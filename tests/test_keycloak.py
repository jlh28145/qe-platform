"""Opt-in real provider test: authorization-code + S256 PKCE, never password grant."""

import base64
import hashlib
import json
import os
import secrets
import time
from collections.abc import Iterator
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings

pytestmark = pytest.mark.keycloak


@dataclass(repr=False)
class DemoCredentials:
    users: dict[str, SecretStr]
    ci_client_secret: SecretStr


class LoginForm(HTMLParser):
    action: str = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "form" and attributes.get("id") == "kc-form-login":
            self.action = attributes.get("action") or ""


@pytest.fixture(scope="module")
def provider() -> tuple[AuthSettings, DemoCredentials]:
    if os.environ.get("QE_TEST_KEYCLOAK") != "1":
        pytest.skip("set QE_TEST_KEYCLOAK=1 with the local identity profile running")
    settings = AuthSettings()
    assert settings.enabled and settings.environment == "development"
    raw = json.loads(Path(".local/identity/credentials.json").read_text())
    credentials = DemoCredentials(
        {name: SecretStr(password) for name, password in raw["users"].items()},
        SecretStr(raw["ci_client_secret"]),
    )
    with httpx.Client(timeout=3, trust_env=False) as client:
        for _ in range(60):
            try:
                response = client.get(settings.issuer + "/.well-known/openid-configuration")
                if response.status_code == 200:
                    assert response.json()["issuer"] == settings.issuer
                    return settings, credentials
            except httpx.TransportError:
                pass
            time.sleep(1)
    pytest.fail("local Keycloak did not become ready within 60 seconds")


@pytest.fixture()
def api(provider: tuple[AuthSettings, DemoCredentials]) -> Iterator[TestClient]:
    settings, _ = provider
    with TestClient(
        create_app(settings), base_url="http://127.0.0.1:8001", client=("127.0.0.1", 50000)
    ) as client:
        yield client


def human_token(settings: AuthSettings, username: str, password: SecretStr) -> str:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    state = secrets.token_urlsafe(24)
    redirect = "http://127.0.0.1:8001/docs/oauth2-redirect"
    params = {
        "client_id": "qe-browser",
        "response_type": "code",
        "scope": "openid",
        "redirect_uri": redirect,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    with httpx.Client(timeout=10, trust_env=False) as client:
        login = client.get(settings.issuer + "/protocol/openid-connect/auth?" + urlencode(params))
        assert login.status_code == 200
        # Browsers allow Secure cookies on trusted loopback origins. http.cookiejar
        # does not implement that exception; emulate it only in this local flow test.
        assert urlsplit(settings.issuer).hostname == "127.0.0.1"
        for cookie in client.cookies.jar:
            cookie.secure = False
        parser = LoginForm()
        parser.feed(login.text)
        assert parser.action.startswith(settings.issuer + "/")
        result = client.post(
            parser.action, data={"username": username, "password": password.get_secret_value()}
        )
        assert result.status_code == 302, "local provider rejected synthetic browser sign-in"
        location = result.headers["location"]
        assert location.startswith(redirect + "?")
        query = parse_qs(urlsplit(location).query)
        assert query["state"] == [state]
        exchange = client.post(
            settings.issuer + "/protocol/openid-connect/token",
            data={
                "grant_type": "authorization_code",
                "client_id": "qe-browser",
                "redirect_uri": redirect,
                "code": query["code"][0],
                "code_verifier": verifier,
            },
        )
        assert exchange.status_code == 200
        token: str = exchange.json()["access_token"]
        return token


@pytest.mark.parametrize(
    "role,permission,expected",
    [
        ("viewer", "execute", 403),
        ("executor", "execute", 204),
        ("executor", "publish", 403),
        ("author", "publish", 204),
        ("admin", "manage_targets", 204),
    ],
)
def test_real_browser_identity(
    provider: tuple[AuthSettings, DemoCredentials],
    api: TestClient,
    role: str,
    permission: str,
    expected: int,
) -> None:
    settings, credentials = provider
    username = "demo-" + role
    token = human_token(settings, username, credentials.users[username])
    headers = {"Authorization": "Bearer " + token}
    response = api.get("/api/v1/projects/lumen-demo/identity", headers=headers)
    assert response.status_code == 200
    assert response.json()["roles"] == [role]
    assert response.json()["kind"] == "human"
    assert (
        api.get("/api/v1/projects/lumen-demo/access/" + permission, headers=headers).status_code
        == expected
    )
    assert api.get("/api/v1/projects/other/identity", headers=headers).status_code == 403


def test_real_service_identity(
    provider: tuple[AuthSettings, DemoCredentials], api: TestClient
) -> None:
    settings, credentials = provider
    with httpx.Client(timeout=10, trust_env=False) as client:
        response = client.post(
            settings.issuer + "/protocol/openid-connect/token",
            data={
                "grant_type": "client_credentials",
                "client_id": "qe-ci",
                "client_secret": credentials.ci_client_secret.get_secret_value(),
            },
        )
    assert response.status_code == 200
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    identity = api.get("/api/v1/projects/lumen-demo/identity", headers=headers)
    assert identity.status_code == 200
    assert identity.json()["kind"] == "ci"
    assert identity.json()["permissions"] == ["ingest"]
    assert (
        api.get("/api/v1/projects/lumen-demo/access/manage_targets", headers=headers).status_code
        == 403
    )
