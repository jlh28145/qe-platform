# ADR-0016: Explicit JUnit mapping and read-only preview

Status: accepted for the first bounded M2 increment, 2026-11-26.

## Boundary

Add a pure JUnit parser/mapper and qe inspect-junit CLI. This increment previews local reports;
it does not authenticate a CI caller, ingest attempts, create import receipts or mutate a database.
The CLI validates a selected local working-tree plan, then passes only its cases to the mapper.
Its output explicitly says preview_only. A future ingest adapter must resolve the selected run's
immutable published case mapping and authorization, not trust this working-tree preview as authority.

## Stable identities

Use the testcase-level JUnit property qe.test_id, exactly matching the Git-authored case's
existing automation.test_id together with an explicitly supplied framework. Map only selected
cases marked automated. Never infer case IDs from testcase name/classname, pytest paths, filename,
suite metadata or report order. Renames therefore do not silently remap a test.

Retain every entry, in source order, with a 1-based source index, normalized outcome and either
one resolved case ID or an explicit issue: missing_stable_id, invalid_stable_id, duplicate_test_id,
unmapped or ambiguous_mapping. Duplicate IDs within a report leave all their entries unresolved;
multiple selected cases claiming the same framework/test ID are ambiguous. Identical duplicates
are still unresolved. Parametrization/aggregation needs a separate explicit policy rather than
last-write-wins behavior. Unselected cases and other frameworks cannot match.

The report digest covers original XML bytes. A separate qe-automation-map-v1 digest covers the
framework and sorted selected-case IDs/types/automation metadata. These identify preview inputs;
they are not import idempotency receipts or proof of producer identity. Source report totals are
not trusted. Empty valid reports have zero entries, not an implicit successful execution.

## Parsing and diagnostics

Use defusedxml.ElementTree with DTDs, entities and external resources explicitly forbidden. Refuse
XInclude. Bound the byte input to 1 MB before parsing, then enforce 5,000 entries, 50,000 nodes and
depth 32. Accept testsuite/testsuites roots, nested
suites and optional XML namespaces, but reject testcase nodes hidden in unsupported structures.
No URLs/files are resolved from XML and no decompression is attempted.

Failure and error normalize to failed; skipped remains skipped; no result node means passed.
An entry claiming skipped and failed/error is rejected. If multiple failures/errors exist, an
error takes diagnostic precedence; output retains a bounded primary message only. Name/classname
are bounded to 500 characters and failure-message attributes to 2,000 with an explicit truncation
flag. Raw system-out/system-err and stack trace bodies are not copied into preview output.
Duration is an optional finite nonnegative decimal string, preserving authored precision and
never converted into a common clock domain. Error messages expose generic codes, not XML snippets,
external paths or parser diagnostics. CLI output may still contain producer-supplied names/messages;
handle it as report data rather than assuming it is free of sensitive content.

## Next integration

M2 still requires selected-run ingestion, authenticated/scoped CI identities, source and target
provenance, atomic append-only attempts/import receipts, original artifact association, conflict-
aware delivery keys and retry semantics. The preview is the testable parser/mapping boundary for
that work. No migration or manual execution behavior changes are needed for this increment.

Reference: [defusedxml's documented parser controls](https://pypi.org/project/defusedxml/).
