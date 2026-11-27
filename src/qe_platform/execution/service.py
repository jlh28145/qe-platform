from typing import Any
from uuid import UUID

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.contexts.persistence import EnvironmentSnapshot, TargetSnapshot
from qe_platform.contexts.service import capture_contexts, context_view, require
from qe_platform.db import Project
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_models import RunEvent
from qe_platform.execution.contracts import CreateRun
from qe_platform.execution.models import Run, RunCase, RunTarget
from qe_platform.execution.projection import closure_view, event_state, latest_attempts
from qe_platform.identity.policy import Principal
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.plans.contracts import PublicationSettings
from qe_platform.plans.git_source import GitDefinitions
from qe_platform.plans.models import PlanItem, PlanVersion


def run_view(
    session: Session, run: Run, project: str, at_revision: int | None = None
) -> dict[str, Any]:
    plan = session.get(PlanVersion, run.plan_version_id)
    environment = session.get(EnvironmentSnapshot, run.environment_snapshot_id)
    assert plan is not None and environment is not None
    cases = session.execute(
        select(RunCase, PlanItem)
        .join(
            PlanItem,
            (PlanItem.plan_version_id == RunCase.plan_version_id)
            & (PlanItem.case_id == RunCase.case_id),
        )
        .where(RunCase.run_id == run.id)
        .order_by(RunCase.case_id)
    ).all()
    targets = session.execute(
        select(RunTarget, TargetSnapshot)
        .join(TargetSnapshot, TargetSnapshot.id == RunTarget.target_snapshot_id)
        .where(RunTarget.run_id == run.id)
        .order_by(RunTarget.target_id)
    ).all()
    if at_revision is None:
        revision, status, closure = event_state(session, run.id)
    else:
        revision, status, closure = event_state(session, run.id, at_revision)
        source = (
            session.scalar(
                select(RunEvent.source_id).where(
                    RunEvent.run_id == run.id, RunEvent.revision == at_revision
                )
            )
            if at_revision
            else None
        )
        if at_revision < 0 or revision != at_revision or source == "junit":
            raise DomainError(
                422,
                "INVALID_REPORT_REVISION",
                "Select an existing committed run boundary (not an import entry)",
            )
    latest = latest_attempts(session, run.id, revision)
    return {
        "run_id": str(run.id),
        "project_id": project,
        "plan_version_id": str(plan.id),
        "published_label": plan.published_label,
        "plan_digest": plan.canonical_digest,
        "submission_id": str(run.submission_id),
        "status": status,
        "revision": revision,
        "closure": closure_view(closure) if closure else None,
        "created_at": run.created_at.isoformat(),
        "created_by": {"subject": run.created_subject, "issuer": run.created_issuer},
        "environment": context_view(environment),
        "targets": [
            {
                "run_target_id": str(link.id),
                "target_id": str(link.target_id),
                "context": context_view(snapshot),
            }
            for link, snapshot in targets
        ],
        "cases": [
            {
                "run_case_id": str(case.id),
                "case_id": case.case_id,
                "status": latest[case.id]["outcome"] if case.id in latest else "not_run",
                "latest_attempt_id": str(latest[case.id]["id"]) if case.id in latest else None,
                "latest_run_target_id": latest[case.id]["run_target_id"]
                if case.id in latest
                else None,
                "attempt_count": latest[case.id]["attempt_count"] if case.id in latest else 0,
                "revision_digest": item.revision_digest,
                "definition": item.case_content,
            }
            for case, item in cases
        ],
    }


class RunService:
    def __init__(self, engine: Engine, sources: PublicationSettings) -> None:
        self.engine, self.sources = engine, sources

    def create(self, request: CreateRun, principal: Principal) -> tuple[bool, dict[str, Any]]:
        require(principal, "create_run", request.project_id)
        data = request.model_dump(mode="json", exclude={"submission_id"})
        data["targets"] = sorted(data["targets"], key=lambda target: target["target_id"])
        input_digest = digest(context_bytes({"algorithm": "qe-run-input-v1", "request": data}))
        with Session(self.engine) as session, session.begin():
            session.execute(text("SET LOCAL lock_timeout = '10s'"))
            session.execute(text("SET LOCAL statement_timeout = '15s'"))
            project = session.scalar(
                select(Project).where(Project.slug == request.project_id).with_for_update()
            )
            if project is None:
                raise DomainError(404, "PROJECT_NOT_FOUND", "Project does not exist")
            existing = session.scalar(
                select(Run).where(
                    Run.project_id == project.id, Run.submission_id == request.submission_id
                )
            )
            if existing is not None:
                if existing.input_digest != input_digest:
                    raise DomainError(
                        409, "IDEMPOTENCY_CONFLICT", "Run submission ID has different input"
                    )
                return False, run_view(session, existing, project.slug)
            plan = session.scalar(
                select(PlanVersion).where(
                    PlanVersion.id == request.plan_version_id, PlanVersion.project_id == project.id
                )
            )
            if plan is None:
                raise DomainError(
                    404, "PLAN_VERSION_NOT_FOUND", "Published plan not found in project"
                )
            source = self.sources.sources.get(project.slug)
            if source is None or (source.source_id, source.definitions_path) != (
                plan.source_id,
                plan.definitions_path,
            ):
                raise DomainError(
                    503,
                    "PROFILE_SOURCE_UNAVAILABLE",
                    "Configure the published plan's profile source",
                )
            catalog = GitDefinitions(source).read(plan.source_commit)
            shared, targets = capture_contexts(
                session, plan, catalog, request.environment, request.targets, principal
            )
            run = Run(
                project_id=project.id,
                plan_version_id=plan.id,
                environment_snapshot_id=shared.id,
                submission_id=request.submission_id,
                input_digest=input_digest,
                target_count=len(targets),
                created_subject=principal.subject,
                created_issuer=principal.issuer,
            )
            session.add(run)
            session.flush()
            items = list(
                session.scalars(select(PlanItem).where(PlanItem.plan_version_id == plan.id))
            )
            session.add_all(
                [
                    RunCase(run_id=run.id, plan_version_id=plan.id, case_id=item.case_id)
                    for item in items
                ]
            )
            session.add_all(
                [
                    RunTarget(
                        run_id=run.id,
                        project_id=project.id,
                        target_id=target.target_id,
                        target_snapshot_id=target.id,
                    )
                    for target in targets
                ]
            )
            session.flush()
            result = run_view(session, run, project.slug)
        return True, result

    def read(
        self, run_id: UUID, identity: VerifiedIdentity, at_revision: int | None = None
    ) -> dict[str, Any]:
        with Session(self.engine) as session:
            row = session.execute(
                select(Run, Project.slug)
                .join(Project, Project.id == Run.project_id)
                .where(Run.id == run_id)
            ).one_or_none()
            if row is None:
                raise DomainError(404, "RUN_NOT_FOUND", "Run does not exist")
            run, project = row
            if identity.for_project(project) is None:
                raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
            return run_view(session, run, project, at_revision)
