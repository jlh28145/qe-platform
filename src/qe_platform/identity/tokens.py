"""Verify Keycloak access tokens using only the operator-configured trust root."""

from dataclasses import dataclass
from typing import Any, Literal

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError, PyJWKError, PyJWKSetError

from qe_platform.identity.config import AuthSettings
from qe_platform.identity.policy import Principal

HUMAN_ROLES = frozenset({"viewer", "executor", "author", "reviewer", "admin"})


class InvalidCredential(Exception):
    pass


class IdentityUnavailable(Exception):
    pass


@dataclass(frozen=True)
class VerifiedIdentity:
    subject: str
    issuer: str
    client_id: str
    kind: Literal["human", "ci"]
    project_roles: frozenset[str]
    scopes: frozenset[str]

    def for_project(self, project: str) -> Principal | None:
        roles = frozenset(
            role.removeprefix(project + ":")
            for role in self.project_roles
            if role.startswith(project + ":")
        )
        if self.kind == "ci":
            if "ci_ingest" not in roles:
                return None
            return Principal(self.subject, project, "ci", scopes=self.scopes, issuer=self.issuer)
        roles &= HUMAN_ROLES
        if not roles:
            return None
        return Principal(self.subject, project, "human", roles=roles, issuer=self.issuer)


class TokenVerifier:
    def __init__(self, settings: AuthSettings) -> None:
        self.settings = settings
        # Never use jku/x5u/issuer supplied by an unverified token as a URL.
        self.jwks = (
            PyJWKClient(
                settings.issuer + "/protocol/openid-connect/certs",
                cache_jwk_set=True,
                lifespan=300,
                timeout=3,
            )
            if settings.enabled
            else None
        )

    def verify(self, token: str) -> VerifiedIdentity:
        if self.jwks is None:
            raise IdentityUnavailable
        try:
            if not token or len(token) > 16384:
                raise InvalidCredential
            header = jwt.get_unverified_header(token)
            if (
                header.get("alg") != "RS256"
                or not isinstance(header.get("kid"), str)
                or not 1 <= len(header["kid"]) <= 200
                or header.get("crit")
            ):
                raise InvalidCredential
            key = self.jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                issuer=self.settings.issuer,
                audience=self.settings.audience,
                options={"require": ["iss", "aud", "sub", "exp", "iat", "azp"]},
            )
            return self._identity(claims)
        except (PyJWKClientConnectionError, PyJWKError, PyJWKSetError) as exc:
            raise IdentityUnavailable from exc
        except (
            jwt.InvalidTokenError,
            PyJWKClientError,
            ValueError,
            TypeError,
            KeyError,
            OverflowError,
        ) as exc:
            raise InvalidCredential from exc

    def _identity(self, claims: dict[str, Any]) -> VerifiedIdentity:
        if (
            claims.get("typ") != "Bearer"
            or not isinstance(claims["sub"], str)
            or not claims["sub"].strip()
            or any(type(claims[field]) is not int for field in ("exp", "iat"))
            or claims["exp"] <= claims["iat"]
        ):
            raise InvalidCredential
        client = claims["azp"]
        if not isinstance(client, str):
            raise InvalidCredential
        kind: Literal["human", "ci"]
        if client in self.settings.human_client_ids:
            kind = "human"
        elif client in self.settings.ci_client_ids:
            kind = "ci"
        else:
            raise InvalidCredential
        resources = claims.get("resource_access", {})
        if not isinstance(resources, dict):
            raise InvalidCredential
        api = resources.get(self.settings.audience, {})
        if not isinstance(api, dict):
            raise InvalidCredential
        roles = api.get("roles", [])
        scope = claims.get("scope", "")
        if (
            not isinstance(roles, list)
            or any(not isinstance(role, str) for role in roles)
            or not isinstance(scope, str)
        ):
            raise InvalidCredential
        return VerifiedIdentity(
            claims["sub"],
            self.settings.issuer,
            client,
            kind,
            frozenset(roles),
            frozenset(scope.split()),
        )
