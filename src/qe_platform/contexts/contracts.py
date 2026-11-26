from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, model_validator

from qe_platform.catalog.models import Identifier, Text
from qe_platform.contexts.canonical import context_bytes, validate_values
from qe_platform.plans.contracts import ProjectSlug


class RegisterTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    asset_id: Identifier
    label: Annotated[Text, Field(max_length=200)]
    target_type: Identifier

    @model_validator(mode="after")
    def valid_text(self) -> "RegisterTarget":
        context_bytes(self.model_dump())
        return self


class TargetView(BaseModel):
    target_id: UUID
    project_id: ProjectSlug
    asset_id: str
    label: str
    target_type: str
    registered_at: AwareDatetime


class EnvironmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: Identifier
    values: dict[str, JsonValue]
    capture_source: Literal["operator-entry"] = "operator-entry"

    @model_validator(mode="after")
    def bounded_values(self) -> "EnvironmentInput":
        validate_values(self.values)
        return self


class TargetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_id: UUID
    profile_id: Identifier
    configuration: dict[str, JsonValue]
    capture_source: Literal["operator-entry"] = "operator-entry"

    @model_validator(mode="after")
    def bounded_values(self) -> "TargetInput":
        validate_values(self.configuration)
        return self


class TargetList(BaseModel):
    items: list[TargetView]
    next_after: UUID | None
