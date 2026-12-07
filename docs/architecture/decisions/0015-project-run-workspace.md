# ADR-0015: Project run browsing and guided creation

Status: accepted as an M1 usability extension, 2026-11-26.

## Decision

The workspace home lists authorized project runs and offers an author/admin form for creating
runs from existing published versions and registered targets. It uses the existing create-run
service, context validation, profile version guards, immutable snapshot constraints and submission
idempotency. No new mutation semantics or database migration are introduced. Plan publication and
initial target registration remain authoring/admin API operations. Git stays the authoring source;
this screen does not edit test definitions or profile schemas.

New read endpoints:

- GET /api/v1/projects/{project}/runs: bounded summaries with current revision/lifecycle status.
- GET /api/v1/projects/{project}/plans: bounded published version choices and case counts.
- GET /api/v1/plans/{plan_id}/profiles: creation profiles from the exact published source commit.

Run/plan lists use ascending UUID keyset pagination (default 25, maximum 100); they are not
chronological activity feeds. Run summaries use one SQL statement including the latest event so
status and revision describe the same committed snapshot. Plan selection does not fetch entire
snapshot bodies into application memory just to count cases. Listing/history remain available
without Git. Profile selection/creation require the allowlisted pinned source; profile reads also
require create_run permission. Neither user input nor a profile response selects a server path or
arbitrary repository URL. Project authorization is checked before listing or reading Git.

## Guided forms

Render native labeled controls from pinned schemas: nested objects, strings, numbers, safe
integers, booleans and scalar enums. Examples are clearly identified as starting values, not
measured metadata. Require review of actual build/target configuration before saving. Device
selection is explicit; target-free software context is supported. The server remains authoritative
for complete JSON Schema validation and all capture rules.

Complex schema combinators, arrays and unsupported field types fail visibly instead of being
flattened or guessed; such profiles remain usable through the API. Optional nested object fields
are rendered as an object when selected, so the UI supports a stricter subset than the complete
schema engine. Very large integers are refused rather than silently rounded by JavaScript.
A future richer form renderer can expand support independently of the stored profile contract.
The UI deliberately does not introduce a raw JSON editor into the tester workflow.

## Retry and navigation

Allocate a submission UUID once, storing the exact request in tab-scoped sessionStorage before
sending. An uncertain response locks editing and offers Retry same run creation, including after
reload or authentication. Profile lookups are unnecessary for this replay; the existing server
checks earlier submissions before touching Git. A confirmed success opens the returned run.
Explicit discard warns that a previously uncertain delivery may already have created a run.
Known validation/permission/conflict failures release the pending request. Explicit app sign-out
clears pending creation input along with local session state. Existing run-creation replay retains
original attribution and returns current derived state, as specified in ADR-0011.

The home page no longer silently reopens the last run. Deep links retain their run through OIDC
redirects, and direct Run ID entry remains available. Project key selection is explicit, with
lumen-demo only a local default; no cross-project discovery or assignment policy is introduced.
All rendered labels, schema descriptions and registry values use DOM text nodes.
