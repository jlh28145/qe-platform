# M2 atomic JUnit ingestion increment

Date: 2026-11-26. Implements the authenticated selected-run adapter over the read-only parser.

Mapped entries now append attributable attempts through the common transactional writer, while
unresolved entries remain in an immutable import receipt. Explicit framework/artifact/target and
expected revision are required; mapping uses frozen published cases, never current Git or client
mapping. Bounded original XML is privately retained with its checksum. Delivery retries bind the
original bytes/options/verified caller and return the original receipt without duplicate attempts.

Migration 0006 adds receipt persistence and deferred aggregate checks, expands ledger source/
algorithm constraints, and refuses destructive downgrade after imports exist. Existing manual
and evidence behavior/fingerprints are preserved. Import summaries are SQL-projected and bounded;
full receipts are fetched on demand. The web workspace displays counts, caller kind/client and
unresolved entry issues without unsafe HTML or raw report retrieval.

ADR-0017 documents transaction, trust, native timing and retention limits. The integration example
and response semantics are in junit-ingestion.md. General evidence uploads/alignment, release
gates, deployment hardening and report retention/redaction remain separate work.

Tests use only original synthetic reports and disposable schemas. The existing user Run A is not
a test target. Final verification and local activation results are recorded below after checks.
This increment is recorded in the feature branch history.

## Final verification and activation

- Final full suite: **285 passed**, one existing upstream TestClient deprecation warning,
  87.29 seconds. Includes real PostgreSQL/Keycloak and six Chromium scenarios, including scoped
  CI ingestion followed by read-only receipt inspection, M1 acceptance and fallback-font layout.
- Targeted ingestion/provider/browser checks: 19 passed after final provenance changes. Tests
  cover exact/changed delivery replay, closed/stale runs, missing/wrong targets, unselected and
  unresolved entries, malformed/oversized XML, role/scope denial, atomic partial-write rollback,
  concurrent imports, source outages, row/truncate mutation and receipt/report tampering.
- Ruff/format, mypy (76 source files), strict TypeScript and Prettier passed. Source/wheel and
  multi-stage Docker builds passed. Final image readiness, UI assets, import route and explicit
  actor-kind receipt schema were verified through HTTP.
- Private database backup created and archive catalog checked before activation:
  .local/backups/before-junit-0006-20261127T040328Z.dump (ignored, mode 600).
- Migration 0006 applied and local API restarted with existing configuration. Read-only checks
  confirmed readiness/import-history endpoints return 200, Run A remains revision 0 with no
  attempts or imports, and no synthetic ingestion was written to the developer's application DB.
- Task-owned smoke services stopped; main application/database/identity services remain running.
  M2/acceptance changes are recorded in the feature branch history. Earlier mobile fix ceac44b is already pushed
  with all hosted jobs green.

Next milestone: M3 deterministic run summary and versioned gate evaluation. Before operational
rollout, add report lifecycle/retention, quotas/load tests, runtime database-role separation and
session/deployment hardening. These are distinct from evidence synchronization or release policy.
