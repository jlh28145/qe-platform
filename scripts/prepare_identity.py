"""Generate local-only Keycloak fixtures; never print credentials or replace existing state."""

import argparse
import json
import os
import secrets
from pathlib import Path


def prepare(directory: Path, port: int, api_port: int) -> None:
    if not 1024 <= port <= 65535 or not 1024 <= api_port <= 65535:
        raise ValueError("use unprivileged ports between 1024 and 65535")
    directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    passwords = {
        role: secrets.token_urlsafe(24) for role in ("viewer", "executor", "author", "admin")
    }
    ci_secret = secrets.token_urlsafe(32)
    admin_password = secrets.token_urlsafe(32)
    audience = {
        "name": "qe-api-audience",
        "protocol": "openid-connect",
        "protocolMapper": "oidc-audience-mapper",
        "config": {
            "included.client.audience": "qe-api",
            "access.token.claim": "true",
            "id.token.claim": "false",
        },
    }
    roles_mapper = {
        "name": "qe-project-roles",
        "protocol": "openid-connect",
        "protocolMapper": "oidc-usermodel-client-role-mapper",
        "config": {
            "usermodel.clientRoleMapping.clientId": "qe-api",
            "claim.name": "resource_access.qe-api.roles",
            "jsonType.label": "String",
            "multivalued": "true",
            "access.token.claim": "true",
            "id.token.claim": "false",
        },
    }
    subject_mapper = {
        "name": "qe-subject",
        "protocol": "openid-connect",
        "protocolMapper": "oidc-sub-mapper",
        "config": {"access.token.claim": "true", "id.token.claim": "true"},
    }
    common = {
        "protocol": "openid-connect",
        "fullScopeAllowed": True,
        "protocolMappers": [audience, roles_mapper, subject_mapper],
        "directAccessGrantsEnabled": False,
        "implicitFlowEnabled": False,
    }
    realm = {
        "realm": "qe-local",
        "enabled": True,
        "sslRequired": "none",
        "registrationAllowed": False,
        "resetPasswordAllowed": False,
        "accessTokenLifespan": 300,
        "roles": {
            "client": {
                "qe-api": [
                    {"name": "lumen-demo:" + role}
                    for role in ("viewer", "executor", "author", "reviewer", "admin", "ci_ingest")
                ]
            }
        },
        "clientScopes": [
            {
                "name": "attempts:ingest",
                "protocol": "openid-connect",
                "attributes": {"include.in.token.scope": "true"},
            }
        ],
        "clients": [
            {"clientId": "qe-api", "protocol": "openid-connect", "bearerOnly": True},
            {
                **common,
                "clientId": "qe-browser",
                "publicClient": True,
                "standardFlowEnabled": True,
                "serviceAccountsEnabled": False,
                "redirectUris": [
                    f"http://127.0.0.1:{api_port}/docs/oauth2-redirect",
                    f"http://127.0.0.1:{api_port}/ui/callback",
                ],
                "webOrigins": [f"http://127.0.0.1:{api_port}"],
                "attributes": {
                    "pkce.code.challenge.method": "S256",
                    "post.logout.redirect.uris": f"http://127.0.0.1:{api_port}/ui/signed-out",
                },
            },
            {
                **common,
                "clientId": "qe-ci",
                "publicClient": False,
                "secret": ci_secret,
                "standardFlowEnabled": False,
                "serviceAccountsEnabled": True,
                "defaultClientScopes": ["attempts:ingest"],
            },
        ],
        "users": [
            {
                "username": "demo-" + role,
                "enabled": True,
                "firstName": "Synthetic",
                "lastName": role.title(),
                "email": role + "@example.invalid",
                "emailVerified": True,
                "credentials": [{"type": "password", "value": password, "temporary": False}],
                "clientRoles": {"qe-api": ["lumen-demo:" + role]},
            }
            for role, password in passwords.items()
        ]
        + [
            {
                "username": "service-account-qe-ci",
                "enabled": True,
                "serviceAccountClientId": "qe-ci",
                "clientRoles": {"qe-api": ["lumen-demo:ci_ingest"]},
            }
        ],
    }
    files = {
        "qe-local-realm.json": json.dumps(realm, indent=2) + "\n",
        "credentials.json": json.dumps(
            {
                "users": {"demo-" + role: password for role, password in passwords.items()},
                "ci_client_secret": ci_secret,
            },
            indent=2,
        )
        + "\n",
        "keycloak.env": "KC_BOOTSTRAP_ADMIN_USERNAME=local-admin\n"
        + f"KC_BOOTSTRAP_ADMIN_PASSWORD={admin_password}\n",
        "env.sh": f"export QE_IDP_PORT={port}\n"
        + "export QE_AUTH_ENABLED=true\n"
        + "export QE_AUTH_ENVIRONMENT=development\n"
        + f"export QE_AUTH_ISSUER=http://127.0.0.1:{port}/realms/qe-local\n"
        + "export QE_AUTH_AUDIENCE=qe-api\n",
    }
    for name, value in files.items():
        path = directory / name
        with path.open("x", encoding="utf-8") as stream:
            os.chmod(path, 0o600)
            stream.write(value)
    print(f"Local identity configuration generated in {directory}; credentials were not printed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(".local/identity"))
    parser.add_argument("--port", type=int, default=58080)
    parser.add_argument("--api-port", type=int, default=8001)
    args = parser.parse_args()
    try:
        prepare(args.directory, args.port, args.api_port)
    except (ValueError, FileExistsError) as exc:
        parser.exit(1, f"{exc}; existing identity data will not be overwritten.\n")
