# ADR-0022: Exact frozen-context run discovery filters

Status: accepted for the P1 discovery increment, 2026-11-27.

Extend bounded authorized project run lists with current ledger status, published plan UUID and
exact build/target/firmware filters. Read context from immutable run snapshots, never current Git
profiles or mutable target inventory. Treat conventional build_id/firmware fields as optional
profile conventions without imposing them on every profile or changing database columns.

Use SQL predicates before pagination. Match asset and firmware inside one correlated frozen-target
existence query, avoiding cross-target false positives and duplicate rows. Preserve string types,
case and whitespace; reject oversized/empty provided values and accept no wildcard or caller SQL.
Status uses the latest committed ledger event, including imports and closures.

The UI captures applied filters separately from form edits, resets the cursor on apply/clear,
disables overlapping pagination and ignores stale asynchronous responses after a newer load/project
selection. The live list is not a pinned historical search snapshot. Existing comparison and
execution actions retain their existing authorization and immutable history. No migration or
new persisted state is required; broader schema-aware queries/indexing remain later work.
