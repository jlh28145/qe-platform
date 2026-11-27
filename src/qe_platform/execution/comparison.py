"""Deterministic read-only comparison of independently pinned run reports."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Engine

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.errors import DomainError
from qe_platform.execution.reports import ReportService, RunReport
from qe_platform.identity.tokens import VerifiedIdentity


class CaseComparison(BaseModel):
    case_id: str
    selection: Literal["both", "left_only", "right_only"]
    definition_changed: bool | None
    left_status: str | None
    right_status: str | None
    outcome_changed: bool


class ContextDifference(BaseModel):
    path: str
    left_present: bool
    right_present: bool
    left: Any
    right: Any


class RunComparison(BaseModel):
    algorithm: Literal["qe-run-comparison-v1"]
    input_digest: str
    left: RunReport
    right: RunReport
    same_plan_version: bool
    same_plan_content: bool
    cases: list[CaseComparison]
    context_differences: list[ContextDifference]


def differences(
    left: dict[str, Any], right: dict[str, Any], prefix: str = ""
) -> list[dict[str, Any]]:
    result = []
    for key in sorted(left.keys() | right.keys()):
        path = prefix + "/" + key.replace("~", "~0").replace("/", "~1")
        a, b = left.get(key), right.get(key)
        if key in left and key in right and isinstance(a, dict) and isinstance(b, dict):
            result.extend(differences(a, b, path))
        elif key not in left or key not in right or context_bytes(a) != context_bytes(b):
            result.append(
                dict(
                    path=path, left_present=key in left, right_present=key in right, left=a, right=b
                )
            )
    return result


def context(report: dict[str, Any]) -> dict[str, Any]:
    run = report["run"]
    return {
        "environment": run["environment"]["snapshot"],
        "targets": {
            target["target_id"]: target["context"]["snapshot"] for target in run["targets"]
        },
    }


class ComparisonService:
    def __init__(self, engine: Engine) -> None:
        self.reports = ReportService(engine)

    def compare(
        self,
        left_id: UUID,
        right_id: UUID,
        identity: VerifiedIdentity,
        left_revision: int | None = None,
        right_revision: int | None = None,
    ) -> dict[str, Any]:
        left = self.reports.summary(left_id, identity, left_revision)
        # Reuse one watermark for a self-comparison when both revisions are omitted.
        if left_id == right_id and left_revision is None and right_revision is None:
            right_revision = left["run"]["revision"]
        right = self.reports.summary(right_id, identity, right_revision)
        if left["run"]["project_id"] != right["run"]["project_id"]:
            raise DomainError(
                422, "COMPARISON_PROJECT_MISMATCH", "Compare runs from the same project"
            )
        a = {case["case_id"]: case for case in left["run"]["cases"]}
        b = {case["case_id"]: case for case in right["run"]["cases"]}
        cases = []
        for case_id in sorted(a.keys() | b.keys()):
            x, y = a.get(case_id), b.get(case_id)
            cases.append(
                dict(
                    case_id=case_id,
                    selection="both" if x and y else "left_only" if x else "right_only",
                    definition_changed=x["revision_digest"] != y["revision_digest"]
                    if x and y
                    else None,
                    left_status=x["status"] if x else None,
                    right_status=y["status"] if y else None,
                    outcome_changed=bool(x and y and x["status"] != y["status"]),
                )
            )
        payload = dict(
            algorithm="qe-run-comparison-v1",
            left=left,
            right=right,
            same_plan_version=left["run"]["plan_version_id"] == right["run"]["plan_version_id"],
            same_plan_content=left["run"]["plan_digest"] == right["run"]["plan_digest"],
            cases=cases,
            context_differences=differences(context(left), context(right)),
        )
        # Normalize timestamps/UUIDs through the public contract before hashing.
        normalized = RunComparison.model_validate({**payload, "input_digest": ""}).model_dump(
            mode="json"
        )
        normalized.pop("input_digest")
        normalized["input_digest"] = digest(context_bytes(normalized))
        return normalized
