"""Reproductions for the independent review of acb6cb7; synthetic data only."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_frozen_runs_postgres import run_input
from test_gates import REVIEWER
from test_plan_publication_postgres import AUTHOR, author_identity

from qe_platform.contexts.contracts import RegisterTarget
from qe_platform.contexts.service import TargetService
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_contracts import CloseRun, SubmitAttempt
from qe_platform.execution.attempt_models import RunEvent
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.contracts import CreateRun
from qe_platform.execution.reports import ReportService
from qe_platform.gates.contracts import EvaluateGate
from qe_platform.gates.service import GateService


@pytest.fixture()
def multi_run(publication_engine: Engine, definition_repo: tuple[Path, str]) -> dict[str, Any]:
    repository, commit = definition_repo
    runs, first = setup(publication_engine, repository, commit)
    _, target = TargetService(publication_engine).register(
        "lumen-demo",
        RegisterTarget(asset_id="REVIEW-SECOND", label="Synthetic second unit", target_type="sim"),
        AUTHOR,
    )
    body = run_input(first["plan_version_id"], first["targets"][0]["target_id"]).model_dump(
        mode="json"
    )
    body["targets"].append({**body["targets"][0], "target_id": target["target_id"]})
    return runs.create(CreateRun.model_validate(body), AUTHOR)[1]


def record(
    engine: Engine, run: dict[str, Any], case: int, target: int, rev: int, outcome: str
) -> None:
    data = attempt_input(
        run, rev, case=case, outcome=outcome, observation="Synthetic review"
    ).model_dump(mode="json")
    data["run_target_id"] = run["targets"][target]["run_target_id"]
    AttemptService(engine).submit(
        UUID(run["run_id"]), uuid4(), SubmitAttempt.model_validate(data), EXECUTOR
    )


@pytest.mark.postgres
@pytest.mark.parametrize("hidden", ["failed", "not_run"])
def test_default_gate_never_masks_failed_or_unexecuted_target(
    publication_engine: Engine, multi_run: dict[str, Any], hidden: str
) -> None:
    revision = 0
    if hidden == "failed":
        record(publication_engine, multi_run, 0, 0, revision, "failed")
        revision += 1
    for case in range(2):
        record(publication_engine, multi_run, case, 1, revision, "passed")
        revision += 1
    request = EvaluateGate(expected_revision=revision)
    assert request.policy_version == 2
    _, result = GateService(publication_engine).evaluate(
        UUID(multi_run["run_id"]), uuid4(), request, REVIEWER
    )
    assert result["outcome"] == ("fail" if hidden == "failed" else "needs_review")
    with pytest.raises(DomainError, match="multi-target"):
        GateService(publication_engine).evaluate(
            UUID(multi_run["run_id"]),
            uuid4(),
            EvaluateGate(expected_revision=revision, policy_version=1),
            REVIEWER,
        )


@pytest.mark.postgres
def test_completion_requires_every_pair_but_accepts_blocked_and_skipped(
    publication_engine: Engine, multi_run: dict[str, Any]
) -> None:
    attempts = AttemptService(publication_engine)
    run_id = UUID(multi_run["run_id"])
    for case in range(2):
        record(publication_engine, multi_run, case, 0, case, "passed")
    with pytest.raises(DomainError) as rejected:
        attempts.close(
            run_id, uuid4(), "completed", CloseRun(expected_revision=2), author_identity()
        )
    assert rejected.value.code == "RUN_INCOMPLETE"
    record(publication_engine, multi_run, 0, 1, 2, "blocked")
    record(publication_engine, multi_run, 1, 1, 3, "skipped")
    key = uuid4()
    result = attempts.close(
        run_id, key, "completed", CloseRun(expected_revision=4), author_identity()
    )
    assert result[0]
    assert attempts.close(
        run_id, key, "completed", CloseRun(expected_revision=4), author_identity()
    ) == (False, result[1])


@pytest.mark.postgres
def test_attempt_downgrade_refuses_and_preserves_bytes(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from alembic.config import Config

    from alembic import command

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    record(publication_engine, run, 0, 0, 0, "passed")
    with Session(publication_engine) as session:
        before = list(session.scalars(select(RunEvent.canonical_content)))
    with pytest.raises(DBAPIError, match="history prevents downgrade"):
        with publication_engine.begin() as connection:
            config = Config("alembic.ini")
            config.attributes["connection"] = connection
            command.downgrade(config, "0003")
    with Session(publication_engine) as session:
        assert list(session.scalars(select(RunEvent.canonical_content))) == before


@pytest.mark.postgres
def test_legacy_v1_receipt_bytes_and_omitted_default_retry_remain_identical(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from qe_platform.gates.models import GateEvaluation

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = GateService(publication_engine)
    key, run_id = uuid4(), UUID(run["run_id"])
    _, legacy = service.evaluate(
        run_id, key, EvaluateGate(expected_revision=0, policy_version=1), REVIEWER
    )
    with Session(publication_engine) as session:
        original = session.scalar(select(GateEvaluation.canonical_content))
    assert service.evaluate(run_id, key, EvaluateGate(expected_revision=0), REVIEWER) == (
        False,
        legacy,
    )
    with Session(publication_engine) as session:
        assert session.scalar(select(GateEvaluation.canonical_content)) == original
    with pytest.raises(DomainError) as changed:
        service.evaluate(run_id, key, EvaluateGate(expected_revision=0, policy_version=2), REVIEWER)
    assert changed.value.code == "IDEMPOTENCY_CONFLICT"


@pytest.mark.postgres
def test_database_rejects_forged_target_incomplete_completion(
    publication_engine: Engine, multi_run: dict[str, Any]
) -> None:
    from qe_platform.contexts.canonical import context_bytes, digest

    for case in range(2):
        record(publication_engine, multi_run, case, 0, case, "passed")
    content = context_bytes(
        {
            "algorithm": "qe-execution-input-v1",
            "run_id": multi_run["run_id"],
            "kind": "completed",
            "source_id": "manual",
            "actor": {"subject": EXECUTOR.subject, "issuer": EXECUTOR.issuer},
            "request": {"expected_revision": 2, "reason": "Synthetic invalid direct closure"},
        }
    )
    import json

    with pytest.raises(DBAPIError, match="unrecorded case/target pairs"):
        with Session(publication_engine) as session, session.begin():
            session.add(
                RunEvent(
                    run_id=UUID(multi_run["run_id"]),
                    revision=3,
                    kind="completed",
                    source_id="manual",
                    submission_id=uuid4(),
                    actor_subject=EXECUTOR.subject,
                    actor_issuer=EXECUTOR.issuer,
                    canonical_content=content,
                    request_payload=json.loads(content),
                    payload_digest=digest(content),
                )
            )


@pytest.mark.postgres
def test_publication_downgrade_refuses_and_preserves_snapshot(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from alembic.config import Config
    from test_plan_publication_postgres import make_publisher, publication_input

    from alembic import command

    repository, commit = definition_repo
    publisher = make_publisher(publication_engine, repository)
    published = publisher.publish(publication_input(commit), AUTHOR).version
    with pytest.raises(DBAPIError, match="publication history prevents downgrade"):
        with publication_engine.begin() as connection:
            config = Config("alembic.ini")
            config.attributes["connection"] = connection
            command.downgrade(config, "0001")
    assert (
        publisher.read_version(UUID(published["plan_version_id"]), author_identity()) == published
    )


@pytest.mark.postgres
def test_legacy_multi_target_receipt_can_replay_but_no_new_v1_is_accepted(
    publication_engine: Engine, multi_run: dict[str, Any]
) -> None:
    """Seed a structurally valid pre-remediation v1 receipt, including its unsafe old meaning."""
    import json
    from datetime import UTC, datetime

    from qe_platform.contexts.canonical import context_bytes, digest
    from qe_platform.gates.contracts import LegacyGateView
    from qe_platform.gates.models import GateEvaluation, GatePolicy
    from qe_platform.gates.policy import default_policy, evaluate

    for case in range(2):
        record(publication_engine, multi_run, case, 0, case, "passed")
    run_id, key = UUID(multi_run["run_id"]), uuid4()
    report = ReportService(publication_engine).summary(run_id, REVIEWER, 2)
    policy = default_policy()
    policy_bytes = context_bytes(policy)
    request = EvaluateGate(expected_revision=2, policy_version=1)
    fingerprint = digest(
        context_bytes(
            {
                "algorithm": "qe-gate-request-v1",
                "run_id": str(run_id),
                "request": request.model_dump(mode="json"),
                "actor": {
                    "subject": REVIEWER.subject,
                    "issuer": REVIEWER.issuer,
                    "client_id": REVIEWER.client_id,
                },
            }
        )
    )
    when, evaluation_id = datetime.now(UTC), uuid4()
    receipt = LegacyGateView.model_validate(
        {
            "algorithm": "qe-gate-evaluation-v1",
            "evaluation_id": str(evaluation_id),
            "run_id": str(run_id),
            "sequence": 1,
            "run_revision": 2,
            "submission_id": str(key),
            "evaluated_at": when,
            "actor": {"subject": REVIEWER.subject, "issuer": REVIEWER.issuer},
            "client_id": REVIEWER.client_id,
            "policy": policy,
            "policy_digest": digest(policy_bytes),
            "input_digest": report["input_digest"],
            "report": report,
            **evaluate(report),
        }
    ).model_dump(mode="json")
    content = context_bytes(receipt)
    with Session(publication_engine) as session, session.begin():
        session.add(
            GatePolicy(
                policy_id=policy["policy_id"],
                version=1,
                policy_digest=digest(policy_bytes),
                canonical_content=policy_bytes,
                policy_payload=policy,
            )
        )
        session.flush()
        session.add(
            GateEvaluation(
                id=evaluation_id,
                run_id=run_id,
                sequence=1,
                run_revision=2,
                submission_id=key,
                request_digest=fingerprint,
                policy_id=policy["policy_id"],
                policy_version=1,
                policy_digest=digest(policy_bytes),
                input_digest=report["input_digest"],
                input_content=context_bytes(
                    {k: v for k, v in report.items() if k != "input_digest"}
                ),
                outcome=receipt["outcome"],
                evaluated_at=when,
                evaluation_payload=json.loads(content),
                canonical_content=content,
                receipt_digest=digest(content),
            )
        )
    assert receipt["outcome"] == "pass"  # Historical semantics must not be retroactively corrected.
    service = GateService(publication_engine)
    assert service.read(run_id, evaluation_id, REVIEWER) == receipt
    assert service.evaluate(run_id, key, EvaluateGate(expected_revision=2), REVIEWER) == (
        False,
        receipt,
    )
    with Session(publication_engine) as session:
        stored = session.get(GateEvaluation, evaluation_id)
        assert stored is not None and stored.canonical_content == content
    with pytest.raises(DomainError, match="multi-target"):
        service.evaluate(run_id, uuid4(), request, REVIEWER)


@pytest.mark.postgres
def test_pair_completion_upgrade_preserves_legacy_incomplete_closure_bytes(
    publication_engine: Engine, multi_run: dict[str, Any]
) -> None:
    import json

    from alembic.config import Config
    from sqlalchemy import text

    from alembic import command
    from qe_platform.contexts.canonical import context_bytes, digest

    for case in range(2):
        record(publication_engine, multi_run, case, 0, case, "passed")
    config = Config("alembic.ini")
    with publication_engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0008")
    content = context_bytes(
        {
            "algorithm": "qe-execution-input-v1",
            "run_id": multi_run["run_id"],
            "kind": "completed",
            "source_id": "manual",
            "actor": {"subject": EXECUTOR.subject, "issuer": EXECUTOR.issuer},
            "request": {"expected_revision": 2, "reason": "Synthetic historical closure"},
        }
    )
    with Session(publication_engine) as session, session.begin():
        session.add(
            RunEvent(
                run_id=UUID(multi_run["run_id"]),
                revision=3,
                kind="completed",
                source_id="manual",
                submission_id=uuid4(),
                actor_subject=EXECUTOR.subject,
                actor_issuer=EXECUTOR.issuer,
                canonical_content=content,
                request_payload=json.loads(content),
                payload_digest=digest(content),
            )
        )
    with publication_engine.begin() as connection:
        before: Sequence[bytes] = (
            connection.execute(text("SELECT canonical_content FROM run_events ORDER BY revision"))
            .scalars()
            .all()
        )
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        assert (
            connection.execute(text("SELECT canonical_content FROM run_events ORDER BY revision"))
            .scalars()
            .all()
            == before
        )
    with pytest.raises(DBAPIError, match="completion history prevents downgrade"):
        with publication_engine.begin() as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "0008")
