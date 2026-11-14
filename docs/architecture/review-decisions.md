# Architecture Design Review #1 — Decision Record

**Date:** 2026-11-14  
**Input:** Product Requirements & Domain Model v0.4  
**Result:** Baseline selected, with auth/demo provider details still proposed.

## Three key questions, answered

### Q1. How do Git definitions connect to runtime history without destroying provenance?

**Answer:** Commit-pinned parsing plus immutable published PlanVersion materialization. Git owns ongoing case/plan definitions. PostgreSQL owns **historical published copies** and runtime records, including revision digests and source commit. Different TestRuns point to the same PlanVersion but record their own attempts, environments and targets. Use transactional version allocation and idempotent publication.

**Why not Git-only?** Execution is multi-writer transactional data, not document authoring. Git branch history alone isn't a reliable run-history database.

### Q2. How can non-engineers and CI use the same results without forcing identical tools?

**Answer:** Both feed `ExecutionAttempt` through a common application service. Manual testers use guided web UI and authenticate as people. CI uses a scoped integration identity, stable case mapping and JUnit ingestion. All attempts share provenance and immutable status semantics, but their input workflows differ.

**Why not separate result models?** Doing that would make comparisons, reporting and audit harder and introduce semantic drift.

### Q3. How can a single platform cover web software, simulators, vehicles and embedded devices?

**Answer:** Separate three levels: versioned `EnvironmentProfile` (schema), frozen `EnvironmentSnapshot` (shared run context), and `TestTargetSnapshot` (actual selected device/vehicle hardware/firmware). Validate extensions with schemas, not a hardcoded vehicle table or unconstrained arbitrary properties. Each relevant attempt links to its actual RunTarget.

**Why not only one environment blob?** It cannot distinguish the test bench from the specific unit under test, particularly when a run includes multiple devices.

## Architectural outcomes

| Dimension | Decision | Status |
|---|---|---|
| Service topology | Modular monolith | Accepted baseline |
| Case/plan authoring | Git YAML | Accepted baseline |
| Published plan version | Canonical immutable DB snapshot + source SHA and digest | Accepted baseline |
| Shared runtime store | PostgreSQL | Accepted baseline |
| Result processing | Unified append-only attempts | Accepted baseline |
| Targets/contexts | Versioned schemas + frozen snapshots | Accepted baseline |
| Evidence/time sync | Timebase metadata P0; uploads/alignment P1 | Accepted baseline |
| Human authentication | OIDC; reproducible local provider details | Proposed / M0 spike |
| UI | Simple responsive web app; React candidate | Provisional implementation choice |

## ADR acceptance meaning

"Accepted baseline" means **we agree to design the first implementation this way**; it does not claim the software or technical choices have already been validated. Prototypes and tests can trigger new ADRs that supersede old ones rather than silently rewriting them.

## Next action

Start **M0: Foundation**, specifically the synthetic fixture set, plan canonicalization spike and PostgreSQL schema constraints. Decide the OIDC demo path before completing M1. M1 must end with the two-run manual testing demo, not a finished video review tool.
