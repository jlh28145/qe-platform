import hashlib
import json
from typing import Any, cast
from uuid import UUID, uuid4, uuid5

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from qe_platform.catalog.models import Case
from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.contexts.service import require
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_contracts import SubmitAttempt
from qe_platform.execution.attempt_models import RunEvent
from qe_platform.execution.attempt_service import execution_run
from qe_platform.execution.models import RunCase, RunTarget
from qe_platform.execution.projection import event_state
from qe_platform.execution.writes import persist_attempt
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.ingestion.contracts import ImportOptions, ImportReceiptView
from qe_platform.ingestion.junit import JUnitError, inspect_junit
from qe_platform.ingestion.models import ImportReceipt
from qe_platform.plans.models import PlanItem


def receipt_view(receipt: ImportReceipt) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(receipt.canonical_content))


class ImportService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def authorize(self, run_id: UUID, identity: VerifiedIdentity) -> None:
        with Session(self.engine) as session:
            _, project = execution_run(session, run_id, identity, False, read=False)
            principal = identity.for_project(project)
            assert principal is not None
            require(principal, "ingest", project)

    def ingest(
        self,
        run_id: UUID,
        key: UUID,
        options: ImportOptions,
        data: bytes,
        identity: VerifiedIdentity,
    ) -> tuple[bool, dict[str, Any]]:
        # No XML parsing or diagnostic output occurs before verified project authorization.
        with Session(self.engine) as session, session.begin():
            session.execute(text("SET LOCAL lock_timeout = '10s'"))
            session.execute(text("SET LOCAL statement_timeout = '15s'"))
            run, project = execution_run(session, run_id, identity, True, read=False)
            principal = identity.for_project(project)
            assert principal is not None
            require(principal, "ingest", project)
            if not 1 <= len(data) <= 1_000_000:
                raise DomainError(413, "JUNIT_SIZE_LIMIT", "Report must contain 1 to 1000000 bytes")
            report_digest = "sha256:" + hashlib.sha256(data).hexdigest()
            input_payload = {
                "algorithm": "qe-junit-delivery-v1",
                "run_id": str(run_id),
                "source_id": "junit-import",
                "options": options.model_dump(mode="json"),
                "report_digest": report_digest,
                "actor": {
                    "subject": identity.subject,
                    "issuer": identity.issuer,
                    "client_id": identity.client_id,
                    "kind": identity.kind,
                },
            }
            input_digest = digest(context_bytes(input_payload))
            event = session.scalar(
                select(RunEvent).where(
                    RunEvent.run_id == run_id,
                    RunEvent.source_id == "junit-import",
                    RunEvent.submission_id == key,
                )
            )
            if event is not None:
                saved = session.get(ImportReceipt, event.id)
                assert saved is not None
                if saved.input_digest != input_digest:
                    raise DomainError(
                        409, "IDEMPOTENCY_CONFLICT", "Import key has different input or actor"
                    )
                return False, receipt_view(saved)
            initial, status, _ = event_state(session, run_id)
            if status in {"completed", "cancelled"}:
                raise DomainError(409, "RUN_CLOSED", "Run is closed to new imports")
            if initial != options.expected_revision:
                raise DomainError(
                    409,
                    "STALE_RUN",
                    "Refresh the run before importing",
                    {"current_revision": initial},
                )
            if run.target_count and options.run_target_id is None:
                raise DomainError(
                    422, "TARGET_REQUIRED", "Select the frozen target tested by this report"
                )
            if (
                options.run_target_id is not None
                and session.scalar(
                    select(RunTarget.id).where(
                        RunTarget.run_id == run_id,
                        RunTarget.id == options.run_target_id,
                    )
                )
                is None
            ):
                raise DomainError(422, "INVALID_RUN_TARGET", "Target does not belong to the run")
            rows = session.execute(
                select(RunCase, PlanItem)
                .join(
                    PlanItem,
                    (PlanItem.plan_version_id == RunCase.plan_version_id)
                    & (PlanItem.case_id == RunCase.case_id),
                )
                .where(RunCase.run_id == run_id)
                .order_by(RunCase.case_id)
            ).all()
            cases = [Case.model_validate(item.case_content) for _, item in rows]
            selected = {case.case_id: case.id for case, _ in rows}
            try:
                inspection = inspect_junit(data, cases, options.framework)
            except JUnitError as exc:
                raise DomainError(422, exc.code, str(exc)) from exc
            if inspection.matched_count > 500:
                raise DomainError(
                    422, "JUNIT_BATCH_LIMIT", "At most 500 matched attempts per import"
                )
            if initial + inspection.matched_count + 1 > 2147483647:
                raise DomainError(409, "REVISION_LIMIT", "Run revision capacity exceeded")
            import_id, revision = uuid4(), initial
            entries = []
            for entry in inspection.entries:
                mapped = entry.model_dump(mode="json")
                mapped.update(attempt_id=None, attempt_revision=None)
                if entry.case_id is not None:
                    request = SubmitAttempt(
                        run_case_id=selected[entry.case_id],
                        run_target_id=options.run_target_id,
                        expected_revision=revision,
                        outcome=entry.outcome,
                        observation=entry.message.strip()
                        or ("JUnit reported failure" if entry.outcome == "failed" else ""),
                    )
                    request_data = request.model_dump(mode="json", exclude={"evidence_references"})
                    request_data.update(
                        import_id=str(import_id),
                        source_index=entry.source_index,
                        report_digest=report_digest,
                    )
                    payload = {
                        "algorithm": "qe-execution-input-v3",
                        "run_id": str(run_id),
                        "kind": "attempt",
                        "source_id": "junit",
                        "actor": {"subject": identity.subject, "issuer": identity.issuer},
                        "request": request_data,
                    }
                    content = context_bytes(payload)
                    event = RunEvent(
                        run_id=run_id,
                        revision=revision + 1,
                        kind="attempt",
                        source_id="junit",
                        submission_id=uuid5(import_id, str(entry.source_index)),
                        actor_subject=identity.subject,
                        actor_issuer=identity.issuer,
                        canonical_content=content,
                        request_payload=json.loads(content),
                        payload_digest=digest(content),
                    )
                    session.add(event)
                    session.flush()
                    attempt = persist_attempt(session, event, request)
                    revision += 1
                    mapped.update(attempt_id=attempt["attempt_id"], attempt_revision=revision)
                entries.append(mapped)
            payload = {
                "algorithm": "qe-junit-import-v1",
                "run_id": str(run_id),
                "kind": "imported",
                "source_id": "junit-import",
                "actor": {"subject": identity.subject, "issuer": identity.issuer},
                "request": {
                    "expected_revision": revision,
                    "reason": "",
                    "input_digest": input_digest,
                    "options": options.model_dump(mode="json"),
                    "report_digest": report_digest,
                    "client_id": identity.client_id,
                    "actor_kind": identity.kind,
                },
            }
            content = context_bytes(payload)
            root = RunEvent(
                id=import_id,
                run_id=run_id,
                revision=revision + 1,
                kind="imported",
                source_id="junit-import",
                submission_id=key,
                actor_subject=identity.subject,
                actor_issuer=identity.issuer,
                canonical_content=content,
                request_payload=json.loads(content),
                payload_digest=digest(content),
            )
            session.add(root)
            session.flush()
            receipt = ImportReceiptView.model_validate(
                {
                    "algorithm": "qe-junit-receipt-v1",
                    "import_id": str(import_id),
                    "run_id": str(run_id),
                    "submission_id": str(key),
                    "revision": root.revision,
                    "initial_revision": initial,
                    "recorded_at": root.recorded_at.isoformat(),
                    "source_id": "junit-import",
                    "actor_kind": identity.kind,
                    "client_id": identity.client_id,
                    "actor": {"subject": identity.subject, "issuer": identity.issuer},
                    "framework": options.framework,
                    "artifact_id": options.artifact_id,
                    "run_target_id": options.run_target_id,
                    "report_digest": report_digest,
                    "mapping_digest": inspection.mapping_digest,
                    "entry_count": inspection.entry_count,
                    "matched_count": inspection.matched_count,
                    "unresolved_count": inspection.unresolved_count,
                    "entries": entries,
                }
            ).model_dump(mode="json")
            receipt_content = context_bytes(receipt)
            session.add(
                ImportReceipt(
                    id=import_id,
                    run_id=run_id,
                    revision=root.revision,
                    report_bytes=data,
                    report_digest=report_digest,
                    input_digest=input_digest,
                    receipt_payload=json.loads(receipt_content),
                    canonical_content=receipt_content,
                    receipt_digest=digest(receipt_content),
                )
            )
        return True, receipt

    def read(self, run_id: UUID, import_id: UUID, identity: VerifiedIdentity) -> dict[str, Any]:
        with Session(self.engine) as session:
            _, project = execution_run(session, run_id, identity, False, read=False)
            principal = identity.for_project(project)
            require(principal, "ingest" if identity.kind == "ci" else "read", project)
            row = session.get(ImportReceipt, import_id)
            if row is None or row.run_id != run_id:
                raise DomainError(404, "IMPORT_NOT_FOUND", "Import receipt does not exist in run")
            if identity.kind == "ci" and not (
                row.receipt_payload["actor"]["subject"] == identity.subject
                and row.receipt_payload["actor"]["issuer"] == identity.issuer
                and row.receipt_payload["client_id"] == identity.client_id
                and row.receipt_payload["actor_kind"] == "ci"
            ):
                raise DomainError(
                    403, "PERMISSION_DENIED", "CI may read only its own import receipts"
                )
            return receipt_view(row)

    def history(
        self, run_id: UUID, identity: VerifiedIdentity, after: int, limit: int
    ) -> dict[str, Any]:
        if after < 0 or not 1 <= limit <= 100:
            raise DomainError(422, "INVALID_PAGE", "Invalid import pagination")
        with Session(self.engine) as session:
            _, project = execution_run(session, run_id, identity, False, read=False)
            require(
                identity.for_project(project),
                "ingest" if identity.kind == "ci" else "read",
                project,
            )
            # Summaries never transfer raw report bytes or complete entry lists.
            query = (
                select(
                    ImportReceipt.id.label("import_id"),
                    ImportReceipt.revision,
                    ImportReceipt.report_digest,
                    *[
                        ImportReceipt.receipt_payload[name].astext.label(name)
                        for name in [
                            "recorded_at",
                            "framework",
                            "artifact_id",
                            "matched_count",
                            "unresolved_count",
                        ]
                    ],
                )
                .where(ImportReceipt.run_id == run_id, ImportReceipt.revision > after)
                .order_by(ImportReceipt.revision)
                .limit(limit + 1)
            )
            if identity.kind == "ci":
                query = query.where(
                    ImportReceipt.receipt_payload["actor"]["subject"].astext == identity.subject,
                    ImportReceipt.receipt_payload["actor"]["issuer"].astext == identity.issuer,
                    ImportReceipt.receipt_payload["client_id"].astext == identity.client_id,
                    ImportReceipt.receipt_payload["actor_kind"].astext == "ci",
                )
            rows = list(session.execute(query).mappings())
            return {
                "items": [dict(row) for row in rows[:limit]],
                "next_after_revision": rows[limit - 1]["revision"] if len(rows) > limit else None,
            }
