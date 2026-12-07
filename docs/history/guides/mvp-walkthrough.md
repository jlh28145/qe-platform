<!-- Preserved detailed setup and milestone walkthrough from the MVP README. -->
# Developer setup and MVP walkthrough

Independent, original Quality Engineering Management Platform for small teams. Python 3.12+,
FastAPI, Typer, PostgreSQL, SQLAlchemy and Alembic. The M0–M3 engineering MVP is implemented;
immutable publication, frozen runs, manual attempt APIs and run closure are implemented.
The execution workspace supports guided runs, evidence references and authenticated JUnit imports.
Immutable release-gate evaluations are available; evidence uploads/alignment remain subsequent increments.

Signed-in project readers can [compare frozen runs](../../development/run-comparison.md), including
pinned historical outcomes and build/target configuration differences.
Comparison reports download as JSON/Markdown in the workspace or through `qe compare-runs`.
[Run-list filters](../../development/run-filters.md) find exact frozen builds, targets and firmware.

[Per-target coverage](../../development/target-coverage.md) keeps each frozen unit’s outcomes and
unexecuted cases visible independently.
[Gate policy version 2](../../development/gate-evaluations.md#default-coverage-aware-policy-version-2)
can explicitly require every pair; historical version-1 decisions remain unchanged.
Original gate receipts download as JSON/Markdown or through `qe gate-report`.

## Delivery and handover

Start with the [completion report](../releases/mvp-completion-report.md),
[requirement evidence](../../release/requirements-traceability.md),
[API/CLI reference](../../reference/api-and-cli.md), [operational recovery](../../release/operations.md)
and [security boundaries](../../release/security-and-threats.md). This is a local-team MVP, not a
production certification or a claim that the entire P1 roadmap/field-usability study is complete.

## Portfolio demo

For a separate Docker stack with generated credentials and a verified two-run/gate walkthrough,
use the [isolated Docker demo](../../development/docker-demo.md). It leaves your existing development
stack separate and includes an optional recorded browser tour.

## Setup

Install Python 3.12+ and uv; Docker Compose is needed for the database.

```bash
cp -n .env.example .env
# Edit .env: replace the local password in both entries; URL-encode special URL characters.
set -a
source .env
set +a
uv sync --locked --python 3.12
# Node 22+ builds the browser app once (and after web changes).
npm ci --prefix web
npm --prefix web run build
docker compose up -d --wait &&
uv run alembic upgrade head &&
uv run qe validate examples &&
uv run qe hash-plan examples smoke &&
uv run uvicorn qe_platform.api:app --host 127.0.0.1 --port 8001 --no-access-log
```

`GET /health` checks process liveness. `GET /ready` returns 503 until the DB is reachable
and migration 0008 is applied. Database details are never returned to clients. There are
no authentication bypasses. Publication, target registration and run creation require author/admin
permissions. Environment variables configure the app;
it deliberately does not auto-load `.env`.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest -q
uv build
```

PostgreSQL tests skip unless `TEST_DATABASE_URL` names an **empty disposable database**.
They create/drop tables, round-trip migrations and verify constraints. Never use a personal
or shared history database. CI provisions its own empty PostgreSQL service.

```bash
docker compose exec postgres createdb -U "$POSTGRES_USER" qe_test
TEST_DATABASE_URL="${QE_DATABASE_URL%/*}/qe_test" uv run pytest -q
```

For another integration run, drop/recreate only that disposable test database. The test
intentionally refuses an already populated DB. API container build: `docker build -t qe-platform .`.
Supply `QE_DATABASE_URL` when starting that image and explicitly connect it to your DB network.
CI builds the image; deployment to hosting is deferred until deployment/auth requirements exist.

## Database operations

```bash
docker compose stop                 # retain data
docker compose down                # remove containers; retain named volume
# DESTRUCTIVE local reset: discards all local DB contents
docker compose down -v
docker compose up -d --wait
uv run alembic upgrade head
```

Backup and restore (protect dumps as sensitive data; do not commit them):

```bash
umask 077
docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > qe-backup.dump
docker compose exec postgres createdb -U "$POSTGRES_USER" qe_restore
docker compose exec -T postgres pg_restore -U "$POSTGRES_USER" -d qe_restore --exit-on-error < qe-backup.dump
docker compose exec postgres psql -U "$POSTGRES_USER" -d qe_restore -c 'SELECT slug FROM projects;'
```

Restore into a new empty DB, verify migrations/data, then switch the configured database URL.
For rollback, back up first. `uv run alembic downgrade base` **drops the projects table and seed**;
use only for empty disposable development data. Protected historical records can refuse downgrade.
Never disable guards to force it; prefer restoring a tested backup for operational rollback.

## Structure

```text
src/qe_platform/
  api.py, cli.py, db.py       # adapters and persistence
  observability.py           # secret-safe request diagnostics
  catalog/                   # case schema and definition validation
  contexts/                  # profile validation, target registry and frozen context
  plans/                     # pinned Git publication and immutable snapshots
  execution/                 # frozen runs, append-only attempts and lifecycle
  ingestion/                 # bounded JUnit parser and immutable import receipts
  evidence/                  # typed existing references and native source clocks
  identity/                  # OIDC verification and project authorization
  gates/                     # immutable v1/v2 decisions and portable receipts
alembic/versions/            # eight incremental, integrity-guarded migrations
tests/                       # negative/integrity tests and real PostgreSQL smoke test
examples/                    # fictional Lumen software and simulated beacon cases
.github/workflows/ci.yml      # lint, types, tests, package and container build
compose.yaml, Dockerfile, uv.lock
docs/                        # original architecture pack and implementation records
```

Evidence-reference, ingestion and immutable gate-evaluation adapters are implemented. See [M0 decisions](../../architecture/decisions/0008-m0-foundation.md) and
[implementation report](../planning/m0-implementation.md).

## Authoring

`qe validate DIRECTORY` recursively reads `.yaml`/`.yml` in sorted order, one definition per
file. `kind` is `case`, `plan`, `environment_profile`, or `target_profile`; `schema_version` is 1. Unknown fields
fail, IDs are unique per kind within one project tree, plan references must resolve and must
not repeat. Cases require title, priority, manual/automated type, and nonempty action/expected
steps; labels and stable automation mapping are optional. Plans accept explicit IDs and
[include_labels selectors](../../development/label-selection.md), resolved at the pinned commit. Steps keep their authored order.
Python models define the contract; examples illustrate it. Environment profiles embed an
inline Draft 2020-12 JSON Schema and a validated example; remote/local `$ref` are unsupported.
There are no backend URL fetches. YAML uses safe loading, rejects duplicate/non-string keys
and limits files to 1 MB. Treat authoring trees as reviewed Git content; parser resource limits
for a future remotely supplied definition service need a separate security review.

The project contains only synthetic fixtures and is available under the [MIT License](../../../LICENSE).

Local defaults use PostgreSQL port 55432 and API port 8001 to avoid common service conflicts.
Set `QE_POSTGRES_PORT` and the port in `QE_DATABASE_URL` together when choosing another DB port.
If startup fails, resolve that error before migrations; a password failure after a bind failure
can mean the client reached a different database already using that port. Do not reset volumes
or stop unrelated services to resolve a port conflict.

## M1 identity boundary

The first M1 increment adds opt-in Keycloak sign-in and verified project permissions.
Follow [local identity setup](../../development/identity.md) for generated credentials, Swagger
sign-in, scoped CI verification and the real-provider tests. The default M0 startup still works
with auth disabled. Protected publication, run creation and result APIs require enabled identity;
the execution UI is available at /ui/.
See [ADR-0009](../../architecture/decisions/0009-oidc-authentication-boundary.md).

## Publish an immutable plan

Follow [publication setup and walkthrough](../../development/publication.md) to migrate to
the current head, configure an allowlisted Git source and publish through Swagger. Published versions
retain complete selected case content even after Git changes or becomes unavailable.
See [ADR-0010](../../architecture/decisions/0010-immutable-plan-publication.md) for transaction,
idempotency and database immutability decisions.

Verification and scope: [M1 publication implementation record](../planning/m1-publication-implementation.md).

## Two-run context slice

Follow the [two-run walkthrough](../../development/runs.md) to register a fictional unit and
create two independent runs of one plan against distinct build/firmware configurations.
The [design decision](../../architecture/decisions/0011-frozen-run-contexts.md) explains pinned
profiles, snapshot ownership, retry behavior and database enforcement.

Verification and remaining scope: [frozen run implementation record](../planning/m1-run-contexts-implementation.md).

## Manual attempts and run closure

Follow the [attempt API walkthrough](../../development/attempts.md) to record outcomes, retry a
submission, retest a case, inspect history and close a run. Executors/admins record attempts;
authors/admins complete or cancel. Read the latest run revision before each new write.
See [ADR-0012](../../architecture/decisions/0012-append-only-execution-attempts.md) and the
[implementation record](../planning/m1-attempts-implementation.md).

## Execution workspace

Open [the local workspace](http://127.0.0.1:8001/ui/) after building assets and restarting the
API. Sign in through the screen, open a run ID, confirm the frozen target, record outcomes
and inspect preserved history. There are no OAuth client fields to fill in. Existing local
identity fixtures need `uv run python scripts/configure_ui_identity.py` once while Keycloak
is running; fresh demo fixtures already include this callback; existing fixtures need the helper.
See [setup and workflow](../../development/execution-ui.md) and
[ADR-0013](../../architecture/decisions/0013-manual-execution-web.md).

## Evidence metadata

Attach existing log/video/photo/report/trace IDs or stable HTTPS references while recording an
attempt. Optional source-native clock metadata is preserved without clock conversion or alignment.
The platform does not retrieve artifacts or verify availability/checksums. See the
[evidence walkthrough](../../development/evidence.md) and
[ADR-0014](../../architecture/decisions/0014-evidence-reference-metadata.md).

## Project workspace

The [workspace home](http://127.0.0.1:8001/ui/) lists authorized project runs. Authors/admins can
select a published plan, fill pinned environment/target profile fields and create a frozen run
without copying UUIDs or JSON into Swagger. See the
[project walkthrough](../../development/project-workspace.md) and
[ADR-0015](../../architecture/decisions/0015-project-run-workspace.md).

## JUnit mapping preview (M2 groundwork)

```bash
uv run qe inspect-junit examples/junit-preview/lumen.xml examples smoke --framework pytest
```

This read-only command maps explicit testcase `qe.test_id` properties to selected working-tree
automation metadata and preserves unresolved entries. It never ingests results or requires a
database. See [preview usage](../../development/junit-preview.md),
[M1 acceptance](../planning/m1-acceptance.md) and
[M2 implementation scope](../planning/m2-junit-preview-implementation.md).

## Authenticated JUnit ingestion

CI can import bounded reports into a selected frozen run, using explicit stable test IDs and
target provenance. Mapped results append immutable attempts; unmatched entries remain in an
original import receipt. The workspace can inspect these receipts and issues.
See [integration instructions](../../development/junit-ingestion.md),
[ADR-0017](../../architecture/decisions/0017-atomic-junit-ingestion.md) and
[implementation record](../planning/m2-junit-ingestion-implementation.md).

## Revision-pinned run reports

The workspace shows server-derived outcome totals and exports JSON/Markdown reports. Authorized
clients can read historical committed revisions without later attempts changing their content.
`qe run-report` uses the API with `QE_ACCESS_TOKEN` supplied securely through the environment.
See [report usage](../../development/run-reports.md) and
[ADR-0018](../../architecture/decisions/0018-revision-pinned-run-reporting.md).
These summaries are execution facts. Separate [gate evaluations](../../development/gate-evaluations.md) preserve policy decisions against a pinned report revision.


The publication CLI completes the plan-publication part of REL-04:
`uv run qe publish-plan lumen-demo smoke FULL_COMMIT --submission-id UUID`.
It uses `QE_ACCESS_TOKEN` and the configured API source. Keep the UUID for identical retries.
See [publication setup and CLI](../../development/publication.md#publish-from-the-cli).
