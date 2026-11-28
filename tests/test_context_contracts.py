import math
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import JsonValue, ValidationError

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.contexts.contracts import EnvironmentInput, RegisterTarget
from qe_platform.contexts.models import TargetProfile
from qe_platform.execution.contracts import CreateRun


def test_context_encoding_preserves_observed_text() -> None:
    assert context_bytes({"b": 2, "a": 1}) == context_bytes({"a": 1, "b": 2})
    assert digest(context_bytes({"v": "é"})) != digest(context_bytes({"v": "e\u0301"}))
    assert context_bytes({"v": "\r\n"}) != context_bytes({"v": "\n"})
    with pytest.raises(ValueError):
        context_bytes({"invalid": math.inf})


@pytest.mark.parametrize(
    "key", ["password", "API-Key", "Client_Secret", "accessToken", "Authorization"]
)
def test_context_rejects_credential_fields(key: str) -> None:
    with pytest.raises(ValidationError, match="credential fields"):
        EnvironmentInput(profile_id="demo", values={"nested": [{key: "synthetic-sensitive-value"}]})


def test_context_size_and_depth() -> None:
    with pytest.raises(ValidationError, match="64 KiB"):
        EnvironmentInput(profile_id="demo", values={"notes": "x" * 65536})
    value: dict[str, JsonValue] = {}
    for _ in range(22):
        value = {"nested": value}
    with pytest.raises(ValidationError, match="20 levels"):
        EnvironmentInput(profile_id="demo", values=value)


def test_duplicate_targets_and_actor_spoofing_rejected() -> None:
    selection = {"target_id": str(uuid4()), "profile_id": "demo", "configuration": {}}
    body = {
        "project_id": "lumen-demo",
        "submission_id": str(uuid4()),
        "plan_version_id": str(uuid4()),
        "environment": {"profile_id": "lumen-lab", "values": {}},
        "targets": [selection, selection],
    }
    with pytest.raises(ValidationError, match="only once"):
        CreateRun.model_validate(body)
    body["targets"] = []
    body["created_by"] = "admin"
    with pytest.raises(ValidationError, match="Extra inputs"):
        CreateRun.model_validate(body)
    with pytest.raises(ValidationError):
        RegisterTarget(asset_id="TEST", label="x" * 201, target_type="simulation")


def test_target_profile_is_schema_governed_and_versioned() -> None:
    profile = TargetProfile(
        schema_version=1,
        kind="target_profile",
        id="demo",
        version=2,
        configuration_schema={
            "type": "object",
            "required": ["firmware"],
            "properties": {"firmware": {"type": "string"}},
        },
        example={"firmware": "fictional-2"},
    )
    assert profile.version == 2
    with pytest.raises(ValidationError, match="schema references"):
        TargetProfile(
            schema_version=1,
            kind="target_profile",
            id="bad",
            configuration_schema={"$ref": "https://invalid.example/schema"},
        )


def test_isolated_demo_has_pinned_profiles(tmp_path: Path) -> None:
    import json
    import subprocess
    import sys

    from qe_platform.plans.contracts import GitSource, PublishRequest
    from qe_platform.plans.git_source import GitDefinitions

    directory = tmp_path / "demo"
    command = [sys.executable, "scripts/prepare_run_demo.py", "--directory", str(directory)]
    subprocess.run(command, check=True, capture_output=True)
    request = PublishRequest.model_validate_json((directory / "publish.json").read_text())
    definitions = GitDefinitions(
        GitSource(source_id="lumen-run-demo", repository=directory / "source")
    ).read(request.git_commit)
    assert "lumen-lab" in definitions.profiles
    assert "lumen-beacon" in definitions.target_profiles
    assert subprocess.run(command, capture_output=True).returncode == 1
    assert json.loads((directory / "publish.json").read_text())["submission_id"] == str(
        request.submission_id
    )
