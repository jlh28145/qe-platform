# QE Platform

**Repeatable test execution for small quality engineering teams working across software and embedded systems.** Engineers author tests in Git; operators execute them in a browser without needing Git access.

A passing result means little without knowing which instructions, build and device configuration produced it. QE Platform freezes that context, keeps every attempt, and preserves the inputs behind each release-gate decision—even after a retest passes.

This personal, MIT-licensed project is an **engineering MVP**, developed with AI assistance and documented engineering review. All examples and showcase data are fictional. It is not a production service or an independently validated operator-usability study.

## See the workflow

### 🎬 QE Platform | 90-Second Product Walkthrough

https://github.com/user-attachments/assets/ff3e8664-17f1-4bf8-8c2e-68d8b590e98f

This is a recorded local demo using fictional test data, not a publicly hosted service. [Reproduce the walkthrough](docs/portfolio/demo-video-walkthrough.md) with the Docker and Playwright capture scripts.

![Guided manual execution with authored steps, target confirmation, outcome and observation fields](docs/assets/showcase/operator-workflow.png)

1. Publish a selected YAML plan from a pinned Git commit.
2. Create independent runs with frozen build, environment and target configurations.
3. Record manual attempts or import mapped JUnit results; retries return the original receipt.
4. Review coverage, compare runs, and save a versioned gate decision against pinned inputs.

| Project workspace | Independent contexts and outcomes |
|---|---|
| ![Authenticated project workspace listing synthetic runs](docs/assets/showcase/project-workspace.png) | ![Pinned comparison showing different builds, firmware and outcomes for the same published plan](docs/assets/showcase/run-comparison.png) |

![Release-gate history retaining the original failure alongside a later passing evaluation](docs/assets/showcase/gate-history.png)

These are captures of the running application, not mockups. [Capture provenance and larger screenshots](docs/assets/showcase/README.md) describe the synthetic scenario and reproducible capture process.

## What is implemented

- **Git/YAML authoring:** strict validation, stable case IDs, explicit-ID/label selection and deterministic snapshot hashing.
- **Immutable publication and runs:** materialized case instructions, pinned profile schemas, separate frozen environments and as-tested target configurations.
- **Guided manual execution:** target confirmation, observations, attributed append-only attempts, idempotent retries and preserved retests.
- **JUnit ingestion:** bounded parsing, explicit automation-ID mapping, atomic imports and retained unresolved entries.
- **Reports and comparison:** revision-pinned JSON/Markdown, exact historical context filters, independent run comparison and per-target coverage.
- **Saved gate receipts:** versioned policies, retained inputs/reasons and portable original decisions. New evaluations default to policy 2 and check each selected case/target pair; historical policy-1 receipts retain their original bytes.
- **Access controls:** verified OIDC/PKCE human sign-in, project roles, scoped CI ingestion with owner-bound receipts, and server-side authorization.
- **Evidence references:** typed external artifact metadata and native-clock provenance; no artifact retrieval or inferred synchronization.

## Try the local demo

Prerequisites: **Git, Python 3.12+, [uv](https://docs.astral.sh/uv/getting-started/installation/), and Docker with Compose v2**. Host Node is not required for this path; Docker builds the frontend. Docker Desktop must share the checkout directory.

```bash
git clone https://github.com/jlh28145/qe-platform.git
cd qe-platform
uv sync --locked --python 3.12
uv run python scripts/prepare_docker_demo.py
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml up -d --build --wait --wait-timeout 240
uv run python scripts/verify_docker_demo.py
```

Open [the local workspace](http://127.0.0.1:58101/ui/), choose **Sign in**, and use `demo-admin` with its generated password from `.local/docker-demo/identity/credentials.json`, viewed only on your own computer. Use the application's sign-in button; application users do not sign into Keycloak's master admin console.

The verifier creates synthetic runs and writes their actual IDs to `.local/docker-demo/verified-runs.json`. It exercises authenticated publication, retry/retest, JUnit, distinct contexts and historical fail/pass gates. Each invocation appends new demo history. Inputs are generated once; do not regenerate credentials for existing volumes.

[The authoritative demo guide](docs/development/docker-demo.md) covers expected screens, alternate ports, stop/resume, troubleshooting and optional recording. The demo uses separate volumes and loopback ports **58101/58180**; it does not use your development `.env`. There is no hosted public demo.

## Architecture and tradeoffs

```mermaid
flowchart LR
    Git["Reviewed Git YAML"] --> Publish["Pinned publication"]
    Browser["TypeScript browser workspace"] --> API["FastAPI modular monolith"]
    CLI["Typer CLI / CI JUnit"] --> API
    OIDC["OIDC provider: local Keycloak"] --> API
    Publish --> API
    API --> DB[("PostgreSQL: snapshots and append-only history")]
```

**Stack:** Python 3.12+, FastAPI, Typer, Pydantic, SQLAlchemy, PostgreSQL 17, Alembic, TypeScript, Docker Compose and Keycloak. Pytest, Playwright, Ruff, mypy and GitHub Actions provide engineering verification.

The documented design addresses reuse of reviewed instructions as builds, hardware and outcomes change. It prioritizes historical meaning over a large feature surface:

- **Git owns authoring; PostgreSQL owns execution history.** Published content survives later Git edits or source unavailability.
- **Retests append rather than overwrite.** Revision preconditions and actor-bound delivery keys handle concurrency and uncertain delivery; database guards protect historical records.
- **Gates store decisions, not moving badges.** Later attempts cannot silently turn an earlier failure receipt into a pass. A passing gate is not deployment authorization.
- **One modular backend keeps transactions local.** Domain modules separate responsibilities without the deployment overhead of microservices.
- **Identity is delegated.** Real OIDC is used in the demo and integration tests; there is no homegrown password store or anonymous write bypass.

[Architecture decisions](docs/adr/README.md) explain alternatives, consequences and implementation deviations.

## Limitations

Evidence is **references and metadata**, not hosted file upload/download, scanning or retention. Log/video alignment, amendments/triage, broad analytics and offline operation remain future work. External evidence availability and checksums are unverified.

Engineering acceptance includes real database/provider/browser tests. It does **not** establish independent non-engineer usability, accessibility certification, production security, scale or an SLA. Production TLS, runtime database roles, provider recovery and operational controls need further design. See [security boundaries](docs/release/security-and-threats.md) and [release readiness](docs/release/portfolio-readiness.md).

## Explore and contribute

| Start here | Purpose |
|---|---|
| [Documentation index](docs/README.md) | Current guides and preserved architecture baseline |
| [API and CLI](docs/reference/api-and-cli.md) | Endpoints, commands and permissions |
| [Developer setup](docs/development/setup.md) | Host setup and detailed feature runbooks |
| [Verification](docs/release/verification.md) | Exact opt-in test setup; skipped tests are not acceptance |
| [Showcase verification and checklist](docs/release/portfolio-readiness.md) | Current evidence, review gates and remaining work |
| [v0.1.0 GitHub release](https://github.com/jlh28145/qe-platform/releases/tag/v0.1.0) | Published engineering MVP, release assets and verification notes |
| [Requirements traceability](docs/release/requirements-traceability.md) | Implemented scope and deferred requirements |
| [Architectural rationale](docs/architecture/rationale.md) | Documented decisions and their engineering tradeoffs |
| [Engineering case study](docs/portfolio/execution-history-case-study.md) | Why immutable history matters and how independent review changed release gates |
| [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE) | Contribution and disclosure policies |
