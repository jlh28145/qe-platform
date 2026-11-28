# ADR-0011: Independent runs and frozen, versioned context

Status: Accepted for M1 increment 3, 2026-11-26. Implements ADR-0005 and run creation from
ADR-0002. The complete manual execution vertical slice is not yet implemented.

## Definition ownership and capture

Git owns environment and target profiles. EnvironmentProfile retains schema_version: 1 for
the YAML format, and gains a separate positive version (default 1 for existing M0 definitions).
TargetProfile uses kind: target_profile, configuration_schema and example. Both use inline
Draft 2020-12 JSON Schema; external/reference resolution is forbidden. The target schema is
product-defined, rather than new hardcoded hardware/firmware columns per device family.

Run creation resolves these profiles at the selected published plan's exact source commit,
source alias and definition directory. The operator's allowlist must match that provenance;
repository relocation is allowed. No request supplies a path or a mutable branch. Store the
complete profile, profile digest and source provenance alongside captured values so historical
reads require neither Git nor the current profile. A future independently pinned profile
revision is deliberately outside this first slice.

Within a project and profile kind, (profile ID, version) identifies immutable canonical profile
content once first captured. Application checks return PROFILE_VERSION_CONFLICT on drift;
a database trigger locks the project and enforces the same rule, including raw SQL inserts.
A changed schema or example requires a version bump. Changing a firmware/build VALUE under an
unchanged schema requires a new run, not a new profile version.

## Canonical context protocol

qe-context-v1 uses UTF-8 JSON, sorted mapping keys, compact separators, no trailing newline,
no BOM and finite JSON numbers. Preserve text code points, newlines, array ordering and JSON
number types. SHA-256 covers algorithm, full profile/digest, pinned source, captured values,
operator-entry provenance, and frozen target identity/label for target snapshots. Capture
actor/time and generated record IDs live in typed columns outside that content digest.

Store original canonical bytes and JSONB, with database digest/equality checks. Reads decode
the canonical bytes, preserving number types and negative zero that JSONB may reformat.
There is no implicit timebase conversion, precision claim or automatically measured hardware.
Only operator-entry capture is currently supported. Values and embedded profile metadata are
limited to 64 KiB and 20 levels; a run selects at most 20 distinct targets. Obvious credential
field names are rejected and request/schema error responses omit submitted configuration values.
This is a guardrail, not a guarantee of detecting secrets hidden in otherwise valid strings.

## Persistence and transactional boundary

Migration 0003 adds test_targets, environment_snapshots, target_snapshots, test_runs, run_cases
and run_targets. A target has a project-scoped stable asset ID/type; label is current inventory
metadata. No live firmware/configuration is stored on the target registry row. Run snapshots
freeze the inventory label and the submitted as-tested configuration. There is no metadata
edit API yet; stable identity fields are protected even against direct SQL updates.

Create a run, its distinct environment snapshot, any distinct target snapshots, run-target
links and all cases from its published plan in one transaction. The application locks the
project before allocating any rows; target reads are locked in stable UUID order. SQL composite
foreign keys enforce same-project plan/context/target links and same-plan run-case membership.
Unique snapshot ownership prevents two runs sharing one environment/target capture record.
Deferred checks require complete plan membership, exact target count, matching source/actor
provenance and attached snapshots. UPDATE, DELETE and TRUNCATE of run baseline/context rows
are refused. Database owner/DDL privileges remain outside these DML integrity guarantees.

Run baselines freeze at creation, including before execution. A correction creates a new run.
This intentionally avoids a draft-baseline editing workflow; it is stricter than allowing
changes until the first attempt. No result state is stored or fabricated: every returned case
is not_run because attempt submission has not been introduced. Run status is created for this
increment; subsequent result/lifecycle services must add the real projection and transitions.

## Idempotency and authorization

A submission UUID is unique within a project. Hash qe-run-input-v1 from validated request data
excluding that UUID, sorting target selections by target UUID. Preserve context text/number
semantics. Identical delivery returns the original run/actor/time; conflicting input returns
409. A NEW submission UUID intentionally creates an independent run even with identical
configuration. Retries check authorization again and can return stored history with Git offline.
Future request-schema evolution must preserve this v1 retry fingerprint contract.

Only human author/admin may register targets or create runs. Executor/viewer/reviewer may read
project runs and human members may list targets. Scoped CI can read a granted project's run
context but cannot create runs or manage inventory. Actors come from verified issuer/subject.
Inventory registration is idempotent by (project, asset ID): same metadata returns the existing
record, different metadata conflicts. Inventory listing uses bounded UUID keyset pagination.

## Delivery and remaining work

GET /runs/{UUID} returns frozen configuration and selected instructions. Result submission,
run completion/cancellation, assignment, execution browser UI, evidence and CI ingestion are
not implemented. Baseline immutability is separate from future attributable execution history.
The local two-run demo source is a private, isolated Git repository with copied original Lumen
fixtures; its helper never commits or pushes the application worktree.

The test fixture now uses only its random schema in search_path. Falling back to public let
Alembic mistake public migration tables for fresh per-test tables after a rollback smoke test;
explicit isolation and an empty-schema assertion prevent that test contamination.

References: [PostgreSQL foreign keys](https://www.postgresql.org/docs/17/ddl-constraints.html),
[deferred triggers](https://www.postgresql.org/docs/17/sql-createtrigger.html).
