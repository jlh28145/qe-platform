# MVP Backlog and Implementation Order — v0.1

**Scope:** One fictional demo project, small QE team, manual-first execution workflow. **Never integrate NODA proprietary code or internal artifacts into this personal repo.**

## Implemented delivery status

The original issue tables below remain the baseline. Current M0–M3 engineering delivery and
selected P1 progress are audited in the [completion report](../releases/mvp-completion-report.md) and
[requirement/evidence matrix](../../release/requirements-traceability.md). Field-user studies and the
remaining P1 upload/alignment/triage roadmap are not claimed complete.

M0-blocking review decisions were resolved: Keycloak local OIDC; authorized self-selection of runs;
author/admin publication without an additional reviewer-approval workflow; online-only MVP.
Upload sizes/retention remain a P1 design decision before implementing binary storage. See the
implementation ADRs rather than treating the original open-question list as current unknowns.

## Milestones

| Milestone | Exit demonstration | Dependencies |
|---|---|---|
| **M0 — Foundation** | Clean clone starts DB and backend; fixtures validate; API health and real migrations | None |
| **M1 — Manual vertical slice** | YAML case -> plan v1 -> two runs with different environments/targets -> simple browser execution -> immutable history | M0 |
| **M2 — Automation ingestion** | JUnit XML imports into a selected run with explicit mapping, idempotency, and unresolved receipts | M1 |
| **M3 — Decision and packaging** | Deterministic gate evaluation, run summary, documented demo and reproducible deployment | M2 |
| **P1 — Evidence intelligence** | Secure uploads, run comparisons, manually anchored log/video review | M3 |

## M0 — Foundation and constraints

| Issue | User story / engineering task | Acceptance criteria | Req |
|---|---|---|---|
| FND-01 | Establish Python monorepo + domain module structure; formatter, mypy, pytest, CI | Unit tests and lint pass on supported Python; no business rules in FastAPI routes | NFR |
| FND-02 | Docker Compose with PostgreSQL, migration and synthetic project seed | Fresh startup works, migration reproducible, backup/restore documented | NFR |
| FND-03 | Author YAML schemas and original synthetic manual/automated cases | Valid cases parse; duplicate IDs and malformed fields fail with paths and errors | FR-01..03 |
| FND-04 | Define auth boundary and local demo mode; prove no anonymous production writes | Role test matrix and CI identity tests run on real API | FR-14..15 |
| FND-05 | Define snapshot digest canonicalization/versioning | Repeated serialization produces identical hash regardless of mapping key ordering | FR-02,05,07 |

## M1 — One complete non-engineer workflow

| Issue | User story / engineering task | Acceptance criteria | Req |
|---|---|---|---|
| RUN-01 | As an author, select test IDs/tags and publish a pinned version | Same commit = same selected contents; v1 not altered by editing Git source; version allocation safe | FR-04..05 |
| RUN-02 | As an engineer, start a run from published v1 | Each run stores its own ID, selected case rows, baseline context | FR-06 |
| RUN-03 | As a tester, see device choices and confirm the actual unit | RunTarget and target configuration snapshot saved; wrong-run target refused | FR-16..17 |
| RUN-04 | As a maintainer, configure software-only and simulated embedded environment profiles | Versioned JSON Schema validates both; no arbitrary unvalidated extension fields | FR-07 |
| RUN-05 | As a non-engineer, follow test instructions in a responsive browser | Simple steps/expected results; keyboard navigation; no Git required; save receipt visible | FR-08,15 |
| RUN-06 | As a tester, submit pass/fail/blocked/skipped + observations | Server creates attributable append-only attempt; not-run distinct; required reason enforced | FR-09 |
| RUN-07 | As a tester, retry an uncertain network submission | Identical request/retry creates one attempt; conflicting payload returns 409 | FR-09 |
| RUN-08 | As a tester, associate an existing log/video/evidence ID with my failure | Typed evidence ref linked to exact attempt; optional timebase preserved, no upload required | FR-18,18a |
| RUN-09 | As a reviewer, compare historical meaning of two runs of v1 | Same frozen steps; different build, environment, target/firmware and attempts visible | FR-06,07,12,17 |

**M1 demo acceptance:** Publish `smoke v1` with two cases; create Run A on fictional DEVICE-DEMO-07 firmware A and Run B on same device firmware B; independent human results recorded; editor changes the YAML afterward; both runs still display the original v1 instructions and their own contexts.

## M2 — Automated execution compatibility

| Issue | User story / engineering task | Acceptance criteria | Req |
|---|---|---|---|
| AUT-01 | Define stable automation test mapping contract (manifest or explicit metadata) | Renaming pytest file path does not silently remap to wrong case | FR-10 |
| AUT-02 | Import JUnit XML into selected run with parse validation | Mapped cases become attempts; unmatched/ambiguous test entries preserved in receipt | FR-10 |
| AUT-03 | Make ingestion idempotent and conflict aware | Same key/digest no-op; same key/different digest 409; retry semantics documented | FR-11 |
| AUT-04 | Guard ingestion security and access | Oversized/malicious XML rejected, machine credentials scoped, no unsafe rendering | FR-14 |

## M3 — Release decision and portfolio delivery

| Issue | User story / engineering task | Acceptance criteria | Req |
|---|---|---|---|
| REL-01 | Implement selected/executed summary | Not-run/blocked/skipped/failed correctly separated; plan version and environments visible | FR-12 |
| REL-02 | Implement versioned simple gate policy | Critical failure, missing execution and blocked cases produce deterministic reasons | FR-13 |
| REL-03 | Persist immutable GateEvaluation | Original policy/input digest preserved after later new attempts; no silent change | FR-13 |
| REL-04 | Add CLI output for plan publish and run report | Machine-readable JSON plus human-readable Markdown report | FR-04..05,12 |
| REL-05 | Portfolio packaging | README architecture overview, ADRs, threat notes, docker-demo, seed data, test coverage, recorded demo | NFR |

## P1 — Clearly deferred

- Safely upload log files and screenshots with validation/checksum/retention, then size-aware video upload.
- Implement human-anchored approximate video/log alignment (with explicit clock domains and uncertainty).
- Add richer run comparison, filtering by hardware/firmware, analytics, manual correction audit flows.
- Evaluate offline field operation and accessible device-specific UX with actual non-engineer usability testing.
- More automation frameworks and requirements traceability.

## Cross-cutting tests to prioritize

1. **Historical integrity:** Modify source YAML after plan publication; previous plan instructions and run context remain unchanged.
2. **Concurrency:** Two clients publish concurrently; two clients submit attempts; duplicate keys do not create duplicates.
3. **Authorization:** Anonymous writes denied; executor cannot publish or alter config; scoped CI token cannot manage users.
4. **Target integrity:** Attempt cannot reference target from another run; as-tested firmware is never pulled from mutable inventory.
5. **Data quality:** `not_run` is not `skipped`, and ambiguous JUnit mapping is never guessed.
6. **Environment extensibility:** Add a fictional software-only profile and embedded-system profile without changing database columns.
7. **Evidence provenance:** Timestamps are stored with original units/clock domain; no false UTC conversion.
8. **Usability:** A tester unfamiliar with Git completes one case on a tablet/desktop without coaching.

## Definition of Done for every implementation story

- Acceptance tests pass; negative case tests accompany successful-path tests.
- Schema changes have Alembic migration + rollback notes.
- New externally writable endpoints document authorization and idempotency semantics.
- Synthetic data only; no workplace proprietary fixtures.
- README/docs updated when interfaces or decisions change.
- Observability includes diagnostic error codes with no sensitive payload leakage.

## Architecture review exit criteria

- [x] Establish system of record for Git-authored definitions, published plans, runtime history and evidence.
- [x] Separate immutable plan versions from independent run attempts and environment/device snapshots.
- [x] Identify modules, deployment shape, auth boundary, extension points and failure handling.
- [x] Create first milestone and acceptance tests.
- [ ] Resolve remaining review questions below during M0 spike, before building production-like auth or upload workflows.

### Open questions (deliberately not invented answers)

1. Which OIDC provider will make the demo reproducible without requiring the evaluator to create a cloud account?
2. How should a tester be assigned a run: self-select from a list or explicit assignment? M1 may default to self-select with project authorization.
3. Does plan version publication require a reviewer approval, or only Git PR approval, for small teams?
4. Is it acceptable to require connectivity for first pilot/field test UX? Product baseline says yes, validate with a user trial.
5. What limits and retention policy will be appropriate for demo evidence artifacts in P1?
