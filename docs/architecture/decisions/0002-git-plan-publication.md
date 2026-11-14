# ADR-0002: Git-authored definitions and immutable plan publication

- **Status:** Accepted for architecture baseline
- **Date:** 2026-11-14

## Context

The same approved test plan must be executed many times against changing builds and devices. Edits to a case or plan after a release cannot alter what a historical run means.

## Decision

Use Git YAML for TestCases, PlanDefinitions, EnvironmentProfiles and GatePolicies. Publish a PlanVersion by resolving a specific verified source commit, materializing selected test cases and step content, canonicalizing selection and content, calculating SHA-256 digests, and committing the frozen PlanVersion + PlanItems to PostgreSQL in one transaction. Expose an optional JSON/Markdown export.

`(project_id, plan_id, version_number)` is unique, and publication input fingerprint is idempotent. A new case content or selection requires a new PlanVersion; version labels are unique within a plan and allocated transactionally. Git remains the authoring source of truth, while frozen DB copies are historical execution source of truth.

## Alternatives

- **Git SHA and file paths only:** history breaks if remote Git data disappears or cases are moved/deleted.
- **Database-first case editor:** easier GUI authoring but duplicates Git review and revision controls.
- **Mutate plan version each run:** makes cross-build comparisons misleading.

## Consequences and validation

- Costs a small amount of redundant data for immutable history.
- Publication must explicitly reject missing or unverified commits, unsafe repository sources, missing cases and duplicate IDs.
- Integration test: publish v1, run twice, change Git case; both previous runs still display original instructions and plan digest.
