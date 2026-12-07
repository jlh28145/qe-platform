# ADR-0028: Target-aware acceptance, restricted CI reads and managed pools

Status: accepted for independent-review remediation, 2026-11-28.
Supersedes unsafe new-evaluation/closure defaults in ADR-0012/0019/0025; historical receipts remain authoritative for their original meaning.

- New gate requests default to policy 2. A new explicit v1 request on a multi-target run is rejected.
  Existing v1 policy bytes, receipts, exports and replay identities remain unchanged. An omitted-policy
  retry resolves to its stored original version before fingerprint comparison; explicit policy changes conflict.
- Every selected case/frozen-target pair requires an outcome before normal completion. With no targets,
  each case has one null-target scope. Blocked/skipped count as outcomes; waiver/applicability features
  remain deferred. Migration 0009 enforces this for newly inserted closure events without rewriting
  old closures. Downgrade refuses completed history rather than weakening its acceptance contract.
- Add human-only project `read` permission. CI keeps current ingest grants and access only to import
  receipts owned by the same subject, issuer, client and CI kind. Receipt lists filter before pagination.
- Reject common credential-like substrings in normalized nested snapshot/profile keys. This heuristic
  has false positives and cannot identify sensitive values under neutral keys; immutable records are
  not scrubbed or rehashed retroactively.
- Create a bounded SQLAlchemy engine/pool at application startup, reuse it through request dependencies,
  and dispose it on shutdown, including exceptional exit. Standalone router tests explicitly supply
  fixture-owned engines. Readiness derives schema heads from the supplied Alembic migration directory.
- Guard early migration downgrades against publication, run/context and execution data loss. Changing
  the downgrade scripts protects future rollback commands; it cannot recover already erased history.

Maintain Git-native authoring, pinned materialized publication, actor-bound retries and append-only
execution. Do not broaden this change into uploads, UI restructuring, lock-scope optimization or
production deployment. Repository reporting/protection settings remain owner-managed review gates.
