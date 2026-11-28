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


def coverage_policy() -> dict[str, Any]:
    policy = default_policy()
    policy.update(version=2, engine="qe-gate-v2", cross_target_coverage="all_selected_pairs")
    for rule in policy["rules"]:
        if rule["id"] == "missing_execution":
            rule["description"] = "Selected case/target pairs without outcomes"
        elif rule["id"] in {"critical_failure", "other_failure", "blocked", "skipped"}:
            rule["description"] += " on any frozen target or no-target scope"
    return policy


def evaluate_coverage(report: dict[str, Any], coverage: dict[str, Any]) -> dict[str, Any]:
    from qe_platform.gates.contracts import AffectedPair, CoverageGateReason

    # Preserve cancellation/import/empty rules, replacing only case-level classifications.
    base = evaluate(report)
    priority = {case["case_id"]: case["definition"]["priority"] for case in report["run"]["cases"]}
    pair_rules: dict[str, list[dict[str, Any]]] = {
        key: []
        for key in ["critical_failure", "other_failure", "missing_execution", "blocked", "skipped"]
    }
    for row in coverage["rows"]:
        for cell, scope in zip(row["cells"], coverage["scopes"], strict=True):
            status = cell["status"]
            rule_id = (
                ("critical_failure" if priority[row["case_id"]] == "critical" else "other_failure")
                if status == "failed"
                else "missing_execution"
                if status == "not_run"
                else status
            )
            if rule_id in pair_rules:
                pair_rules[rule_id].append(
                    dict(
                        case_id=row["case_id"],
                        run_target_id=scope["run_target_id"],
                        asset_id=scope["asset_id"],
                        status=status,
                    )
                )
    reasons = []
    for rule, old in zip(coverage_policy()["rules"], base["reasons"], strict=True):
        pairs = pair_rules.get(rule["id"], [])
        triggered = bool(pairs) if rule["id"] in pair_rules else old["outcome"] != "pass"
        reasons.append(
            CoverageGateReason(
                rule_id=rule["id"],
                outcome=rule["outcome"] if triggered else "pass",
                case_ids=sorted({pair["case_id"] for pair in pairs})
                if rule["id"] in pair_rules
                else old["case_ids"],
                affected_pairs=[AffectedPair.model_validate(pair) for pair in pairs],
                message=("Triggered: " if triggered else "Not triggered: ") + rule["description"],
            ).model_dump(mode="json")
        )
    outcome = (
        "fail"
        if any(reason["outcome"] == "fail" for reason in reasons)
        else "needs_review"
        if any(reason["outcome"] == "needs_review" for reason in reasons)
        else "pass"
    )
    return dict(outcome=outcome, reasons=reasons)
