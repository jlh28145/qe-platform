import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from qe_platform.db import Base


class RunEvent(Base):
    __tablename__ = "run_events"
    __table_args__ = (
        UniqueConstraint("run_id", "revision", name="uq_run_event_revision"),
        UniqueConstraint("run_id", "source_id", "submission_id", name="uq_run_event_delivery"),
        UniqueConstraint("id", "run_id", "revision", name="uq_run_event_identity"),
        Index(
            "uq_run_terminal_event",
            "run_id",
            unique=True,
            postgresql_where=text("kind IN ('completed', 'cancelled')"),
        ),
        CheckConstraint("revision > 0", name="ck_event_revision"),
        CheckConstraint(
            "COALESCE(jsonb_typeof(request_payload->'request'->'expected_revision') "
            "= 'number', false)",
            name="ck_event_request_shape",
        ),
        CheckConstraint(
            "kind = 'attempt' OR COALESCE("
            "jsonb_typeof(request_payload->'request'->'reason') = 'string' "
            "AND length(request_payload->'request'->>'reason') <= 8000, false)",
            name="ck_event_close_shape",
        ),
        CheckConstraint(
            "kind <> 'attempt' OR COALESCE("
            "jsonb_typeof(request_payload->'request'->'run_case_id') = 'string' AND "
            "jsonb_typeof(request_payload->'request'->'outcome') = 'string' AND "
            "jsonb_typeof(request_payload->'request'->'observation') = 'string' AND "
            "jsonb_typeof(request_payload->'request'->'run_target_id') IN ('string', 'null') AND "
            "jsonb_typeof(request_payload->'request'->'client_recorded_at') "
            "IN ('string', 'null'), false)",
            name="ck_event_attempt_shape",
        ),
        CheckConstraint(
            "kind IN ('attempt', 'completed', 'cancelled', 'imported')", name="ck_event_kind"
        ),
        CheckConstraint(
            "(source_id = 'manual' AND kind IN ('attempt','completed','cancelled')) OR "
            "(source_id = 'junit' AND kind = 'attempt') OR "
            "(source_id = 'junit-import' AND kind = 'imported')",
            name="ck_event_source",
        ),
        CheckConstraint(
            "length(trim(actor_subject)) > 0 AND length(trim(actor_issuer)) > 0",
            name="ck_event_actor",
        ),
        CheckConstraint(
            "payload_digest = 'sha256:' || encode(sha256(canonical_content), 'hex')",
            name="ck_event_digest",
        ),
        CheckConstraint(
            "convert_from(canonical_content, 'UTF8')::jsonb = request_payload",
            name="ck_event_bytes",
        ),
        CheckConstraint(
            "COALESCE(request_payload->>'algorithm' IN "
            "('qe-execution-input-v1', 'qe-execution-input-v2', "
            "'qe-execution-input-v3', 'qe-junit-import-v1') AND "
            "request_payload->>'run_id' = run_id::text AND request_payload->>'kind' = kind AND "
            "request_payload->>'source_id' = source_id AND "
            "request_payload->'actor'->>'subject' = actor_subject AND "
            "request_payload->'actor'->>'issuer' = actor_issuer, false)",
            name="ck_event_payload",
        ),
        CheckConstraint(
            "(source_id = 'manual' AND request_payload->>'algorithm' IN "
            "('qe-execution-input-v1','qe-execution-input-v2')) OR "
            "(source_id = 'junit' AND request_payload->>'algorithm' = 'qe-execution-input-v3') OR "
            "(source_id = 'junit-import' AND request_payload->>'algorithm' = 'qe-junit-import-v1')",
            name="ck_event_algorithm_source",
        ),
        CheckConstraint(
            "kind <> 'cancelled' OR "
            "COALESCE(request_payload->'request'->>'reason' ~ '[^[:space:]]', false)",
            name="ck_cancel_reason",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("test_runs.id"))
    revision: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[str] = mapped_column(String(80))
    submission_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    actor_subject: Mapped[str] = mapped_column(String)
    actor_issuer: Mapped[str] = mapped_column(String)
    canonical_content: Mapped[bytes] = mapped_column(LargeBinary)
    request_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    payload_digest: Mapped[str] = mapped_column(String(71))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class ExecutionAttempt(Base):
    __tablename__ = "execution_attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "run_id", "revision"],
            ["run_events.id", "run_events.run_id", "run_events.revision"],
        ),
        ForeignKeyConstraint(["run_id", "run_case_id"], ["run_cases.run_id", "run_cases.id"]),
        ForeignKeyConstraint(["run_id", "run_target_id"], ["run_targets.run_id", "run_targets.id"]),
        Index("ix_attempt_latest", "run_id", "run_case_id", "revision"),
        CheckConstraint(
            "outcome IN ('passed', 'failed', 'blocked', 'skipped')", name="ck_attempt_outcome"
        ),
        CheckConstraint("length(observation) <= 8000", name="ck_attempt_observation_size"),
        CheckConstraint(
            "outcome NOT IN ('failed', 'blocked') OR observation ~ '[^[:space:]]'",
            name="ck_attempt_reason",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    revision: Mapped[int] = mapped_column(Integer)
    run_case_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    run_target_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    outcome: Mapped[str] = mapped_column(String(12))
    observation: Mapped[str] = mapped_column(String(8000))
    client_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
