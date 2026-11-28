# Run summaries and exports

Open a run in the execution workspace. Run summary shows server-derived selected, recorded,
executed and per-outcome totals. Recorded includes blocked/skipped; executed means passed/failed
current cases. Retests add to historical attempts but not selected-case coverage. Counts are
per case across selected targets, not a complete case-by-target matrix or release decision.

Use Download JSON or Download Markdown to save the displayed revision. Reports contain the plan,
frozen environment/target configuration, original definitions, latest observations/evidence and
import counts. Full attempt/import history remains available separately. Imported unresolved entries
are counts for review, never implicitly passed tests. Separate [gate evaluations](gate-evaluations.md) preserve decisions against these reports.

## API

- GET /api/v1/runs/{run_id}/summary: latest committed summary, with input_digest and revision.
- Add ?revision=N for a historical snapshot. Revision 0 is the original unexecuted run.
- GET /api/v1/runs/{run_id}/report?revision=N&format=json or format=markdown: private attachment.

All require verified project access. Future/unknown revisions and internal per-entry import
revisions return 422 INVALID_REPORT_REVISION. An import's final receipt revision is its committed
boundary. Exact historical reports remain unchanged after retests, closure or source Git edits.
No current wall-clock field is added, so reproducible byte/digest comparisons are meaningful.

## CLI

Set QE_ACCESS_TOKEN through your protected environment/credential mechanism. Do not paste tokens
into command arguments, screenshots or issue reports. Then:

```bash
uv run qe run-report RUN_UUID --revision 0
uv run qe run-report RUN_UUID --revision 0 --format markdown --output run-report.md
# Remote example: use your intended trusted API origin.
uv run qe run-report RUN_UUID --api-url https://qe.example.invalid --format json
```

Replace RUN_UUID with an existing run ID. Omitting --revision selects the latest committed
snapshot. The CLI checks the returned run/revision and content checksum, refuses redirects,
accepts HTTPS or loopback HTTP origins and limits downloads to 10 MB. Output files are private
(mode 600), and existing files are never overwritten. Default stdout output is also report data;
handle observations/configuration according to your sharing policy. No DB credentials are needed.

Reporting itself requires no migration beyond 0006; the current application head is 0008 for coverage-aware gate inputs. Rebuild assets and restart the API after updating source
as described in execution-ui.md. Gates, immutable GateEvaluation storage and publication CLI remain
follow-on M3 tasks. Gate policy decisions must reference exact summary/policy versions rather than
reinterpret these counts as automatic release approval.
