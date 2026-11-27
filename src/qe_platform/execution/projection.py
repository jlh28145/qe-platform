import json
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from qe_platform.execution.attempt_models import ExecutionAttempt, RunEvent


def event_state(
    session: Session, run_id: UUID, up_to_revision: int | None = None
) -> tuple[int, str, RunEvent | None]:
    query = select(RunEvent).where(RunEvent.run_id == run_id)
    if up_to_revision is not None:
        query = query.where(RunEvent.revision <= up_to_revision)
    latest = session.scalar(query.order_by(RunEvent.revision.desc()).limit(1))
    if latest is None:
        return 0, "created", None
    status = "in_progress" if latest.kind in {"attempt", "imported"} else latest.kind
    return latest.revision, status, latest if latest.kind in {"completed", "cancelled"} else None


def latest_attempts(
    session: Session, run_id: UUID, up_to_revision: int | None = None
) -> dict[UUID, dict[str, Any]]:
    conditions = [ExecutionAttempt.run_id == run_id]
    if up_to_revision is not None:
        conditions.append(ExecutionAttempt.revision <= up_to_revision)
    ranked = (
        select(
            ExecutionAttempt.id,
            ExecutionAttempt.run_case_id,
            ExecutionAttempt.run_target_id,
            ExecutionAttempt.outcome,
            ExecutionAttempt.revision,
            func.row_number()
            .over(
                partition_by=ExecutionAttempt.run_case_id, order_by=ExecutionAttempt.revision.desc()
            )
            .label("position"),
            func.count().over(partition_by=ExecutionAttempt.run_case_id).label("attempt_count"),
        )
        .where(*conditions)
        .subquery()
    )
    return {
        row["run_case_id"]: dict(row)
        for row in session.execute(select(ranked).where(ranked.c.position == 1)).mappings()
    }


def attempt_view(attempt: ExecutionAttempt, event: RunEvent) -> dict[str, Any]:
    # Read original validated time/notes from canonical bytes, not reformatted JSONB.
    request = json.loads(event.canonical_content)["request"]
    return {
        "attempt_id": str(attempt.id),
        "run_id": str(attempt.run_id),
        "run_case_id": str(attempt.run_case_id),
        "run_target_id": str(attempt.run_target_id) if attempt.run_target_id else None,
        "outcome": attempt.outcome,
        "observation": attempt.observation,
        "revision": attempt.revision,
        "recorded_at": event.recorded_at.isoformat(),
        "client_recorded_at": request.get("client_recorded_at"),
        "actor": {"subject": event.actor_subject, "issuer": event.actor_issuer},
        "source_id": event.source_id,
        "submission_id": str(event.submission_id),
        "payload_digest": event.payload_digest,
        "evidence_references": request.get("evidence_references", []),
        "import_receipt_id": request.get("import_id"),
    }


def closure_view(event: RunEvent) -> dict[str, Any]:
    request = json.loads(event.canonical_content)["request"]
    return {
        "event_id": str(event.id),
        "run_id": str(event.run_id),
        "status": event.kind,
        "revision": event.revision,
        "recorded_at": event.recorded_at.isoformat(),
        "actor": {"subject": event.actor_subject, "issuer": event.actor_issuer},
        "reason": request["reason"],
        "submission_id": str(event.submission_id),
    }
