# Quality Engineering Management Platform
## Product Requirements & Domain Model — v0.4

**Status:** Working design / discovery baseline  
**Product:** Personal, independently developed open-source portfolio project  
**Initial audience:** One small Quality Engineering team (2–10 engineers), with engineers and non-engineering test executors  
**Scope:** One team and one demo project in MVP; extensible product/platform environment profiles, identifiable test targets, evidence metadata, and a path for log/video time alignment  
**Architectural hypothesis:** Git owns test definitions; persistent storage owns run history and evidence metadata. This hypothesis will be tested during architecture design, not assumed to be the only viable solution.

---

## 1. Product outcome

**Problem.** Small QE teams often need version-controlled test definitions, reproducible test selection, a consistent record of manual and automated execution, and defensible release assessments, without immediately adopting a large commercial test-management platform.

**Outcome.** A team can define tests in Git; publish an immutable version of a plan; have technical or nontechnical operators run that same plan version repeatedly against different product builds and environments; ingest automated results; and answer: *Which exact test instructions were used, for which product/software/hardware configuration, by whom, against which specific vehicle/device or other target asset, with what result and supporting evidence, and did the release criteria pass?*

**Non-goal.** Clone all of TestRail, Qase, or enterprise ALM tools.

### Success demonstration

Starting from a fresh clone and an original fictional demo product, the team can: (1) propose and review a YAML test case; (2) publish plan version v1 at a specific Git commit; (3) launch two distinct runs using that same immutable plan version; (4) capture different run-specific environment snapshots; (5) have a non-engineer follow plain-language steps in a browser and record a manual outcome without touching Git; (6) import JUnit XML results for automated tests; (7) compare the two runs and their selected device/vehicle configurations; (8) record evidence references for a failure including source-clock metadata (with a future path for log/video uploads and alignment); and (9) evaluate release gates without retroactively changing the plan or prior results.

---

## 2. Primary actors and permissions

| Actor | Job-to-be-done | MVP needs |
|---|---|---|
| Test author | Create and maintain test intent | YAML schema, validation, Git PR review |
| Test executor (pilot/operator/technician or engineer) | Follow guided steps and report what happened without developer tools | Minimal responsive browser interface, plain language, clear statuses, select/confirm test vehicle or device, observations and evidence references, no Git/YAML knowledge |
| Automation/CI | Report results consistently | Stable test mapping, idempotent ingestion, machine-readable errors |
| Release reviewer | Assess the quality of a build | Historical report, missing coverage, gate decisions with reasons |
| Platform maintainer | Operate the tool | Docker setup, migrations, backups, structured logs, diagnostics |

One person may occupy several roles. For MVP, keep account management lean: authenticated identities for writes, a small permission model (viewer, executor, author/reviewer, admin as needed), and an audit trail. Prefer an established identity mechanism to building a password system. Git provider permissions continue to govern modifications to test definitions. **Test executors must not need Git credentials or access to YAML.** Keep terminology and instructions understandable without requiring software-engineering expertise; provide keyboard and screen-reader-friendly controls and readable layouts.

---

## 3. Key user workflows

### W1. Author and review a test definition
1. Author adds/edits YAML in the test repository.
2. Validation checks schema, unique IDs, controlled vocabulary, and required fields.
3. Reviewer sees the change as a Git pull request.
4. Merged Git commit becomes an eligible source version for new plans.

**Output:** Validated Git-tracked test definition(s) and validation report.  
**Failure handling:** Invalid YAML, duplicate IDs, and unknown tags/fields produce actionable file/line or case-ID errors.

### W2. Publish a reusable, versioned plan
1. Author chooses a reusable plan definition (`smoke`, `regression`) at an exact Git commit.
2. The plan engine resolves selection deterministically using case status, tags, requirements, and explicit IDs.
3. It publishes an **immutable PlanVersion** (the materialized snapshot) containing selected case identities, exact case revisions/content, selection criteria, Git SHA, and a human-readable version label.
4. Later edits to the plan definition or its cases create a **new PlanVersion**; an existing PlanVersion is not rewritten.

**Output:** Plan version ID, human-readable Markdown and machine-readable JSON, validation report.  
**Failure handling:** Invalid selection, missing cases, duplicate identifiers, and inconsistent revisions produce actionable errors or warnings.

### W3. Repeat execution of the same plan version
1. A reviewer selects an existing published PlanVersion (for example, `smoke v1`).
2. They start Run A against software build X in EnvironmentSnapshot A.
3. They later start Run B using **the same PlanVersion** against build Y and/or EnvironmentSnapshot B.
4. Runs have distinct identities, results, timestamps, and evidence, but their plan contents are identical and comparable.

**Output:** Multiple independent TestRuns linked to one PlanVersion.  
**Failure handling:** A run may not silently change its pinned plan, case revisions, target build, or environment snapshot after execution begins.

### W4. Execute manual tests without engineering tools
1. An operator or engineer opens an assigned run in a browser, including on a tablet.
2. The interface presents one clear instruction at a time with expected behavior and relevant safety/prerequisite information.
3. The operator selects `Passed`, `Failed`, `Blocked / Couldn't test`, or `Skipped`; records observations and optional evidence without editing YAML or using the CLI.
4. The executor confirms the device/vehicle being tested where applicable, and can add a link/reference to diagnostic evidence.
5. The system records the actor, time, selected case revision, selected target, and attempt, preserving earlier attempts.

**Output:** Attributed immutable execution attempts and updated current-state projection.  
**Failure handling:** Unsaved data, concurrent edits, missing required reasons, and network errors are visibly communicated; never silently discard observations. Offline execution is deferred unless field-user discovery makes it essential.

### W5. Capture a flexible execution environment snapshot
1. A project selects a versioned **EnvironmentProfile** that defines common required attributes and optional, validated product-specific fields.
2. On run creation, the user/system captures the actual software build(s), target product/platform, OS/runtime, hardware or simulator, relevant feature flags and configuration identifiers.
3. A frozen **EnvironmentSnapshot** is linked to the run, so subsequent changes to the live environment do not rewrite history.
4. Where necessary, per-case attempt metadata records device/sample-specific differences without changing the run-level baseline.

**Output:** Human-readable environment summary plus machine-readable immutable snapshot (including profile/schema version and digest).  
**Failure handling:** Missing required fields are flagged. Secrets, access tokens, personally identifying operational data, and proprietary values are never automatically recorded; store safe identifiers or references instead.

### W5b. Identify a specific physical or virtual test target and freeze its configuration
1. A project registers a **TestTarget** (vehicle, embedded controller, robot, device, test bench, simulator, or a logical software-only target) with a non-sensitive project-scoped identity and a product/type definition.
2. At run setup, an engineer chooses one or more targets and records their actual configuration as immutable **TestTargetSnapshots**, including relevant hardware revisions and firmware/software component versions.
3. A **RunTarget** associates each selected target snapshot with the run. During execution, an operator confirms which target they are working on; a case attempt links to that RunTarget when relevant.
4. A test performed on a different device or vehicle produces a distinct target context even if the plan, environment profile, and software release are otherwise identical.

**Output:** Run-visible device/vehicle identity (safe display label), hardware/firmware inventory as applicable, and per-attempt target correlation.  
**Failure handling:** Missing required device identity/configuration is flagged; a target's live inventory changes do not rewrite an earlier snapshot. Avoid collecting VINs, full serial numbers, GPS coordinates, vehicle registration, or personally identifying owner/operator information by default.

**Boundary:** The run-level **EnvironmentSnapshot** describes shared test context (lab/field/simulator, backend/services, host OS, global settings). **TestTargetSnapshot** describes one specific vehicle/device/system under test. A run may exercise multiple targets, with each attempt linked to the relevant one. Software-only projects can use a logical target or omit a physical asset record by policy.

### W6. Import automated results
1. CI executes tests and produces a supported artifact (start with JUnit XML).
2. Ingestion verifies plan/run identity and maps framework tests to stable case IDs using explicit metadata or a mapping manifest.
3. The system stores raw-artifact reference/checksum and normalized attempts, associated with the exact run/plan/environment context.
4. Replaying the same ingestion request does not double-count results.

**Output:** Ingestion receipt listing imported, ignored, unmatched, and rejected records.  
**Failure handling:** Unmapped tests do not silently become known cases, and import errors do not corrupt previous attempts.

### W6b. Capture and review diagnostic evidence
1. A tester attaches an evidence reference to an attempt, optionally identifying the specific step, type (`log`, `video`, `photo`, `screenshot`, `trace`, `report`, `other`), timestamp/window, and observation.
2. P0 supports typed evidence metadata and safe references (for example, an existing CI artifact URL or an externally managed lab evidence identifier), without requiring a new file service.
3. In P1, authorized users upload smaller logs/photos and subsequently video via a guarded upload flow. Binary data lives in managed object/file storage, not inside the results database or Git.
4. Reviewers can find evidence by run, case, attempt, target, type, and capture time, including after later retry attempts.

**Output:** Immutable, attributable evidence associations with object reference, checksum (when available), content type, capture time, and lifecycle/retention status.  
**Failure handling:** Uploads must check authentication, project permissions, size/type limits, quarantine/scanning, safe download behavior, and retention. Log bundles may contain secrets; images/video may contain faces, locations, license plates, telemetry, or other sensitive material. Expose redaction guidance and avoid public evidence URLs.

### W6c. Correlate log events and video on a common test-run timeline (phased)
1. For each linked diagnostic log/video/telemetry artifact, capture the **native timebase** when known: UTC wall clock, host local clock with timezone, device boot-relative/monotonic ticks, or video media presentation time. Preserve source values and timestamp precision instead of silently converting unknown clock domains.
2. Capture provenance and clock quality: source device/recorder, timebase identifier, nominal units/tick rate, recording start if trustworthy, sync method (NTP, PTP, GPS, manually observed marker, or unknown), reported offset/uncertainty if available, and relevant discontinuities or restarts.
3. When evidence clocks are not already comparable, a reviewer creates a **SynchronizationAnchor** by identifying the *same observable event* in both streams: e.g., operator presses a safe test button visible in video at 00:12.800 and the controller logs that event at device elapsed 00:13.300. This yields a provisional video-time = device-time − 0.500 s transform for that recording/clock segment.
4. The system stores an immutable, attributable **AlignmentRevision** referencing the two evidence streams, anchor(s), transform algorithm/parameters, author, and uncertainty/confidence. Corrections create a new revision; source artifacts and prior alignments are not overwritten.
5. P1 review UI shows a linked timeline: selecting an event in a log seeks the video to its *estimated* corresponding frame and vice versa. Clearly mark the estimate as approximate when uncertainty is unknown or substantial.
6. Multiple well-spaced anchors can estimate clock drift and handle time discontinuities in later milestones. Do not infer sub-frame or millisecond accuracy merely because timestamps contain decimals.

**Output:** An evidence alignment record with provenance, reviewer-visible offset, uncertainty, and a link from a log event to the corresponding approximate video position.  
**Failure handling:** Missing timestamps, clocks that reset/reboot, daylight-saving ambiguities, camera metadata that represents only file creation time, dropped frames, and variable frame rate must not result in fabricated precision. Allow manual alignment or mark evidence as not alignable.

**Two distinct capabilities:** (a) *Clock synchronization at capture* can use existing device infrastructure such as NTP/PTP when actually supported; (b) *post-hoc evidence alignment* uses observed common events even if the recording devices were never synchronized. This product initially **consumes** clock information; it is not a timing server or an embedded clock-control system.

### W7. Review quality and release readiness
1. Reviewer compares results across repeated runs of the same plan version, including differences in build/environment.
2. System distinguishes passed, failed, blocked, skipped, and **not-run** selected cases.
3. Reviewer sees requirements, missing execution, evidence, blockers, the shared environment snapshot, and the target vehicle/device snapshots associated with attempts.
4. A versioned gate policy produces `pass`, `fail`, or `needs_review` with rule-by-rule explanations.

**Output:** Human-readable and machine-readable run/gate reports, pinned to plan version, build, environment, and gate policy version.  
**Failure handling:** Missing results and evidence have explicit behavior; percentages alone never define readiness.

---

## 4. Functional requirements, by priority

### P0 — MVP must work end to end

| ID | Requirement | Acceptance evidence |
|---|---|---|
| FR-01 | Define manual and automated cases in YAML with plain-language steps/expected outcomes | Original sample cases validate and display intelligibly in execution UI |
| FR-02 | Stable unique case IDs and immutable case revisions | Editing a case preserves identity and prior revisions |
| FR-03 | Validate schema, IDs, enums, and required fields | CLI returns nonzero and actionable diagnostics on invalid input |
| FR-04 | Select tests by explicit IDs and tags | Same commit + definition reproduces identical selection |
| FR-05 | Publish immutable, version-labeled PlanVersion with pinned case contents | `smoke v1` remains readable after its source files change |
| FR-06 | Create multiple independent TestRuns from one PlanVersion | Runs A/B share plan version, not results or evidence |
| FR-07 | Capture immutable run EnvironmentSnapshot using a versioned, extensible profile | Two runs record and compare distinct platform/build/configuration values |
| FR-08 | Provide a minimal responsive web execution flow for non-engineers | Nontechnical evaluator completes a case without Git/YAML/CLI |
| FR-09 | Record attributed, append-only manual execution attempts | Actor, time, outcome, observations and evidence refs persist |
| FR-10 | Import automated JUnit XML results | Known case IDs resolve; unknowns appear in import receipt |
| FR-11 | Deduplicate automated result ingestion | Repeated import does not create duplicate attempts |
| FR-12 | Show selected-vs-executed summary with environment and plan version | Not-run distinct from skipped/blocked; environment and build shown |
| FR-13 | Evaluate basic deterministic release gates | Policy reasons and exact inputs are inspectable |
| FR-14 | Authenticate and attribute writes | No unauthenticated mutations; identity recorded |
| FR-15 | Keep executor workflow separate from test-definition editing | Executor permissions cannot alter Git-backed case/plan definitions |
| FR-16 | Register and select a specific test target (vehicle, device, embedded rig, simulator, or logical system) | A run displays a selected target with safe project-local identifier and type |
| FR-17 | Preserve immutable per-run target configuration snapshots | Same plan runs against two target configurations retain distinct hardware, firmware, and component metadata; each attempt identifies its target when applicable |
| FR-18 | Record typed evidence references per attempt (optionally per step) | An operator can record an existing log/video/report link or lab evidence ID; reviewer can find its attempt, run, and target |
| FR-18a | Preserve optional clock/timebase provenance for evidence artifacts | Source-native time values, clock domain, time units, recording origin and known sync quality are stored without pretending clocks agree |

**Implementation note:** P0 includes target association and evidence **references**, not a full equipment inventory tool or large-file upload pipeline. P1 contains actual log/image/video uploads. P0 is the minimum *completed product*, not the first development sprint. The initial vertical slice only needs one case, one immutable plan version, two runs, a small execution form, and an environment snapshot. Extend it incrementally to automation and gates.

### P1 — Strong first release, after the vertical slice

| ID | Requirement | Acceptance evidence |
|---|---|---|
| FR-19 | Requirement traceability report | External requirement IDs linked to tested/untested cases |
| FR-20 | Historical run comparisons and filtering | Same-plan runs compared by build and environment differences |
| FR-21 | Evidence integrity, uploads, and lifecycle | Artifact refs contain checksum and retention status |
| FR-22 | Richer retry/triage and amendments | Prior attempts remain inspectable |
| FR-23 | Expanded dashboard and role-appropriate navigation | Trends and review screens usable without CLI |
| FR-24 | Additional environment profile templates and JSON Schema validation | New fictional product type added without core-code changes |
| FR-25 | Guidance, terminology, and usability improvements from field trials | Basic moderated usability test with non-engineering participants |
| FR-26 | Upload and retrieve diagnostic logs and photos/screenshots securely | Small evidence files can be uploaded/downloaded with validation, attributable links, checksums, access controls, and documented retention |
| FR-27 | Support video evidence uploads with size-aware, resumable transfer | An interrupted video upload can resume safely; reviewers can locate the original file through access-controlled links |
| FR-28 | Search and filter historical executions by target and configuration | Compare the same plan/build across target models, firmware, hardware revisions, and other selected dimensions |
| FR-29 | Create a manual log/video evidence alignment by one shared event | Reviewer identifies an event in each source, sees estimated offset and saves a versioned, attributed alignment without mutating raw evidence |
| FR-30 | Correlated evidence review with approximate-seek UI | Selecting a log timestamp seeks video to its corresponding estimated point; unknown accuracy and unalignable sources are clearly labeled |

### Explicitly deferred

Multi-tenant SaaS; complex enterprise RBAC; native migration from proprietary TMS; AI-generated tests or AI release decisions; full CI orchestration; broad automation adapter catalog; automatic discovery of every test framework; sophisticated requirements management; native mobile applications; offline-first execution/synchronization; unbounded arbitrary environment-property ingestion; enterprise hardware inventory; video encoding/transcoding or live streaming; platform-wide automated clock synchronization, sub-frame precision guarantees, or mandatory hardware timing instrumentation. Advanced multi-anchor drift fitting and PTP/NTP diagnostics remain later work. A **minimal browser execution workflow is P0**, while a rich dashboard remains P1.

---

## 5. Nonfunctional requirements and design constraints

- **Reproducibility:** A published plan version and each of its runs stay intelligible after Git source changes. Pin selected case revisions, preserve normalized contents/digests, and never depend only on a mutable branch. A plan version can be reused across multiple runs.
- **Integrity:** Executions are append-only attempts. Corrections create a new attempt or explicit amendment event.
- **Determinism:** Plan selection and gate evaluation use versioned inputs and documented rules.
- **Idempotence:** Repeated CI submissions with the same idempotency key do not produce duplicate attempts.
- **Portability:** Run locally with Docker Compose and documented configuration; use a fully original fictional project and demo reports. Environment profiles should support diverse software/hardware products without code changes for every new attribute.
- **Visibility:** Structured logs, understandable error messages, ingestion receipts, and basic health diagnostics.
- **Security:** No unauthenticated write API exposed publicly; do not store secrets in repository YAML; sanitize/limit uploaded report content and evidence references.
- **Simplicity:** A single QE team and demo project are enough for MVP; user-facing manual execution must remain simpler than authoring. Avoid making nontechnical users interpret engineering jargon.
- **Accessible execution:** Keyboard-operable controls, labels, visible status, readable contrast/text, responsive layout, plain-language steps and expected behavior. Do not use color alone to convey a result.
- **Flexible environment data:** Use normalized common fields plus schema-governed product-specific attributes; keep required-field validation and redaction. A snapshot captures actual state, not merely a reusable environment name.
- **Device/vehicle identity:** Separate stable test-target identity from its configuration as-tested. Distinguish project-visible labels from sensitive unique identifiers. A run may cover several targets, while an attempt identifies the one it actually tested.
- **Evidence safety:** Evidence metadata should not be confused with raw content storage. Any later upload service must limit content types/sizes, prevent unsafe downloads, apply least-privilege access and retention policies, and allow redaction/deletion according to policy without silently rewriting historical results.
- **Temporal correlation:** Where logs/video are collected, store native timestamp values and units, capture start context, timezone/clock domain/boot epoch, recorded sync state (NTP/PTP/unknown), and uncertainty when available. Do not assume embedded device clocks and server clocks are synchronized. Distinguish post-hoc evidence alignment from true clock synchronization. Video media PTS is a playback timeline, not necessarily UTC capture time.
- **Alignment integrity:** Keep raw evidence immutable; transformations are separately versioned, auditable, and explicit about precision limits. Avoid treating camera file creation timestamps or network arrival timestamps as actual capture timestamps unless provenance supports it.
- **Testability:** Unit tests for selection and gates, integration tests for storage/ingestion, end-to-end tests for the core user journey.
- **Operability:** Schema migration strategy, backup/restore notes, and sample fixtures are part of the repository.

Performance targets should be defined from a baseline benchmark during architecture/implementation, not invented in discovery.

---

## 6. Domain glossary and logical model

| Entity | Meaning | Source of truth / initial ownership |
|---|---|---|
| **Project** | Logical quality scope and configuration for a product/team | Configured project record (single project in MVP) |
| **TestCase** | Stable identity of a verification scenario (`TC-0042`) | Git-tracked definitions |
| **TestCaseRevision** | Exact case content with digest/Git provenance | Git + immutable copy in plan storage |
| **PlanDefinition** | Editable/reusable selection rules (`smoke`, `regression`) | Git-tracked YAML |
| **PlanVersion** | **Published immutable materialization** of a plan definition at a source commit; previously called `PlanSnapshot` in v0.1 | Persisted immutable record/artifact; includes selected case revisions |
| **PlanItem** | Specific case revision within one PlanVersion | Child of PlanVersion |
| **EnvironmentProfile** | Versioned schema/defaults describing relevant fields for a particular platform/product class | Validated project-level config/schema |
| **EnvironmentSnapshot** | Immutable **actual configuration** of product, software, platform and hardware for an execution context | Captured, validated, and linked to a TestRun |
| **TestTarget** | Stable project-scoped identity of an actual or logical unit under test (vehicle, device, controller, simulator, etc.) | Maintained inventory/reference with safe display ID; not Git source of test definitions |
| **TestTargetSnapshot** | Immutable observed configuration of a specific target at run setup: model, hardware revision, firmware/software components, configuration IDs, as available | Runtime snapshot with source/profile version and digest; avoid sensitive identifiers |
| **RunTarget** | Association between a TestRun and one TestTargetSnapshot; supplies the device context selected by an operator/automation | Runtime link; supports multiple targets per run |
| **TestRun** | Distinct execution campaign of one PlanVersion for a target build/environment | Persisted runtime record; many runs can share one PlanVersion |
| **RunCase** | One PlanItem's execution state within a particular run | Runtime projection; initially not-run |
| **ExecutionAttempt** | Append-only manual or automated reported outcome; links to RunTarget when applicable | Persisted runtime record; target and step-level evidence association |
| **EvidenceReference** | Typed artifact reference (`log`, `video`, `photo`, `trace`, etc.) attached to an attempt and optionally a plan step; includes safe locator, capture time, checksum if available, and retention state | Persisted metadata; raw content remains in CI/lab artifacts or managed file/object storage |
| **EvidenceTimebase** | Clock-domain metadata for an evidence stream: UTC, local wall clock, device boot-relative/monotonic, log tick count, video media time; units, origin, and known accuracy/clock sync method | Immutable artifact metadata, without assuming common clocks |
| **SynchronizationAnchor** | One reviewer- or tool-supplied observation of the *same event* at two native time positions, with provenance and optional uncertainty | Immutable observation linked to alignment revision |
| **AlignmentRevision** | Auditable mapping between evidence streams or to a shared run timeline, with transform (offset; later drift), method, author, source references and uncertainty | Persisted append-only alignment record; original evidence unchanged |
| **RequirementReference** | External requirement key associated with case | String/reference on case |
| **GatePolicy** | Versioned deterministic readiness policy | Git-tracked policy or versioned config |
| **GateEvaluation** | Immutable gate result against a run at a moment in time | Persisted runtime record |
| **Actor** | Human or CI identity associated with mutations | Identity-provider/token metadata |

### Entity relationships

```mermaid
erDiagram
    Project ||--o{ TestCase : includes
    Project ||--o{ TestTarget : registers
    TestTarget ||--o{ TestTargetSnapshot : captured_as
    TestTargetSnapshot ||--o{ RunTarget : selected_as
    TestRun ||--o{ RunTarget : includes
    TestCase ||--o{ TestCaseRevision : has
    PlanDefinition ||--o{ PlanVersion : publishes
    PlanVersion ||--|{ PlanItem : contains
    TestCaseRevision ||--o{ PlanItem : selected_as
    PlanVersion ||--o{ TestRun : reused_by
    EnvironmentProfile ||--o{ EnvironmentSnapshot : validates
    EnvironmentSnapshot ||--o{ TestRun : associated_with
    TestRun ||--|{ RunCase : contains
    PlanItem ||--o{ RunCase : instantiated_as
    RunCase ||--o{ ExecutionAttempt : records
    RunTarget ||--o{ ExecutionAttempt : tested_on
    ExecutionAttempt ||--o{ EvidenceReference : supports
    EvidenceReference ||--o| EvidenceTimebase : describes_clock
    EvidenceReference ||--o{ AlignmentRevision : input_to
    AlignmentRevision ||--o{ SynchronizationAnchor : defined_by
    GatePolicy ||--o{ GateEvaluation : applied_in
    TestRun ||--o{ GateEvaluation : assessed_by
```

**Note:** This is a logical domain diagram, not a relational physical schema. The previous `PlanSnapshot` concept is now named `PlanVersion` to emphasize stable reusable plan versions. Each PlanVersion **is** an immutable materialized snapshot; no second competing snapshot entity is needed in MVP.

### Core invariants (should be enforced)

1. `TestCase.id` is stable, unique within the project, and not reused for a different scenario.
2. A published `PlanVersion` never changes its membership, case revisions, source Git SHA, selection criteria, or human-readable label. Re-publishing altered contents creates a new version.
3. One `PlanVersion` can have **many TestRuns**. Every run has its own run ID, actor/time, target build or product revision reference, environment snapshot, attempts, and evidence.
4. A `TestRun` cannot silently replace its PlanVersion or EnvironmentSnapshot after execution starts. A run-level correction requires an attributable amendment or a new run; MVP uses new run for baseline changes.
5. An `EnvironmentProfile` is a reusable field/schema template; an `EnvironmentSnapshot` is the captured actual execution state. Store profile/schema version, canonical fields, validated extension values, timestamp, and digest. No secrets in snapshots.
6. Every `RunCase` corresponds to one PlanItem in its run; no unselected case receives a regular attempt in that run.
7. `ExecutionAttempt` records are append-only; the current status is a projection. `not_run` means no qualifying attempt, not `skipped` or `blocked`.
8. Manual executor authentication and authorization do **not** grant test-definition editing rights. Actor identity must be preserved for each attempt.
9. Automated import requires stable case/run mapping and is idempotent by a documented source/run/artifact key; unmatched results remain visible in import receipts.
10. Gate evaluations reference the exact plan version, run state, gate-policy version, and evaluation timestamp; past evaluations are immutable even as later attempts arrive.
11. A case can be `draft`, `active`, or `retired` independently from an attempt outcome (`passed`, `failed`, `blocked`, `skipped`).
12. Run-level environmental data describes the shared baseline. A specific vehicle/device's identity and as-tested configuration are represented by a `RunTarget` pointing at an immutable `TestTargetSnapshot`; do not silently mutate either.
13. Every target-specific `ExecutionAttempt` references a `RunTarget` belonging to the same `TestRun`; a target switch must be explicit. General software-only attempts may omit this link under project policy.
14. `TestTarget` identifies a unit over time; `TestTargetSnapshot` freezes what was actually present/known at test time. A later firmware update or equipment swap creates a new snapshot, not an edit to an old one.
15. An `EvidenceReference` always belongs to a specific attempt and optionally a selected test step. Upload replacement or redaction must be an attributable lifecycle event; an evidence link is not proof of content integrity unless a validated digest or controlled artifact version exists.
16. Evidence access follows project/run permissions, not possession of a guessable URL. Avoid storing sensitive identifiers/telemetry by default and preserve capture/source timestamps for correlation.
17. Every evidence stream retains its **native timestamp domain and units**; alignment may add a mapping but never rewrites source timestamps or asserts UTC where none was observed.
18. An `AlignmentRevision` references specific immutable evidence identities/digests and has attributable anchors and transform version. Re-alignment creates a new revision; uncertainty is recorded or marked unknown. Alignment cannot silently bridge device resets or clock jumps.
19. A linked viewer displays approximate alignment unless it can justify a tighter accuracy bound from measured synchronization and media timestamps. Never show false precision.

---

## 7. Lifecycle/state design

### Case lifecycle
`draft -> active -> retired` (with explicitly governed reactivation if supported later).

### Plan version lifecycle
`draft plan definition -> validated -> published immutable PlanVersion`. Subsequent definition edits produce new published versions; old versions are not overwritten.

### Run lifecycle
`created -> in_progress -> completed` (explicit `cancelled` may be added later). A completed run is not necessarily release-ready. The same PlanVersion may have multiple independent runs.

### Run-case current execution state
Initial: `not_run` (derived). Once an attempt is submitted: `passed`, `failed`, `blocked`, or `skipped` according to the current-attempt/triage rule.

### Gate evaluation result
`pass`, `fail`, `needs_review`. A reviewer may provide a separate human disposition/override in a later milestone; it must not silently modify the deterministic evaluation.

---

## 8. Example YAML contracts (provisional)

### Test case (Git)

```yaml
id: TC-0042
title: Expired sessions cannot access protected resources
status: active
priority: critical
category: integration
requirements:
  - REQ-AUTH-003
tags: [authentication, smoke, regression]
steps:
  - action: Authenticate with a valid session
    expected: Protected endpoint returns success
  - action: Repeat the request with an expired session
    expected: Protected endpoint responds with 401
automation:
  framework: pytest
  test_id: tests/auth/test_session.py::test_expired_session
```

### Reusable plan definition (Git)

```yaml
id: smoke
name: Smoke suite
selection:
  tags_any: [smoke]
  statuses: [active]
gates:
  policy_id: default-release
```

### Environment profile contract (version-controlled; provisional)

```yaml
id: simulated-device
schema_version: 1
required:
  - product.id
  - software.build_id
  - platform.kind
optional:
  - platform.os
  - hardware.model
  - configuration.feature_flags
extensions:
  namespace: demo
  schema: schemas/demo-environment.schema.json
```

### Registered target and target-configuration example (logical shapes, not final APIs)

```yaml
# Example inventory record. This project uses invented names/IDs only.
id: DEVICE-DEMO-07
type: embedded_vehicle
product: fictional-survey-platform
label: Demo vehicle 07
# Do not require or publish real VIN, full serial, ownership, or location data.
```

```json
{
  "test_target_id": "DEVICE-DEMO-07",
  "captured_at": "2026-11-14T16:00:00Z",
  "profile_id": "fictional-vehicle-v1",
  "hardware": {"model": "demo-rig-mk2", "board_revision": "C"},
  "software_components": {
    "flight_controller": "2.1.4",
    "companion_service": "1.8.0",
    "bootloader": "0.9.2"
  },
  "configuration": {"calibration_revision": "cal-012", "sensor_suite": "simulated-set-a"},
  "capture_source": "operator-entry"
}
```

A physical unit may change between runs, so the logical `TestTarget` ID stays constant while the immutable `TestTargetSnapshot` captures each as-tested configuration. A `RunTarget` links that snapshot to one run. Projects can require different fields depending on their platform, or omit physical-target tracking for pure software.

### Example post-hoc log/video alignment (P1 design example)

```json
{
  "alignment_revision_id": "ALIGN-DEMO-001-R1",
  "log_evidence_id": "EV-LOG-001",
  "video_evidence_id": "EV-VID-001",
  "anchor": {
    "event": "simulated control activated",
    "log_timebase": "device_elapsed_seconds_since_boot",
    "log_time_seconds": 13.3,
    "video_timebase": "video_presentation_seconds",
    "video_time_seconds": 12.8
  },
  "transform": {
    "kind": "constant_offset",
    "video_seconds_from_device_seconds": -0.5
  },
  "method": "human_reviewed_common_event",
  "estimated_uncertainty_seconds": null,
  "review_status": "approximate_unverified"
}
```

In this particular clock segment, a log event at device elapsed `26.1 s` maps to **video `25.6 s`**. It does *not* imply UTC alignment or frame-exact accuracy. Real source records additionally track immutable artifact IDs/digests, author/time, and the evidence source's clock provenance. A future two-anchor fit can detect drift and produce a different revision.

### Captured run environment snapshot (persisted JSON; example)

```json
{
  "profile_id": "simulated-device",
  "profile_schema_version": 1,
  "product": {"id": "fictional-control-app"},
  "software": {"build_id": "demo-build-16", "components": {"api": "2.4.0"}},
  "platform": {"kind": "simulation", "os": "Ubuntu 24.04"},
  "hardware": {"model": "virtual-device"},
  "configuration": {"feature_flags": ["safe-stop"]},
  "extensions": {"demo": {"scenario": "indoor-lab"}}
}
```

The actual snapshot record also includes a generated identifier, capture timestamp, canonical digest, capture actor/source, and validation status. Product-specific fields are validated rather than accepted as uncontrolled arbitrary data. Never persist secrets or sensitive environment values in this record.

**Why provisional?** YAML fields and selection grammar will be finalized with sample fixture validation and API/data-model design. The automation identifier needs an explicit mapping contract; test file paths alone are brittle when code is renamed.

---

## 9. Acceptance scenarios / demonstration script

1. **Case authoring:** Add TC-0042; `qe validate` succeeds. Duplicate the ID; validation fails with case ID and file path.
2. **Plan publication:** Publish `smoke v1` at commit A; then update a test at commit B and publish `smoke v2`. `v1` remains readable and unchanged.
3. **Repeated runs:** Create Run A and Run B of **the exact same `smoke v1`**. They have independent evidence and outcomes; report compares them without mixing data.
4. **Non-engineer execution:** A nontechnical user opens Run A in the browser, follows clear action/expected-result steps, selects Blocked and records why, without seeing Git/YAML or terminal commands.
5. **Environment flexibility:** Run A targets a Linux simulation build; Run B uses a different fictional software build and hardware target. Both resolve to versioned profiles, capture immutable snapshots, and display meaningful differences.
6. **Manual and automated results:** Import one JUnit fixture and submit one manual result; attribute both to the exact Run/PlanVersion/EnvironmentSnapshot.
7. **Missing coverage:** Five planned cases with only four executed yield one `not_run` case, not a false pass.
8. **Idempotence:** Re-import identical JUnit fixture; second import reports deduplication, with no new attempts.
9. **Release gate:** A critical failure produces an explained `fail`; a later passing attempt creates a new gate evaluation while the previous evaluation remains available.
10. **Change resilience:** Change the YAML in Git and modify a live environment; previously published versions and run environment snapshots remain historically interpretable.
11. **Target traceability:** Execute the same plan against two fictional vehicles/devices with different board/firmware revisions; display the unit and recorded configuration for each attempt even after the inventory changes.
12. **Evidence references:** A failed manual attempt includes an existing diagnostic log reference and video reference, each typed and timestamped. The reviewer can navigate from the failing step to evidence metadata and knows whether the file is still retained. Full file uploads are not required for P0.
13. **Upload security (P1):** Upload a large fictional video via authorized, resumable transfer; reject an oversized or disallowed file safely, and ensure a different unauthorized project user cannot retrieve the content.
14. **Accessibility smoke test:** Keyboard-only user can navigate a test, choose a status, enter observations, and submit with an explicit confirmation; status meaning does not depend only on color.
15. **Clock provenance (P0):** Associate fictional embedded-device log evidence (elapsed seconds since boot) and a video recording (media PTS seconds) with their distinct timebases. Display their clock domains without declaring them synchronized.
16. **Manual evidence alignment (P1):** Reviewer tags the same synthetic event at device elapsed 13.3 s and video 12.8 s, producing an approximate -0.5 s offset; selecting log event 26.1 s seeks video near 25.6 s. Correction creates a second alignment revision, preserving the original.
17. **Clock drift / reset edge case (future):** Multiple anchors on a long recording reveal a nonconstant offset, and a device restart splits the stream into independent clock segments. Do not falsely present a simple offset as trustworthy across those segments.

---

## 10. Portfolio deliverables

- `docs/product/requirements-and-domain-model.md` (this document)
- `docs/adr/` with source-of-truth, result-ingestion, identity, and snapshot decisions
- Synthetic demonstration application, test cases, plans, and result fixtures
- CLI and API reference with a documented local installation
- Architecture, plan-versioning, environment/target-snapshot, and evidence-lifecycle sequence diagrams
- A short non-engineer usability demonstration (pilot/technician/operator persona using fictional cases)
- Automated tests plus CI status
- Recorded or reproducible demo focused on end-to-end test traceability and release decision
- Explicit lessons learned and non-goals

**IP boundary:** The public project must use original code, independently created requirements, fictional data, and public documentation only. Do not copy workplace repos, cases, design documents, or confidential release information.

---

## 11. Open decisions for architecture phase

| Decision | Starting hypothesis | What to test |
|---|---|---|
| Test definition ownership | Git | Case identity and revision strategy; reviews and authoring ergonomics |
| Published plan versioning | `PlanVersion` is a single immutable materialized artifact/record | Version assignment, source SHA, reproducible content, approval/publication semantics |
| Repeated plan executions | 1 PlanVersion : N TestRuns | How to compare outcomes when runs have different builds, hardware, or environments |
| Environment representation | `EnvironmentProfile` + immutable `EnvironmentSnapshot` | Common normalized fields, versioned extension schemas, required fields, capture/override semantics |
| Specific test target / fleet identity | `TestTarget` + immutable `TestTargetSnapshot` + `RunTarget` | Asset lifecycle, single/multiple targets per run, target-to-attempt mapping, safe identifiers |
| Equipment fields | Product-type schema/extensions, not a hardcoded vehicle schema | Hardware revisions, multiple firmware images, device IDs, simulators, field operation vs lab contexts |
| Runtime result storage | PostgreSQL preferred for shared team | Could SQLite be used locally for demos while deployment uses Postgres? |
| API boundary | REST | Immutable version/snapshot resources; append-only attempt submission |
| Executor UI | Minimal responsive web execution form in P0 | Can a nontechnical tester complete steps without needing engineering concepts? |
| Administrative UI | Rich dashboards deferred | What minimal run selection/assignment/review controls are necessary? |
| Authentication | Established provider/session/token | Easy operator sign-in without broad Git permissions |
| Ingestion | JUnit XML | Stable IDs, retry semantics, partial failures, artifact lifecycle |
| Release gates | Deterministic, versioned policies | Missing/blocked/critical/quarantined outcomes |
| Evidence | Typed references/metadata P0, log/photo uploads then large video uploads P1 | Attempt/step correlation, access control, checksums, content scanning, retention, privacy, object storage and resumable transfers |
| Field connectivity | Online first for MVP | Do actual users need offline capture? If so, design a later robust sync mechanism |
| Evidence clock provenance | Record optional `EvidenceTimebase` metadata in P0 | How do camera PTS, device monotonic time, wall-clock time, and clock resets differ? |
| Log/video alignment | Manual shared-event anchor and immutable `AlignmentRevision` in P1 | What is a defensible transform and confidence label? What minimum media metadata is required? |
| Synchronization at capture | Integrate with existing NTP/PTP/trigger information when available (later) | What can be *verified* rather than merely configured? Is sub-second precision actually required? |

### Proposed first vertical slice (new)

`author readable YAML case -> publish PlanVersion v1 -> create Run A + EnvironmentSnapshot A + RunTarget A -> non-engineer selects target and records one browser result + evidence reference -> create Run B + EnvironmentSnapshot B + RunTarget B using same plan version -> compare results and as-tested target configurations`.

Once this works, add automated import, gate evaluation, and more detailed evidence handling.

### Discovery questions to validate with potential users

1. Can a test executor understand the action and expected result without help from a QE?
2. Which details must a non-engineer always record versus which can the system capture automatically?
3. Does a project need one environment per run or heterogeneous hardware/device configurations within the run?
4. Does an operator need offline execution or resumable work during unreliable connectivity?
5. What makes a plan version *approved/published* in a team of 2–10?
6. Which equipment identity fields are useful and safe to store (project asset ID, device class, hardware revision, firmware, field/lab setting)? Which data should never be captured?
7. Do testers execute one run against multiple target units, or should each unit have its own run by default?
8. Which failure artifacts matter most first: plaintext logs, compressed log bundles, screenshots, photos, video, telemetry/traces? What size and retention constraints are acceptable?
9. Do embedded/device log timestamps use UTC, local wall time, device boot time, monotonic ticks, or a mixture? Can clocks reset during a run?
10. Is the typical use case rough video-to-log correlation (seconds), tighter sensor correlation (milliseconds), or both? Which events can provide safe sync anchors?
11. Does available evidence contain reliable original capture timestamps or only file creation times and video playback PTS?

---

## 12. Revision history

| Version | Date | Decision / change |
|---|---|---|
| v0.1 | 2026-11-14 | Initial small-QE-team product and domain design |
| v0.2 | 2026-11-14 | Added non-engineer executor workflow and P0 minimal UI; reusable immutable plan versions with repeated runs; flexible versioned environment profiles and immutable per-run snapshots; updated domain entities, invariants, success criteria, and acceptance scenarios |
| v0.3 | 2026-11-14 | Added vehicle/embedded-device target identity and immutable as-tested snapshots (`TestTarget`, `TestTargetSnapshot`, `RunTarget`); per-attempt target correlation; typed log/video/photo evidence references in P0; secure uploads and large-video handling as P1; field-testing/privacy/retention acceptance scenarios |
| v0.4 | 2026-11-14 | Added distinct evidence clock domains and optional sync provenance (P0), post-hoc common-event log/video alignment with auditable revisions and approximate playback (P1), drift/restart handling as later work; acceptance tests and domain model expanded |
