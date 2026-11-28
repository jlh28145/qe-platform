from collections.abc import Callable, Iterator
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from qe_platform.db import Settings
from qe_platform.errors import DomainError
from qe_platform.http_errors import SafeValidationRoute
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.ingestion.contracts import ImportOptions, ImportPage, ImportReceiptView
from qe_platform.ingestion.junit import MAX_BYTES
from qe_platform.ingestion.service import ImportService


def imports_router(authenticate: Callable[..., VerifiedIdentity]) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/runs", tags=["JUnit imports"], route_class=SafeValidationRoute
    )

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
                503, "IMPORT_STORE_UNAVAILABLE", "Import store could not complete request"
            ) from exc
        finally:
            engine.dispose()

    @router.post(
        "/{run_id}/imports/junit",
        status_code=201,
        response_model=ImportReceiptView,
        responses={
            200: {"description": "Original import receipt replayed"},
            413: {"description": "Report exceeds 1 MB"},
        },
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/xml": {"schema": {"type": "string", "format": "binary"}}},
            }
        },
    )
    async def ingest(
        run_id: UUID,
        request: Request,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
        framework: Annotated[str, Query(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")],
        artifact_id: Annotated[str, Query(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$")],
        expected_revision: Annotated[int, Query(ge=0, le=2147483646)],
        run_target_id: UUID | None = None,
    ) -> dict[str, Any]:
        service = ImportService(engine)
        await run_in_threadpool(service.authorize, run_id, identity)
        allowed = {"framework", "artifact_id", "expected_revision", "run_target_id"}
        if any(
            name not in allowed or len(request.query_params.getlist(name)) != 1
            for name in request.query_params
        ):
            raise DomainError(422, "INVALID_IMPORT_OPTIONS", "Unknown or repeated import option")
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() not in {
            "application/xml",
            "text/xml",
        }:
            raise DomainError(
                415, "JUNIT_MEDIA_TYPE", "Send the original report as application/xml"
            )
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BYTES:
                raise DomainError(413, "JUNIT_SIZE_LIMIT", "Report exceeds 1000000 bytes")
            body.extend(chunk)
        options = ImportOptions(
            expected_revision=expected_revision,
            framework=framework,
            artifact_id=artifact_id,
            run_target_id=run_target_id,
        )
        created, receipt = await run_in_threadpool(
            service.ingest, run_id, key, options, bytes(body), identity
        )
        response.status_code = 201 if created else 200
        return receipt

    @router.get("/{run_id}/imports/{import_id}", response_model=ImportReceiptView)
    def read(
        run_id: UUID,
        import_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
    ) -> dict[str, Any]:
        return ImportService(engine).read(run_id, import_id, identity)

    @router.get("/{run_id}/imports", response_model=ImportPage)
    def history(
        run_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        after_revision: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ) -> dict[str, Any]:
        return ImportService(engine).history(run_id, identity, after_revision, limit)

    return router
