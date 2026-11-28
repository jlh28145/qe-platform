import copy
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_frozen_runs_postgres import run_input
from test_plan_publication_postgres import AUTHOR

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.comparison import ComparisonService, differences
from qe_platform.identity.tokens import VerifiedIdentity


@pytest.mark.postgres
def test_comparison_pins_two_independent_contexts_and_preserves_old_outcomes(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, left = setup(publication_engine, repository, commit)
    _, right = runs.create(
        run_input(
            left["plan_version_id"],
            left["targets"][0]["target_id"],
            build="synthetic-B",
            firmware="fw-B",
        ),
        AUTHOR,
    )
    service = ComparisonService(publication_engine)
    AttemptService(publication_engine).submit(
        UUID(left["run_id"]),
        uuid4(),
        attempt_input(left, outcome="failed", observation="Synthetic difference"),
        EXECUTOR,
    )
    result = service.compare(UUID(left["run_id"]), UUID(right["run_id"]), EXECUTOR)
    assert result["left"]["run"]["revision"] == 1 and result["right"]["run"]["revision"] == 0
    assert result["same_plan_version"] and result["same_plan_content"]
    assert result["cases"][0]["left_status"] == "failed"
    assert result["cases"][0]["right_status"] == "not_run"
    assert result["cases"][0]["outcome_changed"]
    assert not result["cases"][0]["definition_changed"]
    assert any(item["path"].endswith("/build_id") for item in result["context_differences"])
    assert any(item["path"].endswith("/firmware") for item in result["context_differences"])
    body = dict(result)
    checksum = body.pop("input_digest")
    assert checksum == digest(context_bytes(body))
    AttemptService(publication_engine).submit(
        UUID(left["run_id"]), uuid4(), attempt_input(left, revision=1), EXECUTOR
    )
    repository.rename(repository.with_name("offline-comparison-source"))
    assert service.compare(UUID(left["run_id"]), UUID(right["run_id"]), EXECUTOR, 1, 0) == result
    assert runs.read(UUID(right["run_id"]), EXECUTOR)["revision"] == 0


@pytest.mark.postgres
def test_self_comparison_uses_one_latest_watermark(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = ComparisonService(publication_engine)
    original = service.reports.summary
    calls = 0

    def racing(
        run_id: UUID, identity: VerifiedIdentity, revision: int | None = None
    ) -> dict[str, Any]:
        nonlocal calls
        report = original(run_id, identity, revision)
        calls += 1
        if calls == 1:
            AttemptService(publication_engine).submit(run_id, uuid4(), attempt_input(run), EXECUTOR)
        return report

    monkeypatch.setattr(service.reports, "summary", racing)
    result = service.compare(UUID(run["run_id"]), UUID(run["run_id"]), EXECUTOR)
    assert result["left"] == result["right"]
    assert result["context_differences"] == []
    assert not any(case["outcome_changed"] for case in result["cases"])


@pytest.mark.postgres
def test_definition_and_selection_changes_are_not_claimed_as_regressions(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = ComparisonService(publication_engine)
    report = service.reports.summary(UUID(run["run_id"]), EXECUTOR)
    other = copy.deepcopy(report)
    other["run"]["plan_version_id"] = str(uuid4())
    other["run"]["plan_digest"] = "sha256:" + "0" * 64
    other["run"]["cases"][0]["revision_digest"] = "sha256:" + "1" * 64
    other["run"]["cases"][1]["case_id"] = "TC-SYNTHETIC-NEW"
    snapshots = iter([report, other])
    monkeypatch.setattr(service.reports, "summary", lambda *args: next(snapshots))
    result = service.compare(uuid4(), uuid4(), EXECUTOR)
    assert not result["same_plan_version"] and not result["same_plan_content"]
    rows = {row["case_id"]: row for row in result["cases"]}
    assert rows["TC-DEVICE-01"]["definition_changed"]
    assert rows["TC-SOFT-01"]["selection"] == "left_only"
    assert rows["TC-SYNTHETIC-NEW"]["selection"] == "right_only"
    assert rows["TC-SYNTHETIC-NEW"]["definition_changed"] is None


@pytest.mark.postgres
def test_comparison_http_requires_access_and_valid_revisions(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from qe_platform.execution.http import runs_router
    from qe_platform.http_errors import domain_error

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    monkeypatch.setenv(
        "QE_DATABASE_URL", publication_engine.url.render_as_string(hide_password=False)
    )
    actor = EXECUTOR

    def authenticate() -> VerifiedIdentity:
        return actor

    app = FastAPI()
    app.state.database_engine = publication_engine
    app.add_exception_handler(DomainError, domain_error)
    app.include_router(runs_router(authenticate))
    params = {"left_run_id": run["run_id"], "right_run_id": run["run_id"]}
    with TestClient(app) as client:
        response = client.get("/api/v1/run-comparison", params=params)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        assert (
            client.get(
                "/api/v1/run-comparison", params={**params, "right_revision": -1}
            ).status_code
            == 422
        )
        assert (
            client.get("/api/v1/run-comparison", params={**params, "right_revision": 1}).status_code
            == 422
        )
        assert (
            client.get(
                "/api/v1/run-comparison", params={**params, "right_run_id": str(uuid4())}
            ).status_code
            == 404
        )
        actor = VerifiedIdentity(
            "outsider",
            EXECUTOR.issuer,
            "qe-browser",
            "human",
            frozenset({"other:viewer"}),
            frozenset({"openid"}),
        )
        assert client.get("/api/v1/run-comparison", params=params).status_code == 403


@pytest.mark.parametrize(
    "left,right,changed",
    [(None, None, False), (None, 0, True), (False, 0, True), ([1, 2], [2, 1], True)],
)
def test_context_differences_preserve_types_nulls_and_array_order(
    left: Any, right: Any, changed: bool
) -> None:
    result = differences({"a/b~": left}, {"a/b~": right})
    assert bool(result) is changed
    if result:
        assert result[0]["path"] == "/a~1b~0"
    missing = differences({}, {"field": None})[0]
    assert not missing["left_present"] and missing["right_present"]
