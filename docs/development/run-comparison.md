# Compare frozen runs without changing history

Open the signed-in project workspace at `/ui/`. Each run has **Use as left comparison** and
**Use as right comparison** controls. They copy that run's ID and displayed revision into the
comparison form. You can also paste existing run IDs. Leave a revision blank to read its latest
committed state. After comparison, the form fills both actual revisions so repeating it is pinned;
clear a revision deliberately to read a newer state.

The result shows plan-version identity, totals, current case outcomes at each watermark, changed
case definitions and frozen context differences. Expand context entries for exact left/right
JSON values. Targets match by registry target ID, not display order, label or run-specific target
ID. Added/removed targets and cases are explicit; absent JSON properties are distinct from null.
Arrays retain order and types stay distinct (false is not 0). Paths use escaped JSON Pointer syntax.

A changed case definition means the same case ID may represent different instructions. Review it
before interpreting an outcome transition. The UI deliberately does not classify changes as a
regression or improvement, and the comparison is not a release-gate decision. Case outcomes use
the existing across-target projection and do not prove per-target execution coverage.

## API

`GET /api/v1/run-comparison` takes:

- `left_run_id` and `right_run_id`: existing run UUIDs, required.
- `left_revision` and `right_revision`: optional committed revisions from 0 to 2147483647.

Both runs require authenticated project access and must belong to the same project. Access is
checked independently by the report service before any comparison payload is returned. Invalid
or unobservable intermediate JUnit revisions are rejected just like revision-pinned reports.
Responses use `Cache-Control: no-store`; no public evidence locations or new write permission are
introduced. Source Git need not remain online because all inputs come from immutable snapshots.

The `qe-run-comparison-v1` response includes full left/right `qe-run-summary-v1` reports and their
digests, stable sorted case comparisons, context differences, plan identity/content equality flags,
and an `input_digest`. Compute SHA-256 over sorted compact UTF-8 JSON excluding only the outer
`input_digest` to verify it. The underlying reports retain their own input digests. No clock is
added during comparison, so the same two pinned revisions reproduce the same payload and digest.
This is content consistency, not independent server attestation.

Omitted revisions are captured separately; the pair is not claimed to be one simultaneous database
read. A self-comparison with both revisions omitted reuses the first captured watermark so a
concurrent writer cannot create a spurious self-difference. Explicit revision choices remain
independent, including comparing two revisions of the same run.

No database migration, comparison persistence, historical updates, evidence retrieval, file uploads,
manual corrections or gate reevaluation occurs. Existing reports, attempts and decisions remain
unchanged. Broader filtering, per-target coverage matrices and richer analytics remain later work.
