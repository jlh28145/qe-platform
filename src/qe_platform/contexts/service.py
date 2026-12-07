import json
from typing import Any
from uuid import UUID

from jsonschema import Draft202012Validator, FormatChecker
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from qe_platform.catalog.service import Catalog
from qe_platform.contexts.canonical import context_bytes, digest, validate_values
from qe_platform.contexts.contracts import EnvironmentInput, RegisterTarget, TargetInput
from qe_platform.contexts.models import EnvironmentProfile, TargetProfile
from qe_platform.contexts.persistence import (
    ContextColumns,
    EnvironmentSnapshot,
    Target,
    TargetSnapshot,
)
from qe_platform.db import Project
from qe_platform.errors import DomainError
from qe_platform.identity.policy import Action, Principal, allowed
from qe_platform.plans.models import PlanVersion


def require(principal: Principal | None, action: Action, project: str) -> None:
    if principal is None or not principal.issuer or not allowed(principal, action, project):
        raise DomainError(403, "PERMISSION_DENIED", "Project permission denied")


def target_view(target: Target, project: str) -> dict[str, Any]:
    return {
        "target_id": str(target.id),
        "project_id": project,
        "asset_id": target.asset_id,
        "label": target.label,
        "target_type": target.target_type,
        "registered_at": target.registered_at.isoformat(),
    }


class TargetService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def register(
        self, project: str, request: RegisterTarget, principal: Principal
    ) -> tuple[bool, dict[str, Any]]:
        require(principal, "manage_targets", project)
        with Session(self.engine) as session, session.begin():
            session.execute(text("SET LOCAL lock_timeout = '10s'"))
            record = session.scalar(
                select(Project).where(Project.slug == project).with_for_update()
            )
            if record is None:
                raise DomainError(404, "PROJECT_NOT_FOUND", "Project does not exist")
            target = session.scalar(
                select(Target).where(
                    Target.project_id == record.id, Target.asset_id == request.asset_id
                )
            )
            created = target is None
            if target is not None:
                if (target.label, target.target_type) != (request.label, request.target_type):
                    raise DomainError(
                        409, "TARGET_ID_CONFLICT", "Asset ID already has different metadata"
                    )
            else:
                target = Target(
                    project_id=record.id,
                    **request.model_dump(),
                    registered_subject=principal.subject,
                    registered_issuer=principal.issuer,
                )
                session.add(target)
                session.flush()
            result = target_view(target, project)
        return created, result

    def list(
        self, project: str, principal: Principal, limit: int, after: UUID | None
    ) -> dict[str, Any]:
        if (
            principal.kind != "human"
            or principal.project != project
            or not principal.issuer
            or not principal.roles
        ):
            raise DomainError(403, "PERMISSION_DENIED", "Human project membership required")
        if not 1 <= limit <= 100:
            raise DomainError(422, "INVALID_PAGE_SIZE", "Page size must be between 1 and 100")
        with Session(self.engine) as session:
            record = session.scalar(select(Project).where(Project.slug == project))
            if record is None:
                raise DomainError(404, "PROJECT_NOT_FOUND", "Project does not exist")
            query = (
                select(Target)
                .where(Target.project_id == record.id)
                .order_by(Target.id)
                .limit(limit + 1)
            )
            if after is not None:
                query = query.where(Target.id > after)
            targets = list(session.scalars(query))
            return {
                "items": [target_view(t, project) for t in targets[:limit]],
                "next_after": str(targets[limit - 1].id) if len(targets) > limit else None,
            }


def validate_schema(schema: dict[str, Any], values: dict[str, Any], location: str) -> None:
    errors = sorted(
        Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(values),
        key=lambda error: ".".join(map(str, error.absolute_path)),
    )
    if errors:
        messages: list[str] = []
        for error in errors[:20]:
            path = ".".join(map(str, error.absolute_path))
            if error.validator == "required" and isinstance(error.instance, dict):
                missing = sorted(set(error.validator_value) - error.instance.keys())
                messages.extend(
                    f"{location}.{path + '.' if path else ''}{name}: required field missing"
                    for name in missing
                )
            else:
                messages.append(f"{location}.{path}: {error.validator} validation failed")
        details = "; ".join(messages)
        raise DomainError(
            422, "CONTEXT_INVALID", "Context does not match the pinned profile", details
        )


def make_snapshot(
    profile: EnvironmentProfile | TargetProfile,
    values: dict[str, Any],
    capture_source: str,
    plan: PlanVersion,
    principal: Principal,
    target: Target | None = None,
) -> EnvironmentSnapshot | TargetSnapshot:
    try:
        validate_values(profile.model_dump(mode="json"))
    except ValueError as exc:
        raise DomainError(
            422,
            "PROFILE_UNSAFE",
            "Profile contains unsupported or unsafe context metadata",
            str(exc),
        ) from exc
    schema = (
        profile.environment_schema
        if isinstance(profile, EnvironmentProfile)
        else profile.configuration_schema
    )
    validate_schema(
        schema, values, "environment.values" if target is None else "target.configuration"
    )
    profile_content = context_bytes(profile.model_dump(mode="json"))
    payload = {
        "algorithm": "qe-context-v1",
        "profile": json.loads(profile_content),
        "profile_digest": digest(profile_content),
        "values": values,
        "capture_source": capture_source,
        "source": {
            "id": plan.source_id,
            "commit": plan.source_commit,
            "definitions_path": plan.definitions_path,
        },
    }
    if target is not None:
        payload["target"] = {
            "id": str(target.id),
            "asset_id": target.asset_id,
            "label": target.label,
            "target_type": target.target_type,
        }
    content = context_bytes(payload)
    columns = {
        "project_id": plan.project_id,
        "profile_id": profile.id,
        "profile_version": profile.version,
        "source_id": plan.source_id,
        "source_commit": plan.source_commit,
        "definitions_path": plan.definitions_path,
        "profile_content": profile_content,
        "canonical_content": content,
        "canonical_digest": digest(content),
        "snapshot_payload": json.loads(content),
        "captured_subject": principal.subject,
        "captured_issuer": principal.issuer,
    }
    return (
        EnvironmentSnapshot(**columns)
        if target is None
        else TargetSnapshot(**columns, target_id=target.id)
    )


def capture_contexts(
    session: Session,
    plan: PlanVersion,
    catalog: Catalog,
    environment: EnvironmentInput,
    targets: list[TargetInput],
    principal: Principal,
) -> tuple[EnvironmentSnapshot, list[TargetSnapshot]]:
    profile = catalog.profiles.get(environment.profile_id)
    if profile is None:
        raise DomainError(
            422, "PROFILE_NOT_FOUND", "Environment profile not found at pinned commit"
        )
    shared = make_snapshot(profile, environment.values, environment.capture_source, plan, principal)
    assert isinstance(shared, EnvironmentSnapshot)
    captured = []
    for selection in sorted(targets, key=lambda item: str(item.target_id)):
        target = session.scalar(
            select(Target)
            .where(Target.id == selection.target_id, Target.project_id == plan.project_id)
            .with_for_update()
        )
        if target is None:
            raise DomainError(422, "TARGET_NOT_FOUND", "Target is not registered in this project")
        target_profile = catalog.target_profiles.get(selection.profile_id)
        if target_profile is None:
            raise DomainError(422, "PROFILE_NOT_FOUND", "Target profile not found at pinned commit")
        snapshot = make_snapshot(
            target_profile,
            selection.configuration,
            selection.capture_source,
            plan,
            principal,
            target,
        )
        assert isinstance(snapshot, TargetSnapshot)
        captured.append(snapshot)
    snapshots: list[EnvironmentSnapshot | TargetSnapshot] = [shared, *captured]
    for snapshot in snapshots:
        model = EnvironmentSnapshot if isinstance(snapshot, EnvironmentSnapshot) else TargetSnapshot
        frozen = session.scalar(
            select(model.profile_content)
            .where(
                model.project_id == snapshot.project_id,
                model.profile_id == snapshot.profile_id,
                model.profile_version == snapshot.profile_version,
            )
            .limit(1)
        )
        if frozen is not None and frozen != snapshot.profile_content:
            raise DomainError(
                409,
                "PROFILE_VERSION_CONFLICT",
                "Captured profile version has different content; increment its version",
            )
    session.add(shared)
    session.add_all(captured)
    session.flush()
    return shared, captured


def context_view(snapshot: ContextColumns) -> dict[str, Any]:
    return {
        "snapshot_id": str(snapshot.id),
        "canonical_digest": snapshot.canonical_digest,
        "captured_at": snapshot.captured_at.isoformat(),
        "captured_by": {"subject": snapshot.captured_subject, "issuer": snapshot.captured_issuer},
        "snapshot": json.loads(snapshot.canonical_content),
    }
