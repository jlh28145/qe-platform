# QE Platform documentation

Current implementation guidance and documented tradeoffs for a synthetic-data engineering MVP.

## Start here

- [Local Docker demo](development/docker-demo.md) · [host developer setup](development/setup.md)
- [Architectural rationale](architecture/rationale.md) · [ADRs](adr/README.md)
- [API/CLI and permissions](reference/api-and-cli.md)
- [Verification](release/verification.md) · [release readiness](release/portfolio-readiness.md)
- [Independent-review remediation](release/review-remediation.md)
- [Security boundaries](release/security-and-threats.md) · [operations/recovery](release/operations.md)
- [Release notes draft](release/v0.1.0-release-notes.md) · [authentic screenshots](assets/showcase/README.md)

## Workflows

[Author/publish](development/publication.md), [run contexts](development/runs.md),
[manual execution](development/execution-ui.md), [attempts/closure](development/attempts.md),
[JUnit ingestion](development/junit-ingestion.md), [reports](development/run-reports.md),
[comparison](development/run-comparison.md), [coverage](development/target-coverage.md),
[gates](development/gate-evaluations.md), [evidence references](development/evidence.md).

## Requirements and history

[Requirement traceability](release/requirements-traceability.md) describes implemented scope and
explicit deferrals. The [original specification](requirements/spec-v0.4.md),
[architecture baseline](architecture/overview.md) and [domain model](architecture/domain-model.md)
are preserved design inputs; later ADRs and current code supersede provisional contracts.

[Historical records](history/README.md) preserve handoffs, milestone plans and dated reports.
They are available for provenance, outside the primary setup/review path.
