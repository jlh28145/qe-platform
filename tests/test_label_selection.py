import json
import shutil
from pathlib import Path
from uuid import UUID

import pytest
import yaml
from sqlalchemy import Engine
from test_plan_publication_postgres import (
    AUTHOR,
    author_identity,
    make_publisher,
    publication_input,
)

from qe_platform.catalog.service import validate_tree
from qe_platform.plans.snapshot import snapshot


def test_label_selection_resolves_union_and_keeps_legacy_golden_hash(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    shutil.copytree(root / "examples", tmp_path / "definitions")
    directory = tmp_path / "definitions"
    legacy = validate_tree(directory)
    explicit = legacy.plans["smoke"]
    assert (
        snapshot(explicit, list(legacy.cases.values())).digest
        == "sha256:7a61c68130a13ec3d3045726c840e88c45fd1bd80f2d150ccca13bb6b5267205"
    )
    data = dict(
        kind="plan",
        schema_version=1,
        id="by-label",
        title="Original label selection",
        include_labels=["smoke"],
    )
    (directory / "labels.yaml").write_text(yaml.safe_dump(data))
    catalog = validate_tree(directory)
    selected = catalog.plans["by-label"]
    assert selected.case_ids == ["TC-DEVICE-01", "TC-SOFT-01"]
    result = snapshot(selected, [catalog.cases[key] for key in selected.case_ids])
    assert json.loads(result.content)["plan"]["include_labels"] == ["smoke"]
    assert result == snapshot(selected, list(reversed(list(catalog.cases.values()))))
    data["case_ids"] = ["TC-DEVICE-01"]
    (directory / "labels.yaml").write_text(yaml.safe_dump(data))
    assert validate_tree(directory).plans["by-label"].case_ids == selected.case_ids


@pytest.mark.parametrize("labels", [["missing"], ["smoke", "smoke"], ["SMOKE"]])
def test_invalid_or_empty_label_selection_has_file_diagnostics(
    tmp_path: Path, labels: list[str]
) -> None:
    root = Path(__file__).resolve().parents[1]
    shutil.copytree(root / "examples", tmp_path / "definitions")
    directory = tmp_path / "definitions"
    (directory / "labels.yaml").write_text(
        yaml.safe_dump(
            dict(
                kind="plan",
                schema_version=1,
                id="bad-label",
                title="Original invalid label fixture",
                include_labels=labels,
            )
        )
    )
    with pytest.raises(ValueError, match=r"labels.yaml: include_labels"):
        validate_tree(directory)


@pytest.mark.postgres
def test_label_publication_is_pinned_and_survives_later_tag_edits(
    publication_engine: Engine, definition_repo: tuple[Path, str]
) -> None:
    from conftest import git

    repository, _ = definition_repo
    plan = repository / "examples/smoke.yaml"
    data = yaml.safe_load(plan.read_text())
    data.pop("case_ids")
    data["include_labels"] = ["smoke"]
    plan.write_text(yaml.safe_dump(data))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Original tag-selected smoke plan")
    commit = git(repository, "rev-parse", "HEAD")
    publisher = make_publisher(publication_engine, repository)
    first = publisher.publish(publication_input(commit), AUTHOR).version
    assert first["selected_case_count"] == 2
    from test_publication_cli import publication_server

    from qe_platform.plans.client import publish_plan

    with publication_server(first) as (origin, _):
        verified = publish_plan(origin, publication_input(commit), "synthetic-selection-client")
        assert verified["plan"]["canonical_digest"] == first["canonical_digest"]

    case = repository / "examples/TC-SOFT-01.yaml"
    changed = yaml.safe_load(case.read_text())
    changed["labels"] = ["other"]
    case.write_text(yaml.safe_dump(changed))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Original later label edit")
    second = publisher.publish(
        publication_input(git(repository, "rev-parse", "HEAD")), AUTHOR
    ).version
    assert second["selected_case_count"] == 1
    assert first["canonical_digest"] != second["canonical_digest"]
    assert publisher.read_version(UUID(first["plan_version_id"]), author_identity()) == first
