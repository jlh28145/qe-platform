# Portfolio showcase readiness

Date: 2026-11-28. Candidate branch: `chore/portfolio-showcase-v0.1`, based on completed MVP
`45e3e308b626fa03eae8b80c8d67f44875c312f6`. Target: `main` (earlier implementation).
The showcase pass changes presentation, documentation and capture tooling; it adds no product milestone.
Review: [PR #1 to main](https://github.com/jlh28145/qe-platform/pull/1), left open and unmerged for independent Claude Code review.

## Visitor acceptance

The README states the audience/problem first, shows actual synthetic workflows, distinguishes
Git authoring from immutable execution history, explains tradeoffs, offers one Docker onboarding
path and links implementation evidence and limitations. Detailed prior README material is preserved
in the [developer walkthrough](../guides/mvp-walkthrough.md). The [media index](../../assets/showcase/README.md)
explains capture provenance. No hosted service, field study or security certification is implied.

## Current verification

These results were rerun for this showcase pass, not copied from the MVP report:

| Check | Current result |
|---|---|
| Full opt-in pytest | **355 passed, 1 warning, 136.55 seconds**; PostgreSQL, real Keycloak and 13 Chromium scenarios enabled |
| Locked installs and frontend | `uv sync --locked --python 3.12`, `npm ci --prefix web`, TypeScript, Prettier and web build passed; npm reported zero vulnerabilities in its bounded dependency audit |
| Python | Ruff lint/format, strict mypy (**108 files**, including new docs checker), examples validation, original golden hash and wheel/sdist build passed |
| Fresh clone | Local Git clone of `7ba87ab7612931bf8c13515d7eec148ab85d388f`, empty generated demo state, no inherited app environment; **86.13 seconds** through Docker/identity/migrations/verifier/web checks/capture |
| Demo behavior | Authenticated publication/replay, two frozen contexts, retry/retest, JUnit, immutable fail/pass gates, comparison/report exports and operator save verified |
| Schema | Fresh startup applied migrations through **0008**; full suite exercised migration/integrity/guard cases on disposable PostgreSQL |
| Media | Four fresh PNGs (**428,345 bytes total**), all inspected at full size; image hashes in [manifest](../../assets/showcase/manifest.json) |
| Markdown | Local targets, heading anchors and image hashes checked with `scripts/check_documentation.py` |
| Diagrams | All **9 Mermaid diagrams** actually rendered in Chromium with temporary Mermaid 11.12.1; four pre-existing sequence-message semicolon errors found and fixed |
| Hosted CI | [Current PR/head checks](https://github.com/jlh28145/qe-platform/pull/1/checks) are authoritative; no old run is represented as current verification |

The test run used a new empty `qe_showcase_verify` database in a task-owned test container. The
fresh clone used Compose project `qe-showcase-verify` on loopback 58201/58280 with independent
volumes and generated identity. Existing developer and portfolio histories were not reset.
The clone reused the Docker build cache; this is a clean-source/state acceptance, not a hermetic
build or a macOS/Windows test. Only docs, capture/check tooling and CI documentation checks change
after that fresh-clone candidate; application/runtime source remains the completed MVP.

Commands (repository root unless noted):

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
# Set TEST_DATABASE_URL to a NEW EMPTY disposable database, then:
source .local/identity/env.sh
QE_TEST_KEYCLOAK=1 QE_TEST_BROWSER=1 uv run pytest -q --tb=short
```

Fresh-clone demo used:

```bash
uv run python scripts/prepare_docker_demo.py --api-port 58201 --idp-port 58280
docker compose -p qe-showcase-verify --env-file .local/docker-demo/compose.env -f compose.demo.yaml config --quiet
docker compose -p qe-showcase-verify --env-file .local/docker-demo/compose.env -f compose.demo.yaml up -d --build --wait --wait-timeout 240
uv run python scripts/verify_docker_demo.py
# After installing web dependencies and Chromium, from web/:
node capture-showcase.mjs ../.local/docker-demo /PRIVATE/OUTPUT
```

The exact test database URL/password, OAuth state, provider credentials and raw logs are private.
The pre-existing TestClient warning is not suppressed. An initial test-container startup needed
readiness before `createdb`; retry after `pg_isready` succeeded. Initial sequence diagrams failed
rendering; punctuation fixes were rerendered successfully. No product/security control was relaxed. GitHub repository and local demo entry points returned HTTP 200.
The uv installation page rejected a raw urllib request (403) but loaded through the web reader; its
authoritative link is retained. This does not claim every historical external link was fetched.

## Security and privacy review

Fetched public branches and scanned all reachable local Git history, not just the working tree.
The initial scan covered **404 distinct reachable blobs**, with zero sensitive-path or credential-pattern findings.
Literal-assignment review found only an explicitly synthetic test token; CI uses disclosed disposable
`ci-only-password` and `.env.example` uses replacement placeholders. Runtime credentials are generated.
The post-media candidate scan covered **425 reachable blobs**, again with no findings.
The final scan before handover must also be clean; these counts describe measured candidates, not an exhaustive security guarantee.
The bounded scan checks sensitive filenames, private keys, GitHub/Google API tokens, AWS keys and JWT patterns;
credential assignment matches are manually reviewed for disposable literals/placeholders. This bounded
review cannot prove the absence of every secret or substitute for independent security review.
Do not paste tokens or raw generated realm/config/credential files into review artifacts.

Review screenshots at full size before copying them into tracked assets. Captures use only generated
Lumen data, page sections without browser/account chrome or sign-in screens, and no auth traces.
No video, private identity import, environment configuration, database dump or browser storage is
included in the showcase commit. Synthetic run UUIDs are not credentials.

## Release-readiness checklist

- [x] Current Python/TypeScript checks, full opt-in tests and package builds pass.
- [x] Fresh-clone synthetic Docker journey passes on independent ports/volumes.
- [x] Public screenshots inspected; sensitive artifacts absent from tracked files/history scan.
- [x] Local Markdown targets/anchors, image links and README diagram validate.
- [x] Showcase branch pushed; [PR #1](https://github.com/jlh28145/qe-platform/pull/1) targets `main` and remains unmerged.
- [ ] Owner confirms the final-head [hosted checks](https://github.com/jlh28145/qe-platform/pull/1/checks) before approving merge.
- [ ] Owner performs independent Claude Code review of the entire MVP plus showcase diff.
- [ ] Findings resolved and owner explicitly approves merge.
- [ ] After merge, separately approve/create `v0.1.0` tag and publish reviewed release notes.
- [ ] Decide any future hosting/security/operations work separately; no public deployment is prepared.

## Repository settings proposal

Description: **Quality engineering for software and embedded teams: Git-authored tests, immutable run contexts, guided execution and auditable release gates.**

Topics: `quality-engineering`, `test-management`, `software-testing`, `embedded-systems`, `fastapi`,
`python`, `postgresql`, `junit`, `oidc`, `portfolio-project`.

These settings are proposed for owner review; repository metadata is not changed by this pass.
Release videos could be reviewed as eventual release assets; large recordings remain outside Git.
