# M1 project workspace increment

Date: 2026-11-26. Adds guided creation and run discovery over the existing immutable services.

The web home now lists project runs, offers published plan choices and renders pinned environment
and target profile forms for author/admin creation. Registered target selection replaces manual
UUID copying. Role-limited actions and explicit configuration review are retained. Creation
requests preserve their submission UUID/input across ambiguous responses, reload and sign-in;
known validation/conflict failures release editing. Direct run links and existing execution,
evidence, history and closure workflows remain supported.

Backend read endpoints use project authorization and bounded UUID keyset pagination. Status and
revision come from a single database statement per summary page. Profile choices read only the
allowlisted source at the published commit; later Git changes cannot change that selection.
No migration is needed beyond 0005. No run-history data is rewritten and no new release-gate,
assignment, evidence storage/sync or automated ingestion behavior is introduced.

ADR-0015 documents limited schema form support and explicit fail-closed behavior for complex
schemas. Initial plan publication and target registry setup remain API operations. Node/OIDC and
browser security boundaries remain unchanged. All new scenarios use original synthetic fixtures.

Final verification/activation results are recorded below. Implementation is committed on the
feature branch; main-branch integration remains separate.

## Final verification and activation

- Full suite: **238 passed**, one existing upstream TestClient deprecation warning, 66 seconds.
  Includes three real Chromium/Keycloak workflows, disposable PostgreSQL and migration checks.
- Browser creation test selects pinned profiles, submits actual build/firmware values, verifies
  numeric/boolean types, refuses an unsafe integer, simulates a response lost after commit,
  reloads and retries the exact submission with no duplicate run.
- Backend tests cover UUID pagination, coherent current status/revision, project denial, profile
  creation permissions, historical list availability offline, exact pinned profiles after Git
  changes, and original creation receipt replay without Git access. Real HTTP tests verify
  protected routes, permission denial and pagination bounds.
- Ruff/format, mypy (65 source files), strict TypeScript and Prettier passed. Source/wheel builds
  and final Docker build passed; image readiness, UI assets and browse/profile OpenAPI paths
  were verified. The workspace layout was visually inspected.
- Local API restarted on 8001 with existing configuration. Read-only authenticated checks of
  local run/plan lists and pinned profiles returned 200. Run A remains revision 0 with no attempts;
  no run was created in the developer's database. No migration/reset was needed.
- Task-owned test API/database containers stopped. Main application and identity services remain
  running. Implementation is recorded in the feature branch history.

Next: finish the documented two-run M1 acceptance review, then implement the M2 JUnit ingestion
adapter with explicit case mapping and immutable/idempotent import receipts. Complex schema UI,
plan publication UI and initial registry UI remain follow-on usability work.
