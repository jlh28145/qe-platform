# M1 evidence-reference increment

Date: 2026-11-26. Implements RUN-08 / FR-18 and FR-18a metadata association.

## Implemented

Typed existing artifact IDs/HTTPS references attach atomically to a manual attempt, optionally
at a frozen 1-based step. History preserves every association across retests. Source-native clock
domain, units, origin and exact text values remain distinct from server receipt/capture times.
No clock alignment or UTC conversion is claimed. Source-reported checksums and externally managed
retention are explicitly unverified. The platform never fetches external references.

The execution form offers labeled controls for multiple references, optional step/checksum/native
clock details and safe text history rendering. Pending deliveries keep evidence through network
failure, reload and reauthentication; an evidence-free retest does not inherit previous artifacts.

Migration 0005 adds immutable ordered evidence rows with canonical bytes/digests, attempt foreign
keys and deferred reference-set/frozen-step validation. v1 attempts retain old fingerprints;
nonempty reference requests use qe-execution-input-v2. Legacy receipts gain an empty reference
array without rewriting original digests. Downgrade refuses to erase existing v2 evidence history.

## Scope boundaries

Uploads, file storage, external synchronization, clock alignment, redaction/tombstone lifecycle,
automation ingestion and release gates remain subsequent work. No new browser evidence lookup
or arbitrary URL proxy is introduced. Locators disallow query tokens and credentials; reviewers
use external artifact access controls. The platform does not claim to validate availability or
content integrity from a reported checksum.

## Verification

Final verification and local activation results are appended after checks complete. All tests use
original fictional metadata and disposable databases/schemas. The developer's Run A is not used
for test writes. Architecture/rollback details are in ADR-0014; browser/API usage is in evidence.md.

Final checks: **236 tests passed** with real PostgreSQL, Keycloak and Chromium, one existing
TestClient deprecation warning. Ruff/format, mypy (63 source files), strict TypeScript and
Prettier checks passed. Package and multi-stage Docker builds passed. Container readiness,
UI assets and OpenAPI evidence schemas returned 200. Browser tests exercised two source clocks,
exact native precision, lost-response retry, reload and reauthentication, plus preserved retests.
Migration tests verified v1 retry fingerprints across 0004-to-0005 upgrade and rollback refusal
when evidence exists. Malformed links/steps/claimed verification and partial/late reference
inserts are rejected; immutable update/delete/truncate checks pass.

Local activation: private backup created and archive catalog checked at
.local/backups/before-evidence-0005-20261126T180704Z.dump (ignored, mode 600). Migration 0005
applied and local API restarted. An authenticated read confirmed Run A remains created at
revision 0, no attempts. Readiness is 200 and the evidence contract is active. Task-owned smoke
services were stopped; the application API and existing database/provider remain running.

Display refinement: native clock metadata is rendered as labeled nonempty fields instead of
raw JSON, preserving source text and the explicit alignment-unknown label. Rebuilt assets are
served directly by the existing API process. Implementation is recorded in the feature branch history.
The targeted Chromium harness passed again after the display refinement (both browser scenarios,
9.26 seconds), with the same upstream warning. The task-owned database was stopped afterward.
