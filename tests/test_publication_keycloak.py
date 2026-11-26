"""Combined real identity + PostgreSQL publication boundary."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_keycloak import DemoCredentials, human_token
from test_keycloak import provider as provider  # register the opt-in real-provider fixture
from test_plan_publication_postgres import counts, publication_input

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings

pytestmark = [pytest.mark.postgres, pytest.mark.keycloak]


def test_real_author_publishes_executor_cannot(
    provider: tuple[AuthSettings, DemoCredentials],
    publication_engine: Engine,
    definition_repo: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings, credentials = provider
    repository, commit = definition_repo
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    monkeypatch.setenv(
        "QE_PUBLICATION_SOURCES",
        json.dumps(
            {
                "lumen-demo": {
                    "source_id": "real-oidc-synthetic-source",
                    "repository": str(repository),
                }
            }
        ),
    )
    author = human_token(settings, "demo-author", credentials.users["demo-author"])
    executor = human_token(settings, "demo-executor", credentials.users["demo-executor"])
    app = create_app(settings)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        author_headers = {"Authorization": "Bearer " + author}
        executor_headers = {"Authorization": "Bearer " + executor}
        body = publication_input(commit).model_dump(mode="json")
        assert (
            client.post("/api/v1/plans/publish", json=body, headers=executor_headers).status_code
            == 403
        )
        response = client.post("/api/v1/plans/publish", json=body, headers=author_headers)
        assert response.status_code == 201
        identity = client.get("/api/v1/projects/lumen-demo/identity", headers=author_headers).json()
        published = response.json()
        assert published["publisher"] == {"subject": identity["subject"], "issuer": settings.issuer}
        assert (
            client.get(
                "/api/v1/plans/" + published["plan_version_id"], headers=executor_headers
            ).json()
            == published
        )
        assert (
            client.post("/api/v1/plans/publish", json=body, headers=author_headers).status_code
            == 200
        )
    assert counts(publication_engine) == (1, 2, 1)
