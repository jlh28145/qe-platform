# QE Platform documentation

Personal, independently developed open-source portfolio project. The architecture files preserve the original review baseline; implemented behavior is documented in the development guides and implementation records. Fixtures and showcase material are synthetic; workplace material must not be contributed.

For the current runnable demonstration, start with the [isolated Docker demo](development/docker-demo.md).

Current delivery status: [completion report](release/completion-report.md),
[requirement matrix](release/requirements-traceability.md), [CLI/API reference](reference/api-and-cli.md),
[sequence diagrams](release/sequence-diagrams.md), [lessons](release/lessons-and-non-goals.md).

## Showcase and release review

- [Current showcase verification and approval checklist](release/portfolio-readiness.md)
- [v0.1.0 release notes — draft](release/v0.1.0-release-notes.md)
- [Authentic screenshots and capture provenance](assets/showcase/README.md)
- [Developer setup and detailed walkthrough](development/mvp-walkthrough.md)

## Preserved architecture baseline

1. [`architecture/review-decisions.md`](architecture/review-decisions.md) — What we decided in Architecture Review #1.
2. [`architecture/overview.md`](architecture/overview.md) — Components, data flows, interfaces, deployment, risks, boundaries.
3. [`architecture/domain-model.md`](architecture/domain-model.md) — Logical model and integrity rules.
4. [`architecture/api-contract-sketch.md`](architecture/api-contract-sketch.md) — Sample request/response shapes and failure codes.
5. [`architecture/decisions/`](architecture/decisions/) — Baseline and implementation ADRs with alternatives and consequences.
6. [`planning/mvp-backlog.md`](planning/mvp-backlog.md) — M0–M3 user stories, acceptance criteria, and P1 deferrals.
7. [`requirements/spec-v0.4.md`](requirements/spec-v0.4.md) — Preserved discovery baseline as input; not overwritten.

## North-star demonstration

Create YAML tests at pinned Git revision → publish immutable `smoke v1` → start Run A with product build and Device A config → non-engineer executes from browser, records result and evidence reference → start Run B from the **same plan version** against a different build/firmware → review distinct histories and environment snapshots. Then add JUnit ingestion, basic release gates and later approximate log/video alignment.

## Architecture choices (short)

- Modular monolith: Python + FastAPI, Typer CLI, browser execution UI.
- Git defines cases, plans, schemas and policies. PostgreSQL stores immutable published plans and all run history.
- Manual and automated outcomes are append-only `ExecutionAttempt`s.
- Versioned EnvironmentProfiles and immutable per-run EnvironmentSnapshots; TestTargets have independent frozen as-tested configurations.
- P0 evidence metadata including timestamp provenance; P1 file upload and common-event alignment.
- Scoped authorization; local Keycloak/OIDC is implemented. See ADR-0009 and the security guide for current boundaries.

## Historical design-pack guidance

The original baseline advised: commit this design pack under `docs/` as documentation, not as a project already implemented. Then create the application structure in separate development commits as the backlog items are completed. Review architecture decisions whenever new evidence challenges them.
