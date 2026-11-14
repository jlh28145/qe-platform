# ADR-0004: Shared append-only execution model for manual and CI results

- **Status:** Accepted for architecture baseline
- **Date:** 2026-11-14

## Context

Manual testers and automated suites must contribute comparable but attributable outcomes. Retrying a submission must never double-count results.

## Decision

A TestRun contains RunCases derived from frozen PlanItems. `ExecutionAttempt` is immutable and records `run_case_id`, actor/source, result, recorded time, optional RunTarget, notes, evidence refs and a client submission key. Both web UI and JUnit adapter use the same application service and status vocabulary (`passed`, `failed`, `blocked`, `skipped`). `not_run` is absence of an attempt.

Apply unique `(run_id, source_id, submission_id)` and a payload digest. Identical retries return the original receipt; same key with different data is a `409 Conflict`. Store automated import receipts and unmatched-case records. Current state is a documented projection of the most recent qualifying attempt, not an UPDATE of history.

## Alternatives

- **Separate manual and automated result stores:** forces complex reporting joins and inconsistent status semantics.
- **Overwriting status rows:** destroys retest history and obscures data correction.

## Consequences

- UI must clearly distinguish a newly submitted attempt from a saved current status.
- Concurrency and replays need integration tests, including two users operating on the same case.
- Test run finalization rules prevent silent new writes after completion unless explicitly reopened with an audit event (reopening deferred; MVP rejects such writes).
