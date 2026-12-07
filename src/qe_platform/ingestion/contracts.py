from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from qe_platform.execution.attempt_contracts import Revision
from qe_platform.ingestion.junit import InspectedEntry
from qe_platform.plans.contracts import PublisherIdentity


class ImportOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: Revision
    framework: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")]
    artifact_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$")]
    run_target_id: UUID | None = None


class ImportedEntry(InspectedEntry):
    attempt_id: UUID | None = None
    attempt_revision: int | None = None


class ImportReceiptView(BaseModel):
    algorithm: Literal["qe-junit-receipt-v1"]
    import_id: UUID
    run_id: UUID
    submission_id: UUID
    revision: int
    initial_revision: int
    recorded_at: AwareDatetime
    actor: PublisherIdentity
    source_id: Literal["junit-import"]
    actor_kind: Literal["human", "ci"]
    client_id: str
    framework: str
    artifact_id: str
    run_target_id: UUID | None
    report_digest: str
    mapping_digest: str
    entry_count: int
    matched_count: int
    unresolved_count: int
    entries: list[ImportedEntry]


class ImportSummary(BaseModel):
    import_id: UUID
    revision: int
    recorded_at: AwareDatetime
    framework: str
    artifact_id: str
    report_digest: str
    matched_count: int
    unresolved_count: int


class ImportPage(BaseModel):
    items: list[ImportSummary]
    next_after_revision: int | None
