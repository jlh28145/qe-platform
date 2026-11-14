# API Contracts and Failure Cases — Design Sketch v0.1

**Status:** Proposed, not an implemented OpenAPI definition. The real API will be defined in Pydantic schemas and contract-tested. This provides precise examples for the architecture review.

## 1. Publish a plan

`POST /api/v1/plans/publish`

```json
{
  "project_id": "fictional-lab",
  "plan_id": "smoke",
  "git_commit": "<verified full Git commit OID>",
  "submission_id": "c81af2e3-3527-4a54-b6dd-ea9830e3e384"
}
```

Response `201 Created` (same input republish returns existing publication/`200 OK`):

```json
{
  "plan_version_id": "pv-0001",
  "plan_id": "smoke",
  "version_number": 1,
  "published_label": "smoke v1",
  "source_git_commit": "<verified full Git commit OID>",
  "canonical_digest": "sha256:<digest>",
  "selected_case_count": 2
}
```

- Unknown Git commit: `422` with code `SOURCE_COMMIT_UNAVAILABLE`.
- Invalid selections or duplicate case IDs: `422` with case IDs/files in diagnostics.
- Same requested version + different content: `409` (never mutate PlanVersion).
- No author permission: `403`.

## 2. Start a run

`POST /api/v1/runs`

```json
{
  "plan_version_id": "pv-0001",
  "environment": {
    "profile_id": "simulated-device",
    "profile_schema_version": 1,
    "product": {"id": "fictional-control-app"},
    "software": {"build_id": "build-001"},
    "platform": {"kind": "simulation"},
    "extensions": {"demo": {"scenario": "indoor"}}
  },
  "targets": [
    {
      "test_target_id": "DEVICE-DEMO-07",
      "configuration": {
        "hardware": {"board_revision": "C"},
        "software_components": {"controller": "2.1.4"}
      },
      "capture_source": "operator-entry"
    }
  ]
}
```

- System computes run UUID, validates environment profile and extensions, freezes snapshots and links to run.
- If as-tested configuration is revised after execution, create a new run.
- Reject secrets, missing required attributes and unregistered targets with usable errors.
- Supports zero targets for configured software-only projects; target can be mandatory for embedded projects.

## 3. Submit a manual attempt

`POST /api/v1/runs/{run_id}/attempts`

Header: `Idempotency-Key: <client-generated UUID>`

```json
{
  "run_case_id": "rc-0001",
  "run_target_id": "rt-0001",
  "outcome": "failed",
  "observation": "Simulated control did not stop within expected interval",
  "client_recorded_at": "2026-11-14T15:01:00Z",
  "evidence_references": [
    {
      "kind": "log",
      "locator_type": "artifact_id",
      "locator": "DEMO-LOG-004",
      "timebase": {
        "domain": "device_monotonic_since_boot",
        "units": "milliseconds",
        "origin": "boot-session-demo-1",
        "sync_quality": "unknown"
      }
    }
  ]
}
```

Response `201` includes `attempt_id`, `recorded_at` (server time), `actor_id` (from auth, **not** trusted from JSON), stored outcome and `run_case_current_state`.

- Same key/same payload -> prior receipt; same key/different payload -> `409 IDEMPOTENCY_CONFLICT`.
- Different run's RunTarget or unselected RunCase -> `422 INVALID_RUN_CONTEXT`.
- Completed run -> `409 RUN_CLOSED`.
- Unauthenticated -> `401`, insufficient role -> `403`.
- Failed/blocked without a reason, if required by policy -> `422 REASON_REQUIRED`.

## 4. View two runs of the same plan

`GET /api/v1/plans/{plan_version_id}` displays frozen selected case content.

`GET /api/v1/runs/{run_id}/summary` reports:

```json
{
  "run_id": "run-A",
  "plan_version_id": "pv-0001",
  "environment_snapshot_digest": "sha256:<digest>",
  "target_snapshots": ["DEVICE-DEMO-07@sha256:<digest>"],
  "totals": {
    "selected": 2,
    "not_run": 0,
    "passed": 1,
    "failed": 1,
    "blocked": 0,
    "skipped": 0
  }
}
```

Run B has a separate run ID and context, but may link `pv-0001` unchanged. Comparing runs should highlight changed build and firmware explicitly; a result difference doesn't automatically prove causality.

## 5. Integrity / safety contracts

- Pydantic validation and project-specific JSON Schema validation run on **every** write path, not only CLI.
- YAML parser uses safe loading and a restricted data schema; no executable/custom tags.
- JUnit import rejects external entity processing, excessive file size and invalid mappings; raw failures surface as safely escaped text.
- No arbitrary user-supplied backend URL fetch for evidence. A browser link preview is restricted and rendered safely.
- All error responses include stable `code`, readable `message`, `details` and `request_id`.
- `Actor` and `recorded_at` are server determined. Optional client time is additional provenance, not authoritative ordering.
