"""Real OIDC -> publication -> target registration -> two frozen runs."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_frozen_runs_postgres import run_counts, run_input
from test_keycloak import DemoCredentials, human_token
from test_keycloak import provider as provider
from test_plan_publication_postgres import publication_input

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings

pytestmark = [pytest.mark.postgres, pytest.mark.keycloak]


def test_real_two_run_context_slice(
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
            {"lumen-demo": {"source_id": "real-context-source", "repository": str(repository)}}
        ),
    )
    author = human_token(settings, "demo-author", credentials.users["demo-author"])
    executor = human_token(settings, "demo-executor", credentials.users["demo-executor"])
    app = create_app(settings)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        headers = {"Authorization": "Bearer " + author}
        execute_headers = {"Authorization": "Bearer " + executor}
        published = client.post(
            "/api/v1/plans/publish",
            headers=headers,
            json=publication_input(commit).model_dump(mode="json"),
        )
        assert published.status_code == 201
        plan = published.json()["plan_version_id"]
        registered = client.post(
            "/api/v1/projects/lumen-demo/targets",
            headers=headers,
            json={
                "asset_id": "LUMEN-REAL-07",
                "label": "Fictional integration beacon",
                "target_type": "simulation",
            },
        )
        assert registered.status_code == 201
        target = registered.json()["target_id"]
        body = run_input(plan, target).model_dump(mode="json")
        assert client.post("/api/v1/runs", headers=execute_headers, json=body).status_code == 403
        first = client.post("/api/v1/runs", headers=headers, json=body)
        assert first.status_code == 201
        second = client.post(
            "/api/v1/runs",
            headers=headers,
            json=run_input(
                plan, target, build="fictional-build-B", firmware="fictional-2.0.0"
            ).model_dump(mode="json"),
        )
        assert second.status_code == 201
        a, b = first.json(), second.json()
        assert a["run_id"] != b["run_id"]
        assert a["plan_version_id"] == b["plan_version_id"] == plan
        assert a["environment"]["snapshot_id"] != b["environment"]["snapshot_id"]
        assert a["targets"][0]["context"]["snapshot"]["values"]["firmware"] == "fictional-1.0.0"
        assert b["targets"][0]["context"]["snapshot"]["values"]["firmware"] == "fictional-2.0.0"
        assert client.get("/api/v1/runs/" + a["run_id"], headers=execute_headers).json() == a
        assert client.get("/api/v1/runs/" + b["run_id"], headers=execute_headers).json() == b
        assert client.post("/api/v1/runs", headers=headers, json=body).status_code == 200
        listed = client.get("/api/v1/projects/lumen-demo/runs", headers=execute_headers)
        assert listed.status_code == 200
        assert {item["run_id"] for item in listed.json()["items"]} == {a["run_id"], b["run_id"]}
        plans = client.get("/api/v1/projects/lumen-demo/plans", headers=execute_headers)
        assert plans.status_code == 200 and plans.json()["items"][0]["case_count"] == 2
        profiles = "/api/v1/plans/" + plan + "/profiles"
        assert client.get(profiles, headers=headers).status_code == 200
        assert client.get(profiles, headers=execute_headers).status_code == 403
        assert client.get("/api/v1/projects/lumen-demo/runs").status_code == 401
        assert (
            client.get("/api/v1/projects/lumen-demo/runs?limit=101", headers=headers).status_code
            == 422
        )

    assert run_counts(publication_engine) == (2, 2, 2, 2, 4)
