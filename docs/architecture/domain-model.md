# Domain Model and Invariants — Architecture v0.1

**Source:** Product specification v0.4. This file translates product concepts into implementation ownership, keys, and cardinalities; it is not yet an executable SQL schema.

## Logical model

```mermaid
erDiagram
  PROJECT ||--o{ TEST_CASE : owns
  TEST_CASE ||--o{ TEST_CASE_REVISION : has
  PLAN_DEFINITION ||--o{ PLAN_VERSION : publishes
  PLAN_VERSION ||--|{ PLAN_ITEM : selects
  TEST_CASE_REVISION ||--o{ PLAN_ITEM : frozen_as
  PLAN_VERSION ||--o{ TEST_RUN : reused_in
  TEST_RUN ||--|{ RUN_CASE : contains
  PLAN_ITEM ||--o{ RUN_CASE : instantiated_as
  RUN_CASE ||--o{ EXECUTION_ATTEMPT : produces
  ENVIRONMENT_PROFILE ||--o{ ENVIRONMENT_SNAPSHOT : validates
  ENVIRONMENT_SNAPSHOT ||--o{ TEST_RUN : used_by
  TEST_TARGET ||--o{ TEST_TARGET_SNAPSHOT : captured_as
  TEST_TARGET_SNAPSHOT ||--o{ RUN_TARGET : selected_as
  TEST_RUN ||--o{ RUN_TARGET : has
  RUN_TARGET ||--o{ EXECUTION_ATTEMPT : target_of
  EXECUTION_ATTEMPT ||--o{ EVIDENCE_REFERENCE : supported_by
  EVIDENCE_REFERENCE ||--o| EVIDENCE_TIMEBASE : uses
  EVIDENCE_REFERENCE ||--o{ ALIGNMENT_REVISION : input_to
  ALIGNMENT_REVISION ||--|{ SYNC_ANCHOR : based_on
  TEST_RUN ||--o{ GATE_EVALUATION : assesses
```

## Physical representation direction

| Entity | Storage | Identity / immutability |
|---|---|---|
| `TestCase`, `TestCaseRevision` | Git authored; cached snapshot in published plan | Stable visible project-scoped ID; revision content SHA-256; plan copy frozen |
| `PlanDefinition` | YAML Git | Stable `plan_id` scoped to project; source commit SHA |
| `PlanVersion` | PostgreSQL and export JSON | UUID PK; `(project_id, plan_id, version_number)` unique; canonical plan digest; write-once |
| `PlanItem` | PostgreSQL | UUID PK or composite `(plan_version_id, case_id)`; immutable captured instructions and revision digest |
| `TestRun` | PostgreSQL | UUID PK; links one PlanVersion and one EnvironmentSnapshot; runtime state transitions |
| `RunCase` | PostgreSQL | `(run_id, plan_item_id)` unique; current status derived from attempts |
| `ExecutionAttempt` | PostgreSQL | UUID PK, append-only, actor, outcome, recorded_at, ordered attempt sequence, optional RunTarget |
| `EnvironmentProfile` | versioned project config / Git | `profile_id + schema_version`; validate extensions against JSON Schema |
| `EnvironmentSnapshot` | PostgreSQL JSONB + required relational keys | Immutable canonical payload digest, capture source/actor/time |
| `TestTarget` | PostgreSQL registry | UUID PK; project-scoped safe visible ID, editable display metadata |
| `TestTargetSnapshot` | PostgreSQL JSONB + required relational keys | Immutable target ID, configuration digest, source/time/profile version |
| `RunTarget` | PostgreSQL | Run-specific link to exact TestTargetSnapshot; checked on attempt submission |
| `EvidenceReference` | PostgreSQL metadata | Attempt-specific, optional step, source type, safe identifier/URI, checksum if verified, retention status |
| `EvidenceTimebase` | PostgreSQL JSONB or typed fields | Native clock domain and units; no assumed common UTC |
| `AlignmentRevision` / `SyncAnchor` | P1 PostgreSQL | Append-only transformation/anchors, source hashes, attribution, uncertainty |
| `GatePolicy` / `GateEvaluation` | Git policy / PostgreSQL immutable result | Policy content digest + run state/input digest and evaluation reason codes |

**Implementation caution:** Use JSONB for schema-validated context extensions; do not turn every relational invariant into arbitrary JSON fields. `RunTarget` and `PlanItem` should have FK constraints. Prefer stable normalized typed columns for IDs, timestamps and foreign keys. Design the schema with Alembic migrations after deciding the API contracts.

## Invariants to test first

- `PlanVersion` frozen plan content (not only Git hash) is unchanged when source files change. Same version can spawn unlimited independent runs.
- The server rejects adding a case to a run unless it appears in that run's PlanVersion.
- A RunTarget referenced by an attempt must belong to the same TestRun. For software-only cases, target may be nullable by policy.
- EnvironmentSnapshot and TestTargetSnapshot are immutable once captured; corrections must create a new snapshot and, after execution begins, a new run.
- Two simultaneously submitted attempts cannot reuse the same client submission key with different payloads. Safe retries return the original record.
- `not_run` is inferred from zero qualifying attempts; `skipped` and `blocked` are *recorded* outcomes.
- Published plan version numbers must be allocated transactionally. Re-publication with identical input has documented idempotent behavior.
- Evidence references never silently replace an original; files can be removed/redacted by policy with tombstone metadata and audit record.
- A log/video alignment may revise a mapping but must preserve original timestamps and labels for unverifiable accuracy.

## State transitions (proposal)

- PlanDefinition: `draft -> validated -> published` (publication produces a new immutable PlanVersion).
- TestRun: `created -> in_progress -> completed` and optional `cancelled` before completion. Run content baseline locks on first attempt.
- RunCase: `not_run` or latest qualifying attempt's outcome: `passed | failed | blocked | skipped`.
- ExecutionAttempt: append-only; no delete/update for result corrections; P1 explicit supersession/triage if needed.
- GateEvaluation: `pass | fail | needs_review`; stored with exact evaluated input and time. It does **not** itself approve a release.

## Subtle use cases worth defending in an interview

1. Plan v1 -> Run A on target firmware 1.0 -> Run B on firmware 1.1; compare without rewriting v1.
2. Plan v1 -> test case renamed in Git -> historical execution still displays original steps.
3. A tester switches physical vehicle mid-run; wrong-target linkage is refused and a new properly frozen context is required.
4. CI retries an import with a different XML body under the same submission ID; API returns conflict, not duplicated attempts.
5. A field video and a device log have different clock domains; UI says `alignment unknown` until a reviewer creates a P1 alignment revision.
