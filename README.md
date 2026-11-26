# QE Platform — Foundation and Frozen Run Contexts

Independent, original Quality Engineering Management Platform for small teams. Python 3.12+,
FastAPI, Typer, PostgreSQL, SQLAlchemy and Alembic. This is a development foundation;
manual execution, ingestion and evidence workflows are not implemented. Immutable plan
publication, run creation with frozen context, and their identity boundary are implemented.

## Setup

Install Python 3.12+ and uv; Docker Compose is needed for the database.

```bash
cp -n .env.example .env
# Edit .env: replace the local password in both entries; URL-encode special URL characters.
set -a
source .env
set +a
uv sync --locked --python 3.12
docker compose up -d --wait &&
uv run alembic upgrade head &&
uv run qe validate examples &&
uv run qe hash-plan examples smoke &&
uv run uvicorn qe_platform.api:app --host 127.0.0.1 --port 8001
```

`GET /health` checks process liveness. `GET /ready` returns 503 until the DB is reachable
and migration 0003 is applied. Database details are never returned to clients. There are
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
docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > qe-backup.dump
docker compose exec postgres createdb -U "$POSTGRES_USER" qe_restore
docker compose exec -T postgres pg_restore -U "$POSTGRES_USER" -d qe_restore --exit-on-error < qe-backup.dump
docker compose exec postgres psql -U "$POSTGRES_USER" -d qe_restore -c 'SELECT slug FROM projects;'
```

Restore into a new empty DB, verify migrations/data, then switch the configured database URL.
For rollback, back up first. `uv run alembic downgrade base` **drops the projects table and seed**;
use only for disposable development data. Prefer restoring a tested backup for operational rollback.

## Structure

```text
src/qe_platform/
  api.py, cli.py, db.py       # adapters and foundation persistence
  catalog/                   # case schema and definition validation
  contexts/                  # profile validation, target registry and frozen context
  plans/                     # pinned Git publication and immutable snapshots
  execution/                 # run creation and fixed plan/target membership
  identity/                  # OIDC verification and project authorization
alembic/versions/            # project foundation, publication and frozen runs
tests/                       # negative/integrity tests and real PostgreSQL smoke test
examples/                    # fictional Lumen software and simulated beacon cases
.github/workflows/ci.yml      # lint, types, tests, package and container build
compose.yaml, Dockerfile, uv.lock
docs/                        # original architecture pack and implementation records
```

Evidence, ingestion and gates modules will be introduced when their behavior is
implemented. See [M0 decisions](docs/architecture/decisions/0008-m0-foundation.md) and
[implementation report](docs/planning/m0-implementation.md).

## Authoring

`qe validate DIRECTORY` recursively reads `.yaml`/`.yml` in sorted order, one definition per
file. `kind` is `case`, `plan`, or `environment_profile`; `schema_version` is 1. Unknown fields
fail, IDs are unique per kind within one project tree, plan references must resolve and must
not repeat. Cases require title, priority, manual/automated type, and nonempty action/expected
steps; labels and stable automation mapping are optional. Steps keep their authored order.
Python models define the contract; examples illustrate it. Environment profiles embed an
inline Draft 2020-12 JSON Schema and a validated example; remote/local `$ref` are unsupported.
There are no backend URL fetches. YAML uses safe loading, rejects duplicate/non-string keys
and limits files to 1 MB. Treat authoring trees as reviewed Git content; parser resource limits
for a future remotely supplied definition service need a separate security review.

The project contains only synthetic fixtures and is available under the [MIT License](LICENSE).

Local defaults use PostgreSQL port 55432 and API port 8001 to avoid common service conflicts.
Set `QE_POSTGRES_PORT` and the port in `QE_DATABASE_URL` together when choosing another DB port.
If startup fails, resolve that error before migrations; a password failure after a bind failure
can mean the client reached a different database already using that port. Do not reset volumes
or stop unrelated services to resolve a port conflict.

## M1 identity boundary

The first M1 increment adds opt-in Keycloak sign-in and verified project permissions.
Follow [local identity setup](docs/development/identity.md) for generated credentials, Swagger
sign-in, scoped CI verification and the real-provider tests. The default M0 startup still works
with auth disabled. Publication and frozen run creation are available; result entry and the
execution UI are subsequent increments.
See [ADR-0009](docs/architecture/decisions/0009-oidc-authentication-boundary.md).

## Publish an immutable plan

Follow [publication setup and walkthrough](docs/development/publication.md) to migrate to
the current head, configure an allowlisted Git source and publish through Swagger. Published versions
retain complete selected case content even after Git changes or becomes unavailable.
See [ADR-0010](docs/architecture/decisions/0010-immutable-plan-publication.md) for transaction,
idempotency and database immutability decisions.

Verification and scope: [M1 publication implementation record](docs/planning/m1-publication-implementation.md).

## Two-run context slice

Follow the [two-run walkthrough](docs/development/runs.md) to register a fictional unit and
create two independent runs of one plan against distinct build/firmware configurations.
The [design decision](docs/architecture/decisions/0011-frozen-run-contexts.md) explains pinned
profiles, snapshot ownership, retry behavior and database enforcement.

Verification and remaining scope: [frozen run implementation record](docs/planning/m1-run-contexts-implementation.md).
