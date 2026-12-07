# ADR-0017: Atomic authenticated JUnit imports

Status: accepted for M2, 2026-11-26.

## Ingress and authority

POST /api/v1/runs/{run_id}/imports/junit accepts original XML bytes (application/xml or text/xml),
a required UUID Idempotency-Key, framework, artifact_id, expected_revision and optional frozen
run_target_id. Authenticate and check project ingest permission before consuming/parsing XML;
repeat authorization inside the locked write transaction. CI requires a verified allowlisted
client, project ci_ingest membership and attempts:ingest scope. Human authors/admins may import;
executors/viewers cannot. Source, caller subject/issuer, client and human/CI kind are server-derived.
Unknown/repeated query options are rejected. Stream no more than 1 MB and apply the preview
adapter's XML, nesting, node and entry limits. No multipart dependency, URL fetch or decompression.

Mapping comes exclusively from the selected run's immutable PlanItem case definitions. Working-
tree preview output and caller-supplied mapping are not trusted inputs. Git is not read, so later
source edits or outages do not change historical execution meaning. The framework remains an
explicit producer declaration. All mapped entries use one selected run-target; device runs
require it even when the report has no matches. Software-only runs can omit it. Multi-target
reports must be partitioned into explicit submissions; no automatic device inference occurs.

## Shared attempts, ordering and receipts

Manual and automated adapters share the transactional attempt persistence primitive and existing
case/target/reason/evidence constraints. A mapped report entry appends a junit-source attempt;
manual callers cannot claim that source or an import ID. Its qe-execution-input-v3 canonical
request includes import ID, source index and original report digest. Native duration strings stay
on the receipt and never order outcomes. Failed/error messages are bounded and a missing failure
message gets a generic JUnit failure observation; skipped never becomes passed/blocked.

After mapped attempts, append one imported ledger event and immutable receipt. If N entries map,
the run revision advances N+1. Unresolved/duplicate/ambiguous entries are retained with their issue
codes and no fabricated attempt; a valid empty/unmapped-only report still creates one auditable
receipt event. Such an import puts the run in_progress without pretending cases executed. No
completion/gate decision is implied. The run lock, expected revision and event sequence guard
serialize imports with manual writes and closure. At most 500 matched attempts are accepted per
transaction; a larger batch rejects atomically. Any failure rolls back every row from that import.

The receipt records the framework, external artifact ID, original byte digest, frozen mapping
digest, verified actor/client/kind, target, capture time, all normalized entries and saved attempt
IDs/revisions. Raw XML (bounded to 1 MB) is retained privately with its digest in PostgreSQL so the
original input is not lost; it is never returned by the receipt API, embedded or logged. It may
contain sensitive producer output, so protect the database/backups and submit appropriate reports.
Artifact identity is a caller-reported reference; external availability/retention is not verified.
No general evidence upload/download or redaction service is introduced.

## Idempotency and database integrity

qe-junit-delivery-v1 hashes original-byte report digest, selected run, validated options (including
initial expected revision) and verified subject/issuer/client/kind. Same run/source/key and same
input return the original receipt with 200 before parsing, mapping or closed/stale checks. Changed
bytes (including whitespace), metadata or caller conflict with 409. Deliberately new submissions
with new keys/current revisions append new attempts even if content repeats. Current authorization
is always required for a retry. The source namespace separates import delivery keys from derived
per-entry attempt keys. Existing manual fingerprints/receipts remain unchanged.

Migration 0006 expands source/event/algorithm constraints and adds import_receipts. Canonical
bytes, SHA checks, composite event identity, deferred aggregate validation and immutable update/
delete/truncate guards enforce receipt/attempt ownership, counts, revisions, source and actor.
Automated attempts cannot commit without their matching import event/receipt; receipt tampering
or partial writes fail at commit. Evidence guards recognize evidence-free automated events while
retaining existing manual/evidence behavior. Downgrade refuses when import history exists; it
never erases or rewrites that history to fit the older schema. DDL owners can bypass protections;
separate runtime/migration privileges before deployment.

## Reads and UI

Authorized readers can get a full receipt by run/import ID. Import history uses bounded revision
pagination and SQL-projected summaries, excluding raw report bytes and large entry arrays. The
workspace shows matched/unresolved counts, explicit producer identity and safely rendered entry
issues, loading full receipts on demand and entries in groups of 25. Attempt history links back
to the import ID. This is result provenance, not a release gate or artifact-integrity claim.

Operational follow-on work includes report retention/redaction policy, quotas/rate controls,
large-batch benchmarks and deployment hardening. Evidence synchronization and release gates remain
separate milestones. All fixtures and verification reports are original synthetic content.
