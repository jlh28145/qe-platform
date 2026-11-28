from collections.abc import Callable, Coroutine
from typing import Any
from uuid import uuid4

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from qe_platform.errors import DomainError


def domain_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, DomainError)
    return JSONResponse(
        status_code=error.status,
        content={
            "code": error.code,
            "message": error.message,
            "details": error.details,
            "request_id": request.scope.get("qe_request_id", str(uuid4())),
        },
    )


class SafeValidationRoute(APIRoute):
    """Context errors must not echo submitted configuration or credential values."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await original(request)
            except RequestValidationError as error:
                return JSONResponse(
                    status_code=422,
                    content={
                        "code": "INVALID_REQUEST",
                        "message": "Invalid request fields",
                        "details": [
                            {"field": ".".join(map(str, item["loc"])), "message": item["msg"]}
                            for item in error.errors()[:20]
                        ],
                        "request_id": request.scope.get("qe_request_id", str(uuid4())),
                    },
                )

        return handle
