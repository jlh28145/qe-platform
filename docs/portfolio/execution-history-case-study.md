# Engineering case study: Trustworthy test execution history

> **Project:** [QE Platform](../../README.md) | **Release:** [v0.1.0](https://github.com/jlh28145/qe-platform/releases/tag/v0.1.0) | **Status:** local engineering MVP
>
> This case study summarizes implemented design decisions and the documented independent-review/remediation cycle. It is a technical project account, not a claim of production deployment or independently measured business impact.

## The problem

Small QE teams often test the same requirements against different builds, environments, devices, and firmware revisions. A bare “passed” result does not tell a reviewer which instructions were followed, which target was used, or whether a later retest has replaced an earlier failure. Manual execution and CI results also need to coexist without losing their original provenance.

The design goal was to let engineers maintain reviewable test definitions while making execution practical for operators and historical results interpretable after the source definitions or target configurations change.

## The architecture

1. **Authoring in Git, historical records in PostgreSQL.** YAML cases, plans, and profile schemas live in version control. Publication pins a full Git commit and materializes the selected instructions with deterministic digests. The tradeoff is additional snapshot storage and migration responsibility, in exchange for historical independence from future Git edits.
2. **Frozen execution context.** Each run references one published plan version and snapshots its actual build, environment values, and selected targets. Separate runs may exercise different configurations without rewriting the plan or contaminating each other's outcomes.
3. **Append-only attempts and delivery semantics.** Manual attempts and mapped JUnit imports add history. Idempotency keys resolve uncertain retries to their original receipt; a deliberate retest creates a new attempt. Run revisions and database constraints defend against stale updates and illegal history mutation.
4. **Versioned gate decisions.** A gate evaluation persists its policy, input revision, affected coverage, and result. Exporting an earlier receipt does not recompute it from newer run state. A gate outcome is evidence for release review, not automatic deployment authorization.
5. **One modular backend.** FastAPI and Typer expose domain services with PostgreSQL transactions, rather than splitting a small team's workflow across distributed services. This keeps operational complexity lower while requiring clear module boundaries.

For deeper tradeoffs and implementation references, see the [architectural rationale](../architecture/rationale.md), [ADR index](../adr/README.md), and [requirements traceability](../release/requirements-traceability.md).

## The defect that changed the design

An independent review of the portfolio PR found a correctness problem in the original default release-gate policy: a later passing attempt for one target could hide a failing or entirely untested pair on another target. The default evaluation could therefore issue a misleading `pass` for a multi-target run.

This matters in embedded and device testing. A release-level claim must not silently generalize one unit's success to an untested or failed unit.

The [review remediation](../release/review-remediation.md) addressed that failure mode without rewriting history:

- New evaluations default to **policy v2**, which evaluates each selected case/target pair.
- New requests for legacy policy v1 on multi-target runs are refused.
- Normal run completion requires a recorded outcome for every applicable pair; a recorded `blocked` or `skipped` is still distinct from passing.
- Previously stored v1 evaluation receipts remain byte-for-byte unchanged. Their older, weaker meaning is documented rather than silently reinterpreted.
- Regression coverage reproduces missing/failed target cases and tests historical compatibility, direct database closure guards, authorization scope, and migration safety.

The broader lesson: **passing automated tests is not enough if the asserted product semantics are wrong.** An independent reviewer needs to challenge what the system claims, not just whether its implementation matches existing tests.

## Verification and evidence

The remediation report records **378 passing tests with zero skipped** in a locally configured full suite with PostgreSQL, Keycloak and browser support. Hosted CI for the [v0.1.0 release commit](https://github.com/jlh28145/qe-platform/actions/runs/47946123148) passed checks, container, identity and Docker-demo jobs. The [local demo](../development/docker-demo.md) provides synthetic runs demonstrating original failure, retest, independent contexts and immutable gate history.

These are dated engineering-verification results, not claims that every environment, accessibility need or operational load has been tested.

## Tradeoffs and remaining work

- PostgreSQL history and strong invariants add persistence complexity; earlier decisions must remain legible when newer policies supersede them.
- The current frontend is a guided TypeScript workspace, but an independent non-engineer usability study has **not** been conducted.
- Evidence currently stores external references and source-native time metadata. Secure binary uploads, artifact retention, and synchronized video/log playback are deferred.
- Git catalog reads under project locks can cause contention; capacity testing and production-grade operations are not yet established.
- Authentication and scoped CI permissions are implemented for the local MVP, but production deployment needs further security and operational design.

## What this demonstrates

The project connects quality strategy with software architecture: reproducible test definitions, immutable evidence, idempotent workflows, cross-target correctness, explicit release criteria, and independent defect remediation. Its portfolio value is not a large feature count; it is the ability to articulate what a test result means, preserve that meaning, and verify that the release decision is trustworthy.

**Implementation note:** AI coding tools contributed to development and documentation. Design and verification evidence is linked above so reviewers can evaluate the engineering work independently.
