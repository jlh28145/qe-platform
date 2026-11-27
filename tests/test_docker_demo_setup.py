import json
import stat
import subprocess
import sys
from pathlib import Path

import pytest


def test_demo_setup_is_private_pinned_and_refuses_replacement(tmp_path: Path) -> None:
    directory = tmp_path / "isolated demo"
    args = [sys.executable, "scripts/prepare_docker_demo.py", "--directory", str(directory)]
    result = subprocess.run(args, capture_output=True, text=True, check=True)
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    private = [
        directory / "api.env",
        directory / "compose.env",
        directory / "identity/credentials.json",
    ]
    original = {path: path.read_bytes() for path in private}
    for path in private:
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    credentials = json.loads((directory / "identity/credentials.json").read_text())
    assert credentials["ci_client_secret"] not in result.stdout
    for password in credentials["users"].values():
        assert password not in result.stdout
    request = json.loads((directory / "definitions/publish.json").read_text())
    actual = subprocess.check_output(
        ["git", "-C", str(directory / "definitions/source"), "rev-parse", "HEAD"], text=True
    ).strip()
    assert request["git_commit"] == actual
    assert "@postgres:5432/qe_demo" in (directory / "api.env").read_text()
    realm = json.loads((directory / "identity/qe-local-realm.json").read_text())
    browser = next(client for client in realm["clients"] if client["clientId"] == "qe-browser")
    assert "http://127.0.0.1:58101/ui/callback" in browser["redirectUris"]
    assert subprocess.run(args, capture_output=True).returncode == 1
    assert {path: path.read_bytes() for path in private} == original


@pytest.mark.parametrize("ports", [(58101, 58101), (80, 58180), (58101, 65536)])
def test_demo_setup_rejects_bad_ports_before_creating_state(
    tmp_path: Path, ports: tuple[int, int]
) -> None:
    directory = tmp_path / "demo"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/prepare_docker_demo.py",
            "--directory",
            str(directory),
            "--api-port",
            str(ports[0]),
            "--idp-port",
            str(ports[1]),
        ],
        capture_output=True,
    )
    assert result.returncode == 1 and not directory.exists()
