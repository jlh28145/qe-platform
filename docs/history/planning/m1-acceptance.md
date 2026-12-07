# M1 acceptance record

Date: 2026-11-26. Scope: RUN-01 through RUN-09 and the two-run manual vertical slice.

The real Chromium harness now includes the complete combined acceptance scenario, in addition
to separate execution, cancellation and guided-creation workflows. It uses a disposable schema,
a synthetic committed source, real local Keycloak logins and a task-owned API.

1. Publish smoke v1 with two original synthetic case definitions; register one fictional target.
2. Create two runs sharing that plan version/registry target, with acceptance-build-A/fw-A and
   acceptance-build-B/fw-B context snapshots.
3. Sign in as executor in the actual browser. Record failed/passed on Run A and passed/blocked
   on Run B. Both have two independently attributable immutable attempts and revision 2.
4. Edit and commit the synthetic case YAML title and expected result after recording outcomes.
5. Read both runs and assert unchanged plan digest, full case definitions, environment snapshot,
   selected target snapshot and original source context. Confirm distinct firmware/build and
   independent current outcomes.
6. Switch to a read-only viewer and open both execution pages. Original instructions and expected
   results remain visible, each run retains its two historical attempts, and result entry is hidden.

The combined browser check passed. Other M1 checks cover failed/blocked reasons, wrong-run
case/target denial, confirmed targets, empty software context, preserved retests, same-delivery
retry after lost response/reload/authentication, stale writes, closure permissions, native clock
evidence references, pinned profiles after Git edits and historical reads with Git offline.

M1's manual workflow acceptance is complete within the documented scope. This does not imply
production readiness: complex profile forms, initial authoring/registry UI, database runtime-role
separation, deployment/session review, automated ingestion, release gates and evidence uploads/
alignment remain distinct follow-on work. No acceptance test modifies the developer's existing
Run A. All reported checks use original synthetic data, not employer material.

Final combined verification after adding JUnit preview: 267 tests passed, including four real
Chromium scenarios. The acceptance harness alone also passed against real Keycloak/PostgreSQL
in 13.05 seconds. No developer application data was changed by these checks.
