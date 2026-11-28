# ADR-0018: Deterministic revision-pinned run reports

Status: accepted for M3 REL-01 and the run-report part of REL-04, 2026-11-27.

## Snapshot and totals

Add authorized summary and JSON/Markdown export APIs over the existing immutable run ledger.
Omitting revision captures the latest committed run revision once. Every subsequent read of
attempts/import counts is bounded by that watermark, even if another writer commits during report
assembly. Explicit revision=0 describes the original unexecuted run; later revisions must exist.
Reject individual junit entry revisions: an atomic import commits its entries and receipt together,
so only its final receipt revision represents an observable historical run state. Manual attempts,
closures and import receipt boundaries are valid report points. No new database migration is needed.

Selected is the frozen case count. Recorded counts any current passed/failed/blocked/skipped case.
Executed counts current passed+failed cases only; blocked/skipped are recorded outcomes without
claiming execution. Not-run stays distinct. Historical attempt count includes retests separately.
Totals are per selected case across targets, consistent with current execution projection, and do
not imply case-by-target coverage. Import totals count receipts and matched/unresolved entries up
to the watermark; unresolved entries never become passed cases. No percentage implies readiness.

The report includes original plan identity/digest, frozen environment/target snapshots, full
selected definitions/current case outcomes, latest attributable observations/evidence and import
counts. It is a condensed snapshot, not a complete audit-history export or raw report download.
Historical summaries continue working with the Git source offline and do not alter any run state.

## Determinism and rendering

qe-run-summary-v1 covers the normalized public report model, excluding only input_digest. Compute
SHA-256 over sorted compact finite UTF-8 JSON. Normalize public timestamp/UUID representations before
hashing; native JSON context values/source clock strings retain their values. No generated-at clock
is included, so the same revision yields the same digest and exported bytes after later results.
The checksum establishes content consistency, not an independent signature of server authenticity.

JSON exports use stable key order. Markdown uses fixed headings and escaped table values, with
context/observation JSON in fences longer than any backtick sequence in their data. It does not
interpret notes as HTML or embeds. Downloads have attachment disposition, no-store, nosniff and a
restrictive CSP. The workspace fetches exports with bearer authorization, not a cookie-only link.

## CLI boundary

qe run-report fetches through the authorized API; it does not bypass permissions via a direct DB
connection. QE_ACCESS_TOKEN is environment-only, not an argument. Allow HTTPS origins or loopback
HTTP development origins without credentials/path/query/fragment. Do not follow redirects, which
could forward a bearer token to another origin. Verify returned run/revision and report digest.
Limit downloads to 10 MB. CLI files are created exclusively with mode 600; existing files remain
untouched. Reports may contain private observations, so export is an explicit user operation.

## Gate requirements remain separate

This increment makes no pass/fail/needs_review release decision and persists no GateEvaluation.
Next add an explicit versioned policy/engine and immutable evaluation record containing the exact
report input/digest, policy contents/version/digest, verified evaluator, server time and rule reasons.
A later retest must create a new evaluation; prior decisions must never silently recompute. Critical
failure, missing results, blocked/skipped handling, evidence policy and precedence must be explicit.
No client-side gate logic or human override is introduced by these reporting endpoints.
