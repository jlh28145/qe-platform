# ADR-0025: Explicit coverage-aware release policy and immutable inputs

Status: accepted for the next P1 decision increment, 2026-11-28.

Retain default-release version 1 exactly, including registry bytes, API defaults and historical
receipt shape. Offer explicitly selected version 2 using every selected case/frozen-target pair
(or one null-target software scope). Failures on any unit cannot be hidden by another unit's pass;
missing/blocked/skipped pairs require review. Critical failure precedence, cancelled/unresolved/
empty review rules and absence of a completion requirement remain. Evidence integrity and
applicability/waiver workflows are still outside scope. Closure behavior is not changed.

Keep the parent-run lock during report and coverage capture at the same committed execution
watermark. Store both complete snapshots, their own digests and a combined canonical input digest
under qe-gate-evaluation-v2. Reasons retain exact affected pair identities/statuses. Preserve the
separate evaluation sequence, execution revision, reviewer/admin permission and actor-bound
idempotency key semantics. A pending browser retry locks its original selected policy.

Migration 0008 extends immutable input identity/byte checks for both protocols, binding report and
coverage to the same frozen run snapshot. No old row is rewritten. Existing history guards remain.
Downgrade refuses coverage-aware history loss; legacy-only downgrade restores original checks.
Discriminated response models preserve version-1 receipts without adding null coverage fields.
Policy content changes require a version bump. The policy stays server-owned and Git-versioned;
there is no caller-defined rule execution or automatic upgrade of saved decisions.
