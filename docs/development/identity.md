# Local identity development

This guide covers the Keycloak access-token boundary. Plan publication and frozen run creation
are covered in publication.md and runs.md; manual result APIs are covered in attempts.md.
M0 startup still works with auth disabled; protected
identity routes require credentials and fail closed. No identity is inferred from request
JSON, cookies, X-User/X-Roles headers, or an API demo switch.

## Start local sign-in

From the repository root, with Docker running:

```bash
uv sync --locked --python 3.12
# Run once. It refuses to overwrite an existing directory or credentials.
uv run python scripts/prepare_identity.py
source .local/identity/env.sh
docker compose -f compose.yaml -f compose.identity.yaml --profile identity up -d --wait --wait-timeout 180 keycloak
# Compose waits for readiness. This URL should then return discovery JSON:
curl --fail http://127.0.0.1:58080/realms/qe-local/.well-known/openid-configuration

# Load the existing database settings; do not overwrite .env.
set -a; source .env; set +a
source .local/identity/env.sh
uv run uvicorn qe_platform.api:app --host 127.0.0.1 --port 8001 --no-access-log
```

Stop an older API process with Ctrl+C before starting the newly configured one. Restart is
required to change auth configuration. Use `127.0.0.1` consistently; `localhost` is a distinct
OIDC issuer and redirect origin. If 58080 is occupied, generate a new local setup using
`--port PORT` before the first startup. `--api-port PORT` changes the allowed Swagger callback.
Existing directories are never overwritten by the generator.

Open `http://127.0.0.1:8001/docs`, click **Authorize**, and use client `qe-browser` with scope
`openid`. Leave client secret empty. The provider sign-in form accepts `demo-viewer`,
`demo-executor`, `demo-author`, or `demo-admin`; retrieve that account's generated password by
opening `.local/identity/credentials.json` locally. Credentials are private files, never
checked in or printed by the setup script. Keycloak's separate bootstrap admin is
`local-admin`; its generated password is in `.local/identity/keycloak.env`. This is an
isolated local realm, not the production configuration.

For guided execution, prefer [the web workspace](execution-ui.md); it supplies the client and
callback automatically. Swagger remains available for development/admin API operations.

## Swagger sign-in troubleshooting

Use Swagger at http://127.0.0.1:8001/docs as the entry point. The OAuth client ID is
`qe-browser`, its client secret is empty, and the scope is `openid`. The username
`demo-author` or `demo-executor` belongs in the subsequent Keycloak login form, not the
client ID field. The login URL must contain `/realms/qe-local/`. The `/admin/` console
uses the master realm and separate bootstrap admin; application demo users cannot log in there.
The account console is not needed for API authorization.

Swagger's Logout clears its token but may retain the provider's browser session. To test a
different role, use a separate private browser session and open Swagger there, then sign in
with that role's username. Use a regular Chrome/Firefox window when the editor's embedded
browser has callback problems. An Authorized label alone does not verify current role or
unexpired access; use the project identity route below to confirm before writes.

For `invalid_grant: Code not valid`, close stale login and oauth2-redirect tabs, reload the
plain `/docs` address, and start one new authorization. Keycloak logs can distinguish a
reused code from other failures. Do not refresh or reuse a callback URL; codes are one-time.
For a later API 401, authorize again for a fresh token. Keep the same run submission UUID or
attempt key/body when retrying an uncertain write. Do not reset databases or identity volumes.

Local realm passwords are in `.local/identity/credentials.json`; copy only the password,
without quotes. Do not share this file, bearer tokens or full generated Curl requests.

Try these routes in Swagger after sign-in:

- `GET /api/v1/projects/lumen-demo/identity`: verified issuer, subject, kind and permissions.
- `GET /api/v1/projects/lumen-demo/access/execute`: 204 for executor/admin, 403 for viewer/author.
- `GET /api/v1/projects/lumen-demo/access/publish`: 204 for author/admin, 403 for executor/viewer.
- The `access` route is a permission check only; it does not publish or execute anything.

Anonymous calls return 401 with a Bearer challenge. Valid identities outside a project's
membership return 403. Invalid credentials return 401; disabled/unavailable identity returns
503 for requests supplying credentials. Health remains public. `/ready` still checks database
migration readiness, not provider availability. Publication, target registration and run creation
are authenticated author/admin operations.

## Machine credentials and permission model

The `qe-ci` service account uses client credentials and the generated `ci_client_secret`.
The real-provider test exercises it without printing tokens. CI needs both project membership
(`lumen-demo:ci_ingest` under the qe-api client roles) and the `attempts:ingest` scope; it cannot
publish, execute manually, or manage targets. Human roles cannot grant machine permissions.
Issuance, secret rotation and revocation are owned by Keycloak, not by a platform password DB.
Do not put secrets or access tokens in CLI arguments, Git, screenshots or issue reports.

Roles are provider-admin-managed client roles: `PROJECT:viewer`, `PROJECT:executor`,
`PROJECT:author`, `PROJECT:reviewer`, `PROJECT:admin`. Roles are independent capabilities;
author does not automatically execute. The API reads only signed qe-api resource roles, never
self-editable profile attributes. A role assignment is a project grant, not proof that a
business project record exists; upcoming business services must also validate resource existence.

## Verification and shutdown

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest -q
source .local/identity/env.sh
QE_TEST_KEYCLOAK=1 uv run pytest tests/test_keycloak.py -q
# Stop only the optional local provider; preserve its data.
docker compose -f compose.yaml -f compose.identity.yaml --profile identity stop keycloak
```

The default suite uses generated RSA keys and tests real signature verification, required
claims, invalid algorithms/signatures, key rotation, cross-project checks, anonymous write
rejection, provider failure and CI limits. A test-only write route proves the shared dependency
rejects unauthorized writes; it is never registered by the product app. The opt-in suite
performs real authorization-code/S256 exchanges for four roles and real machine issuance.
Its HTTP test client emulates browser loopback handling for Secure cookies; deployed cookie
security is not disabled. CI starts the pinned provider image and runs this suite.

Keycloak imports only absent realms on startup. Editing generated realm JSON does not update
an existing realm/volume. Use the local provider admin console for role/credential changes.
If rebuilding the local identity store, preserve anything needed and deliberately reset only
its identity volume; do not delete the PostgreSQL volume. No reset runs automatically.

## Deployment boundary

Auth is off by default. Enable it explicitly using `QE_AUTH_ENABLED=true`,
`QE_AUTH_ENVIRONMENT=production`, `QE_AUTH_ISSUER=https://.../realms/...`,
`QE_AUTH_AUDIENCE=qe-api`, plus JSON arrays `QE_AUTH_HUMAN_CLIENT_IDS` and
`QE_AUTH_CI_CLIENT_IDS` if using different clients. Startup rejects HTTP or loopback production
issuers, overlapping client allowlists, and invalid issuer URLs. Development mode accepts a
loopback HTTP issuer and rejects protected requests from non-loopback clients or public hosts.
Do not expose a loopback development API through a proxy/tunnel; production must use an
independently configured HTTPS provider. Never deploy Keycloak `start-dev` or these local users.

RS256 verification pins issuer, audience, client allowlists and required exp/iat/sub claims.
JWKS come only from the configured provider certificate endpoint, with a 3-second timeout and
5-minute key-set cache; unknown key IDs trigger refresh. Token header URLs are ignored. Access
tokens last 5 minutes in the local realm. Cached valid signatures may remain usable during
provider downtime; role/credential revocation takes effect no later than token expiry. Use
introspection/shorter lifetimes if later deployment requires immediate revocation.

Swagger uses authorization code + S256 PKCE, keeps bearer authorization in page memory and
does not persist it. The API sets no login cookies, so there is no cookie-authenticated write
path requiring API CSRF tokens in this increment. Before the actual execution browser app,
choose an established OIDC browser/session client, review XSS/state/nonce/logout handling and
add CSRF defenses if adopting a backend cookie session. Swagger is a development tool, not
that execution UI. Rate limiting and hardened provider deployment remain deployment tasks.

## Startup troubleshooting

Use both Compose files for local commands so PostgreSQL is recognized as part of the same
project. Do not use `--remove-orphans`: that could remove the database container. The optional
identity service has an internal readiness check; `up --wait` waits until it is healthy.

If discovery is unreachable, inspect the service before retrying curl:

```bash
docker compose -f compose.yaml -f compose.identity.yaml --profile identity ps -a
docker compose -f compose.yaml -f compose.identity.yaml --profile identity logs --tail=100 keycloak
```

An `exec format error` means the process never started. Check image/host architecture and
image integrity; on this development machine a damaged cached image had a zero-byte Bash
executable. Replacing only the failed Keycloak container and cached image restored it. Do not
reset Docker, prune unrelated images, or delete volumes as a routine troubleshooting step.
