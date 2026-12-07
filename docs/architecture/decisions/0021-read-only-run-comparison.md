# ADR-0021: Read-only revision-pinned run comparison

Status: accepted for the first P1 comparison increment, 2026-11-27.

Use existing authorized immutable reports as comparison inputs, preserving independent execution
watermarks and source digests. Return both full reports alongside sorted case/context differences
and a normalized outer digest. Never mutate or silently reevaluate historical outcomes or gates.
No new tables or migrations are needed. Both runs must be authorized and in the same project.

Align selected cases by authored case ID, flag changes to their revision digest, and distinguish
added/removed selections from not_run. Align target context snapshots by stable registry identity,
not per-run snapshot identity or array position. Recursively compare object fields, escape JSON
Pointer paths, preserve array order and distinguish absent/null and JSON scalar types. Compare
frozen context payloads rather than independent capture timestamps/actor wrappers.

The UI shows factual left/right outcomes and changed definitions, avoiding an unsupported claim
of regression, readiness or per-target coverage. Both omitted revisions capture separate committed
states; a self-comparison reuses its first watermark. Explicit revisions allow comparing two
historical points of one run. Render all producer data as DOM text and retain no comparison state
or credentials in new browser storage. Keep uploads/alignment, corrections and analytics separate.
