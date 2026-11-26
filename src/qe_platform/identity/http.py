from collections.abc import Callable
from ipaddress import ip_address
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2AuthorizationCodeBearer

from qe_platform.identity.config import AuthSettings
from qe_platform.identity.policy import Action, Principal, allowed
from qe_platform.identity.tokens import (
    IdentityUnavailable,
    InvalidCredential,
    TokenVerifier,
    VerifiedIdentity,
)


def authentication_dependency(
    settings: AuthSettings, verifier: TokenVerifier
) -> Callable[..., VerifiedIdentity]:
    oauth = OAuth2AuthorizationCodeBearer(
        authorizationUrl=settings.issuer + "/protocol/openid-connect/auth",
        tokenUrl=settings.issuer + "/protocol/openid-connect/token",
        scopes={"openid": "Human sign-in"},
        auto_error=False,
    )

    def authenticate(
        request: Request, token: Annotated[str | None, Depends(oauth)]
    ) -> VerifiedIdentity:
        if settings.enabled and settings.environment == "development":
            try:
                local_client = (
                    request.client is not None and ip_address(request.client.host).is_loopback
                )
            except ValueError:
                local_client = False
            if not local_client or request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise HTTPException(403, "Development identity is loopback-only")
        if not token:
            raise HTTPException(
                401, "Authentication required", headers={"WWW-Authenticate": "Bearer"}
            )
        if not settings.enabled:
            raise HTTPException(503, "Identity service unavailable")
        try:
            return verifier.verify(token)
        except InvalidCredential as exc:
            raise HTTPException(
                401, "Invalid access token", headers={"WWW-Authenticate": "Bearer"}
            ) from exc
        except IdentityUnavailable as exc:
            raise HTTPException(503, "Identity service unavailable") from exc

    return authenticate


def project_principal(identity: VerifiedIdentity, project: str) -> Principal:
    principal = identity.for_project(project)
    if principal is None:
        raise HTTPException(403, "Project access denied")
    return principal


def require_action(principal: Principal, action: Action, project: str) -> None:
    if not allowed(principal, action, project):
        raise HTTPException(403, "Permission denied")
