# Find runs by frozen context

In the signed-in project workspace, fill **Filter runs** and choose **Apply run filters**.
**Clear run filters** removes them and reloads the first page. The applied-filter summary remains
visible. Unapplied edits do not change load-more requests; changing the applied filters resets the
cursor. Existing comparison choices and execution history are unaffected. All project readers can
filter their authorized runs; no write permission or new browser storage is needed.

The project run-list endpoint accepts these optional query parameters:

| Parameter | Meaning |
|---|---|
| `status` | Current ledger status: created, in_progress, completed or cancelled |
| `plan_version_id` | Exact published plan UUID, not its display label |
| `build_id` | Exact string at frozen environment `values.build_id`, 1–200 characters |
| `target_asset_id` | Exact frozen target asset ID, 1–80 characters |
| `firmware` | Exact string at frozen target `values.firmware`, 1–200 characters |

Filters combine with AND. Target asset and firmware must match **one same target** in a run;
they cannot match unrelated units independently. With firmware alone, any one frozen target may
match. Missing fields do not match. Build/firmware are string values, not numeric coercions,
substrings, case-insensitive search, wildcards or arbitrary schema queries. Whitespace is preserved.
These conventional fields are useful for the bundled profiles; profiles using different field
names remain valid but do not match these specific filters. No mutable inventory or current Git
source is consulted. Imports count as in-progress ledger events, and later closure takes precedence.

Example: `GET /api/v1/projects/lumen-demo/runs?status=created&build_id=portfolio-build-B&firmware=fictional-fw-B`.
Use a proper URL query encoder when values contain spaces or reserved characters.

Existing `limit` (1–100, default 25) and `after` UUID pagination are unchanged. Filtering happens in
SQL before the page limit; target existence predicates do not duplicate rows for multi-target runs.
Keep identical filters when following `next_after`. Live status changes/new runs can affect later
pages: this is a live discovery list, not a revision-pinned report or a globally consistent search
snapshot. Refresh from the first page to discover changes. Historical revision comparison remains
available separately. No totals or unbounded result downloads are added.

Project authorization remains mandatory before querying runs. Invalid filters return safe 422
errors; unauthorized project access returns 403. List responses now explicitly use no-store.
No migration, historical mutation, full-text search or database index change is introduced.
