# M0 implementation record

See README for exact setup, checks, backup/restore and destructive reset commands.

- FND-01 done: Python package, CLI, API, module boundaries, locked dependencies, Ruff,
  mypy, pytest, GitHub Actions and container packaging. No M1 modules scaffolded without behavior.
- FND-02 done in code: minimal PostgreSQL schema/seed, Alembic, Compose, migration integration
  test and operational commands. Verification results below distinguish what ran locally.
- FND-03 done: strict versioned definitions, original software/device examples, validated inline
  environment schema, deterministic diagnostics and negative tests.
- FND-04 done as the handoff-permitted health-only spike: API mutation denial and pure policy
  matrix tests. Full OIDC and API role integration are deferred to M1, not claimed implemented.
- FND-05 done: versioned pure canonical bytes, case/content digests, normalization/integrity tests
  and future publication persistence contract in ADR-0008.

## M1 sequence

1. Resolve OIDC demo provider, credential verification, project membership, session/CSRF and
   API-level denial tests before adding writes. Keep machine scopes distinct from human roles.
2. Read only an allowlisted repository at a verified exact commit. Add transactional immutable
   PlanVersion/PlanItem publication, source provenance, version uniqueness and retry identity.
   Prove concurrent publication safety using PostgreSQL, and retain v1 after Git changes.
3. Add schema-validated frozen environment and device snapshots and run links. Start two runs
   from v1 against distinct fictional build/firmware configurations. Enforce relational membership.
4. Add append-only attributed attempts, submission idempotency/conflicts, wrong-run target
   rejection and deterministic current-state projection. Record failed/blocked reasons.
5. Build the guided keyboard-accessible browser entry slice and typed evidence references,
   retaining native timebases. Prove both histories remain independent after authored edits.

No manual UI, publication, execution history workflow, upload, JUnit importer, release gate or
log/video synchronization is implemented. Remaining questions include owner-selected license,
OIDC provider, assignment/approval policy and production hosting. M0 is not production-ready.

## Local verification — 2026-11-14

- Python 3.12.3: full suite **23 passed**, including real PostgreSQL 17 upgrade ->
  metadata drift check -> uniqueness/check constraint failures -> downgrade -> upgrade.
- Python 3.13: full suite also **23 passed** before the final golden-digest assertion was added.
- Final Ruff lint and formatting: passed; strict mypy: passed (15 source/test files).
- Original fixtures: 2 cases, 1 plan, 1 environment profile validated.
- Golden smoke digest:
  `sha256:7a61c68130a13ec3d3045726c840e88c45fd1bd80f2d150ccca13bb6b5267205`.
- Wheel and source distribution built successfully. Docker image built and ran as nonroot;
  live /health returned ok and /ready returned ready against migrated PostgreSQL.
- Compose configuration validated. Local PostgreSQL verification used a dedicated container
  on loopback port 55439, not the default developer database.
- pg_dump/pg_restore into a second database succeeded; restored project slug was lumen-demo.
- One upstream Starlette warning remains: httpx TestClient transport is deprecated in favor of
  httpx2. Current tests pass. Revisit the test transport during dependency maintenance.
- GitHub-hosted workflow was added but not remotely run; no remote/push/deployment was performed.
- CI and local uv installations use uv.lock. Docker currently installs the package's dependency
  ranges; pin container dependency installation/base image digests before distribution or deployment.
- Both task-created smoke containers were stopped, retaining disposable DB data for inspection.
  Local Git repository is initialized on main. The M0 foundation is prepared for its initial commit.

## Repository relocation

Moved the repository to `/home/jlh28145/dev/portfolio/qe-platform` before the initial
foundation commit. Reinstalled locked dependencies to refresh virtual-environment entry points
and editable-package paths. Local `.env` and `.venv` remain ignored.
