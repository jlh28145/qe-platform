# P1 per-target execution coverage increment

Date: 2026-11-27. Follows comparison exports commit `e3c3a3a`.

Added revision-pinned coverage API and execution-workspace panel over every selected case/frozen
target pair. Latest outcomes and retest counts partition by both run-case and run-target. Missing
pairs remain not_run; one unit's pass cannot hide another's failure in this view. Software-only
runs use one explicit null-target scope, not synthetic inventory. Pair totals distinguish recorded
from executed and retain latest receipt/revision attribution. The normalized payload includes a
stable digest and frozen run context.

Existing across-target run reports, default-release policy version 1, closure semantics and old
gate decisions remain unchanged. Coverage is a cross-product observation view, not an applicability
configuration or new release criterion. ADR-0024 and the coverage guide explain these limits.
No schema migration, history write, new role, evidence retrieval or retention change is introduced.
The UI pins to the displayed run revision and ignores older responses for a changed run/revision.

Verification:

- Full suite: **337 passed**, one existing upstream TestClient deprecation warning, 127.06 seconds.
  Actual PostgreSQL, Keycloak and the eleven-scenario Chromium harness were enabled.
- Four targeted coverage tests passed: two-unit failure/pass independence, retest counts and older
  digest preservation with Git offline, blocked/skipped software scope semantics, atomic import
  boundaries, concurrent append exclusion and HTTP authorization/revision validation.
- Actual browser execution failed the manual case on one frozen unit and passed it on another;
  coverage retained one failed pair, one passed pair and two not_run pairs. A viewer could inspect
  the matrix without result entry. 390px overflow checks passed; the mobile view was reviewed and
  attempt-label spacing/expandable technical identifiers were improved before the final full run.
- Ruff lint/format, strict mypy, TypeScript, Prettier, source/wheel and actual Docker builds passed.
  The updated Docker stack stayed healthy and its PKCE/API verifier checked pinned coverage totals
  alongside prior publication/execution/import/gate/report/comparison workflows.
- No migration, original development database write or gate-policy/input modification occurred.
  Verification writes used disposable schemas and separately seeded synthetic Docker-demo runs.
  The updated workspace remains available on port 58101.

Hosted CI is checked after pushing this increment.
