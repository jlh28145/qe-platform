import hashlib
import json
import stat
import subprocess
import sys
from pathlib import Path


def test_local_credentials_private_and_never_overwritten(tmp_path: Path) -> None:
    directory = tmp_path / "identity"
    args = [sys.executable, "scripts/prepare_identity.py", "--directory", str(directory)]
    result = subprocess.run(args, capture_output=True, text=True, check=True)
    assert len(result.stdout.splitlines()) == 1
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    for path in directory.iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    before = hashlib.sha256((directory / "credentials.json").read_bytes()).hexdigest()
    assert subprocess.run(args, capture_output=True).returncode == 1
    assert hashlib.sha256((directory / "credentials.json").read_bytes()).hexdigest() == before
    realm = json.loads((directory / "qe-local-realm.json").read_text())
    clients = {client["clientId"]: client for client in realm["clients"]}
    browser = clients["qe-browser"]
    assert not browser["directAccessGrantsEnabled"]
    assert not browser["serviceAccountsEnabled"]
    assert browser["attributes"]["pkce.code.challenge.method"] == "S256"
    assert browser["redirectUris"] == [
        "http://127.0.0.1:8001/docs/oauth2-redirect",
        "http://127.0.0.1:8001/ui/callback",
    ]
    assert not clients["qe-ci"]["standardFlowEnabled"]
    assert clients["qe-ci"]["serviceAccountsEnabled"]
