from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings


def test_web_configuration_and_security_headers() -> None:
    settings = AuthSettings(
        enabled=True, environment="development", issuer="http://127.0.0.1:58080/realms/qe-local"
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/ui/config")
        assert response.json() == {
            "enabled": True,
            "issuer": settings.issuer,
            "client_id": "qe-browser",
        }
        csp = response.headers["content-security-policy"]
        assert "unsafe-inline" not in csp and "frame-ancestors 'none'" in csp
        assert "connect-src 'self' http://127.0.0.1:58080" in csp
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert client.get("/ui/assets/missing.js").status_code == 404
        assert client.get("/", follow_redirects=False).headers["location"] == "/ui/"


def test_unbuilt_ui_has_actionable_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("qe_platform.web.ASSETS", tmp_path)
    with TestClient(create_app(AuthSettings(enabled=False))) as client:
        assert client.get("/ui/").status_code == 503
        assert client.get("/ui/config").json()["enabled"] is False
