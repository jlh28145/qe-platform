import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_frozen_runs_postgres import prepare, run_counts, run_input
from test_identity import ISSUER, claims, jwk, sign

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings

pytestmark = pytest.mark.postgres


def test_run_api_permissions_validation_and_history(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, commit = definition_repo
    _, plan, target = prepare(publication_engine, repository, commit)
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    monkeypatch.setenv(
        "QE_PUBLICATION_SOURCES",
        json.dumps(
            {"lumen-demo": {"source_id": "synthetic-definitions", "repository": str(repository)}}
        ),
    )
    application = create_app(AuthSettings(enabled=True, environment="development", issuer=ISSUER))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        application.state.token_verifier.jwks, "fetch_data", lambda: {"keys": [jwk(key)]}
    )

    def headers(role: str, **updates: Any) -> dict[str, str]:
        return {"Authorization": "Bearer " + sign(key, claims(role, **updates))}

    body = run_input(plan, target).model_dump(mode="json")
    author = headers("author")
    with TestClient(
        application, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)
    ) as client:
        assert client.post("/api/v1/runs", json=body).status_code == 401
        for role in ["viewer", "executor"]:
            assert client.post("/api/v1/runs", json=body, headers=headers(role)).status_code == 403
        assert (
            client.post(
                "/api/v1/runs",
                json=body,
                headers=headers("ci_ingest", azp="qe-ci", scope="attempts:ingest"),
            ).status_code
            == 403
        )
        registry_body = {
            "asset_id": "LUMEN-09",
            "label": "Fictional rig 09",
            "target_type": "simulation",
        }
        target_url = "/api/v1/projects/lumen-demo/targets"
        assert (
            client.post(target_url, json=registry_body, headers=headers("executor")).status_code
            == 403
        )
        assert client.post(target_url, json=registry_body, headers=author).status_code == 201
        assert client.post(target_url, json=registry_body, headers=author).status_code == 200
        assert (
            client.post(
                target_url, json=dict(registry_body, label="conflict"), headers=author
            ).status_code
            == 409
        )
        assert client.get(target_url, headers=headers("viewer")).status_code == 200
        assert client.get(target_url + "?limit=0", headers=author).status_code == 422
        response = client.post("/api/v1/runs", json=body, headers=author)
        assert response.status_code == 201
        original = response.json()
        assert original["created_by"] == {"subject": "synthetic-human", "issuer": ISSUER}
        assert client.post("/api/v1/runs", json=body, headers=author).json() == original
        assert client.post("/api/v1/runs", json=body, headers=author).status_code == 200
        location = "/api/v1/runs/" + original["run_id"]
        assert client.get(location).status_code == 401
        assert client.get(location, headers=headers("executor")).json() == original
        assert (
            client.get(
                location,
                headers=headers(
                    "viewer", resource_access={"qe-api": {"roles": ["other-project:viewer"]}}
                ),
            ).status_code
            == 403
        )
        spoofed = dict(body, created_by="admin")
        assert client.post("/api/v1/runs", json=spoofed, headers=author).status_code == 422
        bad = run_input(plan, target).model_dump(mode="json")
        bad["environment"]["values"]["password"] = "SYNTHETIC-SECRET-DO-NOT-ECHO"
        rejected = client.post("/api/v1/runs", json=bad, headers=author)
        assert rejected.status_code == 422
        assert "SYNTHETIC-SECRET-DO-NOT-ECHO" not in rejected.text
        assert rejected.json()["code"] == "INVALID_REQUEST"
        bad = run_input(plan, target).model_dump(mode="json")
        bad["targets"][0]["configuration"]["board_revision"] = "SYNTHETIC-PRIVATE-INVALID-VALUE"
        rejected = client.post("/api/v1/runs", json=bad, headers=author)
        assert rejected.status_code == 422
        assert "SYNTHETIC-PRIVATE-INVALID-VALUE" not in rejected.text
        assert "board_revision" in rejected.json()["details"]
        changed = json.loads(json.dumps(body))
        changed["environment"]["values"]["build_id"] = "changed-build"
        assert client.post("/api/v1/runs", json=changed, headers=author).status_code == 409
        assert client.get("/api/v1/runs/" + str(uuid4()), headers=author).status_code == 404
    assert run_counts(publication_engine) == (1, 1, 1, 1, 2)
