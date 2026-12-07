# CLI and API reference

Live interactive schema: `/docs`; machine-readable contract: `/openapi.json`. Use port 58101 for
the isolated portfolio demo or 8001 for the development server. The installed CLI is `qe --help`.
Tokens belong in a protected `QE_ACCESS_TOKEN` environment, never command arguments. IDs in these
examples are **existing server IDs**; placeholders are not values to submit.

| CLI | Purpose |
|---|---|
| qe validate DIRECTORY | Validate original Git-authored definitions and resolve ID/label selectors |
| qe hash-plan DIRECTORY PLAN_ID | Preview deterministic resolved content hash; does not publish |
| qe inspect-junit REPORT DIRECTORY PLAN_ID --framework pytest | Bounded working-tree mapping preview; does not import |
| qe publish-plan PROJECT PLAN_ID FULL_COMMIT --submission-id UUID | Authenticated publication; retain exact UUID/request for retries |
| qe run-report RUN_UUID --revision N --format json\|markdown | Verified pinned run report |
| qe compare-runs LEFT_UUID RIGHT_UUID --left-revision N --right-revision M | Verified pinned comparison; JSON/Markdown |
| qe gate-report RUN_UUID EVALUATION_UUID --format json\|markdown | Original stored v1/v2 decision, never reevaluated |

Read/export commands support `--api-url ORIGIN` and private exclusive `--output PATH`. They refuse
redirect forwarding, unsafe credential/path origins, wrong identities and content checksum failures.
Publication prints its verified JSON receipt. See command `--help` for complete options.

| API group | Key routes | Permission |
|---|---|---|
| Diagnostics | GET /health, /ready | Public liveness/readiness; no DB details |
| Identity | GET /api/v1/projects/{project}/identity; /access/{action} | Verified project identity; permission check does not perform a write |
| Plans | POST /api/v1/plans/publish; GET /api/v1/plans/{id} | Publish author/admin; historical reads human project reader |
| Project discovery | GET /api/v1/projects/{project}/runs, /plans, /targets | Project reader; bounded cursors and exact run filters |
| Creation profiles | GET /api/v1/plans/{id}/profiles | Author/admin; pinned profile source required |
| Target registration | POST /api/v1/projects/{project}/targets | Author/admin |
| Runs | POST /api/v1/runs; GET /api/v1/runs/{id} | Create author/admin; read project reader |
| Manual execution | POST /api/v1/runs/{id}/attempts; GET same | Execute executor/admin; history project reader |
| Closure | POST /api/v1/runs/{id}/complete or /cancel | Author/admin |
| Automation | POST /api/v1/runs/{id}/imports/junit; GET /imports and /imports/{import_id} | Import author/admin or scoped CI; receipt reads human project reader or owner-bound CI |
| Run reports | GET /api/v1/runs/{id}/summary, /report, /coverage | Project reader; optional committed revision |
| Comparison | GET /api/v1/run-comparison and /run-comparison/report | Both runs independently authorized; same project |
| Gates | POST /api/v1/runs/{id}/gate-evaluations; GET history/{evaluation_id} and /report | Evaluate reviewer/admin; reads/exports project reader |

Publication/run creation have body submission UUIDs; attempts/imports/closure/gates use UUID
Idempotency-Key headers and current expected revisions. Identical authorized retries return the
original receipt; conflicts/stale new submissions return 409. Imports are XML bytes, not JSON,
with explicit framework/artifact/target/revision query metadata. Unknown stable mappings remain
unresolved receipts and never become inferred passes.

New gate evaluations default to policy 2; explicit new v1 evaluations of multi-target runs are rejected.
Historical v1 receipts and identical retries retain their original meaning/bytes. Report/coverage revisions
reject unobservable child events inside atomic imports. Comparison watermarks are independent,
not a simultaneous global snapshot. Gate downloads read original saved inputs. All protected
routes enforce server authorization, including direct clients that bypass the browser UI.

Diagnostics emit JSON event/request_id/method/route-template/status/duration only. X-Request-ID is
server-generated; handled domain/validation error bodies use the same ID. Raw queries, paths,
headers, bodies and token claims are not included in application request logs. Start Uvicorn with
--no-access-log as documented; configure external proxy/platform logging separately.

Detailed contracts: [publication](../development/publication.md), [runs](../development/runs.md),
[attempts](../development/attempts.md), [JUnit](../development/junit-ingestion.md),
[evidence](../development/evidence.md), [reports](../development/run-reports.md),
[comparison](../development/run-comparison.md), [filters](../development/run-filters.md),
[coverage](../development/target-coverage.md), [gates](../development/gate-evaluations.md).
