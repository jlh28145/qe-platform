import json
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.contexts.service import require
from qe_platform.db import Project
from qe_platform.errors import DomainError
from qe_platform.evidence.models import EvidenceReferenceRow
from qe_platform.execution.attempt_contracts import CloseRun, SubmitAttempt
from qe_platform.execution.attempt_models import ExecutionAttempt, RunEvent
from qe_platform.execution.models import Run, RunCase, RunTarget
from qe_platform.execution.projection import (
    attempt_view,
    closure_view,
    event_state,
    latest_attempts,
)
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.plans.models import PlanItem


def execution_run(
    session: Session, run_id: UUID, identity: VerifiedIdentity, lock: bool
) -> tuple[Run, str]:
    query = (
        select(Run, Project.slug)
        .join(Project, Project.id == Run.project_id)
        .where(Run.id == run_id)
    )
    if lock:
        query = query.with_for_update(of=Run)
    row = session.execute(query).one_or_none()
    if row is None:
        raise DomainError(404, "RUN_NOT_FOUND", "Run does not exist")
    run, project = row
    if identity.for_project(project) is None:
        raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
    return run, project


class AttemptService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def submit(
        self, run_id: UUID, key: UUID, request: SubmitAttempt, identity: VerifiedIdentity
    ) -> tuple[bool, dict[str, Any]]:
        return self._append(run_id, key, "attempt", request, identity)

    def close(
        self, run_id: UUID, key: UUID, kind: str, request: CloseRun, identity: VerifiedIdentity
    ) -> tuple[bool, dict[str, Any]]:
        if kind not in {"completed", "cancelled"}:
            raise ValueError("unsupported lifecycle action")
        if kind == "cancelled" and not request.reason.strip():
            raise DomainError(422, "REASON_REQUIRED", "Cancellation requires a reason")
        return self._append(run_id, key, kind, request, identity)

    def _append(
        self,
        run_id: UUID,
        key: UUID,
        kind: str,
        request: SubmitAttempt | CloseRun,
        identity: VerifiedIdentity,
    ) -> tuple[bool, dict[str, Any]]:
        with Session(self.engine) as session, session.begin():
            session.execute(text("SET LOCAL lock_timeout = '10s'"))
            session.execute(text("SET LOCAL statement_timeout = '15s'"))
            run, project = execution_run(session, run_id, identity, True)
            principal = identity.for_project(project)
            assert principal is not None
            require(principal, "execute" if kind == "attempt" else "close_run", project)
            request_data = request.model_dump(mode="json")
            references = request_data.pop("evidence_references", [])
            if references:
                request_data["evidence_references"] = references
            payload = {
                "algorithm": "qe-execution-input-v2" if references else "qe-execution-input-v1",
                "run_id": str(run_id),
                "kind": kind,
                "source_id": "manual",
                "actor": {"subject": principal.subject, "issuer": principal.issuer},
                "request": request_data,
            }
            content = context_bytes(payload)
            fingerprint = digest(content)
            existing = session.scalar(
                select(RunEvent).where(
                    RunEvent.run_id == run_id,
                    RunEvent.source_id == "manual",
                    RunEvent.submission_id == key,
                )
            )
            if existing is not None:
                if existing.payload_digest != fingerprint:
                    raise DomainError(
                        409, "IDEMPOTENCY_CONFLICT", "Submission ID has different input or actor"
                    )
                if kind == "attempt":
                    saved = session.get(ExecutionAttempt, existing.id)
                    assert saved is not None
                    return False, attempt_view(saved, existing)
                return False, closure_view(existing)
            revision, status, _ = event_state(session, run_id)
            if status in {"completed", "cancelled"}:
                raise DomainError(409, "RUN_CLOSED", "Run is closed to new submissions")
            if request.expected_revision != revision:
                raise DomainError(
                    409,
                    "STALE_RUN",
                    "Run changed; refresh before submitting",
                    {"current_revision": revision},
                )
            if isinstance(request, SubmitAttempt):
                case = session.scalar(
                    select(RunCase).where(
                        RunCase.run_id == run_id, RunCase.id == request.run_case_id
                    )
                )
                if case is None:
                    raise DomainError(422, "INVALID_RUN_CASE", "Case does not belong to this run")
                # Validate step references against the immutable published case, not Git HEAD.
                item = session.scalar(
                    select(PlanItem).where(
                        PlanItem.plan_version_id == run.plan_version_id,
                        PlanItem.case_id == case.case_id,
                    )
                )
                assert item is not None
                if any(
                    ref.step_index is not None and ref.step_index > len(item.case_content["steps"])
                    for ref in request.evidence_references
                ):
                    raise DomainError(
                        422, "INVALID_EVIDENCE_STEP", "Step is not in the frozen case"
                    )
                if run.target_count and request.run_target_id is None:
                    raise DomainError(
                        422, "TARGET_REQUIRED", "Select the run target used for this attempt"
                    )
                if (
                    request.run_target_id is not None
                    and session.scalar(
                        select(RunTarget.id).where(
                            RunTarget.run_id == run_id, RunTarget.id == request.run_target_id
                        )
                    )
                    is None
                ):
                    raise DomainError(
                        422, "INVALID_RUN_TARGET", "Target does not belong to this run"
                    )
            elif kind == "completed":
                count = len(
                    list(session.scalars(select(RunCase.id).where(RunCase.run_id == run_id)))
                )
                remaining = count - len(latest_attempts(session, run_id))
                if remaining:
                    raise DomainError(
                        409,
                        "RUN_INCOMPLETE",
                        "Record an outcome for every selected case",
                        {"remaining_cases": remaining, "current_revision": revision},
                    )
            event = RunEvent(
                run_id=run_id,
                revision=revision + 1,
                kind=kind,
                source_id="manual",
                submission_id=key,
                actor_subject=principal.subject,
                actor_issuer=principal.issuer,
                canonical_content=content,
                request_payload=json.loads(content),
                payload_digest=fingerprint,
            )
            session.add(event)
            session.flush()
            if isinstance(request, SubmitAttempt):
                attempt = ExecutionAttempt(
                    id=event.id,
                    run_id=run_id,
                    revision=event.revision,
                    run_case_id=request.run_case_id,
                    run_target_id=request.run_target_id,
                    outcome=request.outcome,
                    observation=request.observation,
                    client_recorded_at=request.client_recorded_at,
                )
                session.add(attempt)
                session.flush()
                for position, reference in enumerate(references):
                    reference_content = context_bytes(reference)
                    session.add(
                        EvidenceReferenceRow(
                            attempt_id=attempt.id,
                            position=position,
                            reference_payload=json.loads(reference_content),
                            canonical_content=reference_content,
                            payload_digest=digest(reference_content),
                        )
                    )
                session.flush()
                result = attempt_view(attempt, event)
            else:
                result = closure_view(event)
        return True, result

    def history(
        self, run_id: UUID, identity: VerifiedIdentity, after: int, limit: int
    ) -> dict[str, Any]:
        if after < 0 or not 1 <= limit <= 100:
            raise DomainError(422, "INVALID_PAGE", "Invalid history pagination")
        with Session(self.engine) as session:
            execution_run(session, run_id, identity, False)
            rows = session.execute(
                select(ExecutionAttempt, RunEvent)
                .join(RunEvent, RunEvent.id == ExecutionAttempt.id)
                .where(ExecutionAttempt.run_id == run_id, ExecutionAttempt.revision > after)
                .order_by(ExecutionAttempt.revision)
                .limit(limit + 1)
            ).all()
            return {
                "items": [attempt_view(attempt, event) for attempt, event in rows[:limit]],
                "next_after_revision": rows[limit - 1][0].revision if len(rows) > limit else None,
            }
