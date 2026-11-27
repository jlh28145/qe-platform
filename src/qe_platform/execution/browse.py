"""Project-scoped, bounded selection data for the run workspace."""

from typing import Any
from uuid import UUID

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from qe_platform.contexts.service import require
from qe_platform.db import Project
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_models import RunEvent
from qe_platform.execution.models import Run
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.plans.contracts import PublicationSettings
from qe_platform.plans.git_source import GitDefinitions
from qe_platform.plans.models import PlanVersion


def project_access(session: Session, slug: str, identity: VerifiedIdentity) -> Project:
    if identity.for_project(slug) is None:
        raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
    project = session.scalar(select(Project).where(Project.slug == slug))
    if project is None:
        raise DomainError(404, "PROJECT_NOT_FOUND", "Project does not exist")
    return project


def bounds(limit: int) -> None:
    if not 1 <= limit <= 100:
        raise DomainError(422, "INVALID_PAGE", "Page size must be between 1 and 100")


class RunBrowser:
    def __init__(self, engine: Engine, sources: PublicationSettings) -> None:
        self.engine, self.sources = engine, sources

    def runs(
        self, project: str, identity: VerifiedIdentity, limit: int, after: UUID | None
    ) -> dict[str, Any]:
        bounds(limit)
        with Session(self.engine) as session:
            owner = project_access(session, project, identity)
            last = (
                select(RunEvent.id)
                .where(RunEvent.run_id == Run.id)
                .order_by(RunEvent.revision.desc())
                .limit(1)
                .correlate(Run)
                .scalar_subquery()
            )
            query = (
                select(Run, PlanVersion.published_label, RunEvent.kind, RunEvent.revision)
                .join(PlanVersion, PlanVersion.id == Run.plan_version_id)
                .outerjoin(RunEvent, RunEvent.id == last)
                .where(Run.project_id == owner.id)
                .order_by(Run.id)
                .limit(limit + 1)
            )
            if after is not None:
                query = query.where(Run.id > after)
            rows = session.execute(query).all()
            return {
                "items": [
                    {
                        "run_id": str(run.id),
                        "plan_version_id": str(run.plan_version_id),
                        "published_label": label,
                        "created_at": run.created_at.isoformat(),
                        "status": "in_progress"
                        if kind in {"attempt", "imported"}
                        else kind or "created",
                        "revision": revision or 0,
                        "target_count": run.target_count,
                    }
                    for run, label, kind, revision in rows[:limit]
                ],
                "next_after": str(rows[limit - 1][0].id) if len(rows) > limit else None,
            }

    def plans(
        self, project: str, identity: VerifiedIdentity, limit: int, after: UUID | None
    ) -> dict[str, Any]:
        bounds(limit)
        with Session(self.engine) as session:
            owner = project_access(session, project, identity)
            query = (
                select(
                    PlanVersion.id,
                    PlanVersion.published_label,
                    PlanVersion.source_commit,
                    func.jsonb_array_length(PlanVersion.snapshot_payload["items"]).label(
                        "case_count"
                    ),
                )
                .where(PlanVersion.project_id == owner.id)
                .order_by(PlanVersion.id)
                .limit(limit + 1)
            )
            if after is not None:
                query = query.where(PlanVersion.id > after)
            rows = session.execute(query).all()
            return {
                "items": [
                    {
                        "plan_version_id": str(plan.id),
                        "published_label": plan.published_label,
                        "case_count": plan.case_count,
                        "source_commit": plan.source_commit,
                    }
                    for plan in rows[:limit]
                ],
                "next_after": str(rows[limit - 1].id) if len(rows) > limit else None,
            }

    def profiles(self, plan_id: UUID, identity: VerifiedIdentity) -> dict[str, Any]:
        with Session(self.engine) as session:
            row = session.execute(
                select(PlanVersion, Project.slug)
                .join(Project, Project.id == PlanVersion.project_id)
                .where(PlanVersion.id == plan_id)
            ).one_or_none()
            if row is None:
                raise DomainError(404, "PLAN_VERSION_NOT_FOUND", "Published plan not found")
            plan, project = row
            principal = identity.for_project(project)
            if principal is None:
                raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
            require(principal, "create_run", project)
            source = self.sources.sources.get(project)
            if source is None or (source.source_id, source.definitions_path) != (
                plan.source_id,
                plan.definitions_path,
            ):
                raise DomainError(
                    503, "PROFILE_SOURCE_UNAVAILABLE", "Configure the plan profile source"
                )
            catalog = GitDefinitions(source).read(plan.source_commit)
            return {
                "plan_version_id": str(plan.id),
                "source_commit": plan.source_commit,
                "environment_profiles": [
                    p.model_dump(mode="json") for _, p in sorted(catalog.profiles.items())
                ],
                "target_profiles": [
                    p.model_dump(mode="json") for _, p in sorted(catalog.target_profiles.items())
                ],
            }
