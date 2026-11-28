# M3 immutable gate evaluation increment

Implemented 2026-11-27 after reporting commit `7a4e34e`.

Added server-owned versioned policy, deterministic rule reasons, immutable policy/evaluation
storage, migration 0007, authenticated evaluate/read/history APIs, and reviewer/admin controls
in the execution workspace. Old failures remain visible after passing retests. Gate evaluation
uses a separate sequence and never advances execution revisions. See ADR-0019 and the gate guide.
Fixed account switching during in-flight attempt refresh by disabling session controls until
submission/refresh finishes, rather than silently ignoring the click.

Verification: 308 pytest tests passed with PostgreSQL, actual Keycloak and the Chromium harness
enabled. The browser harness includes eight scenarios, including a failure evaluation at revision
2 retained alongside a pass at revision 3. Coverage includes role denials, HTTP contracts,
idempotency, concurrent duplicate delivery, execution/evaluation races, policy-version conflict,
immutable update/delete/truncate guards and downgrade refusal. One existing Starlette/httpx
TestClient deprecation warning remains. Ruff lint/format, strict mypy, TypeScript and Prettier
checks passed. Python sdist/wheel and Docker image build succeeded. Original synthetic definitions
validate and the snapshot golden digest remains unchanged.

Applied migration 0007 locally after creating and validating a private PostgreSQL backup. Updated
API health/readiness/UI/OpenAPI returned 200 on port 8001. Existing Run A retains zero events,
attempts and gate evaluations. All writes from verification used disposable schemas/databases.

Remaining M3 work includes publication CLI/demo packaging and broader policy/export needs.
Evidence integrity, per-target coverage, import waiver/triage, arbitrary policy authoring and
hosting/deployment remain outside this increment. Gate pass does not authorize deployment.
