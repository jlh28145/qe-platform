from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_frozen_runs_postgres import run_input
from test_plan_publication_postgres import AUTHOR, author_identity

from qe_platform.contexts.contracts import RegisterTarget
from qe_platform.contexts.service import TargetService
from qe_platform.execution.attempt_contracts import CloseRun
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.browse import RunBrowser, RunFilters
from qe_platform.execution.contracts import CreateRun

pytestmark = pytest.mark.postgres


def test_filter_status_plan_and_frozen_context_before_pagination(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, first = setup(publication_engine, repository, commit)
    browser = RunBrowser(publication_engine, runs.sources)
    selected = []
    for firmware in ["FW-exact", "FW-exact", "fw-exact"]:
        _, item = runs.create(
            run_input(
                first["plan_version_id"],
                first["targets"][0]["target_id"],
                build="Build-exact",
                firmware=firmware,
            ),
            AUTHOR,
        )
        selected.append(item)
    filters = RunFilters(
        build_id="Build-exact",
        firmware="FW-exact",
        target_asset_id="LUMEN-07",
        plan_version_id=UUID(first["plan_version_id"]),
    )
    page = browser.runs("lumen-demo", EXECUTOR, 1, None, filters)
    next_page = browser.runs("lumen-demo", EXECUTOR, 1, UUID(page["next_after"]), filters)
    assert {row["run_id"] for row in page["items"] + next_page["items"]} == {
        r["run_id"] for r in selected[:2]
    }
    assert next_page["next_after"] is None
    assert (
        browser.runs("lumen-demo", EXECUTOR, 25, None, RunFilters(plan_version_id=uuid4()))["items"]
        == []
    )
    assert (
        browser.runs("lumen-demo", EXECUTOR, 25, None, RunFilters(build_id="build-exact"))["items"]
        == []
    )
    attempts = AttemptService(publication_engine)
    item = selected[0]
    attempts.submit(UUID(item["run_id"]), uuid4(), attempt_input(item), EXECUTOR)
    progressing = browser.runs("lumen-demo", EXECUTOR, 25, None, RunFilters(status="in_progress"))[
        "items"
    ]
    assert [r["run_id"] for r in progressing] == [item["run_id"]]
    attempts.close(
        UUID(selected[1]["run_id"]),
        uuid4(),
        "cancelled",
        CloseRun(expected_revision=0, reason="Original synthetic cancellation"),
        author_identity(),
    )
    cancelled = browser.runs("lumen-demo", EXECUTOR, 25, None, RunFilters(status="cancelled"))[
        "items"
    ]
    assert [r["run_id"] for r in cancelled] == [selected[1]["run_id"]]
    repository.rename(repository.with_name("offline-filter-source"))
    assert len(browser.runs("lumen-demo", EXECUTOR, 25, None, filters)["items"]) == 2


def test_target_and_firmware_must_match_the_same_frozen_target(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, first = setup(publication_engine, repository, commit)
    _, second = TargetService(publication_engine).register(
        "lumen-demo",
        RegisterTarget(
            asset_id="SYNTHETIC-SECOND",
            label="Original second synthetic unit",
            target_type="simulated_device",
        ),
        AUTHOR,
    )
    body = run_input(
        first["plan_version_id"], first["targets"][0]["target_id"], build="multi", firmware="FW-A"
    ).model_dump(mode="json")
    body["targets"].append(
        {
            "target_id": second["target_id"],
            "profile_id": "lumen-beacon",
            "configuration": {
                "firmware": "FW-B",
                "board_revision": "B",
                "operating_mode": "simulation",
            },
        }
    )
    _, multi = runs.create(CreateRun.model_validate(body), AUTHOR)
    browser = RunBrowser(publication_engine, runs.sources)
    assert (
        browser.runs(
            "lumen-demo",
            EXECUTOR,
            25,
            None,
            RunFilters(build_id="multi", target_asset_id="LUMEN-07", firmware="FW-B"),
        )["items"]
        == []
    )
    matches = browser.runs(
        "lumen-demo",
        EXECUTOR,
        25,
        None,
        RunFilters(build_id="multi", target_asset_id="SYNTHETIC-SECOND", firmware="FW-B"),
    )["items"]
    assert [r["run_id"] for r in matches] == [multi["run_id"]]
    # A literal wildcard is data, never a LIKE expression or SQL fragment.
    assert browser.runs("lumen-demo", EXECUTOR, 25, None, RunFilters(build_id="%"))["items"] == []


def test_filter_http_validation_and_project_access(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from qe_platform.errors import DomainError
    from qe_platform.execution.http import runs_router
    from qe_platform.http_errors import domain_error
    from qe_platform.identity.tokens import VerifiedIdentity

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
    path = "/api/v1/projects/lumen-demo/runs"
    with TestClient(app) as client:
        assert (
            client.get(path, params={"status": "created", "build_id": "fictional-build-A"}).json()[
                "items"
            ][0]["run_id"]
            == run["run_id"]
        )
        for params in [
            {"status": "passed"},
            {"build_id": "bad\x00value"},
            {"build_id": ""},
            {"firmware": "x" * 201},
            {"target_asset_id": "x" * 81},
            {"plan_version_id": "not-a-uuid"},
        ]:
            assert client.get(path, params=params).status_code == 422
        actor = VerifiedIdentity(
            "outsider",
            EXECUTOR.issuer,
            "qe-browser",
            "human",
            frozenset({"other:viewer"}),
            frozenset({"openid"}),
        )
        assert client.get(path, params={"build_id": "fictional-build-A"}).status_code == 403


def test_imported_and_completed_status_filters_follow_latest_event(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from test_junit_imports import CI, XML, options

    from qe_platform.ingestion.service import ImportService

    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit)
    browser = RunBrowser(publication_engine, runs.sources)
    ImportService(publication_engine).ingest(UUID(run["run_id"]), uuid4(), options(run), XML, CI)
    assert (
        browser.runs("lumen-demo", EXECUTOR, 25, None, RunFilters(status="created"))["items"] == []
    )
    assert (
        len(
            browser.runs("lumen-demo", EXECUTOR, 25, None, RunFilters(status="in_progress"))[
                "items"
            ]
        )
        == 1
    )
    attempts = AttemptService(publication_engine)
    attempts.submit(UUID(run["run_id"]), uuid4(), attempt_input(run, revision=2), EXECUTOR)
    attempts.close(
        UUID(run["run_id"]), uuid4(), "completed", CloseRun(expected_revision=3), author_identity()
    )
    assert (
        browser.runs("lumen-demo", EXECUTOR, 25, None, RunFilters(status="in_progress"))["items"]
        == []
    )
    assert (
        len(browser.runs("lumen-demo", EXECUTOR, 25, None, RunFilters(status="completed"))["items"])
        == 1
    )
