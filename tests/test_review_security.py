"""Reproductions for the independent review of acb6cb7; synthetic data only."""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine
from test_attempts_postgres import setup
from test_junit_imports import CI, XML, options
from test_plan_publication_postgres import author_identity

from qe_platform.contexts.canonical import validate_values
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.execution.reports import ReportService
from qe_platform.gates.service import GateService
from qe_platform.ingestion.service import ImportService
from qe_platform.plans.service import Publisher


@pytest.mark.parametrize(
    "key",
    [
        "db_password",
        "api_token",
        "aws_secret_access_key",
        "github_pat",
        "SSH_PRIVATE_KEY",
        "nested-client-secret",
        "AuthorizationHeader",
    ],
)
def test_nested_credential_field_rejected(key: str) -> None:
    with pytest.raises(ValueError, match="credential"):
        validate_values({"hardware": [{"settings": {key: "synthetic-never-store"}}]})


@pytest.mark.postgres
def test_ci_ingests_reads_own_receipt_but_not_project_history(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit)
    run_id = UUID(run["run_id"])
    imports = ImportService(publication_engine)
    _, receipt = imports.ingest(run_id, uuid4(), options(run), XML, CI)
    assert imports.read(run_id, UUID(receipt["import_id"]), CI) == receipt
    readers: list[Callable[[], dict[str, Any]]] = [
        lambda: runs.read(run_id, CI),
        lambda: ReportService(publication_engine).summary(run_id, CI),
        lambda: AttemptService(publication_engine).history(run_id, CI, 0, 10),
        lambda: GateService(publication_engine).history(run_id, CI, 0, 10),
        lambda: Publisher(publication_engine, runs.sources).read_version(
            UUID(run["plan_version_id"]), CI
        ),
    ]
    for read in readers:
        with pytest.raises(DomainError) as denied:
            read()
        assert denied.value.status == 403
    _, other = imports.ingest(run_id, uuid4(), options(run, revision=2), XML, author_identity())
    with pytest.raises(DomainError) as denied:
        imports.read(run_id, UUID(other["import_id"]), CI)
    assert denied.value.status == 403
    own = imports.history(run_id, CI, 0, 100)
    assert [str(item["import_id"]) for item in own["items"]] == [receipt["import_id"]]


@pytest.mark.postgres
@pytest.mark.parametrize("field", ["subject", "issuer", "client_id"])
def test_ci_receipt_owner_checks_bind_subject_issuer_and_client(
    publication_engine: Engine, definition_repo: tuple[Path, str], field: str
) -> None:
    from dataclasses import replace

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    run_id = UUID(run["run_id"])
    imports = ImportService(publication_engine)
    _, receipt = imports.ingest(run_id, uuid4(), options(run), XML, CI)
    other = replace(
        CI,
        subject="synthetic-other-subject" if field == "subject" else CI.subject,
        issuer="synthetic-other-issuer" if field == "issuer" else CI.issuer,
        client_id="synthetic-other-client" if field == "client_id" else CI.client_id,
    )
    with pytest.raises(DomainError) as denied:
        imports.read(run_id, UUID(receipt["import_id"]), other)
    assert denied.value.status == 403
    assert imports.history(run_id, other, 0, 100)["items"] == []


def test_credential_guard_runs_at_both_snapshot_input_boundaries() -> None:
    from pydantic import JsonValue, ValidationError

    from qe_platform.contexts.contracts import EnvironmentInput, TargetInput

    values: dict[str, JsonValue] = {"hardware": [{"db_password": "synthetic-never-capture"}]}
    with pytest.raises(ValidationError, match="credential"):
        EnvironmentInput(profile_id="synthetic", values=values)
    with pytest.raises(ValidationError, match="credential"):
        TargetInput(target_id=uuid4(), profile_id="synthetic", configuration=values)
    # Deliberately document the heuristic's limitation: neutral keys are not value-scanned.
    validate_values({"notes": "synthetic-sensitive-value-under-neutral-key"})
