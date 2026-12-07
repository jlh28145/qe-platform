# Developer setup

For the shortest reproducible start, use the [isolated Docker demo](docker-demo.md). It generates
its own source/identity and does not require manual Swagger payloads or host Node.

Host development requires Python 3.12+, uv, Node 22+, Docker Compose v2 and Git. From the checkout:

```bash
cp -n .env.example .env
# Choose a local password in both entries; preserve any existing .env.
set -a
source .env
set +a
uv sync --locked --python 3.12
npm ci --prefix web
npm --prefix web run build
docker compose up -d --wait
uv run alembic upgrade head
uv run qe validate examples
```

Use [local identity setup](identity.md) to generate/start Keycloak and source its env file, then
[publication setup](publication.md) to configure an allowlisted synthetic Git source. Protected
routes require real enabled identity and project permissions; health-only startup is not a working
execution demo. Start the configured app:

```bash
uv run uvicorn qe_platform.api:app --host 127.0.0.1 --port 8001 --no-access-log
```

Do not reset existing volumes for a password or port error. Readiness compares the database revision
against the supplied Alembic migration directory (current head 0009). The app owns one bounded pool
per instance/worker, created during startup and disposed at shutdown; tests must enter TestClient's
context or explicitly supply a fixture-owned engine to standalone routers. Run from the checkout
root so the migration configuration is available.

Use the [verification guide](../release/verification.md) for Ruff, mypy, pytest, PostgreSQL/provider/
browser checks and builds. Use a new empty disposable database for the full migration suite.
[Operations](../release/operations.md) covers backup/restore and downgrade refusal. Detailed
[current feature runbooks](../README.md) are separate from [historical milestone notes](../history/README.md).
