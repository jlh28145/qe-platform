# ADR-0012: Append-only manual attempts and run lifecycle

Status: accepted for the incremental M1 backend, 2026-11-26.

## Decision

Keep run baselines and published Git-authored cases immutable. Add an append-only run event
ledger with one monotonically increasing revision per run. Attempt payloads reference a selected
run-case and optionally a selected run-target through composite foreign keys. An attempt event
and its payload commit atomically; deferred database constraints reject orphan or mismatched
payloads. UPDATE, DELETE and TRUNCATE are rejected for both tables.

Manual outcomes are passed, failed, blocked or skipped. Failure and blockage require observations.
A retest creates another attempt; latest server revision determines the current case outcome.
Client timestamps are optional metadata and never determine ordering. Server capture uses
clock_timestamp(); revisions remain authoritative even when wall clocks change. Notes are kept
as submitted, without whitespace/newline normalization.

Every attempt on a run with targets must select a frozen run-target ID explicitly. Software-only
runs can omit it. This conservative initial policy extends the frozen context contract; automatic
case/target compatibility and device confirmation UI are deferred. Current case status is per
run-case, across all targets: this is not a case-by-target coverage matrix. Completion requires
one recorded outcome for every selected case, including skipped or blocked outcomes; it does
not imply every case passed or establish a release gate.

Executors/admins record results; authors/admins complete or cancel. Cancellation requires a
reason and never fabricates results for unexecuted cases. Completion and cancellation append
terminal events, and neither reopening nor further attempts is supported. Existing receipt
retries remain readable after closure, subject to current authorization. Human manual endpoints
do not accept CI identities or claimed actor/source fields.

## Transactions and retries

Every write supplies an expected revision and a UUID Idempotency-Key. Writers lock the parent
run, authorize, check a previous delivery, then validate revision and append. Same run/source/key
and identical validated input plus verified actor return the original immutable receipt (200).
Changed input, action or actor conflicts; a new delivery returns 201. A stale revision returns
409 with the current revision. Refresh and deliberately create a new submission after a stale
conflict; uncertain delivery retries keep their original key and body.

SHA-256 covers canonical UTF-8 JSON using qe-execution-input-v1, including expected revision,
action, verified issuer/subject and request. It excludes server time, generated event ID and the
delivery UUID. The digest protects content consistency, not cryptographic authenticity. Database
checks match canonical bytes, JSON payload and materialized attempt columns. Database triggers
serialize revisions, reject inserts after closure, enforce completion coverage and forbid mutable
history. Runtime authorization remains an application responsibility. Owners with DDL privileges
can disable protections; deployment must separate migration and runtime privileges.

Reads capture a revision watermark before projecting latest case outcomes, excluding later
concurrent appends. The returned status, revision and case summaries describe one coherent
ledger prefix under READ COMMITTED. Attempt history is bounded, ascending revision pagination;
closure is exposed separately on the run resource. Creation retries return the original frozen
baseline with its current derived state; attempt/closure retries return original receipts.

## Operations and scope

Migration 0004 adds only execution tables and guards. Downgrading to 0003 destroys attempt and
closure history while retaining frozen run/context/publication baselines. Re-upgrade cannot
recover that history and those runs project as created. Back up first and prefer forward fixes.
Tests verify this explicit destructive rollback behavior using disposable schemas.

No browser execution UI, evidence synchronization, automated ingestion, release gating or
correction/redaction workflow is introduced. All examples and verification data are synthetic.
