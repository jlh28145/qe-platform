# ADR-0010: Pinned Git publication with immutable PostgreSQL aggregates

Status: Accepted for M1 increment 2, 2026-11-26.
Implements ADR-0002 on top of ADR-0009's verified identity boundary.

## Source and authorization

The server maps project slugs to allowlisted local repository roots, stable source aliases and
relative definition directories through QE_PUBLICATION_SOURCES. Requests never supply paths,
remotes or credentials. No source is enabled by default. Publication requires a verified human
author/admin principal for the requested project; the application service checks this as well
as the HTTP boundary. Attribution records the verified issuer/subject, never request JSON.

Only full lowercase SHA-1 or SHA-256 commit OIDs are accepted. Git must confirm the object is
a commit in the configured repository. Read ls-tree/cat-file objects at that exact commit;
never checkout, resolve a mutable branch, run filters/hooks, initialize submodules or fetch.
Git replacement objects and inherited Git overrides are disabled. Protocol access is forbidden,
and pathspecs are literal. Symlinks/gitlinks are rejected beneath the definition directory.
The shared YAML loader rejects aliases to prevent recursive/amplified definitions.
Limits: 5000 tree entries, 1 MB per YAML file, 10 MB total YAML, 10 seconds per Git command.
This is a trusted, reviewed source repository, not an arbitrary remote parsing service.
A verified OID means exact object identity/existence/type; it does not assert a GPG signature
or that the source has passed an external approval workflow.

## Snapshot and provenance

Retain qe-snapshot-v1 canonicalization and unchanged golden digest. Store canonical UTF-8 bytes,
SHA-256, parsed JSONB, algorithm, full selected case contents and per-case canonical bytes/digests.
Record source alias, definition directory, full source commit, project, monotonically allocated
plan version, frozen label, publisher and UTC time. PlanItems support future run membership FKs;
the complete snapshot remains readable if Git disappears. No cached mutable case lookup is
needed for historical reads. Published labels are stored, not reconstructed from future code.

Publication input fingerprint is SHA-256 of canonical algorithm/project/plan/source alias/
definition directory/commit. The directory is encoded as UTF-8 hex before canonicalization
to preserve distinct Git paths even when Unicode normalization would equate their text. It excludes delivery UUID, actor, time and allocated version.
A pinned commit plus the algorithm version determines contents. Future parser/selection changes
that affect content must version the algorithm and preserve old retry behavior. Moving a local
checkout does not alter provenance; changing a stable source alias does.

## Transaction and retry contract

Lock the existing Project row with SELECT FOR UPDATE, then inspect receipts and allocate
max(version)+1 in the same transaction. This serializes all plan publication within a project,
a deliberate small-team simplicity tradeoff. READ COMMITTED is the supported isolation level.
The engine's normal PostgreSQL default provides it; non-default isolation requires a review.

One immutable receipt per (project, submission UUID). Same UUID/same input returns the original
version (200); same UUID/different input returns 409. A new UUID for an already published input
also returns the original version and records a receipt. The first publication returns 201.
The original publisher/time stay unchanged on every replay. Authorization is checked again on
retries. Existing input replay can succeed with Git offline if its source mapping remains set.
Invalid definitions or transaction failure leave no version, items, receipt or version-number gap.
A project-row lock timeout returns a generic store-unavailable error without connection details.

## Database integrity

Migration 0002 adds PlanVersion, PlanItem and PublicationReceipt only. Unique version numbers,
input fingerprints, membership keys and project-consistent receipt FKs guard relationships.
Checks verify byte digests, JSONB/byte equality, labels and identifiers' fundamental constraints.
Write-once triggers reject UPDATE, DELETE and TRUNCATE even through direct SQL. Deferred aggregate
checks reject missing, additional or inconsistent items at transaction commit. Receipt input must
match the referenced version. There is no partly published state visible outside the transaction.

Database owners/superusers can bypass triggers or drop tables; deployment must separate migration
ownership from the runtime role and deny runtime DDL/TRIGGER privileges. This is not a defense
against a malicious DB owner. Deferred checks prioritize integrity for small MVP plans; large-plan
performance has not been benchmarked. Migration downgrade deliberately drops publication history;
back up first and prefer forward fixes once real history exists.

## API and scope

POST /api/v1/plans/publish and authenticated GET /api/v1/plans/{UUID} expose publication and frozen
JSON export. Historical reads check the project's token grant after locating the version; they
do not touch Git. Publication errors include stable code/message/details/request ID; malformed
request fields use FastAPI's 422 diagnostics. Optional Markdown export and CLI publish/report
remain the M3 backlog item REL-04. No runs, browser execution, evidence or ingestion are added.

## References

- [Git ls-tree](https://git-scm.com/docs/git-ls-tree.html)
- [PostgreSQL 17 row locks](https://www.postgresql.org/docs/17/explicit-locking.html)
- [PostgreSQL 17 constraint triggers](https://www.postgresql.org/docs/17/sql-createtrigger.html)
