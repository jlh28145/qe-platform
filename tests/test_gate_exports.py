import copy
import json
import stat
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_gates import REVIEWER
from test_report_http_cli import report_server
from typer.testing import CliRunner

from qe_platform.cli import app
from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.gates.client import fetch_gate
from qe_platform.gates.contracts import EvaluateGate
from qe_platform.gates.exports import gate_export, gate_json, gate_markdown, validated_export
from qe_platform.gates.models import GateEvaluation
from qe_platform.gates.service import GateService

pytestmark = pytest.mark.postgres


@pytest.mark.parametrize("version", [1, 2])
def test_original_gate_exports_survive_retests_and_match_stored_receipt_digest(
    publication_engine: Engine,
    definition_repo: tuple[Path, str],
    version: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    run_id = UUID(run["run_id"])
    attempts = AttemptService(publication_engine)
    attempts.submit(
        run_id,
        uuid4(),
        attempt_input(run, outcome="failed", observation="Original synthetic export failure"),
        EXECUTOR,
    )
    service = GateService(publication_engine)
    _, failed = service.evaluate(
        run_id, uuid4(), EvaluateGate(expected_revision=1, policy_version=version), REVIEWER
    )
    exported = gate_export(failed)
    before = gate_json(exported), gate_markdown(exported)
    with Session(publication_engine) as session:
        row = session.get(GateEvaluation, UUID(failed["evaluation_id"]))
        assert row is not None and row.receipt_digest == exported["receipt_digest"]
    attempts.submit(run_id, uuid4(), attempt_input(run, revision=1), EXECUTOR)
    attempts.submit(run_id, uuid4(), attempt_input(run, revision=2, case=1), EXECUTOR)
    repository.rename(repository.with_name("offline-gate-export-source"))

    def refuse_reevaluation(*args: object) -> None:
        raise AssertionError("export must not reevaluate")

    monkeypatch.setattr("qe_platform.gates.service.evaluate", refuse_reevaluation)
    monkeypatch.setattr("qe_platform.gates.service.evaluate_coverage", refuse_reevaluation)
    original = gate_export(service.read(run_id, UUID(failed["evaluation_id"]), EXECUTOR))
    assert (gate_json(original), gate_markdown(original)) == before
    assert original["evaluation"]["outcome"] == "fail"
    assert original["evaluation"]["run_revision"] == 1


@pytest.mark.parametrize("version", [1, 2])
def test_gate_cli_private_files_identity_and_redirects(
    publication_engine: Engine,
    definition_repo: tuple[Path, str],
    version: int,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    run_id = UUID(run["run_id"])
    _, receipt = GateService(publication_engine).evaluate(
        run_id, uuid4(), EvaluateGate(expected_revision=0, policy_version=version), REVIEWER
    )
    exported = gate_export(receipt)
    monkeypatch.setenv("QE_ACCESS_TOKEN", "synthetic-gate-export-secret")
    with report_server(exported) as (origin, state):
        args = ["gate-report", str(run_id), receipt["evaluation_id"], "--api-url", origin]
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 0, result.output
        assert json.loads(result.output) == exported
        assert state["headers"] == ["Bearer synthetic-gate-export-secret"]
        output = tmp_path / "decision.md"
        assert (
            CliRunner()
            .invoke(app, args + ["--format", "markdown", "--output", str(output)])
            .exit_code
            == 0
        )
        before = output.read_bytes()
        assert stat.S_IMODE(output.stat().st_mode) == 0o600
        assert CliRunner().invoke(app, args + ["--output", str(output)]).exit_code == 1
        assert output.read_bytes() == before
        with pytest.raises(ValueError, match="different run or evaluation"):
            fetch_gate(origin, run_id, uuid4(), "synthetic")
        state["redirect"] = True
        state["paths"].clear()
        blocked = CliRunner().invoke(app, args)
        assert blocked.exit_code == 1 and "HTTP 302" in blocked.output
        assert len(state["paths"]) == 1 and "synthetic-gate-export-secret" not in blocked.output


def test_gate_export_validates_nested_inputs_and_escapes_markdown(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    _, receipt = GateService(publication_engine).evaluate(
        UUID(run["run_id"]), uuid4(), EvaluateGate(expected_revision=0, policy_version=2), REVIEWER
    )
    exported = gate_export(receipt)
    bad = copy.deepcopy(exported)
    bad["evaluation"]["coverage"]["totals"]["passed"] = 42
    bad["receipt_digest"] = digest(context_bytes(bad["evaluation"]))
    with pytest.raises(ValueError, match="coverage digest"):
        validated_export(bad)
    hostile = copy.deepcopy(exported)
    value = hostile["evaluation"]
    value["actor"]["subject"] = "<script>synthetic</script>"
    value["reasons"][0]["message"] = "[synthetic](https://example.invalid)|<img>"
    value["policy"]["review_note"] = "````\nsynthetic\n````"
    value["policy_digest"] = digest(context_bytes(value["policy"]))
    hostile["receipt_digest"] = digest(context_bytes(value))
    markdown = gate_markdown(hostile)
    assert "&lt;script&gt;" in markdown and "\\|&lt;img&gt;" in markdown
    assert "`````json" in markdown
    assert "<script>" not in markdown
    value["policy"]["version"] = "<img>"
    value["policy_digest"] = digest(context_bytes(value["policy"]))
    hostile["receipt_digest"] = digest(context_bytes(value))
    with pytest.raises(ValueError, match="policy identity"):
        validated_export(hostile)


def test_gate_export_http_attachment_headers_and_project_access(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from qe_platform.errors import DomainError
    from qe_platform.gates.http import gates_router
    from qe_platform.http_errors import domain_error
    from qe_platform.identity.tokens import VerifiedIdentity

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    _, receipt = GateService(publication_engine).evaluate(
        UUID(run["run_id"]), uuid4(), EvaluateGate(expected_revision=0, policy_version=2), REVIEWER
    )
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    actor = EXECUTOR

    def authenticate() -> VerifiedIdentity:
        return actor

    api = FastAPI()
    api.state.database_engine = publication_engine
    api.add_exception_handler(DomainError, domain_error)
    api.include_router(gates_router(authenticate))
    path = f"/api/v1/runs/{run['run_id']}/gate-evaluations/{receipt['evaluation_id']}/report"
    with TestClient(api) as client:
        for format, media in [("json", "application/json"), ("markdown", "text/markdown")]:
            response = client.get(path, params={"format": format})
            assert response.status_code == 200
            assert response.headers["content-type"].startswith(media)
            assert response.headers["cache-control"] == "no-store"
            assert response.headers["x-content-type-options"] == "nosniff"
            assert response.headers["content-disposition"].startswith(
                'attachment; filename="qe-gate-'
            )
        assert client.get(path + "?format=html").status_code == 422
        actor = VerifiedIdentity(
            "outside",
            EXECUTOR.issuer,
            "qe-browser",
            "human",
            frozenset({"other:viewer"}),
            frozenset({"openid"}),
        )
        assert client.get(path).status_code == 403
