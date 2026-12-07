# M3 publication CLI increment

Date: 2026-11-27. Gate evaluation work was committed as `3de8d36` before this increment.

Completes the publication part of REL-04 with `qe publish-plan`. It sends an authenticated
publication request to the existing API, requires a full pinned commit and explicit submission
UUID, and prints a machine-readable JSON receipt identifying new/existing publication. It never
opens the source repository or database locally, selects arbitrary server paths, generates a
new key on retry, or bypasses author/admin authorization.

The client shares the existing report client's safe-origin/token validation and redirect refusal.
Publication receipt validation binds requested project, plan and commit; reconstructs selected
case snapshots/revision digests; and checks source-input/content digests and selected count.
Uncertain delivery messages retain the exact retry identity and acknowledge possible success.
Tokens are read from QE_ACCESS_TOKEN, never command arguments or error bodies. Published output
contains the intentionally public project receipt rather than authentication credentials.

Documentation includes CLI setup, UUID generation, retry/conflict behavior and JSON output shape.
No schema/API changes, deployment action or writes to personal run history are introduced.
Portfolio docker-demo packaging and a recorded demonstration remain later REL-05 tasks.

Verification: 314 pytest tests passed in 105.51 seconds with PostgreSQL, real Keycloak and
all eight Chromium scenarios enabled. One existing upstream Starlette/httpx deprecation warning
remains. New cases cover exact authenticated request bodies, 201/200 receipt handling, unchanged
retry input, redirect refusal, authorization errors, tampered snapshots, unsafe origins, and
required valid submission identity. Ruff lint/format, strict mypy, source/wheel builds and Docker
build passed. The built image exposes the new CLI command. Synthetic validation and the golden
plan hash remain unchanged. All publication test writes used disposable test schemas; the user's
application database and run history were not modified by this increment.
