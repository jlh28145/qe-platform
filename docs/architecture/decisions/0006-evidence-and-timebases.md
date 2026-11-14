# ADR-0006: Evidence references now; safe uploads and temporal alignment later

- **Status:** Accepted for architecture baseline
- **Date:** 2026-11-14

## Context

Embedded tests may generate logs, photos, video, or telemetry. Camera presentation time, device ticks and wall clocks cannot be assumed synchronized.

## Decision

P0 captures typed per-attempt `EvidenceReference` records and optional immutable `EvidenceTimebase` metadata (source time domain, units, origin, source/capture provenance, known clock sync quality). Evidence references point only to supported safe external artifact identifiers/allowlisted links; the server does not fetch arbitrary supplied URLs.

P1 adds authorized upload/download with size and type allowlists, generated storage names, checksum, retention, and file storage outside a public web root. P1 also adds manual common-event anchors, append-only `AlignmentRevision` and approximate log-to-video seeking with unknown uncertainty clearly labeled. Drift correction and capture-time clock protocols are deferred.

## Alternatives

- **Store binary files directly in PostgreSQL:** overburdens database/backup needs for video.
- **Always assume UTC:** inaccurate for disconnected embedded devices.
- **Implement full video processing in M1:** consumes the schedule before core test management works.

## Consequences

- Evidence integrity is *unknown* unless a controlled version/checksum is verified.
- Alignment never mutates raw timestamps and cannot infer capture time from video media PTS alone.
- Later uploads follow OWASP's defense-in-depth file-upload guidance: https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
