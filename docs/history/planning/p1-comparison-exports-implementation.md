# P1 deterministic comparison export increment

Date: 2026-11-27. Follows discovery filter commit `40bca18`.

Added authenticated JSON/Markdown attachment endpoints, displayed-revision-bound browser download
controls and the `qe compare-runs` CLI. Exports verify both nested report digests and the outer
comparison digest. Markdown renders escaped metadata and dynamically fenced JSON context data;
JSON preserves the full public payload. No rendering timestamp, migration, history mutation,
new permission or automatic release decision is added.

The CLI accepts protected environment credentials, HTTPS/loopback API origins, a 20 MB response
limit, redirect refusal and requested run/revision binding. File output uses exclusive mode-0600
creation and retains existing files. UI downloads capture the displayed pair's actual IDs/revisions
rather than reading later unsaved form edits. The existing authorization boundary is reapplied for
each download. ADR-0023 and the comparison guide document interpretation/privacy limits.
The Docker verifier now checks that its Markdown comparison carries the expected pinned digest.

Verification:

- Full suite: **333 passed**, one existing upstream TestClient deprecation warning, 115.89 seconds.
  Actual PostgreSQL, Keycloak and the ten-scenario Chromium harness were enabled.
- Targeted export checks passed for HTTP attachment headers/access/invalid format/revision,
  outer/nested content checks, safe Markdown metadata/fences, requested identity binding, redirect
  refusal, private exclusive file output and overwrite retention.
- The real viewer browser downloaded JSON and Markdown from a displayed historical pair after
  editing its form revision, confirming both files retained the original displayed watermarks
  and digest. The mobile overflow checks and existing execution/creation/filter workflows passed.
- Ruff lint/format, strict mypy, TypeScript, Prettier and source/wheel builds passed. The actual
  Docker stack rebuilt healthy and its PKCE/API verifier confirmed the pinned comparison Markdown
  digest. The packaged image exposes the compare-runs command.
- No migration or original development database write occurred. New runtime verification writes
  went only to disposable schemas and separate synthetic Docker-demo runs. The demo remains on
  port 58101, with authenticated comparison download controls available in the project workspace.

Hosted CI is checked after pushing this increment.
