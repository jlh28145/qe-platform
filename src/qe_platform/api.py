from fastapi import FastAPI
from fastapi.responses import JSONResponse

from qe_platform.db import database_ready

app = FastAPI(title="QE Platform", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> JSONResponse:
    ok = database_ready()
    return JSONResponse(
        {"status": "ready" if ok else "unavailable"}, status_code=200 if ok else 503
    )
