# Publish and read an immutable plan

This M1 increment adds publication, not execution. Use the synthetic Lumen project, with the
identity provider from [identity setup](identity.md). Source repositories are configured by the
operator; request JSON cannot select an arbitrary local path or remote URL.

## Start the migrated backend

From the repository root, stop any older API process with Ctrl+C, then:

```bash
uv sync --locked --python 3.12
set -a; source .env; set +a
source .local/identity/env.sh
docker compose -f compose.yaml -f compose.identity.yaml --profile identity up -d --wait --wait-timeout 180
uv run alembic upgrade head
export QE_PUBLICATION_SOURCES="$(python3 -c 'import json,pathlib; print(json.dumps({"lumen-demo":{"source_id":"lumen-demo-definitions","repository":str(pathlib.Path.cwd().resolve()),"definitions_path":"examples"}}))')"
uv run uvicorn qe_platform.api:app --host 127.0.0.1 --port 8001 --no-access-log
```

Generate identity fixtures once if not already present, following the identity setup guide.
The API needs the current migration head (0008; publication was introduced in 0002) for readiness; no existing project rows are replaced. No publication
is made by migration or startup. Add the generated source JSON to your environment management
if you want it to survive a new shell. Default source configuration is empty, so publishing
without it returns 503 SOURCE_UNCONFIGURED. Repository relocation requires updating its path.

## First publication in Swagger

Open http://127.0.0.1:8001/docs. Authorize as demo-author using the generated local password.
In another terminal in the repository root, generate a request body:

```bash
python3 - <<'PYBODY'
import json, subprocess, uuid
print(json.dumps({
    "project_id": "lumen-demo",
    "plan_id": "smoke",
    "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    "submission_id": str(uuid.uuid4()),
}, indent=2))
PYBODY
```

The committed M0 examples already provide a valid source. Uncommitted files are intentionally
ignored. Copy the generated JSON into POST /api/v1/plans/publish and execute it. Keep that UUID
with the request if you need to retry after a connection failure.

Expected first response: 201, a plan_version_id, version_number 1 (on an unpublished project),
published_label smoke v1, full source commit, algorithm/digests, publisher/time and snapshot.
The snapshot includes the complete selected cases and revision digests. If the same input was
already published, expect 200 and the existing version instead. These are immutable local
history records; corrections publish a new version rather than editing this one.

Check:

1. Repeat the exact body: 200 and the same version, digest, publisher and time.
2. Change only submission_id to another UUID: still the same version and 200.
3. Keep an already used UUID but change plan_id: 409 IDEMPOTENCY_CONFLICT; no new version.
4. GET /api/v1/plans/{plan_version_id}: frozen content, accessible to project members.
5. Sign in as demo-executor: publication returns 403; viewing the published plan returns 200.
6. Without authentication: publication/read return 401. Do not share bearer tokens in reports.

To publish changed content, author and commit a revised definition through normal Git review,
then use its full commit and a fresh submission UUID. Older versions retain their full contents.
Branch names, abbreviated hashes, tag objects, unsafe definitions and unknown commits are
rejected. No API writes authored YAML or modifies the source working tree.

## Automated checks and database operations

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest -q
```

For PostgreSQL tests, set TEST_DATABASE_URL to an explicitly disposable PostgreSQL database,
then run pytest. The existing migration round-trip test requires an empty default schema and
leaves it migrated; start with a fresh disposable database for a full repeat. Publication tests
create/drop only their own randomly named schemas within that database. They cover real row
locks, concurrent delivery/version allocation, rollback, tamper rejection and historical reads
with Git offline. Unit Git tests cover SHA-1/SHA-256 repositories, replacement refs, malformed
YAML, symlinks and gitlinks. SQLite does not qualify these invariants.

Migration 0002 adds three tables, triggers and constraint functions. Its downgrade to 0001
removes all publication history. Do not use downgrade/reset as routine recovery after publishing
real records. Follow the README's backup/restore procedure; a forward migration is preferable.
Deployment must give the runtime role DML access without owner/DDL privileges. Keycloak,
publication and database configuration are local development support, not a production deployment.

The backend image includes Git and uses locked Python dependencies. Mount only the configured
source repository read-only, and supply its in-container absolute path in QE_PUBLICATION_SOURCES.
Keep the database/provider network URLs appropriate for the container network; host loopback
addresses inside a container refer to that container.

## Publish from the CLI

`qe publish-plan` uses the same authenticated API as Swagger. The operator must configure the
project's server-side Git source first. The CLI does not upload your working tree, read the
server database, or resolve a branch name. Only a full lowercase Git commit hash is accepted.
Author/admin permission is required; viewer, executor and CI credentials cannot publish.

Set `QE_ACCESS_TOKEN` through your local credential environment, then run:

```bash
# Generate once; retain this UUID with the exact project/plan/commit for retries.
uv run python -c 'from uuid import uuid4; print(uuid4())'
# Replace COMMIT and SUBMISSION_UUID with their actual values.
uv run qe publish-plan lumen-demo smoke COMMIT \
  --submission-id SUBMISSION_UUID --api-url http://127.0.0.1:8001
```

Success prints JSON containing `created`, `submission_id`, and `plan` (the complete verified
publication receipt). `created=true` means HTTP 201; an existing publication returns HTTP 200 and
`created=false`. Save the JSON if needed. This command never silently generates a new retry UUID.

After a timeout, invalid response or connection loss, publication may already have committed.
Retry the **identical project, plan, commit and submission UUID**. Never generate a new UUID merely
because the response was lost. A conflict requires reviewing the original input; the CLI does not
automatically retry or alter it. Error output omits response bodies and access tokens.

The client accepts HTTPS origins or loopback HTTP, rejects embedded URL credentials/paths, and
refuses redirects to avoid forwarding bearer credentials. Receipts are bounded to 10 MB and checked
against the requested project/plan/commit, canonical snapshot and case revisions, selected count,
and source-input digest. These checks establish content consistency, not independent server
attestation. Existing publication authorization/idempotency rules remain unchanged.

For human-readable execution output, use `qe run-report RUN_UUID --format markdown` after a run
exists; publication output itself is machine-readable JSON.
