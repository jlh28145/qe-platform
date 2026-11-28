from pathlib import Path
from typing import Annotated

import typer

from qe_platform.catalog.service import validate_tree
from qe_platform.plans.snapshot import snapshot

app = typer.Typer(no_args_is_help=True)


@app.command()
def validate(path: Path) -> None:
    """Validate all Git-authored YAML definitions in a directory."""
    try:
        catalog = validate_tree(path)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(
        f"Valid: {len(catalog.cases)} cases, {len(catalog.plans)} plans, "
        f"{len(catalog.profiles)} profiles, {len(catalog.target_profiles)} target profiles"
    )


@app.command()
def hash_plan(path: Path, plan_id: str) -> None:
    """Print a content digest; does not publish or verify a Git commit."""
    try:
        catalog = validate_tree(path)
        plan = catalog.plans[plan_id]
        result = snapshot(plan, [catalog.cases[key] for key in plan.case_ids])
    except (ValueError, KeyError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(result.digest)


@app.command("inspect-junit")
def junit_preview(
    report: Path,
    definitions: Path,
    plan_id: str,
    framework: str = typer.Option(
        ..., help="Exact framework from selected cases' automation metadata"
    ),
) -> None:
    """Preview a local JUnit report against a working-tree plan; never ingest results."""
    from qe_platform.ingestion.junit import MAX_BYTES, JUnitError, inspect_junit

    try:
        catalog = validate_tree(definitions)
        plan = catalog.plans.get(plan_id)
        if plan is None:
            raise ValueError("Selected plan does not exist in the supplied definitions")
        with report.open("rb") as source:
            data = source.read(MAX_BYTES + 1)
        result = inspect_junit(data, [catalog.cases[key] for key in plan.case_ids], framework)
    except JUnitError as exc:
        typer.echo(f"{exc.code}: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, ValueError) as exc:
        typer.echo(
            "Could not inspect report: check the local report, definitions and plan", err=True
        )
        raise typer.Exit(1) from exc
    typer.echo(result.model_dump_json(indent=2))


@app.command("run-report")
def run_report(
    run_id: str,
    api_url: str = typer.Option("http://127.0.0.1:8001", help="API origin; HTTPS or loopback HTTP"),
    revision: int | None = typer.Option(None, help="Committed revision; omitted means latest"),
    format: str = typer.Option("json", help="json or markdown"),
    output: Annotated[
        Path | None, typer.Option(help="Create a private file; existing files are retained")
    ] = None,
) -> None:
    """Fetch a revision-pinned report using QE_ACCESS_TOKEN; never read the DB directly."""
    import os
    from uuid import UUID

    from qe_platform.execution.report_client import fetch_report
    from qe_platform.execution.reports import report_json, report_markdown

    try:
        if format not in {"json", "markdown"}:
            raise ValueError("Format must be json or markdown")
        report = fetch_report(
            api_url, UUID(run_id), os.environ.get("QE_ACCESS_TOKEN", ""), revision
        )
        text = report_json(report) if format == "json" else report_markdown(report)
        if output is None:
            typer.echo(text, nl=False)
        else:
            with os.fdopen(
                os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8"
            ) as target:
                target.write(text)
            typer.echo(f"Saved {output}")
    except (ValueError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc


@app.command("publish-plan")
def publish_plan_command(
    project_id: str,
    plan_id: str,
    git_commit: str,
    submission_id: Annotated[str, typer.Option(help="UUID; reuse with identical input on retry")],
    api_url: str = typer.Option("http://127.0.0.1:8001", help="API origin; HTTPS or loopback HTTP"),
) -> None:
    """Publish a pinned Git plan via the API using QE_ACCESS_TOKEN; output a JSON receipt."""
    import json
    import os

    from qe_platform.plans.client import publish_plan
    from qe_platform.plans.contracts import PublishRequest

    try:
        request = PublishRequest.model_validate(
            {
                "project_id": project_id,
                "plan_id": plan_id,
                "git_commit": git_commit,
                "submission_id": submission_id,
            }
        )
    except ValueError as exc:
        typer.echo("Invalid project, plan, full Git commit or submission UUID", err=True)
        raise typer.Exit(1) from exc
    try:
        result = publish_plan(api_url, request, os.environ.get("QE_ACCESS_TOKEN", ""))
    except (ValueError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))


@app.command("compare-runs")
def compare_runs(
    left_run_id: str,
    right_run_id: str,
    api_url: str = typer.Option("http://127.0.0.1:8001"),
    left_revision: int | None = None,
    right_revision: int | None = None,
    format: str = "json",
    output: Annotated[
        Path | None, typer.Option(help="Create a private file; never overwrite")
    ] = None,
) -> None:
    """Export a verified comparison using QE_ACCESS_TOKEN and the authenticated API."""
    import os
    from uuid import UUID

    from qe_platform.execution.comparison_client import fetch_comparison
    from qe_platform.execution.comparison_exports import comparison_json, comparison_markdown

    try:
        if format not in {"json", "markdown"}:
            raise ValueError("Format must be json or markdown")
        data = fetch_comparison(
            api_url,
            UUID(left_run_id),
            UUID(right_run_id),
            os.environ.get("QE_ACCESS_TOKEN", ""),
            left_revision,
            right_revision,
        )
        content = comparison_json(data) if format == "json" else comparison_markdown(data)
        if output is None:
            typer.echo(content, nl=False)
        else:
            with os.fdopen(
                os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8"
            ) as target:
                target.write(content)
            typer.echo(f"Saved {output}")
    except (ValueError, OSError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


@app.command("gate-report")
def gate_report(
    run_id: str,
    evaluation_id: str,
    api_url: str = "http://127.0.0.1:8001",
    format: str = "json",
    output: Annotated[
        Path | None, typer.Option(help="Create a private file; never overwrite")
    ] = None,
) -> None:
    """Export an original immutable gate receipt using QE_ACCESS_TOKEN."""
    import os
    from uuid import UUID

    from qe_platform.gates.client import fetch_gate
    from qe_platform.gates.exports import gate_json, gate_markdown

    try:
        if format not in {"json", "markdown"}:
            raise ValueError("Format must be json or markdown")
        data = fetch_gate(
            api_url, UUID(run_id), UUID(evaluation_id), os.environ.get("QE_ACCESS_TOKEN", "")
        )
        content = gate_json(data) if format == "json" else gate_markdown(data)
        if output is None:
            typer.echo(content, nl=False)
        else:
            with os.fdopen(
                os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                "w",
                encoding="utf-8",
                newline="\n",
            ) as target:
                target.write(content)
            typer.echo(f"Saved {output}")
    except (ValueError, OSError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
