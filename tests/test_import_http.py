from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_attempts_postgres import setup, totals
from test_identity import ISSUER, claims, jwk, sign
from test_junit_imports import XML, options

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings

pytestmark = pytest.mark.postgres


def test_import_http_authorization_limits_replay_and_project_history(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    app = create_app(AuthSettings(enabled=True, environment="development", issuer=ISSUER))
    signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        app.state.token_verifier.jwks, "fetch_data", lambda: {"keys": [jwk(signing_key)]}
    )

    def headers(role: str, **updates: Any) -> dict[str, str]:
        return {
            "Authorization": "Bearer " + sign(signing_key, claims(role, **updates)),
            "Idempotency-Key": str(uuid4()),
            "Content-Type": "application/xml",
        }

    ci = headers("ci_ingest", azp="qe-ci", scope="attempts:ingest")
    author = headers("author")
    params = options(run).model_dump(mode="json")
    route = "/api/v1/runs/" + run["run_id"] + "/imports/junit"
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert client.post(route, params=params, content=XML).status_code == 401
        for identity in [
            headers("executor"),
            headers("viewer"),
            headers("ci_ingest", azp="qe-ci", scope="openid"),
        ]:
            assert (
                client.post(
                    route, params=params, content=b"malformed", headers=identity
                ).status_code
                == 403
            )
        assert (
            client.post(
                route, params=params, content=XML, headers={**ci, "Content-Type": "text/plain"}
            ).status_code
            == 415
        )
        assert (
            client.post(route, params=params, content=b"x" * 1_000_001, headers=ci).status_code
            == 413
        )
        assert (
            client.post(
                route, params={**params, "actor": "spoof"}, content=XML, headers=ci
            ).status_code
            == 422
        )
        unsafe = client.post(
            route,
            params=params,
            content=b'<!DOCTYPE testsuite SYSTEM "file:///PRIVATE-CI-SECRET"><testsuite/>',
            headers=ci,
        )
        assert unsafe.status_code == 422 and "PRIVATE-CI-SECRET" not in unsafe.text
        assert totals(publication_engine) == (0, 0)
        first = client.post(route, params=params, content=XML, headers=ci)
        assert first.status_code == 201, first.text
        again = client.post(route, params=params, content=XML, headers=ci)
        assert again.status_code == 200 and again.json() == first.json()
        assert client.post(route, params=params, content=XML + b"\n", headers=ci).status_code == 409
        location = "/api/v1/runs/" + run["run_id"] + "/imports/" + first.json()["import_id"]
        assert client.get(location, headers=author).json() == first.json()
        assert client.get(
            location, headers=headers("other:viewer", project="other")
        ).status_code in {401, 403}
        listed = client.get("/api/v1/runs/" + run["run_id"] + "/imports", headers=author)
        assert (
            listed.status_code == 200
            and listed.json()["items"][0]["import_id"] == first.json()["import_id"]
        )
        assert (
            client.get(
                "/api/v1/runs/" + run["run_id"] + "/imports?limit=101", headers=author
            ).status_code
            == 422
        )
