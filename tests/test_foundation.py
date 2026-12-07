from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from qe_platform.api import app
from qe_platform.catalog.service import validate_tree
from qe_platform.cli import app as cli
from qe_platform.identity.policy import Principal, allowed
from qe_platform.plans.snapshot import canonical_bytes, snapshot

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_valid_and_cli() -> None:
    catalog = validate_tree(EXAMPLES)
    assert len(catalog.cases) == 2
    assert len(catalog.profiles) == 1
    runner = CliRunner()
    assert runner.invoke(cli, ["validate", str(EXAMPLES)]).exit_code == 0
    result = runner.invoke(cli, ["hash-plan", str(EXAMPLES), "smoke"])
    assert result.exit_code == 0
    assert result.stdout.startswith("sha256:")


@pytest.mark.parametrize(
    "content",
    [
        "[unclosed",
        "!!python/object/apply:os.system ['false']",
        "[]",
        "kind: unknown",
        "kind: case\nkind: plan",
        "1: value",
        "a: &a [*a]",
    ],
)
def test_bad_yaml(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text(content)
    with pytest.raises(ValueError, match="bad.yaml"):
        validate_tree(tmp_path)
    assert CliRunner().invoke(cli, ["validate", str(tmp_path)]).exit_code == 1


@pytest.mark.parametrize("change", ["priority: impossible", "steps: []", "unknown: true"])
def test_invalid_fields(tmp_path: Path, change: str) -> None:
    source = (EXAMPLES / "TC-SOFT-01.yaml").read_text()
    # Appending existing keys also proves duplicate YAML key rejection.
    (tmp_path / "bad.yaml").write_text(source + "\n" + change)
    with pytest.raises(ValueError):
        validate_tree(tmp_path)


def test_duplicates_and_references(tmp_path: Path) -> None:
    source = (EXAMPLES / "TC-SOFT-01.yaml").read_text()
    (tmp_path / "a.yaml").write_text(source)
    (tmp_path / "b.yaml").write_text(source)
    with pytest.raises(ValueError, match="duplicate case ID"):
        validate_tree(tmp_path)
    (tmp_path / "b.yaml").write_text((EXAMPLES / "smoke.yaml").read_text())
    with pytest.raises(ValueError, match="unknown case TC-DEVICE-01"):
        validate_tree(tmp_path)


def test_environment_rejects_invalid_example_and_remote_ref(tmp_path: Path) -> None:
    source = (EXAMPLES / "environment.yaml").read_text()
    for modified in [
        source.replace("platform: simulated-device", "platform: unknown"),
        source.replace("type: object", "$ref: https://invalid.example/schema"),
    ]:
        (tmp_path / "profile.yaml").write_text(modified)
        with pytest.raises(ValueError, match="profile.yaml"):
            validate_tree(tmp_path)


def test_snapshot_invariants() -> None:
    catalog = validate_tree(EXAMPLES)
    plan = catalog.plans["smoke"]
    cases = list(catalog.cases.values())
    original = snapshot(plan, cases)
    assert (
        original.digest == "sha256:7a61c68130a13ec3d3045726c840e88c45fd1bd80f2d150ccca13bb6b5267205"
    )
    assert original == snapshot(plan, list(reversed(cases)))
    assert original == snapshot(
        plan.model_copy(update={"case_ids": list(reversed(plan.case_ids))}), cases
    )
    assert canonical_bytes({"b": "e\u0301\r\n", "a": 1}) == canonical_bytes({"a": 1, "b": "é\n"})
    changed = cases[0].model_copy(update={"title": "Changed instructions"})
    assert original.digest != snapshot(plan, [changed, cases[1]]).digest
    assert (
        original.digest != snapshot(plan.model_copy(update={"title": "Other plan"}), cases).digest
    )
    with pytest.raises(ValueError):
        snapshot(plan, cases[:1])
    with pytest.raises(ValueError):
        snapshot(plan, [cases[0], cases[0]])
    with pytest.raises(ValueError, match="collision"):
        canonical_bytes({"é": 1, "e\u0301": 2})
    assert original.content.startswith(b'{"algorithm":"qe-snapshot-v1"')


@pytest.mark.parametrize(
    "role,action,expected",
    [
        ("viewer", "execute", False),
        ("executor", "execute", True),
        ("executor", "publish", False),
        ("author", "publish", True),
        ("author", "execute", False),
        ("admin", "manage_targets", True),
    ],
)
def test_human_policy(role: str, action: str, expected: bool) -> None:
    from typing import cast

    from qe_platform.identity.policy import Action

    principal = Principal("synthetic-person", "lumen", "human", frozenset({role}))
    assert allowed(principal, cast(Action, action), "lumen") == expected
    assert not allowed(principal, cast(Action, action), "other")
    assert not allowed(None, cast(Action, action), "lumen")


def test_ci_policy() -> None:
    principal = Principal(
        "synthetic-ci", "lumen", "ci", frozenset({"admin"}), frozenset({"attempts:ingest"})
    )
    assert allowed(principal, "ingest", "lumen")
    assert not allowed(principal, "publish", "lumen")
    assert not allowed(principal, "manage_targets", "lumen")
    assert not allowed(Principal("ci", "lumen", "ci"), "ingest", "lumen")


def test_health_only_api(monkeypatch: pytest.MonkeyPatch) -> None:
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert client.get("/health").json() == {"status": "ok"}
        monkeypatch.setattr("qe_platform.api.database_ready", lambda engine: False)
        assert client.get("/ready").status_code == 503
        monkeypatch.setattr("qe_platform.api.database_ready", lambda engine: True)
        assert client.get("/ready").status_code == 200
        assert client.post("/api/v1/plans/publish", json={}).status_code == 401
        assert client.post("/api/v1/runs", json={}).status_code == 401
        assert client.post("/api/v1/runs/demo/attempts", json={}).status_code == 401
        assert client.post("/health", json={}).status_code == 405
