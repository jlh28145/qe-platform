# QE Platform MVP completion report

Date: 2026-11-28. Scope: the engineering deliverables for M0–M3/P0 in the supplied architecture,
requirements and backlog, plus the explicitly implemented P1 comparison/coverage/export increments.
The historical M0-only handoff is preserved; later user requests authorized continued development.

## Current delivery status

The M0–M3/P0 engineering MVP is complete. Implementation, automated verification, recovery
evidence and the consolidated handover are delivered on the feature branch.
This report does not claim all P1 discovery ideas or production readiness are complete.

## Implementation summary

| Foundation item | Engineering status | Result |
|---|---|---|
| FND-01 | Done | Modular Python/FastAPI/Typer app, locked dependencies, Ruff/mypy/pytest, CI and web build |
| FND-02 | Done | PostgreSQL Compose, eight guarded migrations, seed project, operational/recovery documentation |
| FND-03 | Done | Strict safe YAML/schema validation, original software/device cases, profiles, ID/label selection |
| FND-04 | Done | Fail-closed verified OIDC/project roles, scoped CI; no anonymous production write bypass |
| FND-05 | Done | Versioned canonical selection/content hashing and unchanged original smoke golden digest |

M1 delivers immutable publication, two independent frozen contexts, guided manual execution,
attributed append-only attempts, uncertain-delivery retries, target confirmation and native-clock
evidence references. M2 delivers secure bounded stable-ID JUnit ingestion, atomic receipts and
unresolved entries. M3 delivers deterministic pinned reports, immutable versioned decisions,
publication/report CLI, local Docker packaging, original seed data and recorded/reproducible demos.

Selected P1 work includes pinned comparisons/exports, exact historical context filters, per-target
coverage, explicitly selected coverage-aware policy 2 and original decision exports. These do not
claim the remaining uploads/alignment/triage/analytics roadmap is implemented.

## Major files and boundaries

```text
src/qe_platform/
  api.py, cli.py, web.py, observability.py, db.py
  catalog/       strict Git-authored definition contracts and selection
  plans/         allowlisted pinned Git publication and canonical snapshots
  contexts/      profile schemas, registry and frozen actual values
  execution/     immutable runs/attempts, browsing, reports/comparison/coverage
  ingestion/     bounded JUnit parse/mapping and atomic receipts
  evidence/      typed external references and native timebase provenance
  gates/         v1/v2 immutable policy decisions and portable receipts
  identity/      verified provider identity and project authorization
alembic/versions/   0001–0008, integrity constraints and guarded downgrade
web/src/           responsive execution/project/comparison workspace
web/tests/         actual Chromium workflows and mobile checks
scripts/           private fixture preparation, callbacks and actual demo verification
tests/             unit, negative, concurrency, migration, DB and real-provider checks
docs/              preserved baseline, implementation ADRs, guides and this handover
compose*.yaml, Dockerfile, pyproject.toml, uv.lock, web/package-lock.json
```

The final audit added the missing ID/tag selection requirement without changing existing snapshot
bytes, secret-safe JSON request diagnostics, explicit keyboard-only operator evidence and this
consolidated handover set. See [ADR-0027](../../architecture/decisions/0027-mvp-completion-gaps.md).

## Exact setup and checks

From a fresh checkout:

```bash
uv sync --locked --python 3.12
uv run python scripts/prepare_docker_demo.py
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml config --quiet
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml up -d --build --wait --wait-timeout 240
uv run python scripts/verify_docker_demo.py
```

Open http://127.0.0.1:58101/ui/ and sign in through the application using the generated private
`.local/docker-demo/identity/credentials.json`. Never share that file or replace it for existing
volumes. The verifier writes actual run IDs to private verified-runs.json; do not invent run IDs.
For host development: copy .env.example without overwriting .env, choose a local password, source
.env plus generated identity/source env scripts, start PostgreSQL, run `uv run alembic upgrade head`,
build web assets and start `uv run uvicorn qe_platform.api:app --host 127.0.0.1 --port 8001 --no-access-log`.

```bash
npm ci --prefix web
npm --prefix web run check
npm --prefix web run format:check
npm --prefix web run build
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
uv run qe validate examples
uv run qe hash-plan examples smoke
uv build
# With a NEW EMPTY disposable TEST_DATABASE_URL, configured local provider and Chromium:
source .local/identity/env.sh
QE_TEST_KEYCLOAK=1 QE_TEST_BROWSER=1 uv run pytest -q --tb=short
```

Full details: [Docker setup](../../development/docker-demo.md), [verification](../../release/verification.md),
[operations/recovery](../../release/operations.md), [API/CLI](../../reference/api-and-cli.md),
[operator demonstration](../../release/demo-acceptance.md), [traceability](../../release/requirements-traceability.md).

## Decisions and compatibility

Git remains authoring truth; PostgreSQL owns materialized immutable historical meaning. Existing
explicit-ID plan snapshots retain the original golden hash. Report/coverage watermarks exclude
unobservable atomic-import intermediate revisions. Policy 1 and its historical bytes stay unchanged;
policy 2 is explicitly selected and stores complete pair inputs. Exports never reevaluate decisions.
The web frontend is bundled TypeScript with same-origin PKCE, an accepted documented alternative
to the provisional React candidate. Database constraints supplement application checks; the database
owner remains trusted. No proprietary employer code/data/documents were introduced.

## Final verification and release artifacts

The runtime code candidate is `42ef5ff621298444e3789fc6fb4cb91536dde7b0`.
Its [hosted CI run](https://github.com/jlh28145/qe-platform/actions/runs/46155036427)
passed all four jobs: checks, identity, container and docker-demo.

| Check | Measured result |
|---|---|
| Full opt-in local suite | **355 passed**, 143.01 seconds; one upstream TestClient deprecation warning |
| Browser acceptance | **13 Chromium scenarios**, including real PKCE sign-in, keyboard operator flow and mobile layout |
| Static verification | Ruff lint/format, strict mypy (107 files), TypeScript and Prettier passed |
| Build | Web assets, Python wheel/sdist and Docker image built successfully |
| Compatibility | Original smoke digest remains `sha256:7a61c68130a13ec3d3045726c840e88c45fd1bd80f2d150ccca13bb6b5267205` |
| Clean-checkout acceptance | Fresh locked Python/JS install, separate generated identity, migrations and Docker workflow passed on ports 58201/58280; disposable stack removed |
| Recovery | Real dump restored into a new disposable database; all **17 public tables** have identical normalized contents; schema **0008** retained |
| Demonstrations | Fresh reviewer and keyboard-only operator WebM recordings; screenshots and exported synthetic report |

Local warm-request baseline (20 authenticated requests per endpoint, two cases, one target): summary
median/p95 **40.98/91.86 ms**, coverage **37.44/49.39 ms**, original gate export **24.01/27.62 ms**.
These are development-host measurements, not capacity or SLA claims. Docker Desktop rejected the
initial `/tmp` bind mount; acceptance passed from a fresh checkout under its shared development path.

The private delivery archive is `.local/releases/QE_Platform_MVP_2026-11-28.zip`, with a neighboring
SHA-256 sidecar. It contains the tracked source archive, wheel/sdist, handover documentation, selected
recordings/screenshots, normalized verification evidence and a per-file checksum manifest. The
manifest records the final delivery commit separately from the verified runtime candidate.
Generated identity credentials, environment files, browser storage and the actual database dump are
excluded. The dump remains private recovery evidence outside the delivery archive.

## Known limitations and precise follow-up

Independent non-engineer moderated usability validation, formal accessibility certification, load/
capacity/SLA studies and production security/hosting are not completed. The scripted persona is
engineering demonstration evidence, not a human study. One transient local sign-in failure during
audit did not reproduce in a rerun or ten extra verified sign-ins; no authentication checks were
relaxed. The existing Starlette/httpx TestClient deprecation warning remains maintenance work.

Raw evidence upload/scanning/redaction/retention/video resumption, manual clock alignment/playback,
applicability waivers, explicit corrections/triage, external requirements product reports, broad
analytics and offline operation remain deferred. Evidence references retain unknown/unverified
external availability/checksum/synchronization semantics. Gate pass is not deployment authorization.

The recovery drill concerns application PostgreSQL data; production provider recovery/runtime-role
separation/TLS/log retention/RPO/RTO need operational design. Base image tags are not a claim of
byte-identical hermetic builds. Private recordings/reports need review before external sharing.
No automatic GitHub release publication, merge to the default branch or production deployment is
implied by this delivery. The pushed feature branch and reproducible local demo are the deliverables.
