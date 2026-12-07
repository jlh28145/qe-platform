# M3 local portfolio packaging increment

Date: 2026-11-27. Follows publication CLI commit `aaf672b`.

Added isolated `compose.demo.yaml`, a private no-overwrite setup generator, real-PKCE API verifier,
read-only Chromium recording script, complete setup/walkthrough/stop-resume guide and ADR-0020.
The new docker-demo CI job builds and verifies the real packaged stack. Hosted execution of that
job remains pending push; local equivalents have passed. The baseline architecture documents
remain preserved and the documentation index links current implemented workflows.

The stack has independent credentials, ports 58101/58180 and volumes. Its synthetic committed
source is mounted read-only. Startup runs migrations before readiness and supplies Keycloak's
private import through a one-shot no-network copy job supporting differing host/container UIDs.
API/proxy share the provider network namespace to resolve the same loopback issuer. API listens
only on namespace loopback, proxy publishes only host loopback, and existing development origin,
verified-token and project authorization checks are unchanged. Forwarded-address trust is disabled.
This is local demonstration packaging, not production deployment or proof of Docker Desktop support.

Verification:

- Full suite: **318 passed**, one existing upstream TestClient deprecation warning, 110.95 seconds.
  PostgreSQL, actual Keycloak and all eight Chromium scenarios were enabled.
- Ruff lint/format, strict mypy, TypeScript and Prettier passed. Compose config validation and the
  actual container build/start/readiness sequence passed.
- Packaged API verification passed: PKCE authentication, anonymous publication denial, publication
  replay, two independently frozen contexts, exact manual retry, matched JUnit import, retained
  failed gate after passing retest, historical/current report digests and Markdown export.
- Stop/up retained credentials, exact revision-4 report digest and original fail/pass decisions.
- A real Chromium recording completed after restart, with private WebM, screenshots and Markdown
  report under `.local/docker-demo/recording`. Gate-history screenshot was visually reviewed.
- All new runtime writes went to the isolated demo or disposable test schemas. Existing developer
  database/history was not used for demo seeding. The demo stays running; test-only database stops.

REL-05 now has a reproducible local Docker demo and recorded tour. The recording stays private
and untracked until an operator reviews/shares it. Production hosting, TLS/secrets/runtime-role
hardening, independent usability studies and P1 evidence upload/alignment remain separate work.
