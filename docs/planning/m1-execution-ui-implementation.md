# M1 manual execution screen increment

Date: 2026-11-26. Extends the local attempt backend; no evidence or ingestion is introduced.

## Scope

- Same-origin responsive execution workspace at /ui/ and /runs/{run_id}/execute.
- Full-page OIDC code/PKCE sign-in with oidc-client-ts, generated nonce and explicit role switch.
  Users never enter OAuth client IDs or secrets; existing Keycloak users/data are retained.
- Frozen build/target configuration, immutable instructions/expected results, target confirmation,
  labeled outcome/observation form, server receipt, preserved paginated attempt history.
- Pending delivery ID/body recovery across lost responses, reload and reauthentication. Stale
  revision conflicts require refresh/review and preserve visible input. Closure follows API roles.
- Self-hosted assets, CSP, safe text-only rendering, no cookie-authenticated API mutations.
- Locked Node build, package assets, Docker multi-stage build, CI browser checks and setup docs.

## Decisions and limits

ADR-0013 records the provisional React deviation (native TypeScript DOM for a bounded screen),
tab-scoped token/draft storage, callback handling, local-only configuration helper and security
limits. The UI opens a known run ID; plan publication and run creation remain API operations.
There is no case-by-target coverage matrix, automation launch, correction/reopen policy, evidence
synchronization or production deployment. Provider sign-out ends the current session; role switching opens a fresh login form.
Previously issued access tokens remain valid until expiry.

## Test boundary

Real Chromium runs against a task-owned API and isolated PostgreSQL schema, using local Keycloak
for actual authorization-code/PKCE authentication as executor and author. The test simulates a
response lost after commit, reloads and retries the same delivery, retests, introduces a concurrent
write, refreshes a stale draft, records another case and closes the run. It checks malicious-looking
notes render as text and a narrow viewport does not overflow. No tests modify the developer's Run A.

Verification results are appended after checks complete. Backend and frontend changes are recorded in the feature branch's implementation commit.

## Final verification

- Full suite with PostgreSQL, real Keycloak and two Chromium workflows: **221 passed**, one
  existing upstream Starlette/httpx TestClient deprecation warning (59.92 seconds).
- TypeScript strict checking, Prettier, Ruff, Python formatting and mypy (59 source files) passed.
- Runtime npm audit: zero reported vulnerabilities at verification time.
- Source distribution and wheel builds passed; both contain all three generated web assets.
- Final multi-stage Docker build passed; container health, readiness, UI HTML, JavaScript and CSS
  returned 200, and UI responses included the restrictive CSP.
- Desktop and 390px mobile screenshots were visually inspected; browser overflow/XSS checks passed.
- Existing local API restarted on port 8001 with the previous configuration, and local exact UI
  callback/logout addresses registered. The user's Run A remains created at revision 0 with no
  attempts, verified through authenticated read-only access. Task-owned smoke API/database stopped.

No manual Swagger or Keycloak console testing is required to validate this increment. The API
remains running for the developer to use the execution workspace. Setup and restart commands are
in docs/development/execution-ui.md. Evidence references/synchronization and automated ingestion
remain the next functional increments, with run-creation UX a separate follow-on improvement.
