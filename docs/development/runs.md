# Two runs of one published plan

This walkthrough verifies creation and frozen context. New runs start with not_run cases;
continue with [manual attempt APIs](attempts.md) to record results. Browser entry is available in the [execution workspace](execution-ui.md). Use only the fictional Lumen fixtures supplied with the project.

## Prepare and start

From the repository root, stop an older API with Ctrl+C. The demo source is already prepared
in this workspace. On a fresh checkout, prepare identity once as described in identity.md,
and generate the isolated definition repository once:

```bash
uv sync --locked --python 3.12
uv run python scripts/prepare_run_demo.py
```

If the directory already exists, reuse .local/run-demo/env.sh and publish.json. The generator
refuses to overwrite it. It creates a separate local Git commit from the original examples,
including the target profile; it does not commit the application branch. This lets you test
pending application changes without publishing a branch or relying on uncommitted definitions.

```bash
set -a; source .env; set +a
source .local/identity/env.sh
source .local/run-demo/env.sh
docker compose -f compose.yaml -f compose.identity.yaml --profile identity up -d --wait --wait-timeout 180
uv run alembic upgrade head
uv run uvicorn qe_platform.api:app --host 127.0.0.1 --port 8001 --no-access-log
```

Readiness requires the current migration head (0008). Migration 0003 adds run/context tables and retains existing
project/publication data. The demo source temporarily replaces the Lumen project's source
allowlist in this shell. Old historical reads still work; restore your usual source settings
before creating new runs from plans published from a different source alias or Git history.

## Publish and register the unit

Open http://127.0.0.1:8001/docs and authorize as demo-author. Use the generated password in
.local/identity/credentials.json; do not paste it or a bearer token into a report.

1. Execute POST /api/v1/plans/publish with .local/run-demo/publish.json. Save plan_version_id.
   A first publication returns 201; reusing previously published input returns 200.
2. Execute POST /api/v1/projects/{project}/targets with project=lumen-demo and:

```json
{
  "asset_id": "LUMEN-DEMO-07",
  "label": "Fictional Lumen beacon 07",
  "target_type": "simulated_device"
}
```

Save target_id from its response. Same registration returns 200 and the same ID; reusing an
asset ID with different metadata returns 409. GET the targets route to inspect the inventory.

## Generate stable request bodies

In a second terminal at the repository root, provide the TWO UUIDs returned above. This writes
request files once so retries retain the same submission IDs:

```bash
read -r -p "Published plan version UUID: " QE_DEMO_PLAN
read -r -p "Registered target UUID: " QE_DEMO_TARGET
export QE_DEMO_PLAN QE_DEMO_TARGET
uv run python - <<'PYREQUEST'
import json, os
from pathlib import Path
from uuid import UUID, uuid4
from qe_platform.execution.contracts import CreateRun
plan, target = UUID(os.environ["QE_DEMO_PLAN"]), UUID(os.environ["QE_DEMO_TARGET"])
root = Path(".local/run-demo")
if any((root / name).exists() for name in ["run-a.json", "run-b.json"]):
    raise SystemExit("Request files already exist; reuse them for retries.")
for name, build, firmware in [
    ("run-a.json", "fictional-build-A", "fictional-1.0.0"),
    ("run-b.json", "fictional-build-B", "fictional-2.0.0"),
]:
    request = CreateRun.model_validate({
        "project_id": "lumen-demo", "plan_version_id": plan, "submission_id": uuid4(),
        "environment": {"profile_id": "lumen-lab", "values": {
            "build_id": build, "platform": "simulated-device"}},
        "targets": [{"target_id": target, "profile_id": "lumen-beacon", "configuration": {
            "firmware": firmware, "board_revision": "A", "operating_mode": "simulation"}}],
    })
    (root / name).write_text(request.model_dump_json(indent=2) + "\n")
    print(root / name)
PYREQUEST
```

## Create and compare

3. POST /api/v1/runs using run-a.json. Expect 201. Save run_id as Run A.
4. POST the same endpoint with run-b.json. Expect 201 and a different run_id as Run B.
5. GET /api/v1/runs/{run_id} for each. Both reference the same plan_version_id and plan_digest.
   Run A retains build A/firmware 1; Run B retains build B/firmware 2. Environment snapshot IDs,
   target snapshot IDs, run-target IDs and run-case IDs are independent.
6. Each response includes the full pinned profiles, configuration digests, native submitted
   values, server capture time and verified actor. The frozen case definitions come from the
   published plan. The run is created and every case is not_run; no test was actually executed.
7. Resubmit run-a.json: expect 200 and the original Run A with unchanged actor/time/context.
   Keeping its submission UUID while changing input returns 409 IDEMPOTENCY_CONFLICT.
8. Sign in as demo-executor: creation returns 403; reading project runs returns 200. A viewer
   can also read. Anonymous requests return 401; another project's identity returns 403.

A fresh submission UUID intentionally creates another independent run, even with identical
values. Preserve a UUID when retrying an uncertain submission. Corrections require a new run;
there is no baseline edit/delete endpoint. Zero targets are supported for software-only context:
use platform=software and targets=[]. Target selection is optional in this initial contract;
attempts on a run with targets must explicitly select one of its frozen run-target IDs.
Case-specific target compatibility and confirmation UI remain subsequent work.

## Validation and operations

Values must match the pinned profile: unknown attributes, wrong types, missing required fields
or invalid enum choices return 422. Obvious credential keys, excessive size/depth, duplicate
target IDs and claimed automatic measurement provenance are rejected. Values are not echoed in
context validation errors. Do not put credentials or sensitive identifiers into allowed strings;
field checks do not replace responsible metadata authoring.

The example profiles declare version 1. Changing frozen profile content requires bumping its
version and committing/publishing the revised definitions; otherwise creation returns 409
PROFILE_VERSION_CONFLICT. Changes to firmware/build values under the SAME schema just create a
new run. Old M0 environment definitions without version are interpreted as version 1.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest -q
```

For complete PostgreSQL/OIDC checks, use a fresh disposable TEST_DATABASE_URL, source the local
identity env and set QE_TEST_KEYCLOAK=1. Tests create/drop their own isolated schemas; the existing
migration round-trip test requires an empty default schema. Never point tests at your demo data.

Migration 0003 downgrade to 0002 deletes run/context/target data while preserving published plans.
Back up first. Prefer forward fixes for actual history; do not use a reset as routine recovery.
See README for backup/restore. The migration owner can drop tables or disable triggers, so keep
runtime DDL/ownership privileges separate in a deployment. No production deployment was added.
