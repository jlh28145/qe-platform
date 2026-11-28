# P1 explicit coverage-aware gate policy

Date: 2026-11-28. Follows target coverage commit `c9150fa`.

Adds explicitly selected default-release version 2 using every case/frozen-target pair and one
null-target scope for software-only runs. Any unit-specific failure fails; missing/blocked/skipped
pairs require review. Critical failures retain precedence; cancelled/unresolved/empty rules remain.
Version 1 policy content, API/browser defaults and legacy receipt shape stay unchanged.

The v2 receipt protocol stores report+coverage snapshots at one locked execution watermark, their
separate digests, combined input digest and exact affected pairs. Migration 0008 extends identity/
canonical input checks without rewriting history, and refuses downgrade when v2 history exists.
Existing immutable update/delete/truncate guards, parent locks and actor-bound idempotency apply.
The selector locks pending retries to their original version. No applicability waivers, evidence
integrity checks or closure behavior changes are introduced. ADR-0025 records the decision.

Verification and activation:

- Full suite: **341 passed**, one existing upstream TestClient deprecation warning, 126.76 seconds.
  Real PostgreSQL, Keycloak and the twelve-scenario Chromium harness were enabled.
- Coverage-policy integration checks prove a hidden target failure fails v2 despite a v1 pass,
  missing/blocked pairs require review, all four pairs passing yields pass, and exact retries retain
  the old failure after later execution. Critical failure precedence, cancellation and unresolved
  import review rules are covered. Software-only no-target reasons are explicit.
- Migration checks retain legacy canonical bytes across 0008/0007 round trips and refuse downgrade
  once v2 history exists. HTTP response discrimination preserves the old shape and exposes the
  complete v2 snapshot/reason protocol. Existing gate immutability/concurrency/auth tests pass.
- Actual browser admin explicitly selected v2 and inspected stored target-specific failure/missing
  reasons. Pending policy selection is locked. 390px overflow checks passed; the screenshot was
  visually reviewed.
- Ruff lint/format, strict mypy, TypeScript, Prettier, source/wheel and Docker builds passed.
- Created/validated private development and Docker-demo backups before migration. Applied 0008 to
  both; all pre-existing gate canonical hashes remained identical, and original Run A event/
  attempt/evaluation counts were unchanged. No server was running on development port 8001.
- The rebuilt demo remains healthy on 58101 and its real PKCE/API verifier successfully persisted
  a coverage-aware pass while retaining the original v1 fail/pass receipts. New evaluations were
  written only to disposable test schemas and separate synthetic Docker-demo runs.

Hosted CI is checked after pushing this increment. Applicability/waiver workflows, evidence
integrity evaluation and automatic deployment/approval remain outside this policy.
