from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_attempts_postgres import attempt_input, setup
from test_keycloak import DemoCredentials, human_token
from test_keycloak import provider as provider

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings

pytestmark = [pytest.mark.postgres, pytest.mark.keycloak]


def test_real_oidc_execution_and_attributable_history(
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
    executor = human_token(settings, "demo-executor", credentials.users["demo-executor"])
    author = human_token(settings, "demo-author", credentials.users["demo-author"])
    app = create_app(settings)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        executor_headers = {"Authorization": "Bearer " + executor}
        author_headers = {"Authorization": "Bearer " + author}
        location = "/api/v1/runs/" + run["run_id"]
        source_identity = client.get(
            "/api/v1/projects/lumen-demo/identity", headers=executor_headers
        ).json()
        first_key = str(uuid4())
        first_input = attempt_input(
            run, outcome="failed", observation="Synthetic failed indicator"
        ).model_dump(mode="json")
        first_headers = {**executor_headers, "Idempotency-Key": first_key}
        first = client.post(location + "/attempts", json=first_input, headers=first_headers)
        assert first.status_code == 201
        replay = client.post(location + "/attempts", json=first_input, headers=first_headers)
        assert replay.status_code == 200 and replay.json() == first.json()
        stale = client.post(
            location + "/attempts",
            json=first_input,
            headers={**executor_headers, "Idempotency-Key": str(uuid4())},
        )
        assert stale.status_code == 409 and stale.json()["code"] == "STALE_RUN"
        denied = client.post(
            location + "/attempts",
            json=attempt_input(run, 1).model_dump(mode="json"),
            headers={**author_headers, "Idempotency-Key": str(uuid4())},
        )
        assert denied.status_code == 403
        for index in range(2):
            response = client.post(
                location + "/attempts",
                json=attempt_input(run, index + 1, case=index).model_dump(mode="json"),
                headers={**executor_headers, "Idempotency-Key": str(uuid4())},
            )
            assert response.status_code == 201
            assert response.json()["actor"]["subject"] == source_identity["subject"]
            assert response.json()["actor"]["issuer"] == settings.issuer
        closed = client.post(
            location + "/complete",
            json={"expected_revision": 3},
            headers={**author_headers, "Idempotency-Key": str(uuid4())},
        )
        assert closed.status_code == 201
        state = client.get(location, headers=executor_headers).json()
        assert state["status"] == "completed"
        assert state["revision"] == 4
        assert {case["status"] for case in state["cases"]} == {"passed"}
        history = client.get(location + "/attempts", headers=author_headers).json()["items"]
        assert [item["outcome"] for item in history] == ["failed", "passed", "passed"]
        assert state["cases"][0]["attempt_count"] == 2
        replay = client.post(location + "/attempts", json=first_input, headers=first_headers)
        assert replay.status_code == 200 and replay.json() == first.json()
        late = client.post(
            location + "/attempts",
            json=attempt_input(run, 4).model_dump(mode="json"),
            headers={**executor_headers, "Idempotency-Key": str(uuid4())},
        )
        assert late.status_code == 409 and late.json()["code"] == "RUN_CLOSED"
