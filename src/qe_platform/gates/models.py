from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from qe_platform.db import Base

GATE_IDENTITY = (
    "COALESCE(evaluation_payload->>'algorithm' IN "
    "('qe-gate-evaluation-v1','qe-gate-evaluation-v2') AND "
    "evaluation_payload->>'evaluation_id' = id::text AND "
    "evaluation_payload->>'run_id' = run_id::text AND "
    "evaluation_payload->>'outcome' = outcome AND "
    "evaluation_payload->>'input_digest' = input_digest AND "
    "(CASE WHEN evaluation_payload->>'algorithm' = 'qe-gate-evaluation-v1' THEN "
    "evaluation_payload->'report'->>'input_digest' = input_digest ELSE "
    "evaluation_payload->>'report_digest' = evaluation_payload->'report'->>'input_digest' AND "
    "evaluation_payload->>'coverage_digest' = evaluation_payload->'coverage'->>'input_digest' AND "
    "evaluation_payload->'coverage'->'run' = evaluation_payload->'report'->'run' END) AND "
    "evaluation_payload->'report'->'run'->>'run_id' = run_id::text AND "
    "(evaluation_payload->'report'->'run'->>'revision')::integer = run_revision AND "
    "(evaluation_payload->>'sequence')::integer = sequence AND "
    "evaluation_payload->>'submission_id' = submission_id::text AND "
    "(evaluation_payload->>'evaluated_at')::timestamptz = evaluated_at,false)"
)
GATE_INPUT_BYTES = (
    "COALESCE(convert_from(input_content,'UTF8')::jsonb = "
    "CASE WHEN evaluation_payload->>'algorithm' = 'qe-gate-evaluation-v1' "
    "THEN (evaluation_payload->'report') - 'input_digest' "
    "ELSE jsonb_build_object('report', evaluation_payload->'report', "
    "'coverage', evaluation_payload->'coverage') END, false)"
)


class GatePolicy(Base):
    __tablename__ = "gate_policies"
    __table_args__ = (
        UniqueConstraint("policy_id", "version", "policy_digest", name="uq_gate_policy_content"),
        CheckConstraint("version > 0", name="ck_gate_policy_version"),
        CheckConstraint(
            "policy_digest = 'sha256:' || encode(sha256(canonical_content),'hex')",
            name="ck_gate_policy_digest",
        ),
        CheckConstraint(
            "convert_from(canonical_content,'UTF8')::jsonb = policy_payload",
            name="ck_gate_policy_bytes",
        ),
        CheckConstraint(
            "COALESCE(policy_payload->>'policy_id' = policy_id AND "
            "(policy_payload->>'version')::integer = version,false)",
            name="ck_gate_policy_identity",
        ),
    )
    policy_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_digest: Mapped[str] = mapped_column(String(71))
    canonical_content: Mapped[bytes] = mapped_column(LargeBinary)
    policy_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)


class GateEvaluation(Base):
    __tablename__ = "gate_evaluations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["policy_id", "policy_version", "policy_digest"],
            ["gate_policies.policy_id", "gate_policies.version", "gate_policies.policy_digest"],
        ),
        UniqueConstraint("run_id", "submission_id", name="uq_gate_delivery"),
        UniqueConstraint("run_id", "sequence", name="uq_gate_sequence"),
        CheckConstraint("sequence > 0 AND run_revision >= 0", name="ck_gate_revision"),
        CheckConstraint("outcome IN ('pass','fail','needs_review')", name="ck_gate_outcome"),
        CheckConstraint(
            "input_digest = 'sha256:' || encode(sha256(input_content),'hex')",
            name="ck_gate_input_digest",
        ),
        CheckConstraint(
            GATE_INPUT_BYTES,
            name="ck_gate_input_bytes",
        ),
        CheckConstraint(
            "convert_from(canonical_content,'UTF8')::jsonb = evaluation_payload",
            name="ck_gate_bytes",
        ),
        CheckConstraint(
            "receipt_digest = 'sha256:' || encode(sha256(canonical_content),'hex')",
            name="ck_gate_digest",
        ),
        CheckConstraint(GATE_IDENTITY, name="ck_gate_identity"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("test_runs.id"))
    sequence: Mapped[int] = mapped_column(Integer)
    run_revision: Mapped[int] = mapped_column(Integer)
    submission_id: Mapped[UUID] = mapped_column(Uuid)
    request_digest: Mapped[str] = mapped_column(String(71))
    policy_id: Mapped[str] = mapped_column(String(80))
    policy_version: Mapped[int] = mapped_column(Integer)
    policy_digest: Mapped[str] = mapped_column(String(71))
    input_digest: Mapped[str] = mapped_column(String(71))
    input_content: Mapped[bytes] = mapped_column(LargeBinary)
    outcome: Mapped[str] = mapped_column(String(20))
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evaluation_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    canonical_content: Mapped[bytes] = mapped_column(LargeBinary)
    receipt_digest: Mapped[str] = mapped_column(String(71))
