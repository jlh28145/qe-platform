"""Actual browser against an isolated API/schema; opt in with QE_TEST_BROWSER=1."""

import json
import os
import re
import socket
import subprocess
import time
from pathlib import Path

import httpx
import pytest
import yaml
from sqlalchemy import Engine
from test_attempts_postgres import setup
from test_frozen_runs_postgres import run_input
from test_plan_publication_postgres import AUTHOR

pytestmark = [pytest.mark.postgres, pytest.mark.keycloak]


def test_execution_browser(publication_engine: Engine, definition_repo: tuple[Path, str]) -> None:
    if os.environ.get("QE_TEST_BROWSER") != "1":
        pytest.skip("set QE_TEST_BROWSER=1 after npm ci/build and Chromium installation")
    repository, commit = definition_repo
    # Additional original profile fields exercise browser numeric/boolean typing.
    from conftest import git

    profile_path = repository / "examples/environment.yaml"
    profile = yaml.safe_load(profile_path.read_text())
    profile["environment_schema"]["properties"].update(
        retry_count={"type": "integer", "minimum": 0}, calibrated={"type": "boolean"}
    )
    profile["example"].update(retry_count=0, calibrated=False)
    profile_path.write_text(yaml.safe_dump(profile))
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Original browser form scalar fixtures")
    commit = git(repository, "rev-parse", "HEAD")
    runs, run = setup(publication_engine, repository, commit)
    _, cancellation = runs.create(
        run_input(run["plan_version_id"], run["targets"][0]["target_id"]), AUTHOR
    )
    _, acceptance_a = runs.create(
        run_input(
            run["plan_version_id"],
            run["targets"][0]["target_id"],
            build="acceptance-build-A",
            firmware="acceptance-fw-A",
        ),
        AUTHOR,
    )
    _, acceptance_b = runs.create(
        run_input(
            run["plan_version_id"],
            run["targets"][0]["target_id"],
            build="acceptance-build-B",
            firmware="acceptance-fw-B",
        ),
        AUTHOR,
    )
    _, ingestion_run = runs.create(
        run_input(run["plan_version_id"], run["targets"][0]["target_id"]), AUTHOR
    )
    _, gate_run = runs.create(
        run_input(run["plan_version_id"], run["targets"][0]["target_id"]), AUTHOR
    )
    from qe_platform.contexts.contracts import RegisterTarget
    from qe_platform.contexts.service import TargetService
    from qe_platform.execution.contracts import CreateRun

    _, extra_target = TargetService(publication_engine).register(
        "lumen-demo",
        RegisterTarget(
            asset_id="COVERAGE-BROWSER-SECOND",
            label="Original second browser coverage unit",
            target_type="simulated_device",
        ),
        AUTHOR,
    )
    coverage_input = run_input(run["plan_version_id"], run["targets"][0]["target_id"]).model_dump(
        mode="json"
    )
    coverage_input["targets"].append(
        {
            "target_id": extra_target["target_id"],
            "profile_id": "lumen-beacon",
            "configuration": {
                "firmware": "coverage-browser-B",
                "board_revision": "B",
                "operating_mode": "simulation",
            },
        }
    )
    _, coverage_run = runs.create(CreateRun.model_validate(coverage_input), AUTHOR)
    port = int(os.environ.get("QE_TEST_BROWSER_PORT", "8002"))
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", port))
    environment = dict(os.environ)
    environment["QE_DATABASE_URL"] = publication_engine.url.render_as_string(hide_password=False)
    environment["QE_BROWSER_URL"] = f"http://127.0.0.1:{port}"
    environment["QE_PUBLICATION_SOURCES"] = json.dumps(
        runs.sources.model_dump(mode="json")["sources"]
    )
    environment["QE_BROWSER_RUN"] = run["run_id"]
    environment["QE_BROWSER_CANCEL_RUN"] = cancellation["run_id"]
    environment["QE_BROWSER_ACCEPTANCE_A"] = acceptance_a["run_id"]
    environment["QE_BROWSER_ACCEPTANCE_B"] = acceptance_b["run_id"]
    environment["QE_BROWSER_IMPORT_RUN"] = ingestion_run["run_id"]
    environment["QE_BROWSER_IMPORT_TARGET"] = ingestion_run["targets"][0]["run_target_id"]
    environment["QE_BROWSER_GATE_RUN"] = gate_run["run_id"]
    environment["QE_BROWSER_COVERAGE_RUN"] = coverage_run["run_id"]
    _, operator_run = runs.create(
        run_input(run["plan_version_id"], run["targets"][0]["target_id"]), AUTHOR
    )
    environment["QE_BROWSER_OPERATOR_RUN"] = operator_run["run_id"]
    environment["QE_BROWSER_REPOSITORY"] = str(repository)
    process = subprocess.Popen(
        [
            str(Path(".venv/bin/python").absolute()),
            "-m",
            "uvicorn",
            "qe_platform.api:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-access-log",
        ],
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with httpx.Client(trust_env=False) as client:
            for _ in range(60):
                try:
                    if client.get(environment["QE_BROWSER_URL"] + "/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.1)
            else:
                pytest.fail("isolated browser API did not start")
        result = subprocess.run(
            ["npm", "test"],
            cwd="web",
            env=environment,
            capture_output=True,
            text=True,
            timeout=120,
        )
        output = re.sub(
            r"(id_token_hint|code|state|session_state)=[^&\s]+",
            r"\1=[redacted]",
            result.stdout + result.stderr,
        )
        assert result.returncode == 0, output
    finally:
        process.terminate()
        process.wait(timeout=10)
