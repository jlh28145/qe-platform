# Codex Handoff — Quality Engineering Management Platform, Milestone M0

You are the implementation engineer for my **personal, independent, open-source Quality Engineering Management Platform**. Begin implementation now, but **only for M0 (Foundation)**. Do not merely create a plan: inspect the working directory, implement what you can, run the tests, and report exactly what works.

## Source of truth and order of work

I will provide the `QE_Platform_Architecture_Review_v0.1.zip` architecture pack. If its contents are already checked into the repository under `docs/`, read those files in place. Otherwise, unpack/copy the design files into `docs/`, preserving the folder structure. Read these documents in this order:

1. `docs/README.md`
2. `docs/architecture/review-decisions.md`
3. `docs/architecture/overview.md`
4. `docs/architecture/domain-model.md`
5. `docs/architecture/api-contract-sketch.md`
6. `docs/architecture/decisions/0001-*.md` through `0007-*.md`
7. `docs/planning/mvp-backlog.md`
8. `docs/requirements/spec-v0.4.md`

If the architecture pack is not accessible, tell me specifically what is missing and proceed with the noncontroversial M0 foundation only. Do not invent decisions or pretend to have read documents you cannot access. Treat the ADRs as accepted architectural baselines, except authentication provider and frontend choices, which remain provisional. If a technical constraint requires a change, document the alternative and tradeoff instead of silently deviating.

## Product goals and constraints

Audience: small QE teams (2–10 engineers) working with non-engineer testers such as pilots, technicians, and operators. Long-term workflows include Git-authored test cases and plans, guided manual execution, CI ingestion, vehicle/device and software environment snapshots, immutable history, evidence references, and later approximate log/video alignment.

**Strict independence:** This is a personal portfolio product. Use original code and fictional sample products, test cases, assets and device identifiers. Do **not** incorporate or recreate proprietary NODA/PDW source code, documents, internal schemas, test cases, infrastructure details, or credentials. No real workplace datasets, integrations, or brand-specific examples.

Architecture:
- **Modular monolith:** Python 3.12+ with FastAPI backend, Typer CLI, explicit domain/services boundaries.
- **Git:** authoritative source for YAML case, plan, environment profile and policy definitions.
- **PostgreSQL:** future shared run history, immutable published plan versions and frozen environment/target snapshots. Use SQLAlchemy 2.x and Alembic for persistence/migrations.
- **Browser execution UI:** planned for M1, simple enough for non-engineers; do **not** build it yet.
- **Evidence metadata and native timebases:** preserved in design; actual uploads and log/video synchronization are deferred.
- **Auth:** server-enforced authorization boundary; OIDC for deployed human accounts and scoped CI machine credentials are the direction. Do not build a homemade password database or inadvertently expose a production auth bypass.

## Execute M0, not M1

Complete as much of these as possible in a clean series of reviewable changes:

**FND-01 — Project foundation**
- Inspect the repository; preserve existing work and conventions. If blank, scaffold an understandable monorepo with `src/` (or equivalent), `tests/`, `examples/`, `docs/`, `alembic/`, and scripts/configuration.
- Separate `catalog`, `plans`, `execution`, `contexts`, `evidence`, `ingestion`, `gates`, and `identity` conceptually; implement **only modules needed for M0**. Avoid empty boilerplate modules unless useful to show boundaries.
- Set up `pyproject.toml`, formatting/linting (Ruff), type checks (mypy), pytest, and a GitHub Actions CI workflow. Add an executable `qe` CLI and minimal FastAPI app with health/readiness routes; place business logic outside API route handlers.

**FND-02 — PostgreSQL and migrations**
- Add Docker Compose for PostgreSQL and a reproducible local backend startup. No unnecessary extra services.
- Introduce a minimal, coherent schema and Alembic migration(s) needed for the foundation (e.g. a fictional project record and relevant constraints). Do **not** prebuild the whole M1/M2 schema without implementing its invariants.
- Include documented commands for startup, migrations, shutdown and reset; document backup/restore steps. Smoke-test migrations on a fresh PostgreSQL database.
- Ensure secrets and local database configuration are injected through environment variables; ship `.env.example` but no real `.env` or credentials.

**FND-03 — Definition validation and original fixtures**
- Define a small, versioned YAML test case schema that supports stable case ID, title, priority, test type (manual/automated), plain-language steps and expected results, labels and optional automation mapping.
- Add **synthetic** fixture definitions including at least one software-only test and one fictional embedded/device test. Include a small plan definition referencing them and a schema-governed environment profile example.
- Implement `qe validate` with deterministic behavior, safe YAML loading, duplicate-ID detection across files, useful file/field error messages, and a non-zero exit for invalid data. Keep Git authoring separate from execution history.
- Cover valid definitions, invalid fields, malformed YAML, unsafe tags and duplicates with automated tests.

**FND-04 — Authentication boundary spike**
- Document and test the design for anonymous write denial, executor vs author permissions, and scoped CI identity without requiring full OIDC deployment in M0.
- If a seeded local demo identity is used, it must be explicit, dev-only, loopback-only, and fail closed outside development. Never silently ship open write endpoints. If auth setup would block M0, ship read-only/health-only endpoints and an ADR/spike with the implementation decision needed before M1.

**FND-05 — Canonical plan snapshot and hashing spike**
- Implement a pure, well-tested deterministic canonicalization helper for selected case definitions and plan metadata, with a documented schema/algorithm version and SHA-256 digest.
- Normalize ordering (keys and selected cases), define serialization and text/Unicode rules, and test that changing mapping key order does not change the digest, while changing selected content does.
- Define what the future publisher must persist: the full immutable selected-case contents, case revisions/digests, source Git commit, canonical digest and published plan version. No M1 publication endpoint yet.

## Engineering quality bar

- Prefer small, understandable modules over frameworks for their own sake.
- Add negative-path and integrity tests, not only happy paths.
- Run tests and CI-equivalent commands and **report real results**; do not claim unrun checks passed.
- At least one PostgreSQL-backed migration/integration smoke test where the environment supports Docker/Postgres. State clearly if unavailable.
- Never commit secrets. Avoid network calls to live systems, GitHub pushes, destructive cleanup, or changing repo settings without explicit authorization.
- Make reasonable implementation choices autonomously. Ask only if blocked by a genuinely consequential decision. Document assumptions.
- Keep data schemas reasonably extensible for future embedded systems, but do not implement video/log synchronization, uploads, full auth, frontend, automated JUnit ingestion, or release gates at M0.

## Deliverables and completion report

Make the code and configuration changes in the working repository. At the end, provide:

1. Short implementation summary, explicitly mapped to FND-01..FND-05 with `done / partial / blocked` status.
2. Repository tree and major files changed.
3. Exact setup commands to start PostgreSQL, apply migrations, validate sample YAML, start API, and run checks.
4. Test/lint/type-check results and any checks you could not run.
5. Decisions and assumptions (especially auth, canonical hashing and DB constraints), with any new ADRs.
6. Known risks and precise next steps for **M1 manual vertical slice**: YAML -> immutable published plan v1 -> two runs against distinct frozen build/device configurations -> guided browser entry -> attributable results.

**Definition of success:** After a fresh clone and documented setup, an engineer can run a local database and API, migrate the schema, validate original synthetic test definitions using the CLI, obtain stable canonical hashes, and run the automated checks. Nothing should be described as production-ready when it is not.
