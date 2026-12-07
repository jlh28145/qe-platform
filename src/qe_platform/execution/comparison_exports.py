"""Verified deterministic comparison exports; no persistence or recomputation of history."""

import json
from typing import Any

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.execution.comparison import RunComparison
from qe_platform.execution.reports import code_block, markdown_text, validated_report


def validated_comparison(value: dict[str, Any]) -> dict[str, Any]:
    data = RunComparison.model_validate(value).model_dump(mode="json")
    recorded = data.pop("input_digest")
    if recorded != digest(context_bytes(data)):
        raise ValueError("Comparison digest does not match its contents")
    validated_report(data["left"])
    validated_report(data["right"])
    data["input_digest"] = recorded
    return data


def comparison_json(value: dict[str, Any]) -> str:
    return (
        json.dumps(
            validated_comparison(value),
            sort_keys=True,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )


def comparison_markdown(value: dict[str, Any]) -> str:
    data = validated_comparison(value)
    lines = ["# QE Platform run comparison", "", f"Comparison digest: {data['input_digest']}", ""]
    for side in ["left", "right"]:
        report = data[side]
        run = report["run"]
        lines += [
            f"## {side.title()} run",
            "",
            f"Run: {run['run_id']} at revision {run['revision']}",
            f"Project: {markdown_text(run['project_id'])}",
            f"Plan: {markdown_text(run['published_label'])} ({run['plan_version_id']})",
            f"Report digest: {report['input_digest']}",
            "",
            code_block(report["totals"]),
            "",
        ]
    lines += [
        "## Case outcomes (left to right)",
        "",
        "| Case | Selection | Left | Right | Definition changed |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in data["cases"]:
        cells = [
            row["case_id"],
            row["selection"],
            row["left_status"] or "not selected",
            row["right_status"] or "not selected",
            "not comparable"
            if row["definition_changed"] is None
            else "yes"
            if row["definition_changed"]
            else "no",
        ]
        lines.append("| " + " | ".join(markdown_text(cell) for cell in cells) + " |")
    lines += ["", "## Frozen context differences", ""]
    if not data["context_differences"]:
        lines += ["No frozen context differences.", ""]
    for change in data["context_differences"]:
        lines += [
            markdown_text(change["path"]),
            "",
            code_block(
                {key: change[key] for key in ["left_present", "right_present", "left", "right"]}
            ),
            "",
        ]
    lines += [
        "## Interpretation",
        "",
        f"Same plan version: {'yes' if data['same_plan_version'] else 'no'}.",
        f"Same plan content: {'yes' if data['same_plan_content'] else 'no'}.",
        "Review changed definitions before interpreting outcomes as regressions.",
        "These independently pinned snapshots are not a simultaneous read "
        "or a release-gate decision.",
        "Case outcomes summarize across targets and do not establish per-target coverage.",
        "",
    ]
    return "\n".join(lines)
