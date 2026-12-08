# Portfolio release readiness

Updated: 2026-12-07. [PR #1](https://github.com/jlh28145/qe-platform/pull/1) merged as
`cad2567599f4d3f80c70dde6dfc35701ef8fadfb` on 2026-12-07. Its source tree matches the
remediated candidate `89fdb08`. [Post-merge CI](https://github.com/jlh28145/qe-platform/actions/runs/47821164804)
passed all four jobs: checks, container, identity and docker-demo.

The [remediation report](review-remediation.md) traces findings to fixes and regression evidence.
The [architectural rationale](../architecture/rationale.md) describes documented tradeoffs.
Earlier implementation/verification reports remain [archived](../history/README.md).

## Publication follow-up (2026-12-08)

The original checklist below records the **pre-publication state on 2026-12-07**;
its unchecked items are historical, not a claim that the tag is still pending.
The owner subsequently published [v0.1.0](https://github.com/jlh28145/qe-platform/releases/tag/v0.1.0)
on 2026-12-07 with source, wheel, sdist, manifest and checksum assets.
The release is a local engineering MVP, not a hosted/production service.

The release-notes status has been reconciled with the published release. The
recorded absence of an independent post-remediation re-review remains an evidence
limitation unless separately documented; release publication alone is not a
substitute for that review.

## Assessment and approval gates

Engineering deliverables are verified for a local portfolio MVP, not production certification.
The owner approved merging PR #1 and configured the repository controls below. Independent
re-review of the remediated head has not been recorded in the supplied evidence; the initial
Claude review concerned `acb6cb7` and cannot be treated as post-fix sign-off.

- [x] Owner approved and merged PR #1.
- [x] All four post-merge CI jobs passed; default pytest job: 367 passed / 11 opt-in skipped;
  dedicated real-provider/browser job: 11 passed, including the 13 Chromium scenarios.
- [x] Private vulnerability reporting and main-branch protection configured and API-verified.
- [ ] Record independent remediation re-review outcome and reviewed commit.
- [ ] Review/merge the separate release-finalization PR after its required CI passes.
- [ ] Separately authorize the `v0.1.0` tag and GitHub release publication.
- [ ] Treat public hosting as a separate security/operations decision.

No tag, release or public deployment is performed by this finalization pass.

## Verified repository controls (L2)

Read-only API verification on 2026-12-07 confirmed:

- Private vulnerability reporting: enabled.
- Ruleset **Protect Main** (`28932943`): active, targets `refs/heads/main` only, no bypass actors.
- Pull requests and resolved review conversations required; force pushes and deletion blocked.
- Required GitHub Actions checks: `checks`, `container`, `identity`, `docker-demo`.
- Branches must be up to date before merging.
- Required GitHub approvals: **0**, the owner's solo-maintainer configuration. Independent Claude
  review is a separately recorded release gate, not a GitHub approving review.

Settings were changed by the owner, not by the development agent. Recheck these controls before
release; this dated verification is not a guarantee they remain configured indefinitely.

## Release materials

[Release notes](v0.1.0-release-notes.md) describe the first engineering MVP and its limitations.
Use the [asset preparation procedure](release-assets.md) for a commit-bound source archive,
wheel/sdist and checksums. The November delivery ZIP at commit `45e3e30` predates remediation and
must not be uploaded as the new release. Prepared assets are local candidates until separately
approved; regenerate against the eventual approved release commit if its tree changes.

## Known limits

Evidence is references/metadata, not hosted upload/download or verified integrity. Alignment,
waivers/triage, broad analytics and offline workflows remain deferred. Every selected case currently
applies to every frozen target; no applicability exclusions are inferred. Historical v1 gate results
and earlier closures preserve their old meaning and must not be interpreted as strict coverage proof.
Snapshot key heuristics cannot identify every secret. Production TLS, runtime database roles,
provider recovery, capacity/RPO/RTO and independent user/security/accessibility validation remain open.

Repository description/topics remain optional owner-review proposals. No public hosting or
production readiness is implied by repository protection or CI success.
