# M1 increment 1: identity boundary

Implemented on `feat/m1-identity-boundary`; M0 remains the baseline. This increment selects
Keycloak, verifies access tokens, enforces project role/scope boundaries and exposes read-only
identity/capability checks. Publication, runs, execution UI and evidence remain subsequent work.
See ADR-0009 and `docs/development/identity.md` for decisions and exact setup commands.

## Verification — 2026-11-14

- Full Python 3.12 suite with real-provider tests enabled: **78 passed, 1 skipped**.
  The skipped test is the PostgreSQL migration integration test; no DB schema changed.
- Ruff lint/format and strict mypy for src/tests/scripts passed (22 source files).
- Original YAML fixtures validated; the M0 smoke plan digest is unchanged.
- Source distribution and wheel built successfully.
- Real Keycloak 26.8.2 tested: four human roles via authorization-code/S256 PKCE and
  the machine client via client credentials, including fresh realm import and project denial.
- Real installed Chrome completed synthetic executor sign-in, PKCE code exchange and API
  signature/identity verification. This supplementary browser smoke used temporary Playwright
  tooling; no browser dependency was added to the project.
- Docker's socket became unavailable in the execution environment. Instead, official Keycloak
  and Java distributions were run on loopback under /tmp for live verification. Compose config
  validates, but the identity container itself was not successfully exercised locally.
- A dedicated GitHub Actions job provisions the pinned Keycloak image and runs the provider
  integration suite. Hosted CI and deployment have not been run.
- One pre-existing upstream Starlette/httpx test-client deprecation warning remains.
- Generated local credentials and realm data are private/ignored and excluded from Docker context.
  Temporary native provider was stopped after verification; no user database or service was reset.

## Next increment

Add verified Git-commit resolution and transactional immutable plan publication. Require the
shared verified identity dependency and the application authorization policy, then test
concurrent version allocation, immutable historical content and retry conflicts in PostgreSQL.
The future manual UI still needs its own browser OIDC/session integration and security review;
Swagger sign-in is a development aid, not that UI.

## Docker startup verification — 2026-11-15

Resolved the local container failure: the cached Keycloak image contained a zero-byte Bash
executable and exited with `exec format error`. Architecture matched the host. Replacing only
the failed Keycloak container and cached image with a fresh copy of the same official image
restored execution; identity and PostgreSQL volumes were preserved.

Added a management-port readiness health check and `up --wait` to local/CI startup. Local docs
now use both Compose files to recognize PostgreSQL and avoid misleading orphan warnings.
Docker Keycloak is healthy, discovery returns HTTP 200, and all six real-provider role/scope
integration tests pass against the container. Ruff lint/format and strict mypy also pass.
This resolves the earlier local container verification limitation. No unrelated services or
volumes were removed or reset.
