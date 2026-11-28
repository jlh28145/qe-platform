from collections.abc import Callable, Iterator
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError

from qe_platform.db import Settings
from qe_platform.errors import DomainError
from qe_platform.gates.contracts import EvaluateGate, GatePage, GateView
from qe_platform.gates.exports import gate_export, gate_json, gate_markdown
from qe_platform.gates.service import GateService
from qe_platform.http_errors import SafeValidationRoute
from qe_platform.identity.tokens import VerifiedIdentity


def gates_router(authenticate: Callable[..., VerifiedIdentity]) -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/runs", tags=["gate evaluations"], route_class=SafeValidationRoute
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
                503, "GATE_STORE_UNAVAILABLE", "Gate store could not complete request"
            ) from exc
        finally:
            engine.dispose()

    @router.post(
        "/{run_id}/gate-evaluations",
        status_code=201,
        response_model=GateView,
        responses={200: {"description": "Original evaluation replayed"}},
    )
    def evaluate(
        run_id: UUID,
        request: EvaluateGate,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ) -> dict[str, Any]:
        created, result = GateService(engine).evaluate(run_id, key, request, identity)
        response.status_code = 201 if created else 200
        response.headers["Cache-Control"] = "no-store"
        return result

    @router.get("/{run_id}/gate-evaluations/{evaluation_id}", response_model=GateView)
    def read(
        run_id: UUID,
        evaluation_id: UUID,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
    ) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        return GateService(engine).read(run_id, evaluation_id, identity)

    @router.get("/{run_id}/gate-evaluations/{evaluation_id}/report")
    def export(
        run_id: UUID,
        evaluation_id: UUID,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        format: Literal["json", "markdown"] = "json",
    ) -> Response:
        try:
            data = gate_export(GateService(engine).read(run_id, evaluation_id, identity))
        except ValueError as error:
            raise DomainError(
                503, "GATE_RECEIPT_INVALID", "Stored gate receipt could not be verified"
            ) from error
        extension = "json" if format == "json" else "md"
        return Response(
            gate_json(data) if format == "json" else gate_markdown(data),
            media_type="application/json" if format == "json" else "text/markdown",
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": (
                    f'attachment; filename="qe-gate-{evaluation_id}.{extension}"'
                ),
            },
        )

    @router.get("/{run_id}/gate-evaluations", response_model=GatePage)
    def history(
        run_id: UUID,
        response: Response,
        identity: Annotated[VerifiedIdentity, Depends(authenticate)],
        engine: Annotated[Engine, Depends(engine_dependency)],
        after_sequence: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        return GateService(engine).history(run_id, identity, after_sequence, limit)

    return router
