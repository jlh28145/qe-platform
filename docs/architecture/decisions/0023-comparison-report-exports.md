# ADR-0023: Deterministic comparison attachments and CLI

Status: accepted for the P1 comparison-export increment, 2026-11-27.

Add JSON and Markdown attachment rendering over the existing comparison contract. Preserve its
algorithm and outer digest rather than adding a rendering timestamp or new historical data.
Verify the outer digest and both nested run-report digests before export. JSON is the complete
public comparison payload; Markdown is a bounded review representation with escaped metadata,
safe JSON fences, provenance and clear limits on interpreting changed definitions/coverage.

The browser binds downloads to the displayed pair's actual revisions, not subsequent unsaved form
edits. The API independently authorizes both inputs each time. The CLI uses environment-supplied
credentials, HTTPS/loopback origins, redirect refusal, a 20 MB response limit, request identity/
revision verification and exclusive private output files. No persistence, database migration,
new write permission, public download link or historical gate reevaluation is introduced.
