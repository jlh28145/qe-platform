import uuid
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from qe_platform.db import Base


class EvidenceReferenceRow(Base):
    __tablename__ = "evidence_references"
    __table_args__ = (
        UniqueConstraint("attempt_id", "position", name="uq_evidence_position"),
        CheckConstraint("position >= 0 AND position < 20", name="ck_evidence_position"),
        CheckConstraint(
            "convert_from(canonical_content, 'UTF8')::jsonb = reference_payload",
            name="ck_evidence_bytes",
        ),
        CheckConstraint(
            "payload_digest = 'sha256:' || encode(sha256(canonical_content), 'hex')",
            name="ck_evidence_digest",
        ),
        CheckConstraint(
            "COALESCE(reference_payload->>'kind' IN "
            "('log','video','photo','report','trace','other') "
            "AND reference_payload->>'locator_type' IN ('artifact_id','https_uri') "
            "AND length(reference_payload->>'locator') BETWEEN 1 AND 2000 "
            "AND reference_payload->>'retention_status' = 'externally_managed', false)",
            name="ck_evidence_shape",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("execution_attempts.id"))
    position: Mapped[int] = mapped_column(Integer)
    reference_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    canonical_content: Mapped[bytes] = mapped_column(LargeBinary)
    payload_digest: Mapped[str] = mapped_column(String(71))
