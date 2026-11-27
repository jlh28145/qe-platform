from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from qe_platform.contexts.canonical import context_bytes
from qe_platform.evidence.contracts import EvidenceReference
from qe_platform.plans.contracts import PublisherIdentity

Outcome = Literal["passed", "failed", "blocked", "skipped"]
Revision = Annotated[int, Field(ge=0, le=2147483646, strict=True)]
Observation = Annotated[str, Field(max_length=8000)]


class SubmitAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_case_id: UUID
    run_target_id: UUID | None = None
    outcome: Outcome
    observation: Observation = ""
    expected_revision: Revision
    client_recorded_at: AwareDatetime | None = None
    evidence_references: Annotated[list[EvidenceReference], Field(max_length=20)] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def meaningful_reason(self) -> "SubmitAttempt":
        if self.outcome in {"failed", "blocked"} and not self.observation.strip():
            raise ValueError("failed and blocked outcomes require an observation/reason")
        context_bytes(self.model_dump(mode="json"))
        return self


class CloseRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: Revision
    reason: Observation = ""

    @model_validator(mode="after")
    def valid_text(self) -> "CloseRun":
        context_bytes(self.model_dump(mode="json"))
        return self


class AttemptView(BaseModel):
    attempt_id: UUID
    run_id: UUID
    run_case_id: UUID
    run_target_id: UUID | None
    outcome: Outcome
    observation: str
    revision: int
    recorded_at: AwareDatetime
    client_recorded_at: AwareDatetime | None
    actor: PublisherIdentity
    source_id: Literal["manual", "junit"]
    submission_id: UUID
    payload_digest: str
    import_receipt_id: UUID | None = None
    evidence_references: list[EvidenceReference] = Field(default_factory=list)


class AttemptPage(BaseModel):
    items: list[AttemptView]
    next_after_revision: int | None


class ClosureView(BaseModel):
    event_id: UUID
    run_id: UUID
    status: Literal["completed", "cancelled"]
    revision: int
    recorded_at: AwareDatetime
    actor: PublisherIdentity
    reason: str
    submission_id: UUID
