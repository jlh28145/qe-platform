from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_attempts_postgres import attempt_input, setup
from test_junit_imports import XML, options
from test_keycloak import DemoCredentials
from test_keycloak import provider as provider

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings

pytestmark = [pytest.mark.postgres, pytest.mark.keycloak]


def test_real_scoped_ci_ingests_but_cannot_submit_manual_results(
    provider: tuple[AuthSettings, DemoCredentials],
    publication_engine: Engine,
    definition_repo: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings, credentials = provider
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    with httpx.Client(trust_env=False, timeout=10) as client:
        response = client.post(
            settings.issuer + "/protocol/openid-connect/token",
            data={
                "grant_type": "client_credentials",
                "client_id": "qe-ci",
                "client_secret": credentials.ci_client_secret.get_secret_value(),
                "scope": "attempts:ingest",
            },
        )
        assert response.status_code == 200
        token = response.json()["access_token"]
    headers = {
        "Authorization": "Bearer " + token,
        "Idempotency-Key": str(uuid4()),
        "Content-Type": "application/xml",
    }
    with TestClient(
        create_app(settings), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)
    ) as client:
        path = "/api/v1/runs/" + run["run_id"]
        identity = client.get("/api/v1/projects/lumen-demo/identity", headers=headers).json()
        imported = client.post(
            path + "/imports/junit",
            params=options(run).model_dump(mode="json"),
            content=XML,
            headers=headers,
        )
        assert imported.status_code == 201, imported.text
        receipt = imported.json()
        assert receipt["actor"]["subject"] == identity["subject"]
        assert receipt["actor"]["issuer"] == settings.issuer
        assert receipt["source_id"] == "junit-import"
        assert receipt["client_id"] == "qe-ci" and receipt["actor_kind"] == "ci"
        manual = client.post(
            path + "/attempts",
            json=attempt_input(run, 2).model_dump(mode="json"),
            headers={**headers, "Content-Type": "application/json"},
        )
        assert manual.status_code == 403
        for forbidden in [
            path,
            path + "/summary",
            path + "/attempts",
            path + "/coverage",
            path + "/gate-evaluations",
            "/api/v1/plans/" + run["plan_version_id"],
        ]:
            assert client.get(forbidden, headers=headers).status_code == 403
        own = client.get(path + "/imports/" + receipt["import_id"], headers=headers)
        assert own.status_code == 200 and own.json() == receipt
