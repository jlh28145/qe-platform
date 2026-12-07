# Immutable gate evaluations

Apply the current migration head `0009` before starting the updated API (0007 introduced evaluations). In the execution workspace,
sign in as a project reviewer or admin, refresh the run, and choose **Record gate evaluation**.
Project readers can inspect the history and original stored decision. An earlier evaluation
is marked historical when execution advances. A pass is a policy result, not deployment approval.

## API

`POST /api/v1/runs/{run_id}/gate-evaluations` requires an authenticated reviewer/admin,
a UUID `Idempotency-Key` header, and this body (replace the revision with the current run revision):

```json
{"expected_revision": 0, "policy_id": "default-release", "policy_version": 2}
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

## Historical policy version 1 (legacy single-target evaluations only)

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

## Default coverage-aware policy version 2

The browser initially selects **Version 2 · every case/target pair**. The API also defaults to 2, or send
`{"expected_revision": N, "policy_id": "default-release", "policy_version": 2}` to the same API.
New explicit v1 evaluations on multi-target runs return 422 LEGACY_POLICY_MULTI_TARGET. Stored v1
receipts remain unchanged and readable/exportable. Omitted-policy retries bind the stored original
version; an explicit version change with the same key conflicts. A pending
retry keeps its original policy/version/body/key and locks the selector until resolved/discarded.

Version 2 evaluates the full selected-case/frozen-target cross product. A current failure on any
pair fails, including a critical-priority failure. Missing, blocked or skipped pairs require review.
Software-only runs use one explicit null-target scope. Cancellation, unresolved imports and empty
selection retain the version-1 review rules. Completion is not required; evidence integrity is
still not evaluated. This is conservative: there are no applicability exclusions or waivers, so
an intentionally unexecuted pair still requires review. Normal completion separately requires an outcome for every selected case/target pair.

The `qe-gate-evaluation-v2` receipt preserves the complete report and `qe-target-coverage-v1`
snapshot at the same execution watermark, their separate `report_digest`/`coverage_digest`, and
an `input_digest` over canonical `{"report": REPORT, "coverage": COVERAGE}` including their nested
digests. Target-specific reasons include affected case/run-target/asset/status pairs. Old receipts
retain the version-1 shape and original canonical bytes/input semantics; they are not reevaluated.
The history inspector shows stored pair reasons and coverage, even after later retests.

Migration `0008` updates input consistency constraints to support both receipt protocols without
rewriting existing rows. Back up before upgrade. Downgrade to `0007` refuses once a version-2
evaluation exists; with legacy-only history it restores the original checks without losing rows.
The existing immutable policy/receipt update/delete/truncate guards remain in force. A policy
version cannot be reused with changed content. Authorized exact retries return the original
receipt, including version-2 failures after later pairs pass.

## Portable original decision receipts

Each history entry offers **Download gate JSON** and **Download gate Markdown**, including old
failures after later passes. Select the actual history entry you want to review; exports read its
original saved receipt rather than evaluating current execution or current policy code again.
Project readers can download decisions even when they cannot create evaluations.

`GET /api/v1/runs/{run_id}/gate-evaluations/{evaluation_id}/report?format=json|markdown` returns an
authenticated, no-store/nosniff attachment. JSON uses this portable envelope:

```json
{"algorithm": "qe-gate-export-v1", "receipt_digest": "sha256:...", "evaluation": {}}
```

`evaluation` is the complete original v1 or v2 receipt, including policy, report and any coverage
snapshot. The receipt digest matches the immutable stored canonical receipt checksum. Export
validation checks this checksum, policy/input digests, nested report digest and (for v2) coverage/
combined input digests plus run/revision binding. It does **not** rerun rules or override the saved
outcome. Markdown is a condensed decision review with actor/time, reasons, affected pairs, totals,
provenance and original policy; JSON is the full snapshot. Repeated exports produce the same bytes.
Content checks are not independent server signatures or proof of deployment approval.

For automation, set `QE_ACCESS_TOKEN` through your protected credential environment and use:

```bash
# Use existing IDs from run/evaluation history; do not generate either UUID.
uv run qe gate-report RUN_UUID EVALUATION_UUID --api-url http://127.0.0.1:58101
uv run qe gate-report RUN_UUID EVALUATION_UUID --api-url http://127.0.0.1:58101 \
  --format markdown --output gate-decision.md
```

The default API origin is 8001; the separate Docker demo uses 58101. The CLI accepts HTTPS or
loopback HTTP, rejects credential-bearing/path origins, refuses redirects, bounds JSON responses
to 20 MB and verifies requested run/evaluation identities and content digests. Tokens are never
command arguments or error bodies. Output defaults to stdout; `--output` creates a private 0600
file and refuses existing files/symlinks. Exports contain authorized context, observations and
actor identities: share them as private project records. No public artifact URL, new permission,
new history row, migration, evidence retrieval or retention change is introduced.
