from typing import Any, Literal

from jsonschema import Draft202012Validator
from pydantic import Field, model_validator

from qe_platform.catalog.models import Definition


class EnvironmentProfile(Definition):
    kind: Literal["environment_profile"]
    environment_schema: dict[str, Any]
    example: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_schema(self) -> "EnvironmentProfile":
        # Local inline schemas only: validation must never fetch remote references.
        def check(value: Any) -> None:
            if isinstance(value, dict):
                if any(k in value for k in ("$ref", "$dynamicRef")):
                    raise ValueError("schema references are not supported in M0")
                for child in value.values():
                    check(child)
            elif isinstance(value, list):
                for child in value:
                    check(child)

        check(self.environment_schema)
        try:
            Draft202012Validator.check_schema(self.environment_schema)
            Draft202012Validator(self.environment_schema).validate(self.example)
        except Exception as exc:
            raise ValueError(f"invalid environment schema/example: {exc}") from exc
        return self
