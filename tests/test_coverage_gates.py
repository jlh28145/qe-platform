import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_frozen_runs_postgres import run_input
from test_gates import REVIEWER
from test_plan_publication_postgres import AUTHOR

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.contexts.contracts import RegisterTarget
from qe_platform.contexts.service import TargetService
from qe_platform.execution.attempt_contracts import SubmitAttempt
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.contracts import CreateRun
from qe_platform.gates.contracts import EvaluateGate
from qe_platform.gates.models import GateEvaluation
from qe_platform.gates.service import GateService

pytestmark = pytest.mark.postgres


def test_coverage_policy_fails_hidden_unit_failure_and_requires_every_pair(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, first = setup(publication_engine, repository, commit)
    _, target = TargetService(publication_engine).register(
        "lumen-demo",
        RegisterTarget(
            asset_id="GATE-SECOND",
            label="Original coverage gate unit",
            target_type="simulated_device",
        ),
        AUTHOR,
    )
    body = run_input(first["plan_version_id"], first["targets"][0]["target_id"]).model_dump(
        mode="json"
    )
    body["targets"].append(
        {
            "target_id": target["target_id"],
            "profile_id": "lumen-beacon",
            "configuration": {
                "firmware": "synthetic-gate-B",
                "board_revision": "B",
                "operating_mode": "simulation",
            },
        }
    )
    _, run = runs.create(CreateRun.model_validate(body), AUTHOR)
    attempts = AttemptService(publication_engine)
    gates = GateService(publication_engine)
    run_id = UUID(run["run_id"])

    def record(case: int, target: int, revision: int, outcome: str) -> None:
        request = attempt_input(
            run,
            revision=revision,
            case=case,
            outcome=outcome,
            observation="Original synthetic target-specific observation",
        ).model_dump(mode="json")
        request["run_target_id"] = run["targets"][target]["run_target_id"]
        attempts.submit(run_id, uuid4(), SubmitAttempt.model_validate(request), EXECUTOR)

    record(0, 0, 0, "failed")
    record(0, 1, 1, "passed")
    record(1, 1, 2, "passed")
    _, legacy = gates.evaluate(run_id, uuid4(), EvaluateGate(expected_revision=3), REVIEWER)
    assert legacy["outcome"] == "pass" and "coverage" not in legacy
    assert "affected_pairs" not in legacy["reasons"][0]
    key = uuid4()
    request = EvaluateGate(expected_revision=3, policy_version=2)
    _, failed = gates.evaluate(run_id, key, request, REVIEWER)
    assert failed["algorithm"] == "qe-gate-evaluation-v2" and failed["outcome"] == "fail"
    reason = next(r for r in failed["reasons"] if r["rule_id"] == "other_failure")
    assert len(reason["affected_pairs"]) == 1
    assert reason["affected_pairs"][0]["run_target_id"] == run["targets"][0]["run_target_id"]
    assert failed["input_digest"] == digest(
        context_bytes({"report": failed["report"], "coverage": failed["coverage"]})
    )
    assert failed["report_digest"] == failed["report"]["input_digest"]
    assert failed["coverage_digest"] == failed["coverage"]["input_digest"]
    record(0, 0, 3, "passed")
    _, missing = gates.evaluate(
        run_id, uuid4(), EvaluateGate(expected_revision=4, policy_version=2), REVIEWER
    )
    assert missing["outcome"] == "needs_review"
    assert missing["coverage"]["totals"]["not_run"] == 1
    record(1, 0, 4, "blocked")
    _, blocked = gates.evaluate(
        run_id, uuid4(), EvaluateGate(expected_revision=5, policy_version=2), REVIEWER
    )
    assert blocked["outcome"] == "needs_review"
    record(1, 0, 5, "passed")
    _, passed = gates.evaluate(
        run_id, uuid4(), EvaluateGate(expected_revision=6, policy_version=2), REVIEWER
    )
    assert passed["outcome"] == "pass" and passed["coverage"]["totals"]["passed"] == 4
    assert gates.evaluate(run_id, key, request, REVIEWER) == (False, failed)
    assert gates.read(run_id, UUID(legacy["evaluation_id"]), REVIEWER) == legacy
    with Session(publication_engine) as session:
        row = session.get(GateEvaluation, UUID(failed["evaluation_id"]))
        assert row is not None
        assert json.loads(row.input_content) == {
            "report": failed["report"],
            "coverage": failed["coverage"],
        }


def test_migration_preserves_legacy_bytes_and_refuses_coverage_history_loss(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from alembic.config import Config
    from sqlalchemy.exc import DBAPIError

    from alembic import command

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    gates = GateService(publication_engine)
    run_id = UUID(run["run_id"])
    _, legacy = gates.evaluate(run_id, uuid4(), EvaluateGate(expected_revision=0), REVIEWER)
    with Session(publication_engine) as session:
        original = session.scalar(select(GateEvaluation.canonical_content))
    with publication_engine.begin() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.downgrade(config, "0007")
        command.upgrade(config, "head")
    with Session(publication_engine) as session:
        assert session.scalar(select(GateEvaluation.canonical_content)) == original
    assert gates.read(run_id, UUID(legacy["evaluation_id"]), REVIEWER) == legacy
    gates.evaluate(run_id, uuid4(), EvaluateGate(expected_revision=0, policy_version=2), REVIEWER)
    with pytest.raises(DBAPIError, match="coverage gate history prevents downgrade"):
        with publication_engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0007")


def test_coverage_gate_http_keeps_distinct_legacy_and_v2_shapes(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from qe_platform.errors import DomainError
    from qe_platform.gates.http import gates_router
    from qe_platform.http_errors import domain_error

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit, device=False)
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    app = FastAPI()
    app.add_exception_handler(DomainError, domain_error)
    app.include_router(gates_router(lambda: REVIEWER))
    path = f"/api/v1/runs/{run['run_id']}/gate-evaluations"
    with TestClient(app) as client:
        legacy = client.post(
            path, json={"expected_revision": 0}, headers={"Idempotency-Key": str(uuid4())}
        )
        assert legacy.status_code == 201 and "coverage" not in legacy.json()
        result = client.post(
            path,
            json={"expected_revision": 0, "policy_version": 2},
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert result.status_code == 201, result.text
        receipt = result.json()
        assert receipt["outcome"] == "needs_review"
        reason = next(r for r in receipt["reasons"] if r["rule_id"] == "missing_execution")
        assert len(reason["affected_pairs"]) == 2
        assert all(pair["run_target_id"] is None for pair in reason["affected_pairs"])
        assert client.get(path + "/" + receipt["evaluation_id"]).json() == receipt


def test_v2_preserves_critical_failure_cancellation_and_unresolved_import_rules(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    import yaml
    from conftest import git
    from test_junit_imports import CI, XML, options
    from test_plan_publication_postgres import author_identity

    from qe_platform.execution.attempt_contracts import CloseRun
    from qe_platform.ingestion.service import ImportService

    repository, _ = definition_repo
    for path in (repository / "examples").rglob("*.yaml"):
        content = yaml.safe_load(path.read_text())
        if isinstance(content, dict) and content.get("id") == "TC-DEVICE-01":
            content["priority"] = "critical"
            path.write_text(yaml.safe_dump(content))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Original synthetic critical coverage gate case")
    commit = git(repository, "rev-parse", "HEAD")
    _, run = setup(publication_engine, repository, commit)
    run_id = UUID(run["run_id"])
    attempts = AttemptService(publication_engine)
    attempts.submit(
        run_id,
        uuid4(),
        attempt_input(run, outcome="failed", observation="Original critical synthetic failure"),
        EXECUTOR,
    )
    ImportService(publication_engine).ingest(run_id, uuid4(), options(run, revision=1), XML, CI)
    attempts.close(
        run_id,
        uuid4(),
        "cancelled",
        CloseRun(expected_revision=3, reason="Original synthetic cancellation"),
        author_identity(),
    )
    _, result = GateService(publication_engine).evaluate(
        run_id, uuid4(), EvaluateGate(expected_revision=4, policy_version=2), REVIEWER
    )
    reasons = {reason["rule_id"]: reason for reason in result["reasons"]}
    assert result["outcome"] == "fail"
    assert reasons["critical_failure"]["outcome"] == "fail"
    assert reasons["critical_failure"]["affected_pairs"][0]["case_id"] == "TC-DEVICE-01"
    assert reasons["cancelled"]["outcome"] == "needs_review"
    assert reasons["unresolved_imports"]["outcome"] == "needs_review"
