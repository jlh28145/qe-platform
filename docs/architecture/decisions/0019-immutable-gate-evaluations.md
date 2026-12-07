# ADR-0019: Immutable revision-pinned gate evaluations

Status: accepted for the next M3 increment, 2026-11-27.

Store gate decisions separately from the execution ledger. Evaluating a run must not change its
execution revision or report digest. Use a parent-run lock, current-revision precondition, and
actor-bound idempotency key. Keep the entire revision-pinned report and server-owned policy in
an immutable receipt, including their digests, evaluator identity, timestamp and all rule reasons.
A retest may produce a later pass while the earlier failure remains inspectable unchanged.

Reviewers and admins may evaluate; authorized project readers may read. CI ingestion credentials
cannot approve/evaluate gates. This increment adds no deployment action or waiver workflow.
Policy default-release version 1 uses fail > needs_review > pass. Any current failure fails;
missing/blocked/skipped outcomes, cancellation, empty selection and unresolved imports require
review. All selected cases passing can pass without closure. Evidence sufficiency and per-target
coverage remain explicitly unevaluated. See the gate guide for the conservative unresolved-import
rule and API contract.

Policy content is Git-versioned server configuration rather than user-supplied executable rules.
Persist the first used version in an immutable registry and refuse content changes under that
same version. Future policy evolution must bump the version. Migration 0007 adds policy/evaluation
tables with digest/identity constraints and immutable history guards. It refuses a downgrade that
would destroy evaluations. The browser labels older revision decisions as historical.
