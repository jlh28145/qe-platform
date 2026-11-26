from pathlib import Path, PurePosixPath
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from qe_platform.catalog.models import Identifier

Commit = Annotated[str, Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")]
ProjectSlug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")]


class PublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: ProjectSlug
    plan_id: Identifier
    git_commit: Commit
    submission_id: UUID


class GitSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: Identifier
    repository: Path
    definitions_path: str = "examples"

    @field_validator("definitions_path")
    @classmethod
    def safe_prefix(cls, value: str) -> str:
        path = PurePosixPath(value)
        if (
            path.is_absolute()
            or not value
            or str(path) != value
            or any(part in {".", ".."} for part in value.split("/"))
            or "\\" in value
            or "\x00" in value
        ):
            raise ValueError("definitions_path must be a normalized relative directory")
        value.encode("utf-8")  # Git provenance must preserve exact, valid UTF-8 path bytes.
        return value


class PublicationSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QE_PUBLICATION_")
    sources: dict[str, GitSource] = Field(default_factory=dict)


class PublicationError(Exception):
    def __init__(self, status: int, code: str, message: str, details: str = "") -> None:
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        super().__init__(message)


class PublisherIdentity(BaseModel):
    subject: str
    issuer: str


class PublishedPlan(BaseModel):
    """Stable envelope; historical snapshot schema is identified by its stored algorithm."""

    plan_version_id: UUID
    project_id: ProjectSlug
    plan_id: Identifier
    version_number: Annotated[int, Field(gt=0)]
    published_label: str
    source_id: Identifier
    definitions_path: str
    source_git_commit: Commit
    algorithm: Literal["qe-snapshot-v1"]
    canonical_digest: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    input_digest: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    selected_case_count: Annotated[int, Field(gt=0)]
    published_at: AwareDatetime
    publisher: PublisherIdentity
    snapshot: dict[str, Any]
