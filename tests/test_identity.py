import json
import time
from collections.abc import Iterator
from typing import Annotated, Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends
from fastapi.testclient import TestClient
from jwt.exceptions import PyJWKClientConnectionError
from pydantic import ValidationError

from qe_platform.api import create_app
from qe_platform.identity.config import AuthSettings
from qe_platform.identity.http import (
    authentication_dependency,
    project_principal,
    require_action,
)
from qe_platform.identity.tokens import TokenVerifier, VerifiedIdentity

ISSUER = "http://127.0.0.1:58080/realms/qe-local"
PROJECT = "/api/v1/projects/lumen-demo"


@pytest.fixture()
def settings() -> AuthSettings:
    return AuthSettings(enabled=True, environment="development", issuer=ISSUER)


@pytest.fixture()
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def claims(role: str = "executor", **updates: Any) -> dict[str, Any]:
    now = int(time.time())
    return {
        "iss": ISSUER,
        "sub": "synthetic-human",
        "aud": "qe-api",
        "azp": "qe-browser",
        "typ": "Bearer",
        "iat": now,
        "exp": now + 300,
        "resource_access": {"qe-api": {"roles": ["lumen-demo:" + role]}},
        "scope": "openid",
        **updates,
    }


def sign(key: rsa.RSAPrivateKey, payload: dict[str, Any], kid: str = "test-key") -> str:
    return jwt.encode(payload, key, algorithm="RS256", headers={"kid": kid})


def jwk(key: rsa.RSAPrivateKey, kid: str = "test-key") -> dict[str, Any]:
    return {
        **json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())),
        "kid": kid,
        "use": "sig",
        "alg": "RS256",
    }


@pytest.fixture()
def client(
    settings: AuthSettings, key: rsa.RSAPrivateKey, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    app = create_app(settings)
    verifier = app.state.token_verifier
    monkeypatch.setattr(verifier.jwks, "fetch_data", lambda: {"keys": [jwk(key)]})
    # Real HTTP dependency on a test-only write route; no product write feature is invented.
    authenticate = authentication_dependency(settings, verifier)

    @app.post("/test/projects/{project}/{action}", status_code=204)
    def protected_write(
        project: str, action: str, actor: Annotated[VerifiedIdentity, Depends(authenticate)]
    ) -> None:
        from typing import cast

        from qe_platform.identity.policy import Action

        require_action(project_principal(actor, project), cast(Action, action), project)

    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as test_client:
        yield test_client


@pytest.mark.parametrize(
    "role,action,status",
    [
        ("viewer", "execute", 403),
        ("viewer", "publish", 403),
        ("executor", "execute", 204),
        ("executor", "publish", 403),
        ("author", "publish", 204),
        ("author", "execute", 403),
        ("reviewer", "execute", 403),
        ("admin", "manage_targets", 204),
    ],
)
def test_verified_role_matrix(
    client: TestClient, key: rsa.RSAPrivateKey, role: str, action: str, status: int
) -> None:
    headers = {"Authorization": "Bearer " + sign(key, claims(role))}
    assert client.get(PROJECT + "/access/" + action, headers=headers).status_code == status
    assert client.post("/test/projects/lumen-demo/" + action, headers=headers).status_code == status
    identity = client.get(PROJECT + "/identity", headers=headers)
    assert identity.status_code == 200
    assert identity.json()["subject"] == "synthetic-human"
    assert identity.json()["issuer"] == ISSUER
    assert identity.json()["roles"] == [role]
    assert client.get("/api/v1/projects/other/identity", headers=headers).status_code == 403


def test_anonymous_and_spoofed_identity(client: TestClient) -> None:
    for headers in [
        {},
        {"X-User": "admin", "X-Roles": "admin"},
        {"Authorization": "Basic anything"},
        {"Authorization": "Bearer garbage"},
    ]:
        response = client.post(
            "/test/projects/lumen-demo/publish",
            headers=headers,
            json={"subject": "admin", "roles": ["admin"]},
        )
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize(
    "updates",
    [
        {"iss": "https://attacker.invalid"},
        {"aud": "other-api"},
        {"exp": 1},
        {"iat": 9999999999},
        {"nbf": 9999999999},
        {"sub": ""},
        {"sub": 1},
        {"typ": "ID"},
        {"azp": "untrusted-client"},
        {"iat": "1"},
        {"exp": True},
        {"azp": []},
        {"resource_access": []},
        {"resource_access": {"qe-api": {"roles": "admin"}}},
        {"resource_access": {"qe-api": {"roles": [1]}}},
        {"scope": []},
    ],
)
def test_invalid_claims(
    client: TestClient, key: rsa.RSAPrivateKey, updates: dict[str, Any]
) -> None:
    response = client.get(
        PROJECT + "/identity", headers={"Authorization": "Bearer " + sign(key, claims(**updates))}
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid access token"}


@pytest.mark.parametrize("field", ["sub", "exp", "iat", "aud", "iss", "azp"])
def test_missing_claims(client: TestClient, key: rsa.RSAPrivateKey, field: str) -> None:
    payload = claims()
    del payload[field]
    assert (
        client.get(
            PROJECT + "/identity", headers={"Authorization": "Bearer " + sign(key, payload)}
        ).status_code
        == 401
    )


def test_signature_and_algorithm(client: TestClient, key: rsa.RSAPrivateKey) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tokens = [
        sign(other, claims()),
        sign(key, claims(), "unknown-key"),
        jwt.encode(
            claims(),
            "fictional-test-secret-at-least-32-bytes",
            algorithm="HS256",
            headers={"kid": "test-key"},
        ),
        jwt.encode(claims(), "", algorithm="none"),
        "x" * 16385,
        jwt.encode(claims(), key, algorithm="RS256"),
        jwt.encode(
            claims(),
            key,
            algorithm="RS256",
            headers={"kid": "test-key", "crit": ["unhandled-extension"]},
        ),
    ]
    for token in tokens:
        assert (
            client.get(
                PROJECT + "/identity", headers={"Authorization": "Bearer " + token}
            ).status_code
            == 401
        )


def test_ci_has_separate_scope_and_membership(client: TestClient, key: rsa.RSAPrivateKey) -> None:
    machine = claims("ci_ingest", azp="qe-ci", sub="synthetic-service", scope="attempts:ingest")
    headers = {"Authorization": "Bearer " + sign(key, machine)}
    assert client.get(PROJECT + "/identity", headers=headers).json()["kind"] == "ci"
    assert client.post("/test/projects/lumen-demo/ingest", headers=headers).status_code == 204
    for action in ["publish", "execute", "manage_targets"]:
        assert (
            client.post("/test/projects/lumen-demo/" + action, headers=headers).status_code == 403
        )
    no_scope = {**machine, "scope": "openid"}
    assert (
        client.get(
            PROJECT + "/access/ingest", headers={"Authorization": "Bearer " + sign(key, no_scope)}
        ).status_code
        == 403
    )
    human_roles = claims("admin", azp="qe-ci", scope="attempts:ingest")
    assert (
        client.get(
            PROJECT + "/identity", headers={"Authorization": "Bearer " + sign(key, human_roles)}
        ).status_code
        == 403
    )
    no_membership = claims("admin", resource_access={})
    assert (
        client.get(
            PROJECT + "/identity", headers={"Authorization": "Bearer " + sign(key, no_membership)}
        ).status_code
        == 403
    )


def test_key_rotation(
    settings: AuthSettings, key: rsa.RSAPrivateKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    verifier = TokenVerifier(settings)
    second = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    responses = iter([{"keys": [jwk(key)]}, {"keys": [jwk(second, "rotated-key")]}])
    monkeypatch.setattr(verifier.jwks, "fetch_data", lambda: next(responses))
    assert verifier.verify(sign(second, claims(), "rotated-key")).subject == "synthetic-human"


def test_provider_failure_is_closed(
    settings: AuthSettings, key: rsa.RSAPrivateKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(settings)

    def unavailable() -> None:
        raise PyJWKClientConnectionError("private transport details")

    monkeypatch.setattr(app.state.token_verifier.jwks, "fetch_data", unavailable)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        response = client.get(
            PROJECT + "/identity", headers={"Authorization": "Bearer " + sign(key, claims())}
        )
        assert response.status_code == 503
        assert "private" not in response.text
        assert client.get("/health").status_code == 200


def test_disabled_auth_fails_closed() -> None:
    with TestClient(create_app(AuthSettings(enabled=False))) as client:
        assert client.get(PROJECT + "/identity").status_code == 401
        assert (
            client.get(
                PROJECT + "/identity", headers={"Authorization": "Bearer anything"}
            ).status_code
            == 503
        )


@pytest.mark.parametrize(
    "updates",
    [
        {"issuer": "http://example.invalid/realms/demo"},
        {"issuer": ISSUER, "environment": "production"},
        {"issuer": "https://127.0.0.1/realm", "environment": "production"},
        {"issuer": "https://127.0.0.2/realm", "environment": "production"},
        {"issuer": ISSUER + "/"},
        {"issuer": ISSUER + "?query=1"},
        {"issuer": "http://user:secret@127.0.0.1/realm"},
        {"ci_client_ids": ["qe-browser"]},
    ],
)
def test_unsafe_configuration(updates: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        AuthSettings(**{"enabled": True, "environment": "development", "issuer": ISSUER, **updates})


def test_production_configuration() -> None:
    assert AuthSettings(
        enabled=True, environment="production", issuer="https://identity.example.invalid/realms/qe"
    ).enabled


@pytest.mark.parametrize(
    "base_url,remote",
    [
        ("http://public.example.invalid", "127.0.0.1"),
        ("http://127.0.0.1", "192.0.2.9"),
    ],
)
def test_development_rejects_remote(settings: AuthSettings, base_url: str, remote: str) -> None:
    with TestClient(create_app(settings), base_url=base_url, client=(remote, 50000)) as client:
        response = client.get(PROJECT + "/identity", headers={"Authorization": "Bearer anything"})
        assert response.status_code == 403


def test_invalid_provider_keys_fail_closed(
    settings: AuthSettings, key: rsa.RSAPrivateKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(settings)
    monkeypatch.setattr(app.state.token_verifier.jwks, "fetch_data", lambda: {"keys": []})
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        response = client.get(
            PROJECT + "/identity", headers={"Authorization": "Bearer " + sign(key, claims())}
        )
        assert response.status_code == 503


def test_untrusted_jwks_header_is_not_used(client: TestClient, key: rsa.RSAPrivateKey) -> None:
    token = jwt.encode(
        claims(),
        key,
        algorithm="RS256",
        headers={"kid": "test-key", "jku": "https://attacker.invalid/keys.json"},
    )
    assert (
        client.get(PROJECT + "/identity", headers={"Authorization": "Bearer " + token}).status_code
        == 200
    )
