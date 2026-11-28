"""Shared transactional persistence for manual and automated attempt payloads."""

import json
from typing import Any

from sqlalchemy.orm import Session

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.evidence.models import EvidenceReferenceRow
from qe_platform.execution.attempt_contracts import SubmitAttempt
from qe_platform.execution.attempt_models import ExecutionAttempt, RunEvent
from qe_platform.execution.projection import attempt_view


def persist_attempt(session: Session, event: RunEvent, request: SubmitAttempt) -> dict[str, Any]:
    """Caller owns authorization, parent-run lock, sequence allocation and transaction."""
    attempt = ExecutionAttempt(
        id=event.id,
        run_id=event.run_id,
        revision=event.revision,
        run_case_id=request.run_case_id,
        run_target_id=request.run_target_id,
        outcome=request.outcome,
        observation=request.observation,
        client_recorded_at=request.client_recorded_at,
    )
    session.add(attempt)
    session.flush()
    for position, reference in enumerate(request.evidence_references):
        content = context_bytes(reference.model_dump(mode="json"))
        session.add(
            EvidenceReferenceRow(
                attempt_id=attempt.id,
                position=position,
                reference_payload=json.loads(content),
                canonical_content=content,
                payload_digest=digest(content),
            )
        )
    session.flush()
    return attempt_view(attempt, event)
