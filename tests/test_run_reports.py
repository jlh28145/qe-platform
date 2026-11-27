import copy
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine
from test_attempts_postgres import EXECUTOR, attempt_input, setup
from test_junit_imports import CI, XML, options

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.reports import (
    ReportService,
    report_json,
    report_markdown,
    validated_report,
)
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.ingestion.service import ImportService

pytestmark = pytest.mark.postgres


def assert_digest(report: dict[str, Any]) -> None:
    data = copy.deepcopy(report)
    checksum = data.pop("input_digest")
    assert checksum == digest(context_bytes(data))


def test_revision_pinned_summary_distinguishes_recorded_and_executed(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    reports = ReportService(publication_engine)
    initial = reports.summary(UUID(run["run_id"]), EXECUTOR)
    assert initial["totals"] == dict(
        selected=2,
        recorded=0,
        executed=0,
        passed=0,
        failed=0,
        blocked=0,
        skipped=0,
        not_run=2,
        attempts=0,
    )
    assert_digest(initial)
    attempts = AttemptService(publication_engine)
    attempts.submit(
        UUID(run["run_id"]),
        uuid4(),
        attempt_input(run, outcome="blocked", observation="Synthetic service unavailable"),
        EXECUTOR,
    )
    first = reports.summary(UUID(run["run_id"]), EXECUTOR)
    assert first["totals"]["recorded"] == 1 and first["totals"]["executed"] == 0
    assert first["latest_attempts"][0]["observation"] == "Synthetic service unavailable"
    attempts.submit(UUID(run["run_id"]), uuid4(), attempt_input(run, 1, outcome="passed"), EXECUTOR)
    attempts.submit(
        UUID(run["run_id"]), uuid4(), attempt_input(run, 2, case=1, outcome="skipped"), EXECUTOR
    )
    current = reports.summary(UUID(run["run_id"]), EXECUTOR)
    assert current["totals"] == dict(
        selected=2,
        recorded=2,
        executed=1,
        passed=1,
        failed=0,
        blocked=0,
        skipped=1,
        not_run=0,
        attempts=3,
    )
    assert current["run"]["revision"] == 3
    assert reports.summary(UUID(run["run_id"]), EXECUTOR, 0) == initial
    assert reports.summary(UUID(run["run_id"]), EXECUTOR, 1) == first
    assert_digest(current)
    repository.rename(repository.with_name("offline-for-report"))
    assert reports.summary(UUID(run["run_id"]), EXECUTOR, 1) == first
    assert report_json(first) == report_json(reports.summary(UUID(run["run_id"]), EXECUTOR, 1))


def test_import_boundary_and_unresolved_totals_are_explicit(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    imports = ImportService(publication_engine)
    imports.ingest(UUID(run["run_id"]), uuid4(), options(run), XML, CI)
    report = ReportService(publication_engine).summary(UUID(run["run_id"]), EXECUTOR, 2)
    assert report["imports"] == dict(receipts=1, matched_entries=1, unresolved_entries=2)
    assert report["totals"]["passed"] == 1 and report["totals"]["not_run"] == 1
    assert report["latest_attempts"][0]["source_id"] == "junit"
    with pytest.raises(DomainError) as error:
        ReportService(publication_engine).summary(UUID(run["run_id"]), EXECUTOR, 1)
    assert error.value.code == "INVALID_REPORT_REVISION"
    with pytest.raises(DomainError):
        ReportService(publication_engine).summary(UUID(run["run_id"]), EXECUTOR, 3)
    assert_digest(report)


def test_report_escapes_markdown_and_refuses_tampered_exports(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    AttemptService(publication_engine).submit(
        UUID(run["run_id"]),
        uuid4(),
        attempt_input(
            run,
            outcome="failed",
            observation="Synthetic ```\n<script>alert(1)</script> ![image](https://example.invalid/a)",
        ),
        EXECUTOR,
    )
    report = ReportService(publication_engine).summary(UUID(run["run_id"]), EXECUTOR)
    rendered = report_markdown(report)
    assert "````json" in rendered and "This report is not a release-gate decision." in rendered
    altered = copy.deepcopy(report)
    altered["totals"]["passed"] = 999
    with pytest.raises(ValueError, match="digest"):
        validated_report(altered)
    outsider = VerifiedIdentity(
        "outside",
        EXECUTOR.issuer,
        "qe-browser",
        "human",
        frozenset({"other:viewer"}),
        frozenset({"openid"}),
    )
    with pytest.raises(DomainError) as error:
        ReportService(publication_engine).summary(UUID(run["run_id"]), outsider)
    assert error.value.status == 403


def test_report_watermark_excludes_a_later_concurrent_append(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from qe_platform.execution.service import RunService

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    original = RunService.read

    def interleave(self: RunService, *args: Any, **kwargs: Any) -> dict[str, Any]:
        baseline = original(self, *args, **kwargs)
        AttemptService(publication_engine).submit(
            UUID(run["run_id"]), uuid4(), attempt_input(run), EXECUTOR
        )
        return baseline

    with monkeypatch.context() as patch:
        patch.setattr(RunService, "read", interleave)
        report = ReportService(publication_engine).summary(UUID(run["run_id"]), EXECUTOR)
    assert report["run"]["revision"] == 0 and report["latest_attempts"] == []
    assert report["totals"]["not_run"] == 2
    assert_digest(report)
