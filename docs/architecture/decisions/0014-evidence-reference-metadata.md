# ADR-0014: Attempt-specific evidence references and native clocks

Status: accepted for M1 RUN-08, 2026-11-26.

## Scope and provenance

References are metadata associations with an exact immutable attempt, run, case and selected
target. Optional 1-based step indexes resolve against the published frozen instructions, not
current Git files. An attempt accepts at most 20 references, committed atomically with its
result. Kinds are log/video/photo/report/trace/other. Locators are bounded safe artifact IDs or
HTTPS URIs without credentials, query or fragment. URLs are never fetched, embedded or previewed;
the browser renders metadata as text. These restrictions intentionally reject signed/token URLs.
Use a stable artifact ID instead. Application authorization follows the owning run's project.

Optional fields include label, content type, timezone-aware source capture time and a
source-reported SHA-256. Retention is externally_managed. The service does not verify remote
availability, checksum, retention or access control. The UI states this explicitly. There is no
upload, file storage, scanner, redaction, deletion or alignment service in this increment.

## Native timebase

Domain, units, source/recorder, origin/boot session, native start/end, tick rate, timezone,
reported offset/uncertainty and discontinuities can be retained. Native quantities are bounded
strings to preserve leading zeros, authored precision and unknown/custom clock units exactly.
No conversion, arithmetic, UTC inference or validation of relative clock relationships occurs.
A capture timestamp with a known timezone is separate from source-native ticks. Sync method is
recorded as reported metadata; quality is unknown or source_reported, never platform_verified.
The browser shows domain/units, original source values and alignment unknown. Device boot ticks
and video presentation seconds are separate timebases even when associated with one attempt.

## Storage and delivery compatibility

Migration 0005 adds evidence_references, ordered per attempt. Each row stores canonical UTF-8
bytes, digest and JSONB; immutable row/truncate guards forbid edits. Deferred aggregate checks
require the complete ordered reference set to match the event's canonical request content exactly
(the digest is content consistency, not a cryptographic signature). Foreign keys bind rows to
an attempt. Database checks also validate the frozen step range. Validation of rich reference
fields is at the typed API boundary; DDL owners are outside the runtime trust boundary.

No-evidence attempts retain qe-execution-input-v1 with evidence_references omitted from the
canonical request, whether clients omit it or submit []. This preserves pre-0005 delivery
fingerprints. Nonempty references select qe-execution-input-v2, whose fingerprint covers every
validated metadata value and list order. Existing records are never rewritten. Reads add an
empty evidence_references array for legacy receipts; existing digest/actor/time remain unchanged.
A changed reference on the same delivery key conflicts. A retest has its own reference set;
references are not silently inherited. Amendments to saved associations require future policy.

Downgrade to 0004 is permitted only when no v2 evidence events exist. It refuses before mutation
if evidence history would be lost; prefer a forward fix or restore an appropriate backup. Older
0004 rollback behavior must not be used to circumvent the evidence-history guard.

## UI and verification

Native labeled controls add references without JSON authoring. Step/checksum/timebase controls
are optional under details. Pending deliveries retain their exact evidence body across reload
and reauthentication; retry uses that body, not a reconstruction from visible fields. History
keeps original associations on failed attempts even after a successful evidence-free retest.
Tests use only fictional log IDs, invalid-example-domain URIs and synthetic source clocks.
