from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session
from test_attempts_postgres import EXECUTOR, attempt_input, setup, totals
from test_plan_publication_postgres import author_identity

from qe_platform.errors import DomainError
from qe_platform.execution.attempt_contracts import CloseRun
from qe_platform.execution.attempt_service import AttemptService
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.ingestion.contracts import ImportOptions
from qe_platform.ingestion.models import ImportReceipt
from qe_platform.ingestion.service import ImportService

pytestmark = pytest.mark.postgres
CI = VerifiedIdentity(
    "synthetic-ci",
    EXECUTOR.issuer,
    "qe-ci",
    "ci",
    frozenset({"lumen-demo:ci_ingest"}),
    frozenset({"attempts:ingest"}),
)
XML = Path("examples/junit-preview/lumen.xml").read_bytes()


def options(run: dict[str, Any], revision: int = 0, **changes: Any) -> ImportOptions:
    return ImportOptions.model_validate(
        {
            "framework": "pytest",
            "artifact_id": "SYNTHETIC-CI-REPORT-1",
            "run_target_id": run["targets"][0]["run_target_id"] if run["targets"] else None,
            "expected_revision": revision,
            **changes,
        }
    )


def test_atomic_mapped_attempts_unresolved_receipt_and_closed_replay(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    runs, run = setup(publication_engine, repository, commit)
    service = ImportService(publication_engine)
    key, request = uuid4(), options(run)
    created, receipt = service.ingest(UUID(run["run_id"]), key, request, XML, CI)
    assert created and receipt["matched_count"] == 1 and receipt["unresolved_count"] == 2
    assert receipt["revision"] == 2 and receipt["initial_revision"] == 0
    assert receipt["entries"][0]["attempt_revision"] == 1
    assert receipt["entries"][1]["attempt_id"] is None
    assert service.ingest(UUID(run["run_id"]), key, request, XML, CI) == (False, receipt)
    assert service.read(UUID(run["run_id"]), UUID(receipt["import_id"]), EXECUTOR) == receipt
    history = AttemptService(publication_engine).history(UUID(run["run_id"]), EXECUTOR, 0, 10)
    assert history["items"][0]["source_id"] == "junit"
    assert history["items"][0]["import_receipt_id"] == receipt["import_id"]
    state = runs.read(UUID(run["run_id"]), EXECUTOR)
    assert state["status"] == "in_progress" and state["revision"] == 2
    assert state["cases"][0]["status"] == "not_run" and state["cases"][1]["status"] == "passed"
    assert totals(publication_engine) == (2, 1)
    # Manual and automated attempts share history/projection without source spoofing.
    AttemptService(publication_engine).submit(
        UUID(run["run_id"]), uuid4(), attempt_input(run, 2), EXECUTOR
    )
    AttemptService(publication_engine).close(
        UUID(run["run_id"]), uuid4(), "completed", CloseRun(expected_revision=3), author_identity()
    )
    assert service.ingest(UUID(run["run_id"]), key, request, XML, CI) == (False, receipt)
    with pytest.raises(DomainError) as error:
        service.ingest(UUID(run["run_id"]), uuid4(), options(run, 4), XML, CI)
    assert error.value.code == "RUN_CLOSED"
    assert service.history(UUID(run["run_id"]), EXECUTOR, 0, 1)["items"][0]["import_id"] == UUID(
        receipt["import_id"]
    )


@pytest.mark.parametrize("change", ["bytes", "metadata", "actor", "client"])
def test_import_keys_bind_original_report_and_caller(
    publication_engine: Engine, definition_repo: tuple[Path, str], change: str
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = ImportService(publication_engine)
    key, request = uuid4(), options(run)
    service.ingest(UUID(run["run_id"]), key, request, XML, CI)
    actor = CI
    if change == "actor":
        actor = VerifiedIdentity(
            "other-ci", CI.issuer, CI.client_id, CI.kind, CI.project_roles, CI.scopes
        )
    if change == "client":
        actor = VerifiedIdentity(
            CI.subject, CI.issuer, "other-verified-ci", CI.kind, CI.project_roles, CI.scopes
        )
    with pytest.raises(DomainError) as error:
        service.ingest(
            UUID(run["run_id"]),
            key,
            options(run, artifact_id="CHANGED") if change == "metadata" else request,
            XML + b"\n" if change == "bytes" else XML,
            actor,
        )
    assert error.value.code == "IDEMPOTENCY_CONFLICT"
    assert totals(publication_engine) == (2, 1)


def test_permissions_precede_xml_and_invalid_input_leaves_no_history(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = ImportService(publication_engine)
    with pytest.raises(DomainError) as error:
        service.ingest(UUID(run["run_id"]), uuid4(), options(run), b"malformed", EXECUTOR)
    assert error.value.status == 403
    for data, request, code in [
        (b"malformed", options(run), "JUNIT_INVALID_XML"),
        (b"x" * 1_000_001, options(run), "JUNIT_SIZE_LIMIT"),
        (XML, options(run, 1), "STALE_RUN"),
        (XML, options(run, run_target_id=None), "TARGET_REQUIRED"),
        (XML, options(run, run_target_id=uuid4()), "INVALID_RUN_TARGET"),
    ]:
        with pytest.raises(DomainError) as error:
            service.ingest(UUID(run["run_id"]), uuid4(), request, data, CI)
        assert error.value.code == code
    assert totals(publication_engine) == (0, 0)


def test_unmatched_only_and_empty_reports_have_receipts_not_fake_attempts(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit, device=False)
    service = ImportService(publication_engine)
    _, first = service.ingest(
        UUID(run["run_id"]),
        uuid4(),
        options(run),
        b'<testsuite><testcase name="unmapped"/></testsuite>',
        CI,
    )
    assert first["matched_count"] == 0 and first["unresolved_count"] == 1
    _, second = service.ingest(UUID(run["run_id"]), uuid4(), options(run, 1), b"<testsuite/>", CI)
    assert second["entry_count"] == 0 and totals(publication_engine) == (2, 0)
    page = service.history(UUID(run["run_id"]), EXECUTOR, 0, 1)
    assert (
        page["items"][0]["import_id"] == UUID(first["import_id"])
        and page["next_after_revision"] == 1
    )
    assert service.history(UUID(run["run_id"]), EXECUTOR, 1, 1)["items"][0]["import_id"] == UUID(
        second["import_id"]
    )


def test_concurrent_retry_creates_one_atomic_import(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service, barrier, key = ImportService(publication_engine), Barrier(3), uuid4()

    def submit(_: int) -> tuple[bool, dict[str, Any]]:
        barrier.wait(timeout=10)
        return service.ingest(UUID(run["run_id"]), key, options(run), XML, CI)

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(submit, range(3)))
    assert sum(created for created, _ in results) == 1
    assert results[0][1] == results[1][1] == results[2][1]
    assert totals(publication_engine) == (2, 1)


def test_receipts_immutable_and_downgrade_preserves_import_history(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from alembic.config import Config

    from alembic import command

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    service = ImportService(publication_engine)
    service.ingest(UUID(run["run_id"]), uuid4(), options(run), XML, CI)
    for sql in [
        "UPDATE import_receipts SET revision=revision",
        "DELETE FROM import_receipts",
        "TRUNCATE import_receipts",
    ]:
        with pytest.raises(IntegrityError, match="immutable"):
            with publication_engine.begin() as connection:
                connection.execute(text(sql))
    with pytest.raises(DBAPIError, match="import history prevents downgrade"):
        with publication_engine.begin() as connection:
            config = Config("alembic.ini")
            config.attributes["connection"] = connection
            command.downgrade(config, "0005")
    with Session(publication_engine) as session:
        assert session.scalar(select(func.count()).select_from(ImportReceipt)) == 1


def test_ingest_mapping_does_not_depend_on_current_git(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    repository.rename(repository.with_name("source-offline"))
    _, receipt = ImportService(publication_engine).ingest(
        UUID(run["run_id"]), uuid4(), options(run), XML, CI
    )
    assert receipt["entries"][0]["case_id"] == "TC-SOFT-01"


def test_raw_automated_attempt_requires_an_import_receipt(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from test_attempts_postgres import raw_attempt, raw_event

    from qe_platform.contexts.canonical import context_bytes, digest

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    request = attempt_input(run)
    event = raw_event(run, request)
    event.source_id = "junit"
    event.request_payload.update(algorithm="qe-execution-input-v3", source_id="junit")
    event.request_payload["request"].update(
        import_id=str(uuid4()), source_index=1, report_digest="sha256:" + "0" * 64
    )
    event.canonical_content = context_bytes(event.request_payload)
    event.payload_digest = digest(event.canonical_content)
    with pytest.raises(IntegrityError, match="lacks import event"):
        with Session(publication_engine) as session, session.begin():
            session.add(event)
            session.flush()
            session.add(raw_attempt(event, request))
    assert totals(publication_engine) == (0, 0)


def test_failure_after_one_append_rolls_back_entire_import(
    publication_engine: Engine, definition_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import yaml
    from conftest import git

    from qe_platform.execution.writes import persist_attempt as original

    repository, _ = definition_repo
    path = repository / "examples/TC-DEVICE-01.yaml"
    case = yaml.safe_load(path.read_text())
    case["test_type"] = "automated"
    case["automation"] = {"framework": "pytest", "test_id": "lumen-idle"}
    path.write_text(yaml.safe_dump(case))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Original second automated fixture")
    _, run = setup(publication_engine, repository, git(repository, "rev-parse", "HEAD"))
    data = (
        b"<testsuite>"
        + b"".join(
            (
                f'<testcase><properties><property name="qe.test_id" value="{identity}"/>'
                "</properties></testcase>"
            ).encode()
            for identity in ["lumen-save-draft", "lumen-idle"]
        )
        + b"</testsuite>"
    )
    count = 0

    def fail_second(*args: Any, **kwargs: Any) -> dict[str, Any]:
        nonlocal count
        count += 1
        if count == 2:
            raise RuntimeError("Synthetic downstream write failure")
        return original(*args, **kwargs)

    monkeypatch.setattr("qe_platform.ingestion.service.persist_attempt", fail_second)
    with pytest.raises(RuntimeError, match="Synthetic downstream"):
        ImportService(publication_engine).ingest(
            UUID(run["run_id"]), uuid4(), options(run), data, CI
        )
    assert count == 2 and totals(publication_engine) == (0, 0)
    with Session(publication_engine) as session:
        assert session.scalar(select(func.count()).select_from(ImportReceipt)) == 0


def test_concurrent_distinct_import_does_not_overwrite_revision(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    barrier = Barrier(2)

    def submit(_: int) -> str:
        barrier.wait(timeout=10)
        try:
            ImportService(publication_engine).ingest(
                UUID(run["run_id"]), uuid4(), options(run), XML, CI
            )
            return "created"
        except DomainError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == ["STALE_RUN", "created"]
    assert totals(publication_engine) == (2, 1)


def test_author_import_is_attributed_as_human_not_machine(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)
    _, receipt = ImportService(publication_engine).ingest(
        UUID(run["run_id"]), uuid4(), options(run), XML, author_identity()
    )
    assert receipt["actor_kind"] == "human" and receipt["client_id"] == "qe-browser"


@pytest.mark.parametrize("tamper", ["actor", "report"])
def test_receipt_digest_checks_and_actor_binding_reject_tampering(
    publication_engine: Engine, definition_repo: tuple[Path, str], tamper: str
) -> None:
    from sqlalchemy import event

    from qe_platform.contexts.canonical import context_bytes, digest

    repository, commit = definition_repo
    _, run = setup(publication_engine, repository, commit)

    def change(_: Any, __: Any, receipt: ImportReceipt) -> None:
        if tamper == "report":
            receipt.report_bytes += b"\n"
        else:
            receipt.receipt_payload["actor"]["subject"] = "spoofed"
            receipt.canonical_content = context_bytes(receipt.receipt_payload)
            receipt.receipt_digest = digest(receipt.canonical_content)

    event.listen(ImportReceipt, "before_insert", change)
    try:
        with pytest.raises(IntegrityError):
            ImportService(publication_engine).ingest(
                UUID(run["run_id"]), uuid4(), options(run), XML, CI
            )
    finally:
        event.remove(ImportReceipt, "before_insert", change)
    assert totals(publication_engine) == (0, 0)
