# P1 frozen-context run discovery increment

Date: 2026-11-27. Follows comparison commit `7a5eaae`.

Added exact, bounded, project-authorized filters for current ledger status, published plan version,
build ID, target asset ID and firmware. SQL predicates run before pagination; target and firmware
must match one same frozen target. Filters never consult mutable inventory/current Git, duplicate
multi-target rows, coerce non-string JSON values, interpret wildcards or change historical records.
Empty/oversized/NUL-containing query values reject before SQL. Run-list responses use no-store.

The workspace separates applied filters from unapplied form edits, resets pagination on apply or
clear, disables concurrent pagination, and discards stale responses after newer loads/project
selection. No comparison inputs, creation deliveries or execution state are changed. ADR-0022 and
the filter guide document exact-match/profile conventions and live-list pagination limitations.
The real Docker verifier now finds its new Run B by target/build/firmware/status together.

Verification:

- Full regression: **330 passed**, one existing upstream TestClient deprecation warning, 114.55
  seconds. Actual PostgreSQL, Keycloak and all ten Chromium scenarios were enabled.
- Targeted browse/filter checks passed. Coverage includes exact case-sensitive strings, filtered
  pagination before limit, wrong-plan/unknown matches, same-target firmware correlation, wildcard
  literals, Git offline reads, safe invalid query rejection, project denial and imported/completed
  ledger status transitions.
- Viewer Chromium apply/no-match/clear checks passed and the 390px mobile screenshot was visually
  reviewed; no horizontal overflow occurred. Existing comparison and execution scenarios passed.
- Ruff lint/format, strict mypy, TypeScript, Prettier, source/wheel and actual Docker builds passed.
  The rebuilt demo remained healthy and passed its full real-PKCE/API verifier, including the
  combined build/target/firmware/status query selecting only its independently frozen Run B.
- No migration or original development database write occurred. Tests used disposable schemas and
  verification seeded only new separate Docker-demo runs. The demo remains available on 58101.

Hosted CI is checked after pushing this increment.
