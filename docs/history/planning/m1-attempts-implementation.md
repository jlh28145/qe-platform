# M1 manual attempt backend increment

Date: 2026-11-26. The prior frozen-run increment is committed as d8fe790. This increment adds
the execution backend; M1 as a whole is still in progress.

## Implemented behavior

- Manual attempt submission and bounded revision-paginated history APIs, with verified human
  actor attribution and preserved observations. Retests append rather than replace history.
- Run revision/status and latest case outcome/count projection; reads stay consistent with a
  captured revision even when another attempt commits during projection.
- Author/admin completion and cancellation. Completion requires outcomes for all cases;
  cancellation preserves unexecuted cases. Terminal runs reject new writes.
- UUID delivery keys, original receipt replay, actor/input conflict detection, explicit expected
  revision and serialized concurrent writes. Client times never determine current outcomes.
- Explicit frozen run-target selection for every attempt on a run with targets; composite
  foreign keys reject cases/targets owned by another run. Software-only runs remain supported.
- Migration 0004 with append-only event/payload tables, deferred aggregate validation, content
  digest checks, sequencing, closure and immutable UPDATE/DELETE/TRUNCATE guards. Previous run,
  context, Git publication and profile contracts are preserved.
- Local Swagger walkthrough and ADR-0012 describe semantics and remaining policy decisions.

## Verification

- Full suite with real disposable PostgreSQL and local Keycloak: **218 passed**, one upstream
  Starlette/httpx TestClient deprecation warning. No failed or skipped tests in that run.
- Ruff checks/format and mypy (55 source files) passed.
- Locked dependency package build produced both source distribution and wheel.
- Docker image built successfully; container health/readiness returned 200 against migrated
  disposable PostgreSQL and OpenAPI exposed attempt/history/completion/cancellation routes.
  Task-owned API and PostgreSQL smoke services were stopped afterward; Keycloak was retained.
- Original synthetic examples validate; qe-snapshot-v1 hash remains
  sha256:7a61c68130a13ec3d3045726c840e88c45fd1bd80f2d150ccca13bb6b5267205.
- Negative checks include spoofed/anonymous/CI identities, missing reasons, invalid target/case,
  conflicting retries, stale concurrent attempts, cancellation races, raw SQL history mutation,
  missing/mismatched event payload, malformed closure content and populated rollback/re-upgrade.
- Migration tests use disposable isolated schemas and a new test database. Personal/demo run
  history was not migrated or reset by these checks.

## Setup and next increment

Use README setup, local identity instructions and docs/development/attempts.md. Apply
`uv run alembic upgrade head` to your configured local application database before using the
new routes; readiness requires 0004. Back up first if you have history. Downgrade to 0003
retains baselines but deletes attempts and closure events; re-upgrade cannot restore those.

Next build the authenticated manual execution browser screen over these APIs: show the frozen
build/target configuration, choose a run-case/target, record outcomes, refresh stale revisions,
show immutable retests and close runs with the proper role. Evidence references/synchronization,
automated ingestion, case-by-target coverage, run reopening/corrections, runtime database role
separation and deployment remain future work. The current projection is latest result per
run-case across targets, and completion is a recording check rather than a release gate.

This increment is recorded in the feature branch's implementation commit. All new
fixtures and narrative examples are original synthetic content.

## Direct handoff verification

Expanded the real-Keycloak HTTP integration check to record a failed attempt, replay its
original receipt, reject stale revision and author-only result writes, append a successful
retest and second case, complete as author, preserve all three historical attempts and reject
late writes while permitting the original receipt retry. The provider login helper uses the
browser authorization-code/PKCE flow and generated credentials without printing tokens.
These tests use a fresh disposable database; the user's Run A is left unchanged. This checks
the backend/provider boundary, not the editor's embedded Swagger popup behavior. Troubleshooting
for the observed realm/client confusion, expired tokens and reused codes is in identity.md.

Repeat full verification after these additions: **218 passed** in 46.74 seconds, with only
the existing TestClient deprecation warning. Ruff, formatting and mypy passed.
