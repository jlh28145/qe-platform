# ADR-0007: Human identity through OIDC; scoped CI credentials

- **Status:** Proposed: confirm identity-provider demo approach before implementation
- **Date:** 2026-11-14

## Context

Non-engineer operators must save results without Git access. Every write needs attribution; users may not have developer accounts.

## Decision proposal

Use an established OpenID Connect provider for deployed human authentication and mapped per-project roles (`viewer`, `executor`, `author/reviewer`, `admin`). Authenticate CI ingestion with separately issued scoped machine credentials. All authorization is enforced server-side by application service, not only button visibility.

For local development, allow seeded synthetic demo identities only in an explicitly enabled **loopback-only** mode that fails closed on non-local deployment; preferably exercise real OIDC with an optional development provider for integration tests. Do not build a password database or ship hardcoded secrets.

## Alternatives

- **GitHub login only:** fails the non-engineer/pilot usability requirement for users without GitHub accounts.
- **Homegrown user/password system:** substantial unnecessary security and support work.
- **No auth for MVP:** contradicts attributable, controlled execution history.

## Consequences and validation

- Local setup needs a usable identity-provider story; validate it early.
- Test anonymous write denial; executor cannot publish a plan; viewer cannot record attempts; CI cannot mutate asset inventory.
- Cookie-based browser sessions require CSRF defenses, secure cookie configuration and session expiration.
