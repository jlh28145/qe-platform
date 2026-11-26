from collections.abc import Callable, Iterator
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from qe_platform.db import Settings
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.plans.contracts import (
    PublicationError,
    PublicationSettings,
    PublishedPlan,
    PublishRequest,
)
from qe_platform.plans.service import Publisher


def publication_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, PublicationError)
    return JSONResponse(
        status_code=error.status,
        content={
            "code": error.code,
            "message": error.message,
            "details": error.details,
            "request_id": str(uuid4()),
        },
    )


def plans_router(authenticate: Callable[..., VerifiedIdentity]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/plans", tags=["plans"])
    settings = PublicationSettings()

    def publisher() -> Iterator[Publisher]:
        engine = create_engine(
            Settings().database_url,
            connect_args={"connect_timeout": 3},
            isolation_level="READ COMMITTED",
        )
        try:
            yield Publisher(engine, settings)
        except SQLAlchemyError as exc:
            raise PublicationError(
                503,
                "PUBLICATION_STORE_UNAVAILABLE",
                "Publication store could not complete the request",
            ) from exc
        finally:
            engine.dispose()

    @router.post(
        "/publish",
        status_code=201,
        response_model=PublishedPlan,
        responses={
            200: {"description": "Existing immutable publication replayed"},
            409: {"description": "Submission ID conflicts with earlier input"},
        },
    )
    def publish(
        request: PublishRequest,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        service: Annotated[Publisher, Depends(publisher)],
    ) -> dict[str, Any]:
        principal = identity.for_project(request.project_id)
        if principal is None:
            raise PublicationError(403, "PERMISSION_DENIED", "Project access denied")
        result = service.publish(request, principal)
        response.status_code = 201 if result.created else 200
        return result.version

    @router.get("/{version_id}", response_model=PublishedPlan)
    def read(
        version_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        service: Annotated[Publisher, Depends(publisher)],
    ) -> dict[str, Any]:
        return service.read_version(version_id, identity)

    return router
