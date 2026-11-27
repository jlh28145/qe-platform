# ADR-0020: Isolated local Docker portfolio demo

Status: accepted for the local REL-05 packaging increment, 2026-11-27.

Provide an opt-in Compose file with an independent project name, generated private credentials,
PostgreSQL/Keycloak volumes, committed synthetic Git source, migration job and health checks.
Defaults use ports 58101/58180 so existing developer application data remains separate. Inputs
are never automatically replaced and verification creates new synthetic runs rather than
mutating an operator's pre-existing run. The generator and verifier require host uv/Python/Git;
application/web builds and runtime live in containers. This is not production deployment.

OIDC issuer identity must match what browsers and the API verify. Keycloak listens on its public
loopback issuer port within a network namespace shared with API and proxy. Docker NAT changes
incoming client addresses, so the API binds only to namespace loopback and a small nginx proxy
forwards requests there. The proxy is published only on host loopback, preserves the Host header,
strips forwarded-address/protocol headers and disables query logging. Uvicorn does not trust
proxy headers. No development-origin checks or token verification rules are relaxed. The private
Docker network and Docker administrators are part of this local trust boundary; untrusted
containers must not join it. All components remain authenticated and data access is project-scoped.

A one-shot root identity-input container with no network copies the private realm file into a
volume and assigns UID 1000 ownership for Keycloak; the source file remains host-private. The API
uses host UID/GID for a read-only synthetic source bind mount. PostgreSQL has no published host port.
API/proxy startup waits for dependencies and readiness, and migration failures prevent startup.
Use Compose up for namespace dependency recreation, not an isolated Keycloak restart.

A dedicated CI job builds/starts this actual stack and verifies publication replay, manual
idempotency/retest, JUnit import, immutable gate history, independent contexts and report digests
through the authenticated API. An optional read-only Chromium recording script creates private
WebM/screenshots/Markdown artifacts for a human-reviewed portfolio demonstration. These outputs
are deliberately ignored by Git. Linux Docker is verified; other Docker/filesystem-sharing
platforms and production operational hardening remain unverified.
