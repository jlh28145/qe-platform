"""Revision-pinned latest outcomes for each selected case and frozen target."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.execution.attempt_models import ExecutionAttempt
from qe_platform.execution.contracts import RunView
from qe_platform.execution.reports import OutcomeTotals
from qe_platform.execution.service import RunService
from qe_platform.identity.tokens import VerifiedIdentity
from qe_platform.plans.contracts import PublicationSettings


class CoverageScope(BaseModel):
    run_target_id: UUID | None
    target_id: UUID | None
    label: str
    asset_id: str | None


class CoverageCell(BaseModel):
    run_target_id: UUID | None
    status: Literal["not_run", "passed", "failed", "blocked", "skipped"]
    latest_attempt_id: UUID | None
    latest_revision: int | None
    attempt_count: int


class CoverageRow(BaseModel):
    case_id: str
    run_case_id: UUID
    title: str
    cells: list[CoverageCell]


class RunCoverage(BaseModel):
    algorithm: Literal["qe-target-coverage-v1"]
    input_digest: str
    run: RunView
    case_count: int
    target_count: int
    scopes: list[CoverageScope]
    rows: list[CoverageRow]
    totals: OutcomeTotals


class CoverageService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def read(
        self, run_id: UUID, identity: VerifiedIdentity, revision: int | None = None
    ) -> dict[str, Any]:
        run = RunService(self.engine, PublicationSettings()).read(run_id, identity, revision)
        watermark = run["revision"]
        ranked = (
            select(
                ExecutionAttempt.run_case_id,
                ExecutionAttempt.run_target_id,
                ExecutionAttempt.id,
                ExecutionAttempt.outcome,
                ExecutionAttempt.revision,
                func.row_number()
                .over(
                    partition_by=(ExecutionAttempt.run_case_id, ExecutionAttempt.run_target_id),
                    order_by=ExecutionAttempt.revision.desc(),
                )
                .label("position"),
                func.count()
                .over(partition_by=(ExecutionAttempt.run_case_id, ExecutionAttempt.run_target_id))
                .label("attempt_count"),
            )
            .where(ExecutionAttempt.run_id == run_id, ExecutionAttempt.revision <= watermark)
            .subquery()
        )
        with Session(self.engine) as session:
            latest = {
                (str(row.run_case_id), str(row.run_target_id) if row.run_target_id else None): row
                for row in session.execute(select(ranked).where(ranked.c.position == 1))
            }
        scopes = [
            dict(
                run_target_id=t["run_target_id"],
                target_id=t["target_id"],
                label=t["context"]["snapshot"]["target"]["label"],
                asset_id=t["context"]["snapshot"]["target"]["asset_id"],
            )
            for t in sorted(run["targets"], key=lambda target: target["target_id"])
        ]
        if not scopes:
            scopes = [
                dict(
                    run_target_id=None,
                    target_id=None,
                    label="Software-only run (no target)",
                    asset_id=None,
                )
            ]
        rows = []
        counts = dict.fromkeys(["passed", "failed", "blocked", "skipped", "not_run"], 0)
        attempts = 0
        for case in sorted(run["cases"], key=lambda item: item["case_id"]):
            cells = []
            for scope in scopes:
                item = latest.get((case["run_case_id"], scope["run_target_id"]))
                status = item.outcome if item else "not_run"
                counts[status] += 1
                count = item.attempt_count if item else 0
                attempts += count
                cells.append(
                    dict(
                        run_target_id=scope["run_target_id"],
                        status=status,
                        latest_attempt_id=str(item.id) if item else None,
                        latest_revision=item.revision if item else None,
                        attempt_count=count,
                    )
                )
            rows.append(
                dict(
                    case_id=case["case_id"],
                    run_case_id=case["run_case_id"],
                    title=case["definition"]["title"],
                    cells=cells,
                )
            )
        selected = len(rows) * len(scopes)
        totals = OutcomeTotals(
            selected=selected,
            recorded=selected - counts["not_run"],
            executed=counts["passed"] + counts["failed"],
            attempts=attempts,
            **counts,
        )
        data = RunCoverage.model_validate(
            dict(
                algorithm="qe-target-coverage-v1",
                input_digest="",
                run=run,
                case_count=len(rows),
                target_count=len(run["targets"]),
                scopes=scopes,
                rows=rows,
                totals=totals,
            )
        ).model_dump(mode="json")
        data.pop("input_digest")
        data["input_digest"] = digest(context_bytes(data))
        return data
