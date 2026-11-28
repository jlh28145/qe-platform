from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Response
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from qe_platform.db import application_engine, database_ready, pooled_engine
from qe_platform.errors import DomainError
from qe_platform.execution.http import runs_router
from qe_platform.gates.http import gates_router
from qe_platform.http_errors import domain_error
from qe_platform.identity.config import AuthSettings
from qe_platform.identity.http import authentication_dependency, project_principal, require_action
from qe_platform.identity.policy import Action, allowed
from qe_platform.identity.tokens import TokenVerifier, VerifiedIdentity
from qe_platform.ingestion.http import imports_router
from qe_platform.observability import RequestDiagnostics
from qe_platform.plans.http import plans_router
from qe_platform.web import web_router


def create_app(settings: AuthSettings | None = None) -> FastAPI:
    settings = settings or AuthSettings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = application_engine()
        app.state.database_engine = engine
        try:
            yield
        finally:
            app.state.database_engine = None
            engine.dispose()

    application = FastAPI(
        lifespan=lifespan,
        title="QE Platform",
        version="0.1.0",
        swagger_ui_parameters={"persistAuthorization": False},
        swagger_ui_init_oauth={
            "clientId": settings.human_client_ids[0],
            "usePkceWithAuthorizationCodeGrant": True,
            "scopes": "openid",
        },
    )
    application.add_middleware(RequestDiagnostics)
    verifier = TokenVerifier(settings)
    application.state.token_verifier = verifier
    authenticate = authentication_dependency(settings, verifier)
    application.add_exception_handler(DomainError, domain_error)
    application.include_router(web_router(settings))
    application.include_router(plans_router(authenticate))
    application.include_router(runs_router(authenticate))
    application.include_router(imports_router(authenticate))
    application.include_router(gates_router(authenticate))

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/ready")
    def ready(engine: Annotated[Engine, Depends(pooled_engine)]) -> JSONResponse:
        ok = database_ready(engine)
        return JSONResponse(
            {"status": "ready" if ok else "unavailable"}, status_code=200 if ok else 503
        )

    @application.get("/api/v1/projects/{project}/identity")
    def identity(
        project: str, actor: Annotated[VerifiedIdentity, Depends(authenticate)]
    ) -> dict[str, Any]:
        principal = project_principal(actor, project)
        actions: list[Action] = [
            "read",
            "publish",
            "execute",
            "ingest",
            "manage_targets",
            "create_run",
            "close_run",
            "evaluate_gate",
        ]
        return {
            "subject": principal.subject,
            "issuer": actor.issuer,
            "kind": principal.kind,
            "project": project,
            "roles": sorted(principal.roles),
            "permissions": [action for action in actions if allowed(principal, action, project)],
        }

    @application.get("/api/v1/projects/{project}/access/{action}", status_code=204)
    def access(
        project: str, action: Action, actor: Annotated[VerifiedIdentity, Depends(authenticate)]
    ) -> Response:
        """Check a permission without performing a mutation."""
        require_action(project_principal(actor, project), action, project)
        return Response(status_code=204)

    return application


app = create_app()
