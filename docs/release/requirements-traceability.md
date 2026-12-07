# MVP requirement and deliverable traceability

Scope: the supplied [P0 requirements](../requirements/spec-v0.4.md#4-functional-requirements-by-priority)
and M0–M3 backlog. Original discovery/ADRs are preserved. Later user instructions authorized the
subsequent milestones; the original M0-only handoff remains historical guidance. “Implemented” here
means engineering functionality with the cited automated evidence, not an independent field study.

| Requirement | Status and implemented evidence |
|---|---|
| FR-01 manual/automated YAML | Done: catalog models, original Lumen examples, execution steps; test_foundation / browser workflows |
| FR-02 stable IDs/revisions | Done: Git IDs, canonical revision digests and immutable published items; test_plan_publication_postgres / test_git_publication |
| FR-03 validation | Done: safe/unique YAML, strict fields/types/schema, useful path errors and nonzero CLI; test_foundation / test_context_contracts |
| FR-04 IDs and tags | Done at completion audit: include_labels ANY-union with explicit IDs, pinned resolution and golden-hash compatibility; test_label_selection |
| FR-05 immutable labeled plans | Done: full commit, source/digests and materialized contents; publication integrity/concurrency/CLI tests |
| FR-06 independent repeated runs | Done: same plan, separate run/case/target/context/attempt records; frozen-run tests and combined M1 browser acceptance |
| FR-07 extensible frozen environments | Done: pinned JSON Schemas and actual context snapshots; context/frozen-run tests and comparison UI |
| FR-08 non-engineer execution | Implemented: guided responsive forms and recorded keyboard-only operator persona; browser test. Independent non-engineer usability study not performed |
| FR-09 attributed append-only attempts | Done: actor, times, outcomes/reasons, evidence, retests and pair-complete closure; attempt/evidence/ledger tests |
| FR-10 JUnit import | Done: explicit stable published mapping, original XML, unresolved receipts; JUnit/import/real-CI/browser tests |
| FR-11 ingestion deduplication | Done: actor/key/byte/options fingerprint and atomic receipt; import concurrency/conflict tests |
| FR-12 selected/executed report | Done: pinned JSON/Markdown, distinct not_run/blocked/skipped, frozen plan/context and attributable latest results; report tests |
| FR-13 deterministic saved gates | Done: original policy 1 and default per-target policy 2 with legacy multi-target creation refused; immutable inputs/reasons, exports, downgrade guards; gate/coverage/export tests |
| FR-14 verified identity | Done: fixed-issuer/audience/client RS256 OIDC, project authorization and scoped CI; identity negative cases and actual Keycloak/browser jobs |
| FR-15 separate author/executor flows | Done: no case-edit endpoint; executor cannot publish/manage targets; authorization and guided execution tests |
| FR-16 registered target | Done: project-local fictional registry, selected actual run targets and confirmation; contexts/attempt/browser tests |
| FR-17 target snapshot provenance | Done: frozen configuration and per-attempt target checks; historical comparison and target-coverage tests |
| FR-18 typed evidence references | Done: attempt/optional step association, safe artifact/HTTPS metadata, externally managed retention; evidence and browser tests |
| FR-18a native clocks | Done: source-native domains/units/start/end/origin/sync-quality/uncertainty retained without inferred synchronization; evidence tests and browser review |

## Backlog deliverables

| Items | Engineering status | Evidence |
|---|---|---|
| FND-01..05 | Done | Python/FastAPI/Typer modular code, CI, migration checks, synthetic validation, authorization boundary, unchanged golden hash |
| RUN-01..04 | Done | ID/label publication; repeated runs; confirmed targets; schema-governed software/embedded profiles |
| RUN-05..09 | Done, with field-usability caveat | Responsive keyboard workflow, all result states/reasons, idempotence/retests, evidence/timebases, independent histories |
| AUT-01..04 | Done | Stable JUnit identity, bounded parsing, atomic imports, unresolved receipts, scoped CI and negative/security tests |
| REL-01..04 | Done | Reports, versioned saved gates, publication/report CLI, JSON/Markdown output |
| REL-05 | Done for local portfolio release | This handover set, actual Docker/fresh-checkout demo, seed data, test evidence, diagrams, threat notes, private recordings and recovery drill |

## Requested portfolio deliverables

| Deliverable | Location |
|---|---|
| Requirements/domain entry point | [product index](../product/requirements-and-domain-model.md), preserved spec and domain model |
| ADR collection | [ADR index](../adr/README.md), authoritative [decisions](../architecture/decisions) |
| Original sample cases/plans/profiles/results | examples/, tests/, scripts/prepare_run_demo.py and verify_docker_demo.py |
| Local installation and CLI/API reference | [Docker demo](../development/docker-demo.md), [API/CLI reference](../reference/api-and-cli.md), README |
| Implemented flow diagrams | [component/publication/context/evidence sequences](sequence-diagrams.md) |
| Operator demonstration | [persona and acceptance guide](demo-acceptance.md), keyboard Chromium scenario and recorded script |
| Automated checks/CI | [verification](verification.md), .github/workflows/ci.yml, tests/ and web/tests/ |
| Recording/reproducible demo | [Docker walkthrough](../development/docker-demo.md), private release manifest/artifacts referenced by completion report |
| Lessons/non-goals/security | [lessons](lessons-and-non-goals.md), [threat notes](security-and-threats.md), SECURITY.md |
| Final delivery status | [current remediation report](review-remediation.md) |

## Remaining work, not claimed complete

Selected P1 items implemented: same-project pinned comparison, exact build/target/firmware filters,
per-target coverage, explicit coverage-aware gates and portable report/decision exports. FR-20 is
covered for these bounded workflows; FR-28 has selected exact dimensions, not arbitrary querying.
FR-19 traceability product reports, full FR-21/26/27 evidence storage/uploads/scanning/retention/video,
FR-22 amendments/triage, FR-23 broad dashboards, FR-25 field trials and FR-29/30 alignment/review remain
future work. More environment templates and analytics can be added later. No production-readiness,
independent participant validation or full-P1 completion claim is made.
