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
