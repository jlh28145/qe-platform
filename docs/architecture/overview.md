# Quality Engineering Management Platform — System Architecture v0.1

**Status:** Architecture review baseline (proposed decisions for an independent personal portfolio project)  
**Date:** 2026-11-14  
**Source requirements:** [`../requirements/spec-v0.4.md`](../requirements/spec-v0.4.md)  
**Primary users:** One small QE team (2–10 engineers) coordinating engineers, pilots, operators, and technicians.  
**Scope:** One demo project; manual and automated verification; hybrid Git/database storage.

## Architecture in one sentence

A **modular Python monolith** exposes a versioned REST API to a responsive manual execution web app and a developer CLI. **Git** is the system of record for authored case/plan/policy definitions; **PostgreSQL** stores published immutable plan contents and runtime history; an **EvidenceStore** abstraction records evidence references and enables controlled uploads later.

## Component diagram

```mermaid
flowchart TB
  subgraph People[Clients]
    E[Engineer CLI]
    U[Executor Web UI]
    C[CI reporting client]
    R[Reviewer Web UI]
  end
  subgraph Host[Single deployable backend — FastAPI modular monolith]
    A[REST routes + authz]
    T[Definitions + Plan Publisher]
    X[Execution + Target/Environment]
    I[JUnit Ingestion]
    G[Gate Evaluator]
    V[Evidence metadata + future alignment]
    A --> T
    A --> X
    A --> I
    A --> G
    A --> V
  end
  E --> A
  U --> A
  C --> A
  R --> A
  T --> GS[(Read-only Git checkout)]
  T --> DB[(PostgreSQL)]
  X --> DB
  I --> DB
  G --> DB
  V --> DB
  V -. P1 files .-> FS[(File / object store)]
  A --> IDP[OIDC identity provider]
```

**Diagram semantics:** One server process/deployment, not independently deployed services. For P0, Git can be a verified local clone pointed to a commit; the backend never directly writes to the author's working tree.

## Module boundaries and ownership

| Module | Owns | Does not own |
|---|---|---|
| `catalog` | Case parser, schema and ID validation, Git revision references, deterministic case selection | Runtime results or operator authentication |
| `plans` | PlanDefinition validation; immutable PlanVersion/PlanItem publication and export | Changing published plans or executing tests |
| `execution` | Run lifecycle, RunCase projection, append-only ExecutionAttempt, idempotency on manual submission | Authoring tests in Git |
| `contexts` | Versioned EnvironmentProfile, EnvironmentSnapshot, TestTarget inventory, TestTargetSnapshot, RunTarget | Claiming unknown values were automatically measured |
| `ingestion` | JUnit XML adapter, ID mapping, import receipts, duplicate/conflict checks | Deciding release readiness |
| `evidence` | Typed evidence references, timestamp provenance, interface for future uploaded artifacts | Video transcoding or precise time alignment in P0 |
| `gates` | Versioned gate input/policy evaluation and immutable evaluation record | Human release approval |
| `identity` | Actor correlation, authorization checks, CI token scopes | Building a custom password store |

Cross-module calls use explicit Python service interfaces; shared database is permitted within the monolith, but no module bypasses another module's write invariants. Split into services only after a measured reason.

## Primary decisions

1. **ADR-0001** — Modular monolith, not microservices. Smaller ops and easy local development; boundaries remain explicit.
2. **ADR-0002** — Git owns definitions; a published PlanVersion is a self-contained immutable snapshot (source SHA + canonical content hashes) in PostgreSQL; no dependency on current `main` to replay history.
3. **ADR-0003** — PostgreSQL is the shared runtime store. SQLite is allowed for isolated unit tests only, not as an untested substitute for concurrency behavior.
4. **ADR-0004** — One execution model for manual and automated attempts. UI and adapters are different ingress paths, not distinct databases or status vocabularies.
5. **ADR-0005** — Contexts are schema-governed and immutable *as-tested* snapshots; physical target identity is independent of a device's current configuration.
6. **ADR-0006** — Evidence references and native timebases first; file uploads and video/log alignment later. Raw timestamps are never rewritten.
7. **ADR-0007** — Human writes authenticate through OIDC-backed identities; CI uses scoped credentials. Development fixtures must never silently become production authentication.

## Data flows

### A. Author and publish a plan

1. Author submits YAML changes in an independent example repository through Git PR review.
2. `qe validate` checks YAML syntax, schema, ID uniqueness, required fields, and selection semantics.
3. Publisher receives `project_id`, `plan_id`, and **exact source commit SHA**. It resolves an isolated checked-out tree at that commit, not the mutable branch tip.
4. Deterministically materialize sorted selected cases and their exact content/revision digests. Construct canonical serialized snapshot, then hash with SHA-256.
5. Transaction: enforce `(project_id, plan_id, version_number)` uniqueness, and `(project_id, plan_id, publication_input_digest)` idempotence; store PlanVersion and PlanItems. A conflicting publish request must error, not overwrite.
6. Return JSON + Markdown exports with plan version ID, Git SHA, case digests, and publish timestamp.

**Important:** Git history and the database both matter. Git is the authoritative authoring history; the persisted plan artifact is the immutable operational copy used by runs, even if the original Git remote disappears.

### B. Create and execute a manual run

1. Authorized user selects published PlanVersion. Backend validates an EnvironmentProfile and collects environment context.
2. Select zero or more relevant TestTargets; capture actual configurations. Create `EnvironmentSnapshot`, any `TestTargetSnapshot`s, `RunTarget` links, and one TestRun in a transaction.
3. Populate RunCases from PlanItems with derived `not_run` status; do **not** materialize fake "not run" attempts.
4. An executor opens `/runs/{run_id}/execute`; UI displays plain-language instructions, expected behavior, and relevant target. It requires no Git/YAML knowledge.
5. On submit, backend validates actor, selected RunCase, any RunTarget belonging to this run, status, and required reason. Create an append-only attempt atomically with client `submission_id` idempotency key.
6. Show receipt and updated state; stale UI / concurrent writes are visibly surfaced. A newer attempt doesn't erase history.
7. Starting another run from the same PlanVersion captures **new** environment and device snapshots, never modifies the first run.

### C. Automated ingestion (second milestone)

1. CI creates or uses an authorized TestRun and submits JUnit XML with run ID and a stable explicit case mapping manifest (or test metadata mapping).
2. Backend rejects oversized/unsafe XML (external entity processing disabled), checks plan membership and artifact digest, and saves an ingestion receipt.
3. Each uniquely mapped testcase becomes an append-only ExecutionAttempt; unmatched/ambiguous tests are visible in the receipt, **not** silently attached to a wrong case.
4. `(run_id, source_id, submission_id)` is a unique import identity. A same-key/same-digest replay is a no-op; same-key/different-digest is a conflict. Avoid duplicate retries from the same delivery.
5. Retries within a legitimate execution may be separately recorded, but current outcome follows a documented deterministic "latest valid attempt" rule.

### D. Gate evaluation (third milestone)

1. Evaluate a versioned policy against exact run state and its pinned PlanVersion and environment.
2. Treat `not_run`, `skipped`, `blocked`, and `failed` distinctly. Explicitly explain missing requirements, critical failures, or unsupported/unmapped results.
3. Store immutable GateEvaluation with policy digest, evaluated-at timestamp, and input state revision/hash. Never silently convert "needs review" to "pass".

## Data ownership, constraints, and identity

- IDs are project-scoped. Use internal UUIDs for entity keys and stable visible IDs (e.g., `TC-0042`, `DEVICE-DEMO-07`) for people.
- Plan publication is a **transactional boundary**. PlanVersion and its PlanItems are write-once; corrections publish a new version.
- Run context becomes fixed on first execution. A different build, device configuration, or required context means a **new run**, not historical editing.
- ExecutionAttempt is append-only. RunCase current state is computed from attempts and immutable as-tested context; `not_run` is derived from the absence of a qualifying attempt.
- A run can have multiple RunTargets. Every target-specific attempt references a RunTarget belonging to that run.
- Preserve original artifact source timestamps and clock domains. Synced-video offsets are **derived evidence**, stored as immutable alignment revisions in P1.
- Store evidence links as structured **references**, not arbitrary backend-fetch URLs. Restrict retrieval/preview to safe schemes/domains and authorized actors. Raw uploads use safe names, content validation, size limits and out-of-webroot storage in P1.
- Persist who initiated a mutation; log times as timezone-aware UTC timestamps with additional native device timestamps where appropriate.

## API surface (initial contract proposal)

| Route | Method | Role | Notes |
|---|---|---|---|
| `/api/v1/plans/publish` | POST | author/admin | Takes source commit and plan ID; idempotent publication |
| `/api/v1/plans/{plan_version_id}` | GET | viewer+ | Includes frozen case content; no Git dependency at read time |
| `/api/v1/targets` | POST/GET | admin or permitted engineer / viewer+ | Safe asset IDs; not an enterprise inventory system |
| `/api/v1/runs` | POST | author/admin | Creates immutable context and run in one transaction |
| `/api/v1/runs/{run_id}` | GET | viewer+ | Status, plan version, environment and linked targets |
| `/api/v1/runs/{run_id}/cases` | GET | viewer+ | Plain-language steps for execution client |
| `/api/v1/runs/{run_id}/attempts` | POST | executor+ or scoped CI | Validates member case, target, actor, idempotency key |
| `/api/v1/runs/{run_id}/evidence-references` | POST | executor+ | Typed link/timebase for an existing attempt |
| `/api/v1/runs/{run_id}/imports/junit` | POST | scoped CI or author | Receipts, conflict handling, mapping |
| `/api/v1/runs/{run_id}/gates/evaluate` | POST | reviewer/admin | Immutable assessment; policy version is pinned |
| `/api/v1/runs/{run_id}/summary` | GET | viewer+ | Selected vs executed with per-status breakdown |

REST payloads use a single API schema; CLI uses the same application use cases (and optionally API for remote operation). Add pagination, validation error codes, request ID correlation, and API schema tests. Publishing should reject unknown Git remotes/paths and avoid shell injection and untrusted YAML object deserialization.

## Execution UI requirements

- Guided step-by-step view, expected behavior visible, explicit target confirmation, `Pass` / `Fail` / `Couldn't test` / `Skip`, notes and existing evidence reference.
- Clear confirmation on save, network retry without duplication, keyboard usability, readable contrast, no reliance on colors alone.
- Require a reason for `Failed` and `Blocked` (policy-configurable). Make `Skipped` explicit.
- Executor can operate without Git credentials or editing test definitions.
- Keep UI thin: **no release-gate logic in JavaScript** and no independent client-side source of truth.

## Deployment topology

- `api`: one FastAPI image, services/modules within one process; web app can be served as static assets through the same reverse proxy for MVP.
- `postgres`: persisted volume, versioned migrations, migration test and backup/restore procedure.
- `git source`: pinned local clone for demo; publication reads a specific commit. A production-like deployment would need verified remote access and restricted repository allowlists.
- `web`: static frontend build served by the API/reverse proxy; does not require dedicated server process.
- `idp`: configured external OIDC provider for deployed use. Optional development-only OIDC fixture via Compose profile, but never a default public bypass.
- `evidence`: P0 metadata only. P1 controlled file store mounted out of document root; upgrade to S3-compatible object storage through adapter when needed.

## Observability and resilience

- Structured logs with request/run/import IDs and no passwords, tokens, sensitive device identifiers, or raw evidence contents.
- Health/readiness endpoint, backup & restore documented and tested, DB migration on deployment with rollback procedure.
- Import receipt records source, artifact digest, parse status, mapped/unmapped counts and errors. Safe retries must not double-count.
- Threat considerations: leaked evidence links, malicious XML/YAML, invalid case mappings, concurrent submissions, wrong-device execution, runtime context drift, missing Git commit, dependency outage, mutable plan content, unauthorized writes.
- Concurrency tests must run on PostgreSQL, not only SQLite mocks.

## Milestone gates

1. **M1:** One YAML manual case -> frozen plan -> two runs with different as-tested contexts -> browser results -> inspect history.
2. **M2:** JUnit ingestion with explicit mapping, unknown-case receipt and idempotency conflicts.
3. **M3:** deterministic release gate, repeatable evaluation and auditable report.
4. **P1:** secure uploads, richer run comparison, manual log/video alignment, analytics and usability improvements.

## Key risks and open validation tasks

| Risk | Mitigation / proving experiment |
|---|---|
| YAML editing is inaccessible to non-engineers | Author-only Git; executor uses plain-language web flow and small usability study |
| Plan selection changes later | Persist canonical selected case contents + digest, not only Git pointers |
| Environment is too rigid or too free-form | Common fields + versioned JSON Schema extensions; test web and fictional embedded fixtures |
| Device changes during a run | Explicit RunTarget selection; create a new run if as-tested baseline changes |
| CI duplicate/reordered results | Unique import identity, digest conflict, append-only attempts, deterministic current-status projection |
| Demo auth becomes accidental production bypass | Production fails closed without OIDC; local-only seeded demo identity via explicit dev config |
| Evidence links leak or go stale | Authz on references, allowlisted domains/IDs, metadata indicates provenance/unknown integrity |
| Clock alignment asserts false precision | Native timebases, optional uncertainty, P1 approximate mapping only |

## External references

- FastAPI recommends organized multi-file applications with `APIRouter`: https://fastapi.tiangolo.com/tutorial/bigger-applications/
- OWASP File Upload Cheat Sheet (relevant for P1 uploads): https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
