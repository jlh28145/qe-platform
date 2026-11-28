"""Same-origin execution app, public configuration and restrictive browser headers."""

from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from qe_platform.identity.config import AuthSettings

ASSETS = Path(__file__).with_name("web_assets")


def web_router(settings: AuthSettings) -> APIRouter:
    router = APIRouter(include_in_schema=False)
    issuer = urlsplit(settings.issuer)
    provider_origin = f"{issuer.scheme}://{issuer.netloc}" if settings.enabled else ""
    headers = {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            f"connect-src 'self' {provider_origin}; img-src 'self'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        ),
    }

    def asset(name: str) -> FileResponse:
        path = ASSETS / name
        if not path.is_file():
            raise HTTPException(503, "Web assets missing. Run npm ci and npm run build in web/.")
        return FileResponse(path, headers=headers)

    @router.get("/")
    def home() -> RedirectResponse:
        return RedirectResponse("/ui/", status_code=307)

    @router.get("/ui/config")
    def config() -> JSONResponse:
        return JSONResponse(
            {
                "enabled": settings.enabled,
                "issuer": settings.issuer if settings.enabled else "",
                "client_id": settings.human_client_ids[0],
            },
            headers=headers,
        )

    @router.get("/ui/")
    @router.get("/ui/callback")
    @router.get("/ui/signed-out")
    def index() -> FileResponse:
        return asset("index.html")

    @router.get("/runs/{run_id}/execute")
    def execute(run_id: UUID) -> FileResponse:
        return asset("index.html")

    @router.get("/ui/assets/{name}")
    def static(name: str) -> FileResponse:
        if name not in {"app.js", "style.css"}:
            raise HTTPException(404)
        return asset(name)

    return router
