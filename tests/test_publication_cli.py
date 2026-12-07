import json
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Engine
from test_plan_publication_postgres import AUTHOR, make_publisher
from typer.testing import CliRunner

from qe_platform.cli import app
from qe_platform.plans.client import publish_plan
from qe_platform.plans.contracts import PublishRequest


@contextmanager
def publication_server(payload: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    state: dict[str, Any] = {"status": 201, "calls": [], "headers": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            state["calls"].append(
                (self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            )
            state["headers"].append(self.headers.get("Authorization"))
            self.send_response(state["status"])
            if state["status"] == 302:
                self.send_header("Location", "/must-not-receive-token")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def do_GET(self) -> None:
            state["calls"].append((self.path, None))
            self.send_response(500)
            self.end_headers()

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
def test_publish_cli_binds_receipt_and_retries_without_forwarding_credentials(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, commit = definition_repo
    request = PublishRequest(
        project_id="lumen-demo", plan_id="smoke", git_commit=commit, submission_id=uuid4()
    )
    payload = make_publisher(publication_engine, repository).publish(request, AUTHOR).version
    token = "synthetic-publish-secret"
    monkeypatch.setenv("QE_ACCESS_TOKEN", token)
    with publication_server(payload) as (origin, state):
        args = [
            "publish-plan",
            "lumen-demo",
            "smoke",
            commit,
            "--submission-id",
            str(request.submission_id),
            "--api-url",
            origin,
        ]
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 0, result.output
        assert json.loads(result.output)["created"] is True
        assert json.loads(result.output)["plan"]["plan_version_id"] == payload["plan_version_id"]
        assert state["calls"][0] == ("/api/v1/plans/publish", request.model_dump(mode="json"))
        assert state["headers"] == ["Bearer " + token]
        state["status"] = 200
        replay = CliRunner().invoke(app, args)
        assert replay.exit_code == 0
        assert json.loads(replay.output)["created"] is False
        assert state["calls"][0] == state["calls"][1]
        state["status"] = 302
        state["calls"].clear()
        redirected = CliRunner().invoke(app, args)
        assert redirected.exit_code == 1 and "HTTP 302" in redirected.output
        assert len(state["calls"]) == 1 and token not in redirected.output
        state["status"] = 401
        assert "HTTP 401" in CliRunner().invoke(app, args).output
        state["status"] = 200
        payload["snapshot"]["items"][0]["case"]["title"] = "Altered synthetic receipt"
        tampered = CliRunner().invoke(app, args)
        assert tampered.exit_code == 1 and "verification failed" in tampered.output
        assert token not in tampered.output


@pytest.mark.parametrize(
    "origin",
    [
        "http://example.invalid",
        "https://user:secret@example.invalid",
        "https://example.invalid/path",
        "file:///tmp/plan",
    ],
)
def test_publish_client_rejects_unsafe_origins(origin: str) -> None:
    request = PublishRequest(
        project_id="lumen-demo", plan_id="smoke", git_commit="a" * 40, submission_id=uuid4()
    )
    with pytest.raises(ValueError):
        publish_plan(origin, request, "synthetic")


def test_publish_cli_requires_explicit_valid_retry_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QE_ACCESS_TOKEN", "synthetic-never-echo")
    assert CliRunner().invoke(app, ["publish-plan", "lumen-demo", "smoke", "a" * 40]).exit_code != 0
    invalid = CliRunner().invoke(
        app, ["publish-plan", "lumen-demo", "smoke", "HEAD", "--submission-id", str(uuid4())]
    )
    assert invalid.exit_code == 1 and "Invalid project" in invalid.output
    assert "synthetic-never-echo" not in invalid.output
