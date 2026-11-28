# Per-target execution coverage

Open a run in the execution workspace and expand **Per-target execution coverage**. Each frozen
target has its own selected-case list, current outcomes, attempt counts and latest receipt/revision.
A failure on one unit remains visible after a later pass on a different unit. Cases without an
attempt on a particular target show **Not run**, not a copied result from another target.
All authorized project readers can inspect this view. Recording still uses the existing confirmed
target workflow and execution permission; coverage introduces no writes or new role.

## Scope and totals

The matrix represents every selected case crossed with every frozen run target. Hardware runs use
actual run-target identities; no mutable inventory or current Git source is read. A software-only
run with zero targets has one explicit **Software-only run (no target)** scope, backed by null-target
attempts. This does not create a fake registered device.

`totals.selected` counts case/scope pairs rather than selected cases. `case_count` and `target_count`
remain separate; software-only target_count is zero while its scope count is one. Recorded includes
passed/failed/blocked/skipped; executed counts passed/failed only. Attempt totals include retests,
while each cell's status is the latest attempt on that exact pair at the pinned revision.

This is a complete cross-product view, not a configured test-to-target applicability plan. A case
not intended for a target still appears not_run unless a real outcome is recorded. No automatic
skip, waiver or mandatory per-target release policy is inferred. Default-release version 1 and
qe-run-summary-v1 retain their existing across-target case semantics; coverage does not alter them
or silently recompute historical gates. Review this view separately when per-unit coverage matters.

## API and reproducibility

`GET /api/v1/runs/{run_id}/coverage?revision=N` returns `qe-target-coverage-v1` with the frozen run,
ordered scopes/rows/cells, pair totals and an input_digest. Omit revision to capture latest once.
The browser requests the displayed run revision. Explicit revision 0 shows all pairs not_run;
intermediate child revisions inside an atomic JUnit import are rejected, matching report semantics.
Mapped imports contribute only to their selected target; unresolved entries are not coverage.

Latest-cell selection and per-pair attempt counts are bounded by the captured watermark, excluding
later concurrent appends. Sort cases by authored ID and targets by stable registry ID. Normalize
the public model, then hash compact sorted UTF-8 JSON excluding only input_digest. Thus the same
revision reproduces the payload/digest after retests or a source Git outage. The digest establishes
content consistency, not an independent server signature.

Responses use no-store and require existing project access. No migration, artifact retrieval,
retention change, comparison/report format change or gate reevaluation is introduced. Coverage-aware [policy version 2](gate-evaluations.md#explicit-coverage-aware-policy-version-2)
is now available by explicit selection. CSV exports and applicability modeling remain future work.
