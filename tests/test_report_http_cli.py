import json
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from uuid import UUID, uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_attempts_postgres import EXECUTOR, setup
from test_identity import ISSUER, claims, jwk, sign
from typer.testing import CliRunner

from qe_platform.api import create_app
from qe_platform.cli import app as cli
from qe_platform.execution.report_client import fetch_report
from qe_platform.execution.reports import ReportService
from qe_platform.identity.config import AuthSettings


@pytest.mark.postgres
def test_report_http_requires_project_access_and_downloads_private_snapshots(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    app = create_app(AuthSettings(enabled=True, environment="development", issuer=ISSUER))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(app.state.token_verifier.jwks, "fetch_data", lambda: {"keys": [jwk(key)]})
    headers = {"Authorization": "Bearer " + sign(key, claims("viewer"))}
    path = "/api/v1/runs/" + run["run_id"]
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert client.get(path + "/summary").status_code == 401
        response = client.get(path + "/summary", headers=headers)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["totals"]["not_run"] == 2
        for format, media in [("json", "application/json"), ("markdown", "text/markdown")]:
            exported = client.get(
                path + "/report", params={"revision": 0, "format": format}, headers=headers
            )
            assert exported.status_code == 200
            assert exported.headers["content-type"].startswith(media)
            assert exported.headers["content-disposition"].startswith("attachment;")
            assert exported.headers["x-content-type-options"] == "nosniff"
            assert exported.headers["cache-control"] == "no-store"
            assert response.json()["input_digest"] in exported.text
        assert client.get(path + "/summary?revision=1", headers=headers).status_code == 422
        assert client.get(path + "/report?format=html", headers=headers).status_code == 422
        outside = {
            "Authorization": "Bearer "
            + sign(key, claims(resource_access={"qe-api": {"roles": ["other:viewer"]}}))
        }
        assert client.get(path + "/summary", headers=outside).status_code == 403


@contextmanager
def report_server(payload: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    state: dict[str, Any] = {"redirect": False, "paths": [], "headers": []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            state["paths"].append(self.path)
            state["headers"].append(self.headers.get("Authorization"))
            if state["redirect"]:
                self.send_response(302)
                self.send_header("Location", "/must-not-receive-token")
                self.end_headers()
                return
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.mark.postgres
def test_cli_uses_bearer_read_api_verifies_digest_and_never_overwrites(
    publication_engine: Engine,
    definition_repo: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    payload = ReportService(publication_engine).summary(UUID(run["run_id"]), EXECUTOR, 0)
    monkeypatch.setenv("QE_ACCESS_TOKEN", "synthetic-report-token")
    with report_server(payload) as (origin, state):
        command = ["run-report", run["run_id"], "--api-url", origin, "--revision", "0"]
        result = CliRunner().invoke(cli, command)
        assert result.exit_code == 0, result.output
        assert json.loads(result.output) == payload
        assert state["headers"] == ["Bearer synthetic-report-token"]
        output = tmp_path / "run.md"
        saved = CliRunner().invoke(cli, command + ["--format", "markdown", "--output", str(output)])
        assert saved.exit_code == 0, saved.output
        original = output.read_bytes()
        assert stat.S_IMODE(output.stat().st_mode) == 0o600
        assert CliRunner().invoke(cli, command + ["--output", str(output)]).exit_code == 1
        assert output.read_bytes() == original
        payload["totals"]["passed"] = 999
        bad = CliRunner().invoke(cli, command)
        assert bad.exit_code == 1 and "digest" in bad.output
        state["redirect"] = True
        state["paths"].clear()
        redirected = CliRunner().invoke(cli, command)
        assert redirected.exit_code == 1 and "HTTP 302" in redirected.output
        assert len(state["paths"]) == 1


@pytest.mark.parametrize(
    "origin",
    [
        "http://example.invalid",
        "https://user:password@example.invalid",
        "https://example.invalid/path",
        "https://example.invalid?token=secret",
        "file:///tmp/report",
    ],
)
def test_report_client_rejects_unsafe_origins_without_sending_tokens(origin: str) -> None:
    with pytest.raises(ValueError):
        fetch_report(origin, uuid4(), "synthetic", None)
