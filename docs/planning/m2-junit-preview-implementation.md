# M2 JUnit preview increment

Date: 2026-11-26. Begins AUT-01 and the parsing/security foundation of AUT-02/AUT-04.

Added a bounded defusedxml adapter, explicit framework/stable-ID mapping against selected automated
cases and qe inspect-junit. The command emits deterministic normalized preview JSON with report
and mapping digests and preserves all unresolved entries. No database, Keycloak, CI authorization,
execution attempts or immutable ingestion receipts are involved yet. It is not the completed M2
import endpoint. Schema and trust decisions are in ADR-0016; usage is in junit-preview.md.

The original synthetic fixture includes matched, unmapped and missing-ID entries. Unit checks
cover path/name independence, plan/framework isolation, ambiguous mappings, duplicate report IDs,
invalid metadata, all normalized outcomes, namespace/nested suite order, invalid durations,
contradictions, limits, UTF-16/DTD/entity/external XML and safe error output. The CLI check runs
with an intentionally invalid database URL to prove preview has no database dependency.

M1 acceptance was also completed in the real browser: two independently executed runs of one
published plan retain their distinct configurations and original instructions after a committed
source edit. See m1-acceptance.md. All tests use isolated original synthetic data.

Final verification results follow below. This increment is recorded in the feature branch history.

## Final verification

- Full suite: **267 passed**, one existing upstream TestClient deprecation warning, 70.98 seconds.
  Includes real PostgreSQL, Keycloak and four Chromium workflows with the full M1 acceptance check.
- New parser/mapping/CLI checks: 29 passed. Ruff/format, mypy (68 source files), strict TypeScript
  and Prettier checks passed.
- Source distribution and wheel builds passed, as did the locked multi-stage Docker build.
  The installed container CLI inspected read-only synthetic fixtures without database configuration
  and returned the expected one matched/two unresolved entries.
- Original examples still validate; qe-snapshot-v1 hash remains
  sha256:7a61c68130a13ec3d3045726c840e88c45fd1bd80f2d150ccca13bb6b5267205.
- No migration, user-run write or application restart was needed. The existing workspace remains
  running. Only the task-owned disposable PostgreSQL service was stopped after checks.

Next: authenticated, scoped selected-run ingestion using frozen mapping, transactional immutable
import receipts, explicit run-target provenance, concurrent revision checks and delivery-key/digest
conflict semantics. Do not use local preview output as authority to write execution history.
