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
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from qe_platform.db import Base


class Target(Base):
    __tablename__ = "test_targets"
    __table_args__ = (
        UniqueConstraint("project_id", "asset_id", name="uq_target_asset"),
        UniqueConstraint("project_id", "id", name="uq_target_project_id"),
        CheckConstraint("asset_id ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$'", name="ck_target_asset"),
        CheckConstraint("length(trim(label)) > 0", name="ck_target_label"),
        CheckConstraint(
            "length(trim(registered_subject)) > 0 AND length(trim(registered_issuer)) > 0",
            name="ck_target_actor",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"))
    asset_id: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(200))
    target_type: Mapped[str] = mapped_column(String(80))
    registered_subject: Mapped[str] = mapped_column(String)
    registered_issuer: Mapped[str] = mapped_column(String)
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ContextColumns:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"))
    profile_id: Mapped[str] = mapped_column(String(80))
    profile_version: Mapped[int] = mapped_column(Integer)
    source_id: Mapped[str] = mapped_column(String(80))
    source_commit: Mapped[str] = mapped_column(String(64))
    definitions_path: Mapped[str] = mapped_column(String)
    profile_content: Mapped[bytes] = mapped_column(LargeBinary)
    canonical_content: Mapped[bytes] = mapped_column(LargeBinary)
    canonical_digest: Mapped[str] = mapped_column(String(71))
    snapshot_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    captured_subject: Mapped[str] = mapped_column(String)
    captured_issuer: Mapped[str] = mapped_column(String)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


def context_constraints(kind: str) -> tuple[CheckConstraint, ...]:
    return (
        CheckConstraint("profile_version > 0", name="ck_context_profile_version"),
        CheckConstraint(
            "canonical_digest = 'sha256:' || encode(sha256(canonical_content), 'hex')",
            name="ck_context_digest",
        ),
        CheckConstraint(
            "convert_from(canonical_content, 'UTF8')::jsonb = snapshot_payload",
            name="ck_context_bytes",
        ),
        CheckConstraint(
            "convert_from(profile_content, 'UTF8')::jsonb = snapshot_payload->'profile'",
            name="ck_context_profile_bytes",
        ),
        CheckConstraint(
            "COALESCE(snapshot_payload->>'profile_digest' = 'sha256:' || "
            "encode(sha256(profile_content), 'hex'), false)",
            name="ck_context_profile_digest",
        ),
        CheckConstraint(
            "COALESCE(snapshot_payload->>'algorithm' = 'qe-context-v1' AND "
            "snapshot_payload->'profile'->>'id' = profile_id AND "
            "(snapshot_payload->'profile'->>'version')::integer = profile_version AND "
            f"snapshot_payload->'profile'->>'kind' = '{kind}' AND "
            "snapshot_payload->'source'->>'id' = source_id AND "
            "snapshot_payload->'source'->>'commit' = source_commit AND "
            "snapshot_payload->'source'->>'definitions_path' = definitions_path AND "
            "snapshot_payload->>'capture_source' = 'operator-entry', false)",
            name="ck_context_shape",
        ),
        CheckConstraint(
            "length(trim(captured_subject)) > 0 AND length(trim(captured_issuer)) > 0",
            name="ck_context_actor",
        ),
    )


class EnvironmentSnapshot(ContextColumns, Base):
    __tablename__ = "environment_snapshots"
    __table_args__ = (
        UniqueConstraint("project_id", "id", name="uq_environment_project_id"),
        Index("ix_environment_snapshots_profile", "project_id", "profile_id", "profile_version"),
        *context_constraints("environment_profile"),
    )


class TargetSnapshot(ContextColumns, Base):
    __tablename__ = "target_snapshots"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "target_id"], ["test_targets.project_id", "test_targets.id"]
        ),
        UniqueConstraint("project_id", "target_id", "id", name="uq_target_snapshot_identity"),
        CheckConstraint(
            "COALESCE(snapshot_payload->'target'->>'id' = target_id::text, false)",
            name="ck_target_snapshot_identity",
        ),
        Index("ix_target_snapshots_profile", "project_id", "profile_id", "profile_version"),
        *context_constraints("target_profile"),
    )
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid)
