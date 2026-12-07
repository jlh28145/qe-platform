# P1 portable original gate receipts

Date: 2026-11-28. Follows coverage-policy commit `583007c`.

Added project-authorized JSON/Markdown gate attachments, per-history-entry browser downloads and
`qe gate-report`. The export envelope preserves the original v1/v2 evaluation and a checksum that
matches its immutable stored canonical receipt. Validate policy/input/report/coverage digests and
run/revision binding, without calling rule evaluation or reconstructing current execution.

Markdown provides a condensed decision review with attribution, reasons, affected pairs, stored
totals, policy and provenance. JSON keeps the complete snapshots. Metadata is escaped and policy
JSON uses dynamically sized fences. The CLI uses protected environment credentials, safe origins,
redirect refusal, 20 MB bounds, exact run/evaluation binding and exclusive private output files.
No migration, new write permission, historical update, public artifact URL or evidence retrieval
is introduced. ADR-0026 and the gate guide document content-check/privacy/approval limits.
Browser download plumbing is shared with comparison exports and captures each displayed run ID.
The Docker verifier checks original failed v1 and coverage-aware v2 exports through real auth.

Verification:

- Full suite: **347 passed**, one existing upstream TestClient deprecation warning, 134.03 seconds.
  Actual PostgreSQL, Keycloak and the twelve-scenario Chromium harness were enabled.
- Six targeted export tests cover original v1/v2 failures after later retests/Git outage, explicit
  no-reevaluation guards, exact stored receipt checksum matching, nested input tamper rejection,
  safe Markdown/fence rendering, malformed policy identity, requested evaluation binding, redirects,
  private exclusive files/overwrite refusal and HTTP attachment/access/format behavior.
- The actual browser downloaded the earlier v1 failure after a later passing evaluation and checked
  its original revision/outcome/digest in JSON and Markdown. It also downloaded v2 coverage inputs.
  Existing comparison downloads, mobile overflow and execution/filter workflows passed.
- Ruff lint/format, strict mypy, TypeScript, Prettier and source/wheel builds passed. The rebuilt
  Docker demo stayed healthy; its real PKCE/API verifier exported original v1 and v2 receipts
  unchanged, and the packaged image exposes gate-report.
- No migration or original development database write occurred. Tests used disposable schemas;
  demo verification seeded only separate synthetic runs. The updated demo remains on port 58101.

Hosted CI is checked after pushing this increment.
