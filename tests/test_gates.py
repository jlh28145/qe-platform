import copy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_junit_imports import CI, XML, options

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.reports import ReportService
from qe_platform.gates.contracts import EvaluateGate
from qe_platform.gates.models import GateEvaluation, GatePolicy
from qe_platform.gates.policy import default_policy, evaluate
from qe_platform.gates.service import GateService
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.ingestion.service import ImportService

pytestmark = pytest.mark.postgres
REVIEWER = VerifiedIdentity(
    "synthetic-reviewer",
    EXECUTOR.issuer,
    "qe-browser",
    "human",
    frozenset({"lumen-demo:reviewer"}),
    frozenset({"openid"}),
)


def test_gate_history_retains_fail_after_retest_and_has_no_execution_side_effects(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit)
    reports = ReportService(publication_engine)
    gates = GateService(publication_engine)
    before = reports.summary(UUID(run["run_id"]), EXECUTOR)
    _, initial = gates.evaluate(
        UUID(run["run_id"]), uuid4(), EvaluateGate(expected_revision=0, policy_version=1), REVIEWER
    )
    assert initial["outcome"] == "needs_review"
    assert reports.summary(UUID(run["run_id"]), EXECUTOR) == before
    attempts = AttemptService(publication_engine)
    attempts.submit(
        UUID(run["run_id"]),
        uuid4(),
        attempt_input(run, outcome="failed", observation="Synthetic failure"),
        EXECUTOR,
    )
    key = uuid4()
    request = EvaluateGate(expected_revision=1, policy_version=1)
    _, failed = gates.evaluate(UUID(run["run_id"]), key, request, REVIEWER)
    assert failed["outcome"] == "fail"
    attempts.submit(UUID(run["run_id"]), uuid4(), attempt_input(run, 1), EXECUTOR)
    attempts.submit(UUID(run["run_id"]), uuid4(), attempt_input(run, 2, case=1), EXECUTOR)
    _, passed = gates.evaluate(
        UUID(run["run_id"]), uuid4(), EvaluateGate(expected_revision=3, policy_version=1), REVIEWER
    )
    assert passed["outcome"] == "pass" and passed["sequence"] == 3
    assert gates.read(UUID(run["run_id"]), UUID(failed["evaluation_id"]), REVIEWER) == failed
    assert gates.evaluate(UUID(run["run_id"]), key, request, REVIEWER) == (False, failed)
    assert failed["input_digest"] != passed["input_digest"]
    assert passed["policy"] == default_policy()
    assert passed["policy_digest"] == digest(context_bytes(passed["policy"]))
    assert passed["input_digest"] == passed["report"]["input_digest"]
    assert runs.read(UUID(run["run_id"]), EXECUTOR)["revision"] == 3
    first = gates.history(UUID(run["run_id"]), EXECUTOR, 0, 1)
    assert first["next_after_sequence"] == 1 and first["items"][0]["sequence"] == 1


@pytest.mark.parametrize(
    "status,outcome",
    [
        ("not_run", "needs_review"),
        ("passed", "pass"),
        ("failed", "fail"),
        ("blocked", "needs_review"),
        ("skipped", "needs_review"),
    ],
)
def test_deterministic_rules_and_critical_failure_reason(
    publication_engine: Engine, definition_repo: tuple[Path, str], status: str, outcome: str
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    report = ReportService(publication_engine).summary(UUID(run["run_id"]), EXECUTOR)
    for case in report["run"]["cases"]:
        case["status"] = status
    report["run"]["cases"][0]["definition"]["priority"] = "critical"
    report.pop("input_digest")
    report["input_digest"] = digest(context_bytes(report))
    result = evaluate(report)
    assert result["outcome"] == outcome
    assert evaluate(copy.deepcopy(report)) == result
    if status == "failed":
        assert result["reasons"][0]["rule_id"] == "critical_failure"
        assert result["reasons"][0]["outcome"] == "fail"


def test_unresolved_import_requires_review_even_if_later_clean_reports_arrive(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    ImportService(publication_engine).ingest(UUID(run["run_id"]), uuid4(), options(run), XML, CI)
    AttemptService(publication_engine).submit(
        UUID(run["run_id"]), uuid4(), attempt_input(run, 2), EXECUTOR
    )
    _, evaluation = GateService(publication_engine).evaluate(
        UUID(run["run_id"]), uuid4(), EvaluateGate(expected_revision=3, policy_version=1), REVIEWER
    )
    assert evaluation["outcome"] == "needs_review"
    assert (
        next(
            reason for reason in evaluation["reasons"] if reason["rule_id"] == "unresolved_imports"
        )["outcome"]
        == "needs_review"
    )


def test_gate_permission_stale_conflicts_and_policy_version_pin(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = GateService(publication_engine)
    key = uuid4()
    request = EvaluateGate(expected_revision=0, policy_version=1)
    for actor in [EXECUTOR, CI]:
        with pytest.raises(DomainError) as error:
            service.evaluate(UUID(run["run_id"]), key, request, actor)
        assert error.value.status == 403
    _, saved = service.evaluate(UUID(run["run_id"]), key, request, REVIEWER)
    with pytest.raises(DomainError) as error:
        service.evaluate(
            UUID(run["run_id"]), key, EvaluateGate(expected_revision=1, policy_version=1), REVIEWER
        )
    assert error.value.code == "IDEMPOTENCY_CONFLICT"
    with pytest.raises(DomainError) as error:
        service.evaluate(
            UUID(run["run_id"]),
            uuid4(),
            EvaluateGate(expected_revision=1, policy_version=1),
            REVIEWER,
        )
    assert error.value.code == "STALE_RUN"
    changed = default_policy()
    changed["requires_completed_run"] = True
    monkeypatch.setattr("qe_platform.gates.service.default_policy", lambda: changed)
    with pytest.raises(DomainError) as error:
        service.evaluate(UUID(run["run_id"]), uuid4(), request, REVIEWER)
    assert error.value.code == "GATE_POLICY_VERSION_CONFLICT"
    assert service.read(UUID(run["run_id"]), UUID(saved["evaluation_id"]), REVIEWER) == saved


def test_gate_concurrent_retry_is_one_evaluation(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = GateService(publication_engine)
    key = uuid4()
    barrier = Barrier(3)

    def submit(_: int) -> bool:
        barrier.wait(timeout=10)
        return service.evaluate(
            UUID(run["run_id"]), key, EvaluateGate(expected_revision=0, policy_version=1), REVIEWER
        )[0]

    with ThreadPoolExecutor(max_workers=3) as pool:
        assert sum(pool.map(submit, range(3))) == 1
    assert len(service.history(UUID(run["run_id"]), REVIEWER, 0, 10)["items"]) == 1


def test_gate_rows_are_immutable_and_downgrade_refuses_decision_loss(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from alembic.config import Config

    from alembic import command

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    GateService(publication_engine).evaluate(
        UUID(run["run_id"]), uuid4(), EvaluateGate(expected_revision=0, policy_version=1), REVIEWER
    )
    for table in ["gate_policies", "gate_evaluations"]:
        for sql in [
            f"UPDATE {table} SET policy_digest = policy_digest",
            f"DELETE FROM {table}",
            f"TRUNCATE {table} CASCADE",
        ]:
            with pytest.raises(IntegrityError, match="immutable"):
                with publication_engine.begin() as connection:
                    connection.execute(text(sql))
    with pytest.raises(DBAPIError, match="gate history prevents downgrade"):
        with publication_engine.begin() as connection:
            config = Config("alembic.ini")
            config.attributes["connection"] = connection
            command.downgrade(config, "0006")
    with Session(publication_engine) as session:
        assert session.scalar(select(GatePolicy.version)) == 1
        assert session.scalar(select(GateEvaluation.outcome)) == "needs_review"


def test_gate_http_contract_and_authorization(
    publication_engine: Engine,
    definition_repo: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from test_plan_publication_postgres import author_identity

    from qe_platform.gates.http import gates_router
    from qe_platform.http_errors import domain_error

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    actor = REVIEWER

    def authenticate() -> VerifiedIdentity:
        return actor

    app = FastAPI()
    app.state.database_engine = publication_engine
    app.add_exception_handler(DomainError, domain_error)
    app.include_router(gates_router(authenticate))
    path = f"/api/v1/runs/{run['run_id']}/gate-evaluations"
    key = str(uuid4())
    headers = {"Idempotency-Key": key}
    with TestClient(app) as client:
        for denied in [author_identity(), EXECUTOR, CI]:
            actor = denied
            assert (
                client.post(path, json={"expected_revision": 0}, headers=headers).status_code == 403
            )
        actor = REVIEWER
        assert client.post(path, json={"expected_revision": 0}).status_code == 422
        assert (
            client.post(path, json={"expected_revision": True}, headers=headers).status_code == 422
        )
        unsupported = client.post(
            path, json={"expected_revision": 0, "policy_version": 999}, headers=headers
        )
        assert unsupported.status_code == 404
        result = client.post(path, json={"expected_revision": 0}, headers=headers)
        assert result.status_code == 201
        assert result.headers["Cache-Control"] == "no-store"
        replay = client.post(path, json={"expected_revision": 0}, headers=headers)
        assert replay.status_code == 200 and replay.json() == result.json()
        conflict = client.post(path, json={"expected_revision": 1}, headers=headers)
        assert conflict.status_code == 409
        stale = client.post(
            path, json={"expected_revision": 1}, headers={"Idempotency-Key": str(uuid4())}
        )
        assert stale.status_code == 409
        actor = EXECUTOR
        saved = client.get(f"{path}/{result.json()['evaluation_id']}")
        assert saved.json() == result.json()
        assert saved.headers["Cache-Control"] == "no-store"
        assert client.get(path).json()["items"][0]["outcome"] == "needs_review"
        assert client.get(path + "?limit=101").status_code == 422


def test_execution_racing_evaluation_never_stores_a_mixed_revision(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    run_id = UUID(run["run_id"])
    barrier = Barrier(2)

    def write() -> None:
        barrier.wait(timeout=10)
        AttemptService(publication_engine).submit(
            run_id,
            uuid4(),
            attempt_input(run, outcome="failed", observation="Synthetic race"),
            EXECUTOR,
        )

    def decide() -> dict[str, object] | None:
        barrier.wait(timeout=10)
        try:
            return GateService(publication_engine).evaluate(
                run_id, uuid4(), EvaluateGate(expected_revision=0, policy_version=1), REVIEWER
            )[1]
        except DomainError as error:
            assert error.code == "STALE_RUN"
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(write)
        decision = pool.submit(decide).result(timeout=20)
        writer.result(timeout=20)
    if decision is not None:
        assert decision["run_revision"] == 0 and decision["outcome"] == "needs_review"
        saved = GateService(publication_engine).read(
            run_id, UUID(str(decision["evaluation_id"])), REVIEWER
        )
        assert saved["report"]["totals"]["attempts"] == 0
    assert ReportService(publication_engine).summary(run_id, EXECUTOR)["totals"]["failed"] == 1
