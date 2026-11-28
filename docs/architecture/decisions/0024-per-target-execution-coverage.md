# ADR-0024: Revision-pinned per-target execution coverage

Status: accepted for the P1 target-coverage increment, 2026-11-27.

Keep existing across-target case summaries and historical policy semantics unchanged. Add a
read-only matrix over selected cases and frozen run targets so latest results on other units
cannot hide a target-specific failure or missing execution. For runs without targets, represent
one explicit null-target software scope. Do not create synthetic inventory identities.

Authorize/pin the run using the existing historical read boundary. Use a SQL window partitioned
by run-case/run-target and bounded by that watermark to select latest outcome and count retests.
Include latest attempt identity/revision for provenance, all not_run cells, pair totals and a
normalized content digest. Render producer titles/labels using DOM text. No tables/migrations,
write permissions or historical changes are needed.

The default is an explicit cross product, not implicit applicability or a new release criterion.
Coverage-aware policy evolution must be a separately versioned future decision, preserving the
old policy/input meaning. Existing gates still declare cross-target coverage not_evaluated.
Atomic import boundary rules and project authorization remain the same as revision-pinned reports.
