"""Sanitized JSON request diagnostics: never log raw URLs, credentials or producer data."""

import json
import logging
import time
from uuid import uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("qe_platform.http")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False


class RequestDiagnostics:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = str(uuid4())
        scope["qe_request_id"] = request_id
        start = time.monotonic()
        status = 500

        async def respond(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = list(message.get("headers", []))
                headers = [
                    (name, value) for name, value in headers if name.lower() != b"x-request-id"
                ]
                headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, respond)
        finally:
            route = scope.get("route")
            template = getattr(route, "path", "unmatched")
            # Method is an untrusted HTTP token; only fixed known values enter diagnostics.
            method = scope.get("method")
            if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}:
                method = "OTHER"
            logger.info(
                json.dumps(
                    dict(
                        event="http_request",
                        request_id=request_id,
                        method=method,
                        route=template,
                        status=status,
                        duration_ms=round((time.monotonic() - start) * 1000, 3),
                    ),
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
