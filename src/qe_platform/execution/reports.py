"""Deterministic, revision-pinned summaries; no release-gate decisions."""

import html
import json
import re
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.execution.attempt_contracts import AttemptView
from qe_platform.execution.attempt_models import ExecutionAttempt, RunEvent
from qe_platform.execution.contracts import RunView
from qe_platform.execution.projection import attempt_view
from qe_platform.execution.service import RunService
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.ingestion.models import ImportReceipt
from qe_platform.plans.contracts import PublicationSettings


class OutcomeTotals(BaseModel):
    selected: int
    recorded: int
    executed: int
    passed: int
    failed: int
    blocked: int
    skipped: int
    not_run: int
    attempts: int


class ImportTotals(BaseModel):
    receipts: int
    matched_entries: int
    unresolved_entries: int


class RunReport(BaseModel):
    algorithm: Literal["qe-run-summary-v1"]
    input_digest: str
    run: RunView
    totals: OutcomeTotals
    imports: ImportTotals
    latest_attempts: list[AttemptView]


class ReportService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def summary(
        self, run_id: UUID, identity: VerifiedIdentity, revision: int | None = None
    ) -> dict[str, Any]:
        # Authorization and the watermark are established before reading any report history.
        run = RunService(self.engine, PublicationSettings()).read(run_id, identity, revision)
        watermark = run["revision"]
        ids = [
            UUID(case["latest_attempt_id"]) for case in run["cases"] if case["latest_attempt_id"]
        ]
        with Session(self.engine) as session:
            rows = session.execute(
                select(ExecutionAttempt, RunEvent)
                .join(RunEvent, RunEvent.id == ExecutionAttempt.id)
                .where(
                    ExecutionAttempt.run_id == run_id,
                    ExecutionAttempt.id.in_(ids),
                    ExecutionAttempt.revision <= watermark,
                )
                .order_by(ExecutionAttempt.run_case_id)
            ).all()
            latest = [attempt_view(attempt, event) for attempt, event in rows]
            imported = session.execute(
                select(
                    func.count(ImportReceipt.id),
                    func.coalesce(
                        func.sum(ImportReceipt.receipt_payload["matched_count"].as_integer()), 0
                    ),
                    func.coalesce(
                        func.sum(ImportReceipt.receipt_payload["unresolved_count"].as_integer()), 0
                    ),
                ).where(ImportReceipt.run_id == run_id, ImportReceipt.revision <= watermark)
            ).one()
        counts = {
            status: sum(case["status"] == status for case in run["cases"])
            for status in ["passed", "failed", "blocked", "skipped", "not_run"]
        }
        totals = OutcomeTotals(
            selected=len(run["cases"]),
            recorded=len(ids),
            executed=counts["passed"] + counts["failed"],
            attempts=sum(c["attempt_count"] for c in run["cases"]),
            **counts,
        )
        # Stable case order, independent of database row/UUID ordering.
        order = {case["run_case_id"]: index for index, case in enumerate(run["cases"])}
        latest.sort(key=lambda attempt: order[attempt["run_case_id"]])
        payload = {
            "algorithm": "qe-run-summary-v1",
            "run": run,
            "totals": totals.model_dump(),
            "imports": {
                "receipts": imported[0],
                "matched_entries": imported[1],
                "unresolved_entries": imported[2],
            },
            "latest_attempts": latest,
        }
        payload["input_digest"] = ""
        normalized = RunReport.model_validate(payload).model_dump(mode="json")
        normalized.pop("input_digest")
        normalized["input_digest"] = digest(context_bytes(normalized))
        return normalized


def validated_report(report: dict[str, Any]) -> dict[str, Any]:
    normalized = RunReport.model_validate(report).model_dump(mode="json")
    recorded = normalized.pop("input_digest")
    if recorded != digest(context_bytes(normalized)):
        raise ValueError("Report digest does not match its contents")
    normalized["input_digest"] = recorded
    return normalized


def report_json(report: dict[str, Any]) -> str:
    return (
        json.dumps(
            validated_report(report), sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False
        )
        + "\n"
    )


def markdown_text(value: object) -> str:
    text = html.escape(str(value), quote=False).replace("\r", " ").replace("\n", " ")
    return re.sub(r"([\\`*_{}\[\]()#+.!|>~\-])", r"\\\1", text)


def code_block(value: object) -> str:
    content = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    fence = "`" * max(3, max((len(run) for run in re.findall(r"`+", content)), default=0) + 1)
    return f"{fence}json\n{content}\n{fence}"


def report_markdown(report: dict[str, Any]) -> str:
    data = validated_report(report)
    run, totals = data["run"], data["totals"]
    lines = [
        "# QE Platform run report",
        "",
        f"Run: {run['run_id']}",
        f"Project: {markdown_text(run['project_id'])}",
        f"Plan: {markdown_text(run['published_label'])} ({run['plan_version_id']})",
        f"Plan digest: {run['plan_digest']}",
        f"State: {run['status']} at revision {run['revision']}",
        f"Report digest: {data['input_digest']}",
        "",
        "## Outcomes",
        "",
        "| Selected | Recorded | Executed | Passed | Failed | Blocked "
        "| Skipped | Not run | Attempts |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        "| "
        + " | ".join(
            str(totals[name])
            for name in [
                "selected",
                "recorded",
                "executed",
                "passed",
                "failed",
                "blocked",
                "skipped",
                "not_run",
                "attempts",
            ]
        )
        + " |",
        "",
        "Recorded includes blocked/skipped. Executed counts passed/failed only.",
        "This report is not a release-gate decision.",
        "",
        "## Frozen context",
        "",
        code_block({"environment": run["environment"], "targets": run["targets"]}),
        "",
        "## Selected cases",
        "",
        "| Case | Title | Priority | Outcome | Attempts | Latest attempt |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for case in run["cases"]:
        lines.append(
            "| "
            + " | ".join(
                markdown_text(value)
                for value in [
                    case["case_id"],
                    case["definition"]["title"],
                    case["definition"]["priority"],
                    case["status"],
                    case["attempt_count"],
                    case["latest_attempt_id"] or "none",
                ]
            )
            + " |"
        )
    lines += [
        "",
        "## Latest observations and evidence",
        "",
        code_block(data["latest_attempts"]),
        "",
        "## Automated import totals",
        "",
        code_block(data["imports"]),
        "",
        "Unresolved imports are not passed cases. Full attempt/import history remains in the API.",
        "No cross-target coverage or evidence checksum/availability guarantee is implied.",
        "",
    ]
    return "\n".join(lines)
