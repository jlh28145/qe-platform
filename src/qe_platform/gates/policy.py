"""Server-owned, Git-versioned release policy. Never execute caller-supplied rules."""

from typing import Any, Literal

from pydantic import BaseModel

from qe_platform.execution.reports import validated_report


class GateReason(BaseModel):
    rule_id: str
    outcome: Literal["pass", "fail", "needs_review"]
    case_ids: list[str]
    message: str


def default_policy() -> dict[str, Any]:
    return {
        "policy_id": "default-release",
        "version": 1,
        "engine": "qe-gate-v1",
        "precedence": ["fail", "needs_review", "pass"],
        "rules": [
            {
                "id": "critical_failure",
                "outcome": "fail",
                "description": "Any current critical-priority failure",
            },
            {"id": "other_failure", "outcome": "fail", "description": "Any other current failure"},
            {
                "id": "missing_execution",
                "outcome": "needs_review",
                "description": "Selected cases without outcomes",
            },
            {"id": "blocked", "outcome": "needs_review", "description": "Current blocked outcomes"},
            {"id": "skipped", "outcome": "needs_review", "description": "Current skipped outcomes"},
            {"id": "cancelled", "outcome": "needs_review", "description": "Cancelled run"},
            {
                "id": "unresolved_imports",
                "outcome": "needs_review",
                "description": "Unresolved entries in any import at this revision",
            },
            {
                "id": "empty_selection",
                "outcome": "needs_review",
                "description": "No selected cases",
            },
        ],
        "requires_completed_run": False,
        "evidence_checks": "not_evaluated",
        "cross_target_coverage": "not_evaluated",
    }


def evaluate(report: dict[str, Any]) -> dict[str, Any]:
    data = validated_report(report)
    cases = data["run"]["cases"]
    matched = {
        "critical_failure": [
            c["case_id"]
            for c in cases
            if c["status"] == "failed" and c["definition"]["priority"] == "critical"
        ],
        "other_failure": [
            c["case_id"]
            for c in cases
            if c["status"] == "failed" and c["definition"]["priority"] != "critical"
        ],
        "missing_execution": [c["case_id"] for c in cases if c["status"] == "not_run"],
        "blocked": [c["case_id"] for c in cases if c["status"] == "blocked"],
        "skipped": [c["case_id"] for c in cases if c["status"] == "skipped"],
        "cancelled": ["run"] if data["run"]["status"] == "cancelled" else [],
        "unresolved_imports": ["imports"] if data["imports"]["unresolved_entries"] else [],
        "empty_selection": ["selection"] if not cases else [],
    }
    reasons = []
    for rule in default_policy()["rules"]:
        ids = sorted(matched[rule["id"]])
        reasons.append(
            GateReason(
                rule_id=rule["id"],
                outcome=rule["outcome"] if ids else "pass",
                case_ids=ids
                if rule["id"] not in {"cancelled", "unresolved_imports", "empty_selection"}
                else [],
                message=("Triggered: " if ids else "Not triggered: ") + rule["description"],
            ).model_dump()
        )
    outcome = (
        "fail"
        if any(r["outcome"] == "fail" for r in reasons)
        else "needs_review"
        if any(r["outcome"] == "needs_review" for r in reasons)
        else "pass"
    )
    return {"outcome": outcome, "reasons": reasons}
