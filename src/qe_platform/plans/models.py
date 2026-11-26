"""Published snapshots are immutable; migrations enforce aggregate invariants."""

import uuid
from datetime import datetime
from typing import Any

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
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from qe_platform.db import Base


class PlanVersion(Base):
    __tablename__ = "plan_versions"
    __table_args__ = (
        UniqueConstraint("project_id", "plan_id", "version_number", name="uq_plan_version_number"),
        UniqueConstraint("project_id", "plan_id", "input_digest", name="uq_plan_publication_input"),
        UniqueConstraint("project_id", "id", name="uq_plan_project_id"),
        CheckConstraint(
            "published_label = plan_id || ' v' || version_number::text", name="ck_plan_frozen_label"
        ),
        CheckConstraint("version_number > 0", name="ck_plan_positive_version"),
        CheckConstraint("source_commit ~ '^([0-9a-f]{40}|[0-9a-f]{64})$'", name="ck_plan_commit"),
        CheckConstraint("algorithm = 'qe-snapshot-v1'", name="ck_plan_algorithm"),
        CheckConstraint("input_digest ~ '^sha256:[0-9a-f]{64}$'", name="ck_plan_input_digest"),
        CheckConstraint(
            "canonical_digest = 'sha256:' || encode(sha256(canonical_content), 'hex')",
            name="ck_plan_content_digest",
        ),
        CheckConstraint(
            "convert_from(canonical_content, 'UTF8')::jsonb = snapshot_payload",
            name="ck_plan_payload_bytes",
        ),
        CheckConstraint(
            "COALESCE(snapshot_payload->>'algorithm' = algorithm AND "
            "snapshot_payload->'plan'->>'id' = plan_id AND "
            "jsonb_array_length(snapshot_payload->'items') > 0, false)",
            name="ck_plan_snapshot_shape",
        ),
        CheckConstraint(
            "length(trim(publisher_subject)) > 0 AND length(trim(publisher_issuer)) > 0",
            name="ck_plan_publisher",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), nullable=False)
    plan_id: Mapped[str] = mapped_column(String(80))
    version_number: Mapped[int] = mapped_column(Integer)
    published_label: Mapped[str] = mapped_column(String(120))
    source_id: Mapped[str] = mapped_column(String(80))
    definitions_path: Mapped[str] = mapped_column(String)
    source_commit: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(40))
    input_digest: Mapped[str] = mapped_column(String(71))
    canonical_digest: Mapped[str] = mapped_column(String(71))
    canonical_content: Mapped[bytes] = mapped_column(LargeBinary)
    snapshot_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    publisher_subject: Mapped[str] = mapped_column(String)
    publisher_issuer: Mapped[str] = mapped_column(String)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PlanItem(Base):
    __tablename__ = "plan_items"
    __table_args__ = (
        CheckConstraint(
            "COALESCE(case_content->>'id' = case_id, false)", name="ck_plan_item_case_id"
        ),
        CheckConstraint(
            "revision_digest = 'sha256:' || encode(sha256(case_canonical_content), 'hex')",
            name="ck_item_content_digest",
        ),
        CheckConstraint(
            "convert_from(case_canonical_content, 'UTF8')::jsonb = case_content",
            name="ck_item_payload_bytes",
        ),
        CheckConstraint("revision_digest ~ '^sha256:[0-9a-f]{64}$'", name="ck_plan_item_digest"),
    )
    plan_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plan_versions.id"), primary_key=True
    )
    case_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    revision_digest: Mapped[str] = mapped_column(String(71))
    case_content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    case_canonical_content: Mapped[bytes] = mapped_column(LargeBinary)


class PublicationReceipt(Base):
    __tablename__ = "publication_receipts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "plan_version_id"], ["plan_versions.project_id", "plan_versions.id"]
        ),
        CheckConstraint("input_digest ~ '^sha256:[0-9a-f]{64}$'", name="ck_receipt_digest"),
    )
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    submission_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    plan_version_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    input_digest: Mapped[str] = mapped_column(String(71))
    requester_subject: Mapped[str] = mapped_column(String)
    requester_issuer: Mapped[str] = mapped_column(String)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
