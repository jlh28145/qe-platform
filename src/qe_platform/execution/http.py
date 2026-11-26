from collections.abc import Callable, Iterator
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError

from qe_platform.contexts.contracts import RegisterTarget, TargetList, TargetView
from qe_platform.contexts.service import TargetService
from qe_platform.db import Settings
from qe_platform.errors import DomainError
from qe_platform.execution.contracts import CreateRun, RunView
from qe_platform.execution.service import RunService
from qe_platform.http_errors import SafeValidationRoute
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.plans.contracts import ProjectSlug, PublicationSettings


def runs_router(authenticate: Callable[..., VerifiedIdentity]) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1", tags=["runs and contexts"], route_class=SafeValidationRoute
    )
    sources = PublicationSettings()

    def engine_dependency() -> Iterator[Engine]:
        engine = create_engine(
            Settings().database_url,
            connect_args={"connect_timeout": 3},
            isolation_level="READ COMMITTED",
        )
        try:
            yield engine
        except SQLAlchemyError as exc:
            raise DomainError(
                503, "CONTEXT_STORE_UNAVAILABLE", "Context store could not complete request"
            ) from exc
        finally:
            engine.dispose()

    @router.post(
        "/projects/{project}/targets",
        status_code=201,
        response_model=TargetView,
        responses={
            200: {"description": "Existing target registration"},
            409: {"description": "Asset ID conflict"},
        },
    )
    def register(
        project: ProjectSlug,
        request: RegisterTarget,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
    ) -> dict[str, Any]:
        principal = identity.for_project(project)
        if principal is None:
            raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
        created, target = TargetService(engine).register(project, request, principal)
        response.status_code = 201 if created else 200
        return target

    @router.get("/projects/{project}/targets", response_model=TargetList)
    def targets(
        project: ProjectSlug,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        after: UUID | None = None,
    ) -> dict[str, Any]:
        principal = identity.for_project(project)
        if principal is None:
            raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
        return TargetService(engine).list(project, principal, limit, after)

    @router.post(
        "/runs",
        status_code=201,
        response_model=RunView,
        responses={
            200: {"description": "Existing run creation replayed"},
            409: {"description": "Run submission conflict"},
        },
    )
    def create(
        request: CreateRun,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
    ) -> dict[str, Any]:
        principal = identity.for_project(request.project_id)
        if principal is None:
            raise DomainError(403, "PERMISSION_DENIED", "Project access denied")
        created, run = RunService(engine, sources).create(request, principal)
        response.status_code = 201 if created else 200
        return run

    @router.get("/runs/{run_id}", response_model=RunView)
    def read(
        run_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
    ) -> dict[str, Any]:
        return RunService(engine, sources).read(run_id, identity)

    return router
