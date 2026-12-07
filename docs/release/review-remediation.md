# Independent-review remediation

Updated: 2026-12-07. Review baseline: `acb6cb7`, [PR #1](https://github.com/jlh28145/qe-platform/pull/1).
Scope: H1, M1, M2, M4, M5, M7, L1 and L3; read-only assessment of L2. No product roadmap features,
major frontend rewrite, merge, tag, release or deployment. Current acceptance requires independent re-review.

## Finding-to-fix traceability

| Finding | Changed behavior / files | Regression evidence |
|---|---|---|
| H1 unsafe gate default | `gates/contracts.py` and browser select default to policy 2. `gates/service.py` rejects new v1 multi-target evaluations after checking original retries | `test_review_coverage`: hidden failed/missing target; legacy v1 bytes, implicit-default retry and explicit-policy conflict; old multi-target receipt read/replay |
| M1 target-blind completion | `execution/attempt_service.py` counts missing case/target pairs. Migration `0009_pair_completion.py` independently enforces pair coverage for newly inserted completions | Incomplete normal/direct-SQL closures refused; blocked/skipped accepted; old closure bytes survive upgrade; retry remains identical |
| M4 CI read authorization | `identity/policy.py` adds human `read`; plan/run/browser/report/coverage/attempt/gate reads enforce it. `ingestion/service.py` grants only owner-bound CI receipts and filters lists before pagination | `test_review_security`, real CI Keycloak test and browser CI import: ingest succeeds; unrestricted reads fail; other subject/issuer/client receipts denied |
| M5 credential keys | `contexts/canonical.py` checks normalized credential-like substrings recursively, including passwords/tokens/private keys/access keys/GitHub PAT; applies to capture values and pinned profiles | Nested dict/list patterns and both environment/target input boundaries; explicit neutral-key limitation |
| L3 destructive rollback | Downgrades 0002–0004 refuse populated publication, run/context and execution stores. 0009 refuses removal of pair-completion enforcement once closures exist | Populated downgrade refusal with unchanged bytes; empty round trip; old closure and v1 receipt upgrade compatibility |
| M2 per-request engines | `api.py` owns a bounded pool per app lifespan; four router dependencies and readiness reuse it; shutdown disposes it | `test_review_lifecycle`: repeated readiness uses one engine, no request disposal; two app pools isolated; exceptional shutdown clears/disposes state |
| L1 stale README | Remove branch-specific checkout and permanent “review pending” copy; standard clone path remains correct after merge | Documentation checks and README inspection |
| M7 process-heavy docs | Preserve original handoffs, milestone plans and dated reports under `docs/history/`; concise rationale and current workflow index lead navigation | Local references/anchors verified; history retained, no invented personal motivations |
| L2 repository settings | Private reporting disabled; `main` unprotected (read-only API assessment) | [Exact owner actions](portfolio-readiness.md#github-configuration-required-l2); settings unchanged |

Related L4 is addressed because schema 0009 makes a hard-coded readiness revision incorrect:
`database_ready` derives the expected heads from the supplied Alembic directory. It fails closed
when the database or migration configuration is unavailable. No production package-only topology is
introduced; supplied server commands run from the checkout/image with migration scripts.

## Historical compatibility

Existing case summary/report projections retain their versioned across-target meaning. Strict
coverage is enforced for new decisions and ordinary closure rather than reinterpreting old reports.
Policy-1 registry bytes, stored receipts, exports and original retries remain unchanged—even a
historical multi-target pass retains its original, weaker meaning. A new explicit v1 multi-target
request is refused. If a retry omitted the policy under the original default, its saved version is
used before comparing fingerprints; explicitly changing version with that key conflicts.

All selected cases currently apply to every frozen target; software-only runs have one null-target
scope. Blocked and skipped are recorded outcomes for closure, but require gate review. There is no
new applicability/waiver system. Migration 0009 does not relabel existing completed runs; those old
closures are not strict-coverage evidence. Existing database-owner trust limitations remain.

Credential filtering is a best-effort key heuristic with possible false positives. Values under
neutral keys are not scanned. Old immutable snapshots are neither scrubbed nor rehashed. Rotate any
real exposed credential and design explicit retention/remediation rather than silently mutating history.

## Verification evidence

Before implementation, the new regression suite reproduced **12 failures** covering gate defaults,
closure, CI reads, nested credential keys and destructive downgrade. A separate pool regression
reproduced **one additional failure**: two readiness requests created/disposed two engines. These
were actual pre-fix runs against PostgreSQL, not claims inferred from the review text.

Fresh final verification results are recorded after the full suite and CI complete. The earlier
[MVP report](../history/releases/mvp-completion-report.md) and [showcase report](../history/releases/portfolio-showcase-verification.md)
are preserved dated evidence; their passing counts are not substituted for current runs.

Run the commands in [verification](verification.md), with a new empty `TEST_DATABASE_URL`, real
local Keycloak and `QE_TEST_KEYCLOAK=1 QE_TEST_BROWSER=1`. Standalone router tests explicitly inject
a fixture-owned engine; application tests enter the lifespan. Builds run from repository root.

## Remaining risks / intentionally deferred findings

- **M3:** Git catalog I/O still occurs while project locks are held. It remains outside this targeted scope; lock contention is documented, with existing timeouts/concurrency tests. A
  future change should move immutable-commit validation outside the write transaction and recheck
  persistence invariants, without weakening offline/idempotent replay.
- **M6:** Existing keyboard-only and narrow-screen tests remain; no axe scan or independent usability/
  accessibility certification is claimed. No broad UI rewrite was made.
- **L5:** Actions/image tags, duplicate push/PR workflows, Python vulnerability auditing and automated
  dependency updates remain supply-chain follow-up. Existing npm install audits are not a complete
  dependency/security assessment.
- **L6:** UUID existence distinctions remain; no claim of constant-response resource hiding.
- Pools are bounded per application worker (5 retained + 5 overflow, 5-second checkout timeout,
  pre-ping). Total connections still scale with workers; no load/capacity or exhaustion SLA is claimed.
- Database runtime/migration role separation, provider recovery, TLS and other production operations
  remain open. Early downgrade guards prevent future command-driven loss; already erased data cannot
  be recovered by this patch.

No additional product-scope decision is needed for these fixes. Private reporting and branch
protection require owner configuration. Stop for independent re-review before any merge/release.
