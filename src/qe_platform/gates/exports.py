"""Portable immutable gate receipts; validate stored content, never reevaluate policy."""

import json
from typing import Any, Literal

from pydantic import BaseModel

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.execution.reports import code_block, markdown_text, validated_report
from qe_platform.gates.contracts import GateView


class GateExport(BaseModel):
    algorithm: Literal["qe-gate-export-v1"]
    receipt_digest: str
    evaluation: GateView


def validated_export(value: dict[str, Any]) -> dict[str, Any]:
    data = GateExport.model_validate(value).model_dump(mode="json")
    receipt = data["evaluation"]
    if digest(context_bytes(receipt)) != data["receipt_digest"]:
        raise ValueError("Gate receipt digest mismatch")
    policy = receipt["policy"]
    if (
        not isinstance(policy.get("policy_id"), str)
        or type(policy.get("version")) is not int
        or policy["version"] < 1
    ):
        raise ValueError("Invalid stored policy identity")
    if digest(context_bytes(receipt["policy"])) != receipt["policy_digest"]:
        raise ValueError("Gate policy digest mismatch")
    report = validated_report(receipt["report"])
    if (
        receipt["run_id"] != report["run"]["run_id"]
        or receipt["run_revision"] != report["run"]["revision"]
    ):
        raise ValueError("Gate receipt run/revision mismatch")
    if receipt["algorithm"] == "qe-gate-evaluation-v1":
        if receipt["input_digest"] != report["input_digest"]:
            raise ValueError("Gate input digest mismatch")
    else:
        coverage = dict(receipt["coverage"])
        coverage_digest = coverage.pop("input_digest")
        if (
            coverage_digest != digest(context_bytes(coverage))
            or coverage_digest != receipt["coverage_digest"]
        ):
            raise ValueError("Gate coverage digest mismatch")
        if coverage["run"] != report["run"] or receipt["report_digest"] != report["input_digest"]:
            raise ValueError("Gate input snapshot mismatch")
        if receipt["input_digest"] != digest(
            context_bytes({"report": receipt["report"], "coverage": receipt["coverage"]})
        ):
            raise ValueError("Gate combined input digest mismatch")
    return data


def gate_export(receipt: dict[str, Any]) -> dict[str, Any]:
    return validated_export(
        dict(
            algorithm="qe-gate-export-v1",
            receipt_digest=digest(context_bytes(receipt)),
            evaluation=receipt,
        )
    )


def gate_json(value: dict[str, Any]) -> str:
    return (
        json.dumps(
            validated_export(value), sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False
        )
        + "\n"
    )


def gate_markdown(value: dict[str, Any]) -> str:
    data = validated_export(value)
    receipt = data["evaluation"]
    policy = receipt["policy"]
    lines = [
        "# QE Platform gate evaluation",
        "",
        f"Evaluation: {receipt['evaluation_id']}",
        f"Run: {receipt['run_id']} at revision {receipt['run_revision']}",
        f"Outcome: {receipt['outcome']}",
        f"Policy: {markdown_text(policy['policy_id'])} version {markdown_text(policy['version'])}",
        f"Evaluated at: {markdown_text(receipt['evaluated_at'])}",
        f"Evaluator: {markdown_text(receipt['actor']['subject'])}",
        f"Issuer: {markdown_text(receipt['actor']['issuer'])}",
        f"Client: {markdown_text(receipt['client_id'])}",
        f"Receipt digest: {data['receipt_digest']}",
        f"Policy digest: {receipt['policy_digest']}",
        f"Input digest: {receipt['input_digest']}",
        "",
        "## Recorded reasons",
        "",
    ]
    for reason in receipt["reasons"]:
        lines += [
            f"- {markdown_text(reason['rule_id'])}: {reason['outcome']} — "
            f"{markdown_text(reason['message'])}"
        ]
        for pair in reason.get("affected_pairs", []):
            lines += [
                f"  - {markdown_text(pair['case_id'])} / "
                f"{markdown_text(pair['asset_id'] or 'No-target scope')}: {pair['status']} "
                f"(run target {pair['run_target_id'] or 'none'})"
            ]
    lines += ["", "## Stored execution summary", "", code_block(receipt["report"]["totals"]), ""]
    if "coverage" in receipt:
        lines += [
            "## Stored per-target coverage",
            "",
            f"Coverage digest: {receipt['coverage_digest']}",
            f"Report digest: {receipt['report_digest']}",
            "",
            code_block(receipt["coverage"]["totals"]),
            "",
        ]
    lines += [
        "## Original policy",
        "",
        code_block(policy),
        "",
        "This is the original stored decision, not a reevaluation of the current run.",
        "A later retest may have a different outcome. This receipt is not deployment approval.",
        "Content digests establish consistency, not an independent server signature.",
        "",
    ]
    return "\n".join(lines)
