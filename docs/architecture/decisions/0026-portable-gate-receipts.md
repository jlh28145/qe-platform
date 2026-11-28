# ADR-0026: Export original immutable gate decisions

Status: accepted for the P1 release-review increment, 2026-11-28.

Offer authenticated JSON/Markdown attachments and a gate-report CLI over original saved receipts.
Never invoke current rule evaluation, report reconstruction or coverage computation while exporting.
Use a qe-gate-export-v1 envelope containing the unchanged v1/v2 receipt and its canonical checksum,
matching the existing immutable database receipt digest. Validate policy/input/report digests,
v2 coverage/combined input digests and run/revision binding without changing decision semantics.

Markdown condenses attribution, reasons/affected pairs, stored totals, policy and provenance using
escaped text/dynamically sized JSON fences. JSON retains full input snapshots. Browser controls
bind to each displayed run/evaluation ID. All project readers retain existing access checks on
each request. The CLI uses protected environment credentials, safe origins, redirect refusal,
20 MB bounds, exact identity verification and exclusive private output files. Content checks are
not independent signatures, policy reapproval or authorization to deploy.

Keep v1/v2 historical shapes, policy content and storage untouched. No migration, new write role,
public sharing link, evidence fetch or retention action is introduced. Invalid stored receipts
fail closed with a safe diagnostic rather than rendering unverified decisions.
