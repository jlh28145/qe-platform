import copy
import json
import stat
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine
from test_attempts_postgres import EXECUTOR, setup
from test_report_http_cli import report_server
from typer.testing import CliRunner

from qe_platform.cli import app
from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.execution.comparison import ComparisonService
from qe_platform.execution.comparison_client import fetch_comparison
from qe_platform.execution.comparison_exports import comparison_markdown, validated_comparison

pytestmark = pytest.mark.postgres


def test_comparison_cli_verifies_identity_and_private_output(
    publication_engine: Engine,
    definition_repo: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    run_id = UUID(run["run_id"])
    payload = ComparisonService(publication_engine).compare(run_id, run_id, EXECUTOR)
    monkeypatch.setenv("QE_ACCESS_TOKEN", "synthetic-comparison-token")
    with report_server(payload) as (origin, state):
        args = [
            "compare-runs",
            str(run_id),
            str(run_id),
            "--api-url",
            origin,
            "--left-revision",
            "0",
            "--right-revision",
            "0",
        ]
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 0, result.output
        assert json.loads(result.output) == payload
        assert state["headers"] == ["Bearer synthetic-comparison-token"]
        assert "left_revision=0" in state["paths"][0] and "right_revision=0" in state["paths"][0]
        output = tmp_path / "comparison.md"
        saved = CliRunner().invoke(app, args + ["--format", "markdown", "--output", str(output)])
        assert saved.exit_code == 0 and output.read_text().startswith(
            "# QE Platform run comparison"
        )
        assert payload["input_digest"] in output.read_text()
        assert stat.S_IMODE(output.stat().st_mode) == 0o600
        before = output.read_bytes()
        assert CliRunner().invoke(app, args + ["--output", str(output)]).exit_code == 1
        assert output.read_bytes() == before
        with pytest.raises(ValueError, match="different run"):
            fetch_comparison(origin, uuid4(), run_id, "synthetic")
        state["redirect"] = True
        state["paths"].clear()
        redirected = CliRunner().invoke(app, args)
        assert redirected.exit_code == 1 and "HTTP 302" in redirected.output
        assert len(state["paths"]) == 1 and "synthetic-comparison-token" not in redirected.output


def test_comparison_exports_reject_nested_tampering_and_escape_producer_text(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    run_id = UUID(run["run_id"])
    original = ComparisonService(publication_engine).compare(run_id, run_id, EXECUTOR)
    tampered = copy.deepcopy(original)
    tampered["left"]["totals"]["passed"] = 42
    body = dict(tampered)
    body.pop("input_digest")
    tampered["input_digest"] = digest(context_bytes(body))
    with pytest.raises(ValueError, match="Report digest"):
        validated_comparison(tampered)
    hostile = copy.deepcopy(original)
    hostile["context_differences"] = [
        {
            "path": "/<script>|[click](https://example.invalid)",
            "left_present": True,
            "right_present": False,
            "left": "```\n<script>synthetic</script>\n````",
            "right": None,
        }
    ]
    hostile.pop("input_digest")
    hostile["input_digest"] = digest(context_bytes(hostile))
    rendered = comparison_markdown(hostile)
    assert "&lt;script&gt;" in rendered and "\\|" in rendered
    assert "`````json" in rendered
    assert comparison_markdown(hostile) == rendered


def test_comparison_export_http_headers_and_access(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from qe_platform.errors import DomainError
    from qe_platform.execution.http import runs_router
    from qe_platform.http_errors import domain_error
    from qe_platform.identity.tokens import VerifiedIdentity

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    actor = EXECUTOR

    def authenticate() -> VerifiedIdentity:
        return actor

    api = FastAPI()
    api.state.database_engine = publication_engine
    api.add_exception_handler(DomainError, domain_error)
    api.include_router(runs_router(authenticate))
    params = {
        "left_run_id": run["run_id"],
        "right_run_id": run["run_id"],
        "left_revision": 0,
        "right_revision": 0,
    }
    with TestClient(api) as client:
        path = "/api/v1/run-comparison/report"
        for format, media in [("json", "application/json"), ("markdown", "text/markdown")]:
            response = client.get(path, params={**params, "format": format})
            assert response.status_code == 200
            assert response.headers["content-type"].startswith(media)
            assert response.headers["cache-control"] == "no-store"
            assert response.headers["x-content-type-options"] == "nosniff"
            assert response.headers["content-disposition"].startswith(
                'attachment; filename="qe-comparison-'
            )
        assert client.get(path, params={**params, "format": "html"}).status_code == 422
        assert client.get(path, params={**params, "right_revision": 1}).status_code == 422
        actor = VerifiedIdentity(
            "outsider",
            EXECUTOR.issuer,
            "qe-browser",
            "human",
            frozenset({"other:viewer"}),
            frozenset({"openid"}),
        )
        assert client.get(path, params=params).status_code == 403
