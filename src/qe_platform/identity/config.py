from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QE_AUTH_", extra="ignore")
    enabled: bool = False
    environment: Literal["development", "production"] = "production"
    issuer: str = ""
    audience: str = "qe-api"
    human_client_ids: list[str] = ["qe-browser"]
    ci_client_ids: list[str] = ["qe-ci"]

    @model_validator(mode="after")
    def validate_trust(self) -> "AuthSettings":
        if not self.enabled:
            return self
        url = urlsplit(self.issuer)
        local = url.hostname == "localhost"
        try:
            local = local or ip_address(url.hostname or "").is_loopback
        except ValueError:
            pass
        if (
            not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
            or self.issuer.endswith("/")
        ):
            raise ValueError(
                "issuer must be an absolute URL without credentials/query/trailing slash"
            )
        if self.environment == "development":
            if not local or url.scheme != "http":
                raise ValueError("development identity requires a loopback HTTP issuer")
        elif local or url.scheme != "https":
            raise ValueError("production identity requires a non-loopback HTTPS issuer")
        if not self.audience or not self.human_client_ids or not self.ci_client_ids:
            raise ValueError("audience and client allowlists must be nonempty")
        if set(self.human_client_ids) & set(self.ci_client_ids):
            raise ValueError("human and machine client allowlists must be disjoint")
        return self
