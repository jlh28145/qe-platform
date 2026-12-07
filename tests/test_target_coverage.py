from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_frozen_runs_postgres import run_input
from test_plan_publication_postgres import AUTHOR

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.contexts.contracts import RegisterTarget
from qe_platform.contexts.service import TargetService
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_contracts import SubmitAttempt
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.contracts import CreateRun
from qe_platform.execution.coverage import CoverageService

pytestmark = pytest.mark.postgres


def test_multi_target_coverage_does_not_hide_a_failure_behind_a_later_other_target_pass(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, first = setup(publication_engine, repository, commit)
    _, target = TargetService(publication_engine).register(
        "lumen-demo",
        RegisterTarget(
            asset_id="COVERAGE-SECOND",
            label="Original synthetic coverage target",
            target_type="simulated_device",
        ),
        AUTHOR,
    )
    body = run_input(first["plan_version_id"], first["targets"][0]["target_id"]).model_dump(
        mode="json"
    )
    body["targets"].append(
        {
            "target_id": target["target_id"],
            "profile_id": "lumen-beacon",
            "configuration": {
                "firmware": "coverage-fw-B",
                "board_revision": "B",
                "operating_mode": "simulation",
            },
        }
    )
    _, run = runs.create(CreateRun.model_validate(body), AUTHOR)
    service = CoverageService(publication_engine)
    attempts = AttemptService(publication_engine)
    a = attempt_input(run, outcome="failed", observation="Original target A failure")
    attempts.submit(UUID(run["run_id"]), uuid4(), a, EXECUTOR)
    b = a.model_dump(mode="json")
    b.update(
        expected_revision=1,
        run_target_id=run["targets"][1]["run_target_id"],
        outcome="passed",
        observation="Original target B pass",
    )
    attempts.submit(UUID(run["run_id"]), uuid4(), SubmitAttempt.model_validate(b), EXECUTOR)
    saved = service.read(UUID(run["run_id"]), EXECUTOR, 2)
    assert saved["target_count"] == 2 and saved["case_count"] == 2
    assert saved["totals"] == dict(
        selected=4,
        recorded=2,
        executed=2,
        passed=1,
        failed=1,
        blocked=0,
        skipped=0,
        not_run=2,
        attempts=2,
    )
    assert saved["run"]["cases"][0]["status"] == "passed"
    row = next(row for row in saved["rows"] if row["case_id"] == "TC-DEVICE-01")
    assert {cell["status"] for cell in row["cells"]} == {"passed", "failed"}
    checksum = saved["input_digest"]
    payload = dict(saved)
    payload.pop("input_digest")
    assert checksum == digest(context_bytes(payload))
    attempts.submit(UUID(run["run_id"]), uuid4(), attempt_input(run, revision=2), EXECUTOR)
    current = service.read(UUID(run["run_id"]), EXECUTOR)
    assert current["totals"]["failed"] == 0 and current["totals"]["attempts"] == 3
    assert sorted(cell["attempt_count"] for cell in current["rows"][0]["cells"]) == [1, 2]
    repository.rename(repository.with_name("offline-coverage-source"))
    assert service.read(UUID(run["run_id"]), EXECUTOR, 2) == saved


def test_software_scope_distinguishes_recorded_blocked_and_skipped_from_executed(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit, device=False)
    attempts = AttemptService(publication_engine)
    attempts.submit(
        UUID(run["run_id"]),
        uuid4(),
        attempt_input(run, outcome="blocked", observation="Synthetic software dependency"),
        EXECUTOR,
    )
    attempts.submit(
        UUID(run["run_id"]),
        uuid4(),
        attempt_input(run, revision=1, case=1, outcome="skipped"),
        EXECUTOR,
    )
    result = CoverageService(publication_engine).read(UUID(run["run_id"]), EXECUTOR)
    assert result["target_count"] == 0 and len(result["scopes"]) == 1
    assert result["scopes"][0]["run_target_id"] is None
    assert result["totals"]["selected"] == result["totals"]["recorded"] == 2
    assert result["totals"]["executed"] == 0
    assert result["totals"]["blocked"] == result["totals"]["skipped"] == 1


def test_coverage_import_boundary_and_concurrent_append_are_pinned(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_junit_imports import CI, XML, options

    from qe_platform.execution.service import RunService
    from qe_platform.identity.tokens import VerifiedIdentity
    from qe_platform.ingestion.service import ImportService

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    ImportService(publication_engine).ingest(UUID(run["run_id"]), uuid4(), options(run), XML, CI)
    service = CoverageService(publication_engine)
    with pytest.raises(DomainError) as error:
        service.read(UUID(run["run_id"]), EXECUTOR, 1)
    assert error.value.code == "INVALID_REPORT_REVISION"
    baseline = service.read(UUID(run["run_id"]), EXECUTOR, 2)
    original = RunService.read

    def racing(
        self: RunService, run_id: UUID, identity: VerifiedIdentity, at_revision: int | None = None
    ) -> dict[str, Any]:
        view = original(self, run_id, identity, at_revision)
        AttemptService(publication_engine).submit(
            run_id,
            uuid4(),
            attempt_input(
                run, revision=2, outcome="failed", observation="Synthetic concurrent append"
            ),
            EXECUTOR,
        )
        return view

    monkeypatch.setattr(RunService, "read", racing)
    assert service.read(UUID(run["run_id"]), EXECUTOR) == baseline


def test_coverage_http_requires_project_access_and_valid_revision(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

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
    with TestClient(app) as client:
        path = f"/api/v1/runs/{run['run_id']}/coverage"
        result = client.get(path)
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
        assert result.json()["totals"]["not_run"] == 2
        assert client.get(path + "?revision=-1").status_code == 422
        assert client.get(path + "?revision=1").status_code == 422
        actor = VerifiedIdentity(
            "outsider",
            EXECUTOR.issuer,
            "qe-browser",
            "human",
            frozenset({"other:viewer"}),
            frozenset({"openid"}),
        )
        assert client.get(path).status_code == 403
