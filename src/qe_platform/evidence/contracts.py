"""Reference metadata only: no artifact retrieval or clock alignment."""

from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from qe_platform.contexts.canonical import context_bytes

Label = Annotated[str, Field(min_length=1, max_length=200)]
NativeValue = Annotated[str, Field(min_length=1, max_length=200)]


class EvidenceTimebase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    domain: Label
    units: Label
    origin: Label | None = None
    source: Label | None = None
    native_start: NativeValue | None = None
    native_end: NativeValue | None = None
    tick_rate: NativeValue | None = None
    timezone: Label | None = None
    sync_method: Literal["unknown", "ntp", "ptp", "gps", "manual_marker", "other"] = "unknown"
    sync_quality: Literal["unknown", "source_reported"] = "unknown"
    reported_offset: NativeValue | None = None
    reported_uncertainty: NativeValue | None = None
    discontinuities: Annotated[str, Field(max_length=2000)] = ""


class EvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["log", "video", "photo", "report", "trace", "other"]
    locator_type: Literal["artifact_id", "https_uri"]
    locator: Annotated[str, Field(min_length=1, max_length=2000)]
    label: Label | None = None
    step_index: Annotated[int, Field(ge=1, strict=True)] | None = None
    content_type: (
        Annotated[str, Field(max_length=120, pattern=r"^[a-zA-Z0-9.+-]+/[a-zA-Z0-9.+-]+$")] | None
    ) = None
    captured_at: AwareDatetime | None = None
    reported_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None
    retention_status: Literal["externally_managed"] = "externally_managed"
    timebase: EvidenceTimebase | None = None

    @model_validator(mode="after")
    def safe_locator(self) -> "EvidenceReference":
        if not self.locator.strip() or self.locator != self.locator.strip():
            raise ValueError("evidence locator must be nonblank without surrounding whitespace")
        if any(ord(c) < 32 or ord(c) == 127 for c in self.locator):
            raise ValueError("control characters are not allowed in evidence locators")
        if self.locator_type == "artifact_id":
            import re

            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}", self.locator):
                raise ValueError("use a safe lab/artifact ID without credentials or query strings")
        else:
            url = urlsplit(self.locator)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username
                or url.password
                or url.query
                or url.fragment
                or "\\" in self.locator
                or any(c.isspace() for c in self.locator)
            ):
                raise ValueError("use an HTTPS reference without credentials, query or fragment")
            _ = url.port
        context_bytes(self.model_dump(mode="json"))
        return self
