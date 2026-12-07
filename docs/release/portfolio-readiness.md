# Portfolio release readiness

Candidate: [PR #1](https://github.com/jlh28145/qe-platform/pull/1), targeting `main`; unmerged.
The independent review of `acb6cb7` identified release-gate, closure, CI authorization, credential-key,
rollback and connection-pool defects. The [remediation report](review-remediation.md) records fixes,
regressions and fresh verification. The [architectural rationale](../architecture/rationale.md)
describes actual documented tradeoffs. Earlier execution reports are [archived](../history/README.md).

## Assessment

Independent re-review is required before merge/release approval. Engineering acceptance is separate
from operator field usability, accessibility/security certification and production readiness.
No merge, tag, release, repository settings change or public deployment is authorized by this work.

## Review and approval gates

- [ ] Independent reviewer verifies the remediation and current [PR checks](https://github.com/jlh28145/qe-platform/pull/1/checks).
- [ ] Owner accepts remaining limitations and explicitly approves merge.
- [ ] Owner configures private vulnerability reporting and main-branch protection below.
- [ ] After merge, separately approve the `v0.1.0` tag and publication of reviewed notes.
- [ ] Treat any future hosted deployment as a separate security/operations decision.

## GitHub configuration required (L2)

Read-only API assessment on 2026-12-07: private vulnerability reporting returned `enabled: false`;
main branch protection returned 404, “Branch not protected”, and the active main-branch rules list
was empty. No settings were changed.

Owner actions:

1. In repository **Settings → Security / Code security**, enable **Private vulnerability reporting**.
   Confirm the Security tab offers “Report a vulnerability” before naming it as an available channel.
2. In **Settings → Rules → Rulesets** (or Branch protection rules), protect `main`: require pull
   requests, at least one independent approval, and passing `checks`, `container`, `identity` and
   `docker-demo` status checks. Select the actual checks from the current successful workflow.
3. Block force pushes and branch deletion; review administrator/bypass allowances deliberately.
   Recheck the API/rules after saving. Do not merge solely because CI is green.

## Known limits

Evidence is references/metadata, not hosted upload/download or verified integrity. Alignment,
waivers/triage, broad analytics and offline workflows remain deferred. Every selected case currently
applies to every frozen target; no applicability exclusions are inferred. Historical v1 gate results
and earlier closures preserve their old meaning and must not be interpreted as strict coverage proof.
Snapshot key heuristics cannot identify every secret. Production TLS, runtime database roles,
provider recovery, capacity/RPO/RTO and independent user/security/accessibility validation remain open.

Repository description/topics from the original showcase remain owner-review proposals; settings
are unchanged. [Draft release notes](v0.1.0-release-notes.md) describe the candidate without publishing it.
