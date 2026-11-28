from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Integer, LargeBinary, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from qe_platform.db import Base


class ImportReceipt(Base):
    __tablename__ = "import_receipts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "run_id", "revision"],
            ["run_events.id", "run_events.run_id", "run_events.revision"],
        ),
        CheckConstraint("octet_length(report_bytes) BETWEEN 1 AND 1000000", name="ck_import_size"),
        CheckConstraint(
            "report_digest = 'sha256:' || encode(sha256(report_bytes), 'hex')",
            name="ck_import_report_digest",
        ),
        CheckConstraint(
            "convert_from(canonical_content, 'UTF8')::jsonb = receipt_payload",
            name="ck_import_bytes",
        ),
        CheckConstraint(
            "receipt_digest = 'sha256:' || encode(sha256(canonical_content), 'hex')",
            name="ck_import_receipt_digest",
        ),
        CheckConstraint(
            "COALESCE(receipt_payload->>'algorithm' = 'qe-junit-receipt-v1' AND "
            "receipt_payload->>'import_id' = id::text AND "
            "receipt_payload->>'run_id' = run_id::text AND "
            "receipt_payload->>'report_digest' = report_digest AND "
            "(receipt_payload->>'revision')::integer = revision, false)",
            name="ck_import_shape",
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    run_id: Mapped[UUID] = mapped_column(Uuid)
    revision: Mapped[int] = mapped_column(Integer)
    report_bytes: Mapped[bytes] = mapped_column(LargeBinary)
    input_digest: Mapped[str] = mapped_column(String(71))
    report_digest: Mapped[str] = mapped_column(String(71))
    receipt_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    canonical_content: Mapped[bytes] = mapped_column(LargeBinary)
    receipt_digest: Mapped[str] = mapped_column(String(71))
