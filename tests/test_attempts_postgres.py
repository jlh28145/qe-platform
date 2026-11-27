from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_frozen_runs_postgres import prepare, run_input
from test_plan_publication_postgres import AUTHOR, author_identity

from qe_platform.errors import DomainError
from qe_platform.execution.attempt_contracts import CloseRun, SubmitAttempt
from qe_platform.execution.attempt_models import ExecutionAttempt, RunEvent
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.service import RunService
from qe_platform.identity.tokens import VerifiedIdentity

pytestmark = pytest.mark.postgres
EXECUTOR = VerifiedIdentity(
    "synthetic-executor",
    AUTHOR.issuer,
    "qe-browser",
    "human",
    frozenset({"lumen-demo:executor"}),
    frozenset({"openid"}),
)


def setup(
    engine: Engine, repository: Path, commit: str, device: bool = True
) -> tuple[RunService, dict[str, Any]]:
    service, plan, target = prepare(engine, repository, commit)
    _, run = service.create(run_input(plan, target if device else None), AUTHOR)
    return service, run


def attempt_input(
    run: dict[str, Any], revision: int = 0, case: int = 0, **updates: Any
) -> SubmitAttempt:
    return SubmitAttempt.model_validate(
        {
            "run_case_id": run["cases"][case]["run_case_id"],
            "run_target_id": run["targets"][0]["run_target_id"] if run["targets"] else None,
            "expected_revision": revision,
            "outcome": "passed",
            **updates,
        }
    )


def totals(engine: Engine) -> tuple[int, int]:
    with Session(engine) as session:
        return (
            session.scalar(select(func.count()).select_from(RunEvent)) or 0,
            session.scalar(select(func.count()).select_from(ExecutionAttempt)) or 0,
        )


def test_retests_preserve_history_and_client_time_does_not_order(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit)
    service = AttemptService(publication_engine)
    first_request = attempt_input(
        run,
        outcome="failed",
        observation="Fictional indicator stayed on",
        client_recorded_at=datetime(2030, 1, 1, tzinfo=UTC),
    )
    key = uuid4()
    created, first = service.submit(UUID(run["run_id"]), key, first_request, EXECUTOR)
    assert created and first["revision"] == 1
    assert first["actor"]["subject"] == EXECUTOR.subject
    assert first["recorded_at"] != first["client_recorded_at"]
    _, second = service.submit(
        UUID(run["run_id"]),
        uuid4(),
        attempt_input(run, 1, client_recorded_at=datetime(2000, 1, 1, tzinfo=UTC)),
        EXECUTOR,
    )
    state = runs.read(UUID(run["run_id"]), author_identity())
    assert state["status"] == "in_progress" and state["revision"] == 2
    assert state["cases"][0]["status"] == "passed"
    assert state["cases"][0]["attempt_count"] == 2
    assert state["cases"][0]["latest_attempt_id"] == second["attempt_id"]
    assert state["cases"][1]["status"] == "not_run"
    with pytest.raises(DomainError) as incomplete:
        service.close(
            UUID(run["run_id"]),
            uuid4(),
            "completed",
            CloseRun(expected_revision=2),
            author_identity(),
        )
    assert incomplete.value.code == "RUN_INCOMPLETE"
    assert incomplete.value.details == {"remaining_cases": 1, "current_revision": 2}
    assert service.submit(UUID(run["run_id"]), key, first_request, EXECUTOR) == (False, first)
    page = service.history(UUID(run["run_id"]), author_identity(), 0, 1)
    assert page["items"] == [first] and page["next_after_revision"] == 1
    assert service.history(UUID(run["run_id"]), author_identity(), 1, 1)["items"] == [second]
    assert totals(publication_engine) == (2, 2)
    assert state["environment"] == run["environment"] and state["targets"] == run["targets"]


def test_stale_and_conflicting_actor_or_payload_fail(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = AttemptService(publication_engine)
    key, request = uuid4(), attempt_input(run)
    service.submit(UUID(run["run_id"]), key, request, EXECUTOR)
    other = VerifiedIdentity(
        "other-executor",
        EXECUTOR.issuer,
        "qe-browser",
        "human",
        EXECUTOR.project_roles,
        EXECUTOR.scopes,
    )
    for payload, actor in [
        (request.model_copy(update={"observation": "changed"}), EXECUTOR),
        (request, other),
    ]:
        with pytest.raises(DomainError) as error:
            service.submit(UUID(run["run_id"]), key, payload, actor)
        assert error.value.code == "IDEMPOTENCY_CONFLICT"
    with pytest.raises(DomainError) as error:
        service.submit(UUID(run["run_id"]), uuid4(), request, EXECUTOR)
    assert error.value.code == "STALE_RUN"
    assert error.value.details == {"current_revision": 1}
    assert totals(publication_engine) == (1, 1)


@pytest.mark.parametrize(
    "change,code",
    [
        ("case", "INVALID_RUN_CASE"),
        ("target", "INVALID_RUN_TARGET"),
        ("missing_target", "TARGET_REQUIRED"),
    ],
)
def test_attempt_requires_selected_case_and_target(
    publication_engine: Engine, definition_repo: tuple[Path, str], change: str, code: str
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    data = attempt_input(run).model_dump(mode="json")
    if change == "case":
        data["run_case_id"] = str(uuid4())
    elif change == "target":
        data["run_target_id"] = str(uuid4())
    else:
        data["run_target_id"] = None
    with pytest.raises(DomainError) as error:
        AttemptService(publication_engine).submit(
            UUID(run["run_id"]), uuid4(), SubmitAttempt.model_validate(data), EXECUTOR
        )
    assert error.value.code == code
    assert totals(publication_engine) == (0, 0)


def test_wrong_run_target_is_rejected(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, a = setup(publication_engine, repository, commit)
    _, b = runs.create(run_input(a["plan_version_id"], a["targets"][0]["target_id"]), AUTHOR)
    with pytest.raises(DomainError) as error:
        AttemptService(publication_engine).submit(
            UUID(a["run_id"]),
            uuid4(),
            attempt_input(a, run_target_id=b["targets"][0]["run_target_id"]),
            EXECUTOR,
        )
    assert error.value.code == "INVALID_RUN_TARGET"
    assert totals(publication_engine) == (0, 0)


@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_submissions_are_ordered_or_conflict(
    publication_engine: Engine, definition_repo: tuple[Path, str], same_key: bool
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit, device=False)
    service, key, barrier = AttemptService(publication_engine), uuid4(), Barrier(4)

    def submit(_: int) -> int:
        barrier.wait(timeout=10)
        try:
            created, _receipt = service.submit(
                UUID(run["run_id"]), key if same_key else uuid4(), attempt_input(run), EXECUTOR
            )
            return 201 if created else 200
        except DomainError as error:
            assert error.code == "STALE_RUN"
            return error.status

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = sorted(pool.map(submit, range(4)))
    assert results == ([200, 200, 200, 201] if same_key else [201, 409, 409, 409])
    assert totals(publication_engine) == (1, 1)


def test_completion_requires_outcomes_and_closes_writes(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit)
    service = AttemptService(publication_engine)
    run_id = UUID(run["run_id"])
    with pytest.raises(DomainError) as error:
        service.close(
            run_id, uuid4(), "completed", CloseRun(expected_revision=0), author_identity()
        )
    assert error.value.code == "RUN_INCOMPLETE"
    first_key, first_request = (
        uuid4(),
        attempt_input(run, outcome="blocked", observation="Fictional simulator unavailable"),
    )
    _, first = service.submit(run_id, first_key, first_request, EXECUTOR)
    service.submit(run_id, uuid4(), attempt_input(run, 1, case=1, outcome="skipped"), EXECUTOR)
    key, request = uuid4(), CloseRun(expected_revision=2, reason="All planned cases reviewed")
    created, closed = service.close(run_id, key, "completed", request, author_identity())
    assert created and closed["revision"] == 3
    assert runs.read(run_id, EXECUTOR)["status"] == "completed"
    assert {case["status"] for case in runs.read(run_id, EXECUTOR)["cases"]} == {
        "blocked",
        "skipped",
    }
    assert service.close(run_id, key, "completed", request, author_identity()) == (False, closed)
    assert service.submit(run_id, first_key, first_request, EXECUTOR) == (False, first)
    with pytest.raises(DomainError) as error:
        service.submit(run_id, uuid4(), attempt_input(run, 3), EXECUTOR)
    assert error.value.code == "RUN_CLOSED"
    with pytest.raises(DomainError) as error:
        service.close(
            run_id,
            uuid4(),
            "cancelled",
            CloseRun(expected_revision=3, reason="new action"),
            author_identity(),
        )
    assert error.value.code == "RUN_CLOSED"
    assert totals(publication_engine) == (3, 2)


def test_cancellation_is_attributable_without_fabricated_attempts(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit, device=False)
    service = AttemptService(publication_engine)
    with pytest.raises(DomainError, match="reason"):
        service.close(
            UUID(run["run_id"]),
            uuid4(),
            "cancelled",
            CloseRun(expected_revision=0),
            author_identity(),
        )
    service.close(
        UUID(run["run_id"]),
        uuid4(),
        "cancelled",
        CloseRun(expected_revision=0, reason="Wrong build selected"),
        author_identity(),
    )
    state = runs.read(UUID(run["run_id"]), EXECUTOR)
    assert state["status"] == "cancelled" and state["revision"] == 1
    assert state["closure"]["actor"]["subject"] == AUTHOR.subject
    assert all(case["status"] == "not_run" for case in state["cases"])
    assert totals(publication_engine) == (1, 0)


@pytest.mark.parametrize("table", ["run_events", "execution_attempts"])
@pytest.mark.parametrize(
    "operation", ["UPDATE {table} SET id=id", "DELETE FROM {table}", "TRUNCATE {table} CASCADE"]
)
def test_attempt_history_is_immutable(
    publication_engine: Engine, definition_repo: tuple[Path, str], table: str, operation: str
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    AttemptService(publication_engine).submit(
        UUID(run["run_id"]), uuid4(), attempt_input(run), EXECUTOR
    )
    with pytest.raises(IntegrityError, match="immutable"), publication_engine.begin() as connection:
        connection.execute(text(operation.format(table=table)))
    assert totals(publication_engine) == (1, 1)


def test_read_projection_uses_a_consistent_revision_watermark(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from qe_platform.execution.projection import event_state

    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit, device=False)

    def interleave(session: Session, run_id: UUID) -> Any:
        state = event_state(session, run_id)
        AttemptService(publication_engine).submit(run_id, uuid4(), attempt_input(run), EXECUTOR)
        return state

    with monkeypatch.context() as patch:
        patch.setattr("qe_platform.execution.service.event_state", interleave)
        original = runs.read(UUID(run["run_id"]), EXECUTOR)
    assert original["revision"] == 0 and original["status"] == "created"
    assert all(case["status"] == "not_run" for case in original["cases"])
    refreshed = runs.read(UUID(run["run_id"]), EXECUTOR)
    assert refreshed["revision"] == 1 and refreshed["cases"][0]["status"] == "passed"


def raw_event(
    run: dict[str, Any], request: SubmitAttempt | CloseRun, revision: int = 1, kind: str = "attempt"
) -> RunEvent:
    import json

    from qe_platform.contexts.canonical import context_bytes, digest

    payload = {
        "algorithm": "qe-execution-input-v1",
        "run_id": run["run_id"],
        "kind": kind,
        "source_id": "manual",
        "actor": {"subject": EXECUTOR.subject, "issuer": EXECUTOR.issuer},
        "request": request.model_dump(mode="json"),
    }
    if isinstance(request, SubmitAttempt) and not request.evidence_references:
        payload["request"].pop("evidence_references", None)
    content = context_bytes(payload)
    return RunEvent(
        run_id=UUID(run["run_id"]),
        revision=revision,
        kind=kind,
        source_id="manual",
        submission_id=uuid4(),
        actor_subject=EXECUTOR.subject,
        actor_issuer=EXECUTOR.issuer,
        canonical_content=content,
        request_payload=json.loads(content),
        payload_digest=digest(content),
    )


def raw_attempt(event: RunEvent, request: SubmitAttempt, **updates: Any) -> ExecutionAttempt:
    return ExecutionAttempt(
        **{
            "id": event.id,
            "run_id": event.run_id,
            "revision": event.revision,
            "run_case_id": request.run_case_id,
            "run_target_id": request.run_target_id,
            "outcome": request.outcome,
            "observation": request.observation,
            "client_recorded_at": request.client_recorded_at,
            **updates,
        }
    )


@pytest.mark.parametrize(
    "mode,match",
    [
        ("missing", "lacks payload"),
        ("target", "explicit run target"),
        ("mismatch", "payload mismatch"),
        ("digest", "ck_event_digest"),
        ("revision", "nonsequential"),
    ],
)
def test_database_attempt_aggregate_guards(
    publication_engine: Engine, definition_repo: tuple[Path, str], mode: str, match: str
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    request = attempt_input(
        run,
        observation="Synthetic operator observation",
        run_target_id=None if mode == "target" else run["targets"][0]["run_target_id"],
    )
    with pytest.raises(IntegrityError, match=match):
        with Session(publication_engine) as session, session.begin():
            event = raw_event(run, request, revision=2 if mode == "revision" else 1)
            if mode == "digest":
                event.payload_digest = "sha256:" + "0" * 64
            session.add(event)
            session.flush()
            if mode != "missing":
                session.add(
                    raw_attempt(
                        event, request, **({"outcome": "blocked"} if mode == "mismatch" else {})
                    )
                )
    assert totals(publication_engine) == (0, 0)


@pytest.mark.parametrize("reference", ["case", "target"])
def test_database_refuses_other_runs_case_or_target(
    publication_engine: Engine, definition_repo: tuple[Path, str], reference: str
) -> None:
    repository, commit = definition_repo
    runs, first = setup(publication_engine, repository, commit)
    _, second = runs.create(
        run_input(first["plan_version_id"], first["targets"][0]["target_id"]), AUTHOR
    )
    request = attempt_input(
        first,
        **(
            {"run_case_id": second["cases"][0]["run_case_id"]}
            if reference == "case"
            else {"run_target_id": second["targets"][0]["run_target_id"]}
        ),
    )
    with pytest.raises(IntegrityError, match="foreign key"):
        with Session(publication_engine) as session, session.begin():
            event = raw_event(first, request)
            session.add(event)
            session.flush()
            session.add(raw_attempt(event, request))
    assert totals(publication_engine) == (0, 0)


def test_database_lifecycle_and_late_insert_guards(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit, device=False)
    with pytest.raises(IntegrityError, match="unrecorded cases"):
        with Session(publication_engine) as session, session.begin():
            session.add(raw_event(run, CloseRun(expected_revision=0), kind="completed"))
    service = AttemptService(publication_engine)
    _, closed = service.close(
        UUID(run["run_id"]),
        uuid4(),
        "cancelled",
        CloseRun(expected_revision=0, reason="Synthetic cancellation"),
        author_identity(),
    )
    with pytest.raises(IntegrityError, match="run is closed"):
        with Session(publication_engine) as session, session.begin():
            session.add(raw_event(run, attempt_input(run, 1), revision=2))
    with pytest.raises(IntegrityError, match="lifecycle event cannot"):
        with Session(publication_engine) as session, session.begin():
            event = session.get(RunEvent, UUID(closed["event_id"]))
            assert event is not None
            session.add(raw_attempt(event, attempt_input(run)))
    assert totals(publication_engine) == (1, 0)


def test_cancel_racing_with_attempt_is_not_a_lost_write(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit, device=False)
    service, barrier = AttemptService(publication_engine), Barrier(2)

    def submit(kind: str) -> int:
        barrier.wait(timeout=10)
        try:
            if kind == "attempt":
                service.submit(UUID(run["run_id"]), uuid4(), attempt_input(run), EXECUTOR)
            else:
                service.close(
                    UUID(run["run_id"]),
                    uuid4(),
                    "cancelled",
                    CloseRun(expected_revision=0, reason="Wrong selected build"),
                    author_identity(),
                )
            return 201
        except DomainError as error:
            assert error.code in {"STALE_RUN", "RUN_CLOSED"}
            return error.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, ["attempt", "cancel"])) == [201, 409]
    state = runs.read(UUID(run["run_id"]), EXECUTOR)
    assert state["revision"] == 1
    assert state["status"] in {"cancelled", "in_progress"}


@pytest.mark.parametrize("reason", [None, 7, "x" * 8001])
def test_database_rejects_invalid_lifecycle_payload(
    publication_engine: Engine, definition_repo: tuple[Path, str], reason: Any
) -> None:
    from qe_platform.contexts.canonical import context_bytes, digest

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit, device=False)
    event = raw_event(run, CloseRun(expected_revision=0), kind="completed")
    event.request_payload["request"]["reason"] = reason
    event.canonical_content = context_bytes(event.request_payload)
    event.payload_digest = digest(event.canonical_content)
    with pytest.raises(IntegrityError, match="ck_event_close_shape"):
        with Session(publication_engine) as session, session.begin():
            session.add(event)
    assert totals(publication_engine) == (0, 0)


def test_attempt_migration_rollback_preserves_frozen_baselines(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from alembic.config import Config

    from alembic import command

    repository, commit = definition_repo
    runs, before = setup(publication_engine, repository, commit)
    service = AttemptService(publication_engine)
    service.submit(UUID(before["run_id"]), uuid4(), attempt_input(before), EXECUTOR)
    service.close(
        UUID(before["run_id"]),
        uuid4(),
        "cancelled",
        CloseRun(expected_revision=1, reason="Synthetic rollback fixture"),
        author_identity(),
    )
    with publication_engine.begin() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.downgrade(config, "0003")
        assert connection.scalar(text("SELECT count(*) FROM test_runs")) == 1
        assert connection.scalar(text("SELECT count(*) FROM run_cases")) == 2
        assert connection.scalar(text("SELECT count(*) FROM run_targets")) == 1
        command.upgrade(config, "head")
        command.check(config)
    assert totals(publication_engine) == (0, 0)
    assert runs.read(UUID(before["run_id"]), author_identity()) == before
