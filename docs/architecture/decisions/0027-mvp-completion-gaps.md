# ADR-0027: Close MVP selection and diagnostic gaps before handover

Status: accepted for MVP completion, 2026-11-28.

The completion audit found FR-04/RUN-01 required both ID and tag selection, while initial plans
supported explicit IDs only. Add include_labels over the existing exact case labels, with ANY-label
union plus explicit IDs, duplicate/unknown/empty validation and commit-pinned resolution. Store
resolved IDs and selectors in immutable snapshots. Omit the new optional field when empty to keep
all existing qe-snapshot-v1 bytes/hashes unchanged. Existing archived plans are never recomputed.

Close the nonfunctional visibility gap with application JSON request diagnostics and generated
request IDs. Log only fixed event/method labels, matched route templates, response status and elapsed
time. Never log raw paths, queries, headers, bodies, claims, actor IDs or exception payloads. Request
IDs are server-generated and correlate handled domain/validation errors with response headers.
Use no-access-log in supplied startup/container commands to avoid OAuth query-code leakage.

Provide an actual keyboard-only operator demonstration, consolidated requirement/deliverable
traceability, sequence diagrams, threat notes and a completion report. A synthetic scripted operator
demo is not a moderated study with an independent non-engineer. Preserve that limitation rather
than claiming field validation. Complete the M0–M3 engineering deliverables; unfinished P1 uploads,
alignment, triage, broad analytics and field studies remain explicit subsequent work.
