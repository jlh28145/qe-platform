import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from qe_platform.db import Project
from qe_platform.identity.policy import Principal, allowed
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.plans.contracts import PublicationError, PublicationSettings, PublishRequest
from qe_platform.plans.git_source import GitDefinitions
from qe_platform.plans.models import PlanItem, PlanVersion, PublicationReceipt
from qe_platform.plans.snapshot import canonical_bytes, digest, snapshot


@dataclass(frozen=True)
class PublicationResult:
    created: bool
    version: dict[str, Any]


def version_document(version: PlanVersion, project: str) -> dict[str, Any]:
    return {
        "plan_version_id": str(version.id),
        "project_id": project,
        "plan_id": version.plan_id,
        "version_number": version.version_number,
        "published_label": version.published_label,
        "source_id": version.source_id,
        "definitions_path": version.definitions_path,
        "source_git_commit": version.source_commit,
        "algorithm": version.algorithm,
        "canonical_digest": version.canonical_digest,
        "input_digest": version.input_digest,
        "selected_case_count": len(version.snapshot_payload["items"]),
        "published_at": version.published_at.isoformat(),
        "publisher": {"subject": version.publisher_subject, "issuer": version.publisher_issuer},
        "snapshot": version.snapshot_payload,
    }


class Publisher:
    def __init__(self, engine: Engine, settings: PublicationSettings) -> None:
        self.engine = engine
        self.settings = settings

    def publish(self, request: PublishRequest, principal: Principal) -> PublicationResult:
        if not allowed(principal, "publish", request.project_id) or not principal.issuer:
            raise PublicationError(403, "PERMISSION_DENIED", "Author permission is required")
        source = self.settings.sources.get(request.project_id)
        if source is None:
            raise PublicationError(
                503, "SOURCE_UNCONFIGURED", "No Git source configured for project"
            )
        input_digest = digest(
            canonical_bytes(
                {
                    "algorithm": "qe-snapshot-v1",
                    "project_id": request.project_id,
                    "plan_id": request.plan_id,
                    "source_id": source.source_id,
                    "definitions_path_utf8_hex": source.definitions_path.encode("utf-8").hex(),
                    "source_commit": request.git_commit,
                }
            )
        )
        with Session(self.engine) as session, session.begin():
            session.execute(text("SET LOCAL lock_timeout = '10s'"))
            session.execute(text("SET LOCAL statement_timeout = '15s'"))
            project = session.scalar(
                select(Project).where(Project.slug == request.project_id).with_for_update()
            )
            if project is None:
                raise PublicationError(404, "PROJECT_NOT_FOUND", "Project does not exist")
            receipt = session.get(PublicationReceipt, (project.id, request.submission_id))
            if receipt:
                if receipt.input_digest != input_digest:
                    raise PublicationError(
                        409,
                        "IDEMPOTENCY_CONFLICT",
                        "Submission ID was already used for different input",
                    )
                version = session.get(PlanVersion, receipt.plan_version_id)
                assert version is not None
                return PublicationResult(False, version_document(version, project.slug))
            version = session.scalar(
                select(PlanVersion).where(
                    PlanVersion.project_id == project.id,
                    PlanVersion.plan_id == request.plan_id,
                    PlanVersion.input_digest == input_digest,
                )
            )
            created = version is None
            if version is None:
                catalog = GitDefinitions(source).read(request.git_commit)
                plan = catalog.plans.get(request.plan_id)
                if plan is None:
                    raise PublicationError(
                        422, "PLAN_NOT_FOUND", "Plan is absent from pinned definitions"
                    )
                selected = snapshot(plan, [catalog.cases[case_id] for case_id in plan.case_ids])
                payload = json.loads(selected.content)
                previous = (
                    session.scalar(
                        select(func.max(PlanVersion.version_number)).where(
                            PlanVersion.project_id == project.id,
                            PlanVersion.plan_id == request.plan_id,
                        )
                    )
                    or 0
                )
                version = PlanVersion(
                    project_id=project.id,
                    plan_id=request.plan_id,
                    version_number=previous + 1,
                    published_label=f"{request.plan_id} v{previous + 1}",
                    source_id=source.source_id,
                    definitions_path=source.definitions_path,
                    source_commit=request.git_commit,
                    algorithm="qe-snapshot-v1",
                    input_digest=input_digest,
                    canonical_digest=selected.digest,
                    canonical_content=selected.content,
                    snapshot_payload=payload,
                    publisher_subject=principal.subject,
                    publisher_issuer=principal.issuer,
                )
                session.add(version)
                session.flush()
                session.add_all(
                    [
                        PlanItem(
                            plan_version_id=version.id,
                            case_id=item["case"]["id"],
                            revision_digest=item["revision_digest"],
                            case_content=item["case"],
                            case_canonical_content=canonical_bytes(item["case"]),
                        )
                        for item in payload["items"]
                    ]
                )
            session.add(
                PublicationReceipt(
                    project_id=project.id,
                    submission_id=request.submission_id,
                    plan_version_id=version.id,
                    input_digest=input_digest,
                    requester_subject=principal.subject,
                    requester_issuer=principal.issuer,
                )
            )
            session.flush()
            result = PublicationResult(created, version_document(version, project.slug))
        return result

    def read_version(self, version_id: UUID, identity: VerifiedIdentity) -> dict[str, Any]:
        with Session(self.engine) as session:
            row = session.execute(
                select(PlanVersion, Project.slug)
                .join(Project, Project.id == PlanVersion.project_id)
                .where(PlanVersion.id == version_id)
            ).one_or_none()
            if row is None:
                raise PublicationError(
                    404, "PLAN_VERSION_NOT_FOUND", "Published plan does not exist"
                )
            version, project = row
            if not allowed(identity.for_project(project), "read", project):
                raise PublicationError(
                    403, "PERMISSION_DENIED", "Project history requires read permission"
                )
            return version_document(version, project)
