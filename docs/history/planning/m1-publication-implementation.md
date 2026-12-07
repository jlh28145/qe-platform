# M1 increment 2: immutable plan publication

Implemented 2026-11-26 on the existing `feat/m1-identity-boundary` worktree, preserving its
uncommitted identity implementation. This increment completes publication for the existing
explicit-case-ID plan schema. Tag-based selection, runs, frozen run contexts, the execution UI,
attempts and evidence are subsequent work; the full M1 vertical slice is not complete.

## Implementation

- Pinned, allowlisted local Git reading without checkout, hooks, replacement refs, submodules,
  symlinks, filters or network fetches; SHA-1 and SHA-256 commit repositories are tested.
- Shared case/plan/profile validation for CLI files and committed Git blobs. YAML aliases are
  rejected before expansion; the original synthetic fixtures and canonical digest are unchanged.
- Migration 0002 stores immutable PlanVersion, PlanItem and PublicationReceipt records. It
  preserves the original project seed and does not publish a demo plan automatically.
- Transactional project locking allocates plan versions and handles same-input replays,
  conflicting submission UUIDs and concurrent clients. Publisher issuer/subject come from auth.
- PostgreSQL checks/triggers enforce byte digests, full aggregate membership, receipt consistency
  and immutable UPDATE/DELETE/TRUNCATE behavior. Stored snapshots survive loss of Git access.
- Authenticated publication and historical JSON endpoints have typed envelopes/OpenAPI schemas;
  CLI publish/report and optional Markdown export remain the existing M3 REL-04 backlog item.
- Container includes Git and installs runtime Python dependencies from uv.lock. CI provisions
  both PostgreSQL and Keycloak for the combined real-provider publication test.

See ADR-0010 for invariants/tradeoffs and `docs/development/publication.md` for exact setup,
migration, Swagger requests, response expectations and rollback guidance.

## Verification

- Complete Python 3.12 suite with PostgreSQL 17 and Docker Keycloak 26.8.2 enabled:
  **119 passed, no skips**.
- Ruff lint/format and strict mypy passed (31 source/test/script files).
- Migration upgrade, metadata drift check, downgrade and re-upgrade passed on a fresh disposable
  database. Publication tests used isolated schemas in task-created test databases.
- Real author tokens published successfully; executor and CI publication were denied. Project
  members read frozen content; anonymous and cross-project access were denied.
- Concurrent same-input delivery created one version; distinct inputs allocated distinct versions;
  conflicting delivery UUIDs failed cleanly. Direct SQL mutation and incomplete/late membership
  insertion were rejected, and invalid definitions left no partial publication.
- Original golden content digest remains:
  `sha256:7a61c68130a13ec3d3045726c840e88c45fd1bd80f2d150ccca13bb6b5267205`.
- Regression test proves distinct Unicode Git directory byte sequences cannot collapse to the
  same publication input fingerprint through NFC normalization.
- Wheel/source distribution and final Docker image built. Nonroot image validated committed
  definitions from a read-only repository mount; live image health/readiness returned 200.
- Task-created API/PostgreSQL smoke containers were stopped, retaining their disposable data.
  The user's QE project database was not migrated or reset; apply 0002 using the walkthrough.
  Keycloak was left running for local sign-in. Other applications were untouched.
- Hosted CI was updated but not remotely run. One existing Starlette/httpx deprecation warning
  remains. Large-plan throughput and production runtime-role privilege deployment are not qualified.

## Next increment

Capture schema-validated immutable shared environment and per-device configurations when creating
runs from a published plan. Add two independent runs from one version and enforce relational
plan-item/target membership. Then introduce attributable append-only attempts with idempotency
and a guided browser execution form, preserving the publication/auth invariants established here.
