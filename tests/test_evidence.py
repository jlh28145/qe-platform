from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_plan_publication_postgres import author_identity

from qe_platform.errors import DomainError
from qe_platform.evidence.contracts import EvidenceReference
from qe_platform.evidence.models import EvidenceReferenceRow
from qe_platform.execution.attempt_contracts import SubmitAttempt
from qe_platform.execution.attempt_models import RunEvent
from qe_platform.execution.attempt_service import AttemptService

REFERENCES: list[dict[str, Any]] = [
    {
        "kind": "log",
        "locator_type": "artifact_id",
        "locator": "DEMO-LOG-004",
        "step_index": 1,
        "timebase": {
            "domain": "device_monotonic_since_boot",
            "units": "milliseconds",
            "origin": "fictional-boot-1",
            "native_start": "000123.4500",
        },
    },
    {
        "kind": "video",
        "locator_type": "https_uri",
        "locator": "https://example.invalid/lab/video-004",
        "timebase": {
            "domain": "video_presentation_time",
            "units": "seconds",
            "native_start": "0.000000",
            "sync_quality": "unknown",
        },
    },
]


@pytest.mark.parametrize(
    "locator",
    [
        "javascript:alert(1)",
        "http://example.invalid/log",
        "https://user:secret@example.invalid/log",
        "https://example.invalid/log?token=secret",
        "https://example.invalid/log#fragment",
        "https://example.invalid/\\evil",
        " \n",
    ],
)
def test_unsafe_links_rejected(locator: str) -> None:
    with pytest.raises(ValidationError):
        EvidenceReference(kind="log", locator_type="https_uri", locator=locator)


def test_unverified_checksum_and_timebase_contract() -> None:
    ref = EvidenceReference.model_validate(REFERENCES[0])
    assert ref.timebase and ref.timebase.native_start == "000123.4500"
    with pytest.raises(ValidationError):
        EvidenceReference.model_validate({**REFERENCES[0], "verified": True})
    with pytest.raises(ValidationError):
        EvidenceReference.model_validate({**REFERENCES[0], "reported_sha256": "bad"})
    with pytest.raises(ValidationError):
        EvidenceReference.model_validate({**REFERENCES[0], "step_index": True})


@pytest.mark.postgres
def test_evidence_is_atomic_replayable_and_preserves_clocks(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit)
    service = AttemptService(publication_engine)
    request = attempt_input(run, evidence_references=REFERENCES)
    key = uuid4()
    _, receipt = service.submit(UUID(run["run_id"]), key, request, EXECUTOR)
    assert service.submit(UUID(run["run_id"]), key, request, EXECUTOR) == (False, receipt)
    restored = receipt["evidence_references"]
    assert restored[0]["timebase"]["native_start"] == "000123.4500"
    assert restored[1]["timebase"]["domain"] == "video_presentation_time"
    assert restored[1]["timebase"]["sync_quality"] == "unknown"
    assert (
        restored
        == service.history(UUID(run["run_id"]), author_identity(), 0, 10)["items"][0][
            "evidence_references"
        ]
    )
    assert runs.read(UUID(run["run_id"]), EXECUTOR)["revision"] == 1
    with Session(publication_engine) as session:
        assert session.scalar(select(func.count()).select_from(EvidenceReferenceRow)) == 2
    changed = request.model_dump(mode="json")
    changed["evidence_references"][0]["locator"] = "DEMO-LOG-CHANGED"
    with pytest.raises(DomainError, match="different input"):
        service.submit(UUID(run["run_id"]), key, SubmitAttempt.model_validate(changed), EXECUTOR)
    for statement in [
        "UPDATE evidence_references SET position = position",
        "DELETE FROM evidence_references",
        "TRUNCATE evidence_references",
    ]:
        with pytest.raises(IntegrityError, match="immutable"):
            with publication_engine.begin() as connection:
                connection.execute(text(statement))


@pytest.mark.postgres
def test_bad_frozen_step_does_not_partially_save(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    request = attempt_input(run, evidence_references=[{**REFERENCES[0], "step_index": 2}])
    with pytest.raises(DomainError) as error:
        AttemptService(publication_engine).submit(UUID(run["run_id"]), uuid4(), request, EXECUTOR)
    assert error.value.code == "INVALID_EVIDENCE_STEP"
    with Session(publication_engine) as session:
        assert session.scalar(select(func.count()).select_from(RunEvent)) == 0
        assert session.scalar(select(func.count()).select_from(EvidenceReferenceRow)) == 0


@pytest.mark.postgres
def test_evidence_downgrade_refuses_to_destroy_history(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from alembic.config import Config

    from alembic import command

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = AttemptService(publication_engine)
    service.submit(
        UUID(run["run_id"]), uuid4(), attempt_input(run, evidence_references=REFERENCES), EXECUTOR
    )
    with pytest.raises(DBAPIError, match="evidence history prevents downgrade"):
        with publication_engine.begin() as connection:
            config = Config("alembic.ini")
            config.attributes["connection"] = connection
            command.downgrade(config, "0004")
    assert (
        len(
            service.history(UUID(run["run_id"]), EXECUTOR, 0, 10)["items"][0]["evidence_references"]
        )
        == 2
    )


@pytest.mark.postgres
def test_event_cannot_commit_without_its_claimed_evidence(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from test_attempts_postgres import raw_attempt, raw_event

    from qe_platform.contexts.canonical import context_bytes, digest

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    request = attempt_input(run, evidence_references=REFERENCES)
    event = raw_event(run, request)
    event.request_payload["algorithm"] = "qe-execution-input-v2"
    event.canonical_content = context_bytes(event.request_payload)
    event.payload_digest = digest(event.canonical_content)
    with pytest.raises(IntegrityError, match="evidence aggregate mismatch"):
        with Session(publication_engine) as session, session.begin():
            session.add(event)
            session.flush()
            session.add(raw_attempt(event, request))
    with Session(publication_engine) as session:
        assert session.scalar(select(func.count()).select_from(RunEvent)) == 0


@pytest.mark.postgres
def test_legacy_attempt_digest_and_receipt_replay_survive_upgrade(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from alembic.config import Config
    from test_attempts_postgres import raw_attempt, raw_event

    from alembic import command

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    request = attempt_input(run)
    with publication_engine.begin() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.downgrade(config, "0004")
    event = raw_event(run, request)
    with Session(publication_engine) as session, session.begin():
        session.add(event)
        session.flush()
        session.add(raw_attempt(event, request))
        key, before = event.submission_id, event.payload_digest
    with publication_engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        command.check(config)
    created, receipt = AttemptService(publication_engine).submit(
        UUID(run["run_id"]), key, request, EXECUTOR
    )
    assert created is False and receipt["payload_digest"] == before
    assert receipt["evidence_references"] == []


def test_attempt_limits_reference_count_and_does_not_accept_verified_claims() -> None:
    from uuid import uuid4

    body = {
        "run_case_id": str(uuid4()),
        "expected_revision": 0,
        "outcome": "passed",
        "evidence_references": [REFERENCES[0]] * 21,
    }
    with pytest.raises(ValidationError):
        SubmitAttempt.model_validate(body)
    with pytest.raises(ValidationError):
        EvidenceReference.model_validate(
            {**REFERENCES[0], "retention_status": "verified_available"}
        )


@pytest.mark.postgres
def test_evidence_from_another_attempt_cannot_be_added_later(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from qe_platform.contexts.canonical import context_bytes, digest

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = AttemptService(publication_engine)
    _, first = service.submit(UUID(run["run_id"]), uuid4(), attempt_input(run), EXECUTOR)
    reference = EvidenceReference.model_validate(REFERENCES[0]).model_dump(mode="json")
    content = context_bytes(reference)
    with pytest.raises(IntegrityError, match="evidence aggregate mismatch"):
        with Session(publication_engine) as session, session.begin():
            session.add(
                EvidenceReferenceRow(
                    attempt_id=UUID(first["attempt_id"]),
                    position=0,
                    reference_payload=reference,
                    canonical_content=content,
                    payload_digest=digest(content),
                )
            )
    assert (
        service.history(UUID(run["run_id"]), EXECUTOR, 0, 10)["items"][0]["evidence_references"]
        == []
    )
