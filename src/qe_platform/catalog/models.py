from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1, pattern=r"\S")]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")]


class Definition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal[1]
    id: Identifier


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Text
    expected: Text


class Automation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    framework: Text
    test_id: Identifier


class Case(Definition):
    kind: Literal["case"]
    title: Text
    priority: Literal["low", "medium", "high", "critical"]
    test_type: Literal["manual", "automated"]
    steps: Annotated[list[Step], Field(min_length=1)]
    labels: list[Identifier] = Field(default_factory=list)
    automation: Automation | None = None


class Plan(Definition):
    kind: Literal["plan"]
    title: Text
    case_ids: list[Identifier] = Field(default_factory=list)
    include_labels: list[Identifier] = Field(default_factory=list)

    @model_validator(mode="after")
    def nonempty_selection(self) -> "Plan":
        if not self.case_ids and not self.include_labels:
            raise ValueError("select at least one case ID or include_labels tag")
        return self
