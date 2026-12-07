from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from qe_platform.contexts.contracts import EnvironmentInput, TargetInput
from qe_platform.execution.attempt_contracts import ClosureView
from qe_platform.plans.contracts import ProjectSlug, PublisherIdentity


class CreateRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: ProjectSlug
    plan_version_id: UUID
    submission_id: UUID
    environment: EnvironmentInput
    targets: Annotated[list[TargetInput], Field(max_length=20)] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_targets(self) -> "CreateRun":
        if len({target.target_id for target in self.targets}) != len(self.targets):
            raise ValueError("a target can appear only once in a run")
        return self


class ContextView(BaseModel):
    snapshot_id: UUID
    canonical_digest: str
    captured_at: AwareDatetime
    captured_by: PublisherIdentity
    snapshot: dict[str, Any]


class RunTargetView(BaseModel):
    run_target_id: UUID
    target_id: UUID
    context: ContextView


class RunCaseView(BaseModel):
    run_case_id: UUID
    case_id: str
    status: Literal["not_run", "passed", "failed", "blocked", "skipped"]
    latest_attempt_id: UUID | None
    latest_run_target_id: UUID | None
    attempt_count: int
    revision_digest: str
    definition: dict[str, Any]


class RunView(BaseModel):
    run_id: UUID
    project_id: ProjectSlug
    plan_version_id: UUID
    published_label: str
    plan_digest: str
    submission_id: UUID
    status: Literal["created", "in_progress", "completed", "cancelled"]
    revision: int
    closure: ClosureView | None
    created_at: AwareDatetime
    created_by: PublisherIdentity
    environment: ContextView
    targets: list[RunTargetView]
    cases: list[RunCaseView]


class RunSummary(BaseModel):
    run_id: UUID
    plan_version_id: UUID
    published_label: str
    created_at: AwareDatetime
    status: Literal["created", "in_progress", "completed", "cancelled"]
    revision: int
    target_count: int


class RunPage(BaseModel):
    items: list[RunSummary]
    next_after: UUID | None


class PlanChoice(BaseModel):
    plan_version_id: UUID
    published_label: str
    case_count: int
    source_commit: str


class PlanChoicePage(BaseModel):
    items: list[PlanChoice]
    next_after: UUID | None


class RunProfiles(BaseModel):
    plan_version_id: UUID
    source_commit: str
    environment_profiles: list[dict[str, Any]]
    target_profiles: list[dict[str, Any]]
