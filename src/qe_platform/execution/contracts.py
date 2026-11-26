from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from qe_platform.contexts.contracts import EnvironmentInput, TargetInput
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
    status: Literal["not_run"]
    revision_digest: str
    definition: dict[str, Any]


class RunView(BaseModel):
    run_id: UUID
    project_id: ProjectSlug
    plan_version_id: UUID
    published_label: str
    plan_digest: str
    submission_id: UUID
    status: Literal["created"]
    created_at: AwareDatetime
    created_by: PublisherIdentity
    environment: ContextView
    targets: list[RunTargetView]
    cases: list[RunCaseView]
