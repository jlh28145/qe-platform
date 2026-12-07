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

## Download and automate a comparison

After loading a comparison, use **Download comparison JSON** or **Download comparison Markdown**.
Downloads bind the actual run IDs/revisions in that displayed result. Editing the form afterward
does not change them; submit a new comparison deliberately to change the displayed pair.
JSON retains the complete nested reports, differences and digests. Markdown is a condensed review
report with run identities, totals, case transitions, context differences and interpretation limits;
it is not a complete audit-history export or a release decision.

`GET /api/v1/run-comparison/report` accepts the same IDs/revisions plus `format=json|markdown`.
Both formats are authenticated attachments with no-store and nosniff headers. Explicit revisions
produce deterministic bytes after later attempts. Both sides still require project access on each
request; an earlier comparison does not grant later access.

The CLI uses `QE_ACCESS_TOKEN` from your protected credential environment:

```bash
# Replace LEFT_UUID and RIGHT_UUID with actual existing run IDs.
uv run qe compare-runs LEFT_UUID RIGHT_UUID --left-revision 4 --right-revision 0
uv run qe compare-runs LEFT_UUID RIGHT_UUID --left-revision 4 --right-revision 0 \
  --format markdown --output comparison.md
```

Without revisions, the API resolves the pair and returns actual watermarks. Keep those watermarks
for reproducible later exports. `--api-url` defaults to `http://127.0.0.1:8001`; the separate Docker
demo uses `--api-url http://127.0.0.1:58101`. HTTPS and loopback HTTP origins are supported; embedded
URL credentials, origin paths and redirects are rejected before forwarding bearer credentials.
The response is bounded to 20 MB and both requested identities/revisions, outer comparison digest,
and nested report digests are checked. These are content-consistency checks, not server signatures.

Output defaults to stdout. `--output` creates a private mode-0600 file and refuses existing files,
including symlinks. CLI failures omit server bodies/tokens. Markdown escapes metadata, and JSON
context values use safe dynamically sized code fences so producer text cannot escape into markup.
The exported files contain authorized project context/results; handle them like private reports.
