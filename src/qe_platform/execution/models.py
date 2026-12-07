import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from qe_platform.db import Base


class Run(Base):
    __tablename__ = "test_runs"
    __table_args__ = (
        UniqueConstraint("project_id", "submission_id", name="uq_run_submission"),
        UniqueConstraint("id", "project_id", name="uq_run_project"),
        UniqueConstraint("id", "plan_version_id", name="uq_run_plan"),
        UniqueConstraint("environment_snapshot_id", name="uq_run_environment"),
        ForeignKeyConstraint(
            ["project_id", "plan_version_id"], ["plan_versions.project_id", "plan_versions.id"]
        ),
        ForeignKeyConstraint(
            ["project_id", "environment_snapshot_id"],
            ["environment_snapshots.project_id", "environment_snapshots.id"],
        ),
        CheckConstraint("target_count BETWEEN 0 AND 20", name="ck_run_target_count"),
        CheckConstraint("input_digest ~ '^sha256:[0-9a-f]{64}$'", name="ck_run_input_digest"),
        CheckConstraint(
            "length(trim(created_subject)) > 0 AND length(trim(created_issuer)) > 0",
            name="ck_run_actor",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    plan_version_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    environment_snapshot_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    submission_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    input_digest: Mapped[str] = mapped_column(String(71))
    target_count: Mapped[int] = mapped_column(Integer)
    created_subject: Mapped[str] = mapped_column(String)
    created_issuer: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RunTarget(Base):
    __tablename__ = "run_targets"
    __table_args__ = (
        ForeignKeyConstraint(["run_id", "project_id"], ["test_runs.id", "test_runs.project_id"]),
        ForeignKeyConstraint(
            ["project_id", "target_id", "target_snapshot_id"],
            ["target_snapshots.project_id", "target_snapshots.target_id", "target_snapshots.id"],
        ),
        UniqueConstraint("run_id", "target_id", name="uq_run_target"),
        UniqueConstraint("target_snapshot_id", name="uq_run_target_snapshot"),
        UniqueConstraint("run_id", "id", name="uq_run_target_membership"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    target_snapshot_id: Mapped[uuid.UUID] = mapped_column(Uuid)


class RunCase(Base):
    __tablename__ = "run_cases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "plan_version_id"], ["test_runs.id", "test_runs.plan_version_id"]
        ),
        ForeignKeyConstraint(
            ["plan_version_id", "case_id"], ["plan_items.plan_version_id", "plan_items.case_id"]
        ),
        UniqueConstraint("run_id", "case_id", name="uq_run_case"),
        UniqueConstraint("run_id", "id", name="uq_run_case_membership"),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    plan_version_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    case_id: Mapped[str] = mapped_column(String(80))
