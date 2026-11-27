from pathlib import Path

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
