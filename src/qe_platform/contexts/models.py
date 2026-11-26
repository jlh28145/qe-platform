from typing import Annotated, Any, Literal

from jsonschema import Draft202012Validator, FormatChecker
from pydantic import Field, model_validator

from qe_platform.catalog.models import Definition


def check_inline_schema(schema: dict[str, Any], example: dict[str, Any]) -> None:
    def check(value: Any) -> None:
        if isinstance(value, dict):
            if any(key in value for key in ("$ref", "$dynamicRef")):
                raise ValueError("schema references are not supported")
            for child in value.values():
                check(child)
        elif isinstance(value, list):
            for child in value:
                check(child)

    check(schema)
    try:
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(example)
    except Exception as exc:
        raise ValueError("invalid inline schema/example") from exc


class EnvironmentProfile(Definition):
    kind: Literal["environment_profile"]
    version: Annotated[int, Field(gt=0)] = 1
    environment_schema: dict[str, Any]
    example: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_schema(self) -> "EnvironmentProfile":
        check_inline_schema(self.environment_schema, self.example)
        return self


class TargetProfile(Definition):
    kind: Literal["target_profile"]
    version: Annotated[int, Field(gt=0)] = 1
    configuration_schema: dict[str, Any]
    example: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_schema(self) -> "TargetProfile":
        check_inline_schema(self.configuration_schema, self.example)
        return self
