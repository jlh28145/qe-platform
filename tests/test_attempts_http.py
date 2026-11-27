from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_attempts_postgres import attempt_input, setup, totals
from test_identity import ISSUER, claims, jwk, sign

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings

pytestmark = pytest.mark.postgres


def test_manual_attempt_and_closure_http_boundary(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    app = create_app(AuthSettings(enabled=True, environment="development", issuer=ISSUER))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(app.state.token_verifier.jwks, "fetch_data", lambda: {"keys": [jwk(key)]})

    def headers(role: str, submission: str | None = None, **updates: Any) -> dict[str, str]:
        result = {"Authorization": "Bearer " + sign(key, claims(role, **updates))}
        if submission is not None:
            result["Idempotency-Key"] = submission
        return result

    executor, author = headers("executor"), headers("author")
    location = "/api/v1/runs/" + run["run_id"]
    body = attempt_input(run).model_dump(mode="json")
    submission = str(uuid4())
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert client.post(location + "/attempts", json=body).status_code == 401
        for role in ["author", "viewer", "reviewer"]:
            assert (
                client.post(
                    location + "/attempts", json=body, headers=headers(role, submission)
                ).status_code
                == 403
            )
        machine = headers("ci_ingest", submission, azp="qe-ci", scope="attempts:ingest")
        assert client.post(location + "/attempts", json=body, headers=machine).status_code == 403
        assert client.post(location + "/attempts", json=body, headers=executor).status_code == 422
        bad = dict(body, outcome="failed", observation=" \t")
        assert (
            client.post(
                location + "/attempts", json=bad, headers=headers("executor", submission)
            ).status_code
            == 422
        )
        assert (
            client.post(
                location + "/attempts",
                json=dict(body, actor="spoofed"),
                headers=headers("executor", submission),
            ).status_code
            == 422
        )
        response = client.post(
            location + "/attempts", json=body, headers=headers("executor", submission)
        )
        assert response.status_code == 201
        first = response.json()
        assert first["actor"] == {"subject": "synthetic-human", "issuer": ISSUER}
        assert first["source_id"] == "manual"
        repeat = client.post(
            location + "/attempts", json=body, headers=headers("executor", submission)
        )
        assert repeat.status_code == 200 and repeat.json() == first
        stale = client.post(
            location + "/attempts", json=body, headers=headers("executor", str(uuid4()))
        )
        assert stale.status_code == 409 and stale.json()["code"] == "STALE_RUN"
        assert stale.json()["details"] == {"current_revision": 1}
        assert client.get(location, headers=author).json()["cases"][0]["status"] == "passed"
        assert client.get(location + "/attempts", headers=headers("viewer")).json()["items"] == [
            first
        ]
        outsider = headers("viewer", resource_access={"qe-api": {"roles": ["other:viewer"]}})
        assert client.get(location + "/attempts", headers=outsider).status_code == 403
        assert client.get(location + "/attempts?limit=0", headers=executor).status_code == 422
        second = attempt_input(
            run, 1, case=1, outcome="blocked", observation="Fictional test bench unavailable"
        )
        assert (
            client.post(
                location + "/attempts",
                json=second.model_dump(mode="json"),
                headers=headers("executor", str(uuid4())),
            ).status_code
            == 201
        )
        closure_body = {"expected_revision": 2, "reason": "Recorded all planned outcomes"}
        assert (
            client.post(
                location + "/complete", json=closure_body, headers=headers("executor", str(uuid4()))
            ).status_code
            == 403
        )
        closure_key = str(uuid4())
        closed = client.post(
            location + "/complete", json=closure_body, headers=headers("author", closure_key)
        )
        assert closed.status_code == 201
        assert (
            client.post(
                location + "/complete", json=closure_body, headers=headers("author", closure_key)
            ).json()
            == closed.json()
        )
        state = client.get(location, headers=executor).json()
        assert state["status"] == "completed" and state["revision"] == 3
        assert state["closure"]["reason"] == closure_body["reason"]
        assert (
            client.post(
                location + "/attempts",
                json=attempt_input(run, 3).model_dump(mode="json"),
                headers=headers("executor", str(uuid4())),
            ).json()["code"]
            == "RUN_CLOSED"
        )
    assert totals(publication_engine) == (3, 2)
