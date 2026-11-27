# Immutable gate evaluations

Apply migration `0007` before starting the updated API. In the execution workspace,
sign in as a project reviewer or admin, refresh the run, and choose **Record gate evaluation**.
Project readers can inspect the history and original stored decision. An earlier evaluation
is marked historical when execution advances. A pass is a policy result, not deployment approval.

## API

`POST /api/v1/runs/{run_id}/gate-evaluations` requires an authenticated reviewer/admin,
a UUID `Idempotency-Key` header, and this body (replace the revision with the current run revision):

```json
{"expected_revision": 0, "policy_id": "default-release", "policy_version": 1}
```

A new evaluation returns 201. Retrying the same key/body/verified actor returns the original
receipt with 200, even after execution changes. Changed input or actor with that key returns
409; a stale revision with a new key also returns 409. Refresh before a new evaluation.
The browser retains uncertain submissions in session storage for exact retries. Discarding
a pending request does not undo any decision already stored by the server.

`GET /api/v1/runs/{run_id}/gate-evaluations?after_sequence=0&limit=25` lists decisions in
sequence order (limit 1–100). Follow `next_after_sequence` while non-null.
`GET /api/v1/runs/{run_id}/gate-evaluations/{evaluation_id}` returns the original receipt.
Responses use `Cache-Control: no-store`. CI principals cannot evaluate gates.

## Default policy version 1

Any current failed case produces `fail`, with separate critical/noncritical reasons.
Otherwise, missing outcomes, blocked/skipped cases, cancellation, any unresolved import
entries, or an empty selection produce `needs_review`. Otherwise the result is `pass`.
Precedence is `fail` > `needs_review` > `pass`. Every rule has an explicit reason in the receipt.

Unresolved import entries are conservative: any receipt containing them at the report watermark
continues to require review. A later clean import does not erase them. Resolution/waiver workflows
are not implemented. Completion is not required; an open run with all selected cases passing can
pass. Evidence sufficiency, evidence synchronization and case-by-target coverage are explicitly
not evaluated. Case totals use the existing case projection across targets.

## Persistence

Each receipt retains the full normalized report, report digest, full versioned policy and digest,
evaluator identity/client, database timestamp, decision and reasons. It never recomputes an old
decision from current execution or policy. Parent-run locking serializes evaluations with execution
writes. A separate sequence orders evaluations without advancing the execution revision.
Policy versions cannot be reused with different content. The policy is server-owned and versioned
in Git; arbitrary caller-supplied rules are rejected. Digest checks are content consistency checks,
not independent cryptographic signatures of server authenticity.

PostgreSQL rejects updates, deletes and truncation of policy/evaluation history. Downgrade refuses
when evaluations exist. Back up before applying migrations; restore backups instead of deleting
historical decisions. Gate evaluation does not modify attempts, plan snapshots, or run closure.
