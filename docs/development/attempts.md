# Record manual outcomes through the API

First complete [local identity setup](identity.md) and the [two-run walkthrough](runs.md).
Keep the API running on port 8001. This is an API walkthrough; for guided entry use the
[execution web screen](execution-ui.md).
From the repository root in a separate terminal, load configuration and migrate:

```bash
set -a; source .env; set +a
source .local/identity/env.sh
source .local/run-demo/env.sh
uv run alembic upgrade head
```

GET /ready must return 200 with the current migration head (0009). If restarting the API, use:

```bash
uv run uvicorn qe_platform.api:app --host 127.0.0.1 --port 8001 --no-access-log
```

## Select the actual run and case

Open http://127.0.0.1:8001/docs. Authorize as demo-executor using the locally generated password.
GET /api/v1/runs/{run_id} with Run A's UUID from the prior walkthrough. Save its revision (0 on
an untouched run), the first cases entry's run_case_id and the targets entry's run_target_id.
Use these UUIDs, not the authored case ID or registered target_id. Read the frozen definition,
actions, expected results, build and target configuration before recording an outcome.

Generate a submission UUID in a terminal:

```bash
uv run python -c 'from uuid import uuid4; print(uuid4())'
```

POST /api/v1/runs/{run_id}/attempts. Paste that UUID into Swagger's required Idempotency-Key
header field. Replace the placeholders and revision in this body:

```json
{
  "run_case_id": "UUID-FROM-CASES",
  "run_target_id": "UUID-FROM-TARGETS",
  "expected_revision": 0,
  "outcome": "failed",
  "observation": "Synthetic demo: indicator stayed on after the fictional reset."
}
```

Expect 201 with attempt_id, revision 1, server recorded_at, verified actor and payload_digest.
For software-only runs with targets=[], use run_target_id=null. Any run with targets requires
an explicit selected run_target_id on every attempt. Never enter credentials in observations.
An optional client_recorded_at must include a timezone; it does not change result ordering.

## Verify retries, retests and preserved history

1. Repeat exactly the same header and body. Expect 200 and the original receipt; no duplicate.
2. Change the observation with the same key. Expect 409 IDEMPOTENCY_CONFLICT.
3. GET the run again. Its status is in_progress, revision is 1 and the case is failed with
   attempt_count=1. The second case remains not_run. Context and plan digests stay unchanged.
4. Generate a NEW UUID. Submit the same case/target with expected_revision=1, outcome=passed
   and an observation describing the synthetic retest. Expect 201, revision 2. Repeating an
   old expected revision with a new key returns 409 STALE_RUN with current_revision; refresh
   before deliberately submitting again. Retry uncertain deliveries with their original input.
5. GET /api/v1/runs/{run_id}/attempts?after_revision=0&limit=1. Follow next_after_revision while
   present. Both failed and passed attempts survive, ordered by server revision. GET the run:
   the case now shows passed, attempt_count=2 and the newest attempt ID.
6. GET Run B: it is unchanged. Other runs' case/target IDs return 422 when submitted to Run A.
   Missing failure/blockage notes, unknown fields or missing/invalid UUID headers return 422.

The case summary projects the latest attempt across selected targets. Normal completion separately
requires an outcome for every selected case/target pair; repeated attempts on one pair do not cover
another target. Software-only runs use one null-target scope per case.

## Complete or cancel

Executors cannot close runs. Reauthorize as demo-author. POST /api/v1/runs/{run_id}/complete
with a new Idempotency-Key UUID and {"expected_revision": 2, "reason": "Synthetic review"}.
If another case is still not_run, expect 409 RUN_INCOMPLETE and remaining_pairs. Record an
outcome for that case as demo-executor, using a new key and the latest revision, then retry
completion as demo-author with a new key and refreshed revision. Passed, failed, blocked and
skipped all qualify as recorded outcomes; completion is not a pass gate.

Expect 201 and a completed closure receipt. GET the run shows closure actor, reason and time,
and revision incremented. New attempts or closure actions return 409 RUN_CLOSED. Exact delivery
retries with the original key/body still return their original 200 receipts.

To abandon Run B instead, authorize as demo-author and POST /api/v1/runs/{run_id}/cancel with a
new UUID header and {"expected_revision": 0, "reason": "Synthetic build selected in error"}.
Use its actual current revision if it has changed. Cancellation requires a nonblank reason;
remaining cases retain not_run. Neither closure supports reopening. Viewer/reviewer identities
may read project history but cannot write; anonymous requests return 401 and out-of-project
requests return 403. Scoped CI clients cannot submit manual attempts.

## Verification and migration

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest -q
```

For full integration checks, use an empty disposable TEST_DATABASE_URL, load the local identity
env and set QE_TEST_KEYCLOAK=1. Never test against your run history database. Migration 0004
rollback deletes all execution/closure history; retained run baselines then appear unexecuted.
Back up before migration and prefer forward fixes. See [ADR-0012](../architecture/decisions/0012-append-only-execution-attempts.md).
