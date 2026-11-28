# Verification and reproduction

Use a fresh disposable PostgreSQL database, never personal history. The suite deliberately refuses
an already populated default schema for its migration round trip; other integration fixtures create
private schemas and drop them afterward. Unit-only runs skip opt-in database/provider/browser tests.
A green unit-only run is not the complete acceptance result.

```bash
uv sync --locked --python 3.12
npm ci --prefix web
npm --prefix web run check
npm --prefix web run format:check
npm --prefix web run build
uv run python scripts/check_documentation.py
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
uv run qe validate examples
uv run qe hash-plan examples smoke
uv build
```

Original golden hash: `sha256:7a61c68130a13ec3d3045726c840e88c45fd1bd80f2d150ccca13bb6b5267205`.
An empty include_labels selector is omitted to preserve those exact legacy snapshot bytes.

With the local identity guide configured and a **new empty disposable DB URL**:

```bash
source .local/identity/env.sh
# Set TEST_DATABASE_URL securely to the fresh disposable DB; do not use .env's history DB.
# Node 22+ and Playwright Chromium/system dependencies are required.
cd web && npx playwright install --with-deps chromium && cd ..
QE_TEST_KEYCLOAK=1 QE_TEST_BROWSER=1 uv run pytest -q --tb=short
```

The browser fixture starts its isolated API on 8002 (or QE_TEST_BROWSER_PORT), uses original
committed fixtures and real OIDC, and keeps writes out of personal runs. Provider callbacks must
include the selected test origin; the existing helper/CI configure the expected local callbacks.

The four GitHub Actions jobs independently run checks/integration, container build, actual
identity/Chromium flows and an actual fresh Docker-demo startup/verifier. Default CI checks skip
real-provider cases; the identity job supplies that evidence separately. Local full-suite execution
enables both integrations together. Final measured results and run links are in the completion report.

Coverage evidence is behavioral (unit/negative/integrity/concurrency/migration/browser), not an
invented line-coverage percentage. The existing upstream Starlette/httpx TestClient deprecation
warning is tracked as a maintenance limitation. No moderated external usability or load study was run.

The documentation check validates local targets/heading anchors and the approved PNG hashes.
Showcase-specific current results and diagram/media review are in [portfolio readiness](portfolio-readiness.md);
the earlier completion report retains historical MVP evidence. External sites and Mermaid rendering
are separate review checks, not implied by the local link checker.
