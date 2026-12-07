# M3 deterministic reporting increment

Date: 2026-11-27. Completed M2 was committed as d853459 before beginning this work.

Implements REL-01 and the run-report portion of REL-04: revision-pinned summary/attachment APIs,
server-derived totals, private JSON/Markdown downloads in the workspace and an authorized API CLI.
Historical reports bind original plan/context, current outcomes at a committed watermark and
latest observation/evidence provenance. They are deterministic after later writes and source edits.
Atomic import entry revisions are refused as unobservable intermediate states. Counts distinguish
recorded and executed and do not turn unresolved imports into case results.

No execution write or database migration is introduced. The CLI uses protected token environment,
blocks redirect forwarding, verifies identity/revision/content checksum and creates private files
without overwriting existing reports. Markdown escapes metadata and safely fences diagnostic data.
ADR-0018 records the snapshot/export boundary and next gate-policy/evaluation requirements.

This increment does not implement release decisions, immutable GateEvaluation persistence, plan
publication CLI or final deployment/portfolio packaging. Those remain explicit M3 tasks. All new
verification scenarios use original synthetic data and disposable schemas, not the user's run.

Final verification and local activation results follow after checks complete. New reporting
changes remain local and uncommitted; the M2 commit has not been pushed by this turn.

## Final verification and activation

- Full suite: **296 passed**, one existing upstream TestClient deprecation warning, 89.87 seconds.
  Includes real PostgreSQL/Keycloak and seven Chromium workflows, with authenticated JSON/Markdown
  downloads and strict mobile overflow checks.
- Targeted summary/client/browser checks: 12 passed. After binding downloads explicitly to the
  displayed summary revision, the entire browser harness passed again in 16.76 seconds.
- Tests cover retests preserving earlier snapshots, recorded/executed distinction, unresolved
  import counts, atomic import boundaries, concurrent append exclusion, Git outages, export
  content checksums, unsafe Markdown data, project denial, private files, overwrite refusal and
  bearer redirect blocking.
- Ruff/format, mypy (80 source files), strict TypeScript and Prettier passed. Source/wheel builds
  and the final multi-stage Docker build passed; image readiness/assets/report OpenAPI paths
  returned 200.
- Local API restarted on 8001 without database migration. An authenticated viewer read confirmed
  summary and Markdown export return 200 and the CLI verifies the live content digest. Existing
  Run A remains revision 0 with no attempts. No test writes targeted the application database.
- Task-owned smoke services stopped; application/database/provider remain running. M2 commit
  d853459 is local and unpushed; new M3 reporting changes remain uncommitted.

Next: explicit versioned gate rules and immutable GateEvaluation snapshots using these precise
inputs. This increment does not make or persist release decisions.
