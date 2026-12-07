# M1 increment 3: frozen run contexts

Implemented 2026-11-26 on `feat/m1-frozen-run-contexts` after the published 271e6e0 baseline.
This increment creates runs and freezes their configuration. It does not complete the M1
manual execution vertical slice: result entry, run lifecycle actions and the browser UI remain.

## Changes and scope

- Migration 0003 adds a project-scoped target registry, distinct environment/target snapshots,
  runs, plan-derived cases and run-target membership. Existing publication/project data is retained.
- Environment profiles gain positive version (default 1 for M0 compatibility); target profiles
  provide inline, versioned configuration schemas without product-specific database columns.
- Profile contents are resolved at the plan's pinned Git revision and stored in full. A captured
  (project, kind, profile ID, version) cannot acquire different content without a version bump.
- Context canonical bytes retain exact text, JSON number types and negative zero. Reads use those
  bytes rather than JSONB's numeric rendering. Digests, schema bytes and metadata are DB-checked.
- Authenticated target registration/listing and run creation/read APIs use verified project roles.
  Run creation is idempotent by project/submission UUID and serializes through the project lock.
- Composite FKs, unique snapshot ownership, immutable row/truncate triggers and deferred checks
  enforce plan/target/project membership, complete baselines and source/actor consistency.
- All selected cases begin as derived not_run; no execution-attempt or fake result rows exist.
- The isolated demo helper commits only copied original fixtures under .local/run-demo/source,
  never the application worktree. Stable publication and run request files support safe retries.
- Shared domain errors retain the publication error contract. Context-specific validation omits
  submitted values and rejects obvious credential fields, excessive size/depth and fake capture
  provenance. Profile metadata is checked too; this does not promise detection of arbitrary secrets.
- Test fixtures now exclude public from search_path and assert an initially empty owned schema,
  preventing Alembic/public-table fallback after migration smoke tests. The legacy publication
  truncate test now uses CASCADE to exercise its immutable guard through the new foreign keys.

See ADR-0011 for decisions/tradeoffs and docs/development/runs.md for exact local setup and
Swagger verification. Baselines are deliberately frozen from creation; corrections use a new run.
No API edits current inventory labels or history; label-only direct DB changes cannot rewrite
captured target identity/configuration. Git schema changes and context snapshots remain separate
from future execution attempts, evidence and CI ingestion.

## Verification

- Full Python 3.12 suite with PostgreSQL 17 and real Docker Keycloak enabled: **171 passed**,
  no skips. One pre-existing Starlette/httpx test-client deprecation warning remains.
- Ruff lint/format and strict mypy passed (47 source/test/script files).
- Migration 0001 -> 0003, metadata drift, downgrade/re-upgrade passed. Populated 0003 rollback
  preserves published plans and deliberately removes run/context data, as documented.
- Real author tokens published a plan, registered one unit and created two distinct runs with
  build A/firmware 1 and build B/firmware 2. Executor creation was denied; project reads worked.
- Negative/integrity tests cover wrong project/plan references, incomplete and late membership,
  orphan/shared snapshots, digest/provenance tampering, profile drift, SQL mutation and retry
  conflicts. Concurrent identical deliveries create one run; fresh UUIDs create independent runs.
- Historical reads retain configuration after Git disappears or the inventory label changes.
  Numeric precision tests preserve negative zero/types and reproduce the original digest.
- Source distribution/wheel and Docker image built. Nonroot image read the committed demo
  profiles through a read-only mount. Live image health, migration readiness and OpenAPI passed.
- The walkthrough's request generator was executed in a temporary directory and validated
  against CreateRun. The workspace's isolated demo source is already prepared for review.
- Only task-owned disposable PostgreSQL databases/schemas were used. Its API and DB smoke
  containers were stopped, retaining disposable data. The user's QE database was not migrated
  or reset; Keycloak remains available for local sign-in. Other applications were untouched.
- The hosted workflow now includes the real two-run test; this branch has not been committed,
  pushed or run on GitHub Actions. Local .env, credentials and demo artifacts remain ignored.

## Next increment

Implement attributable append-only attempts with safe submission retries, wrong-run target
rejection, explicit outcomes/reasons and a real run-case status projection. Add lifecycle rules
without changing frozen baselines. Then build the guided browser workflow and verify the full
two-run M1 demonstration with a non-engineer persona. Evidence synchronization remains deferred.
