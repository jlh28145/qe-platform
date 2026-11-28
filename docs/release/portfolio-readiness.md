# Portfolio showcase readiness

Date: 2026-11-28. Candidate branch: `chore/portfolio-showcase-v0.1`, based on completed MVP
`45e3e308b626fa03eae8b80c8d67f44875c312f6`. Target: `main` (earlier implementation).
The showcase pass changes presentation, documentation and capture tooling; it adds no product milestone.

## Visitor acceptance

The README states the audience/problem first, shows actual synthetic workflows, distinguishes
Git authoring from immutable execution history, explains tradeoffs, offers one Docker onboarding
path and links implementation evidence and limitations. Detailed prior README material is preserved
in the [developer walkthrough](../development/mvp-walkthrough.md). The [media index](../assets/showcase/README.md)
explains capture provenance. No hosted service, field study or security certification is implied.

## Current verification

Verification results are finalized after the current checks finish. Earlier completion-report numbers
are historical evidence. Exact current commands and any failures will be recorded here before review.

## Security and privacy review

Review all reachable local Git history after fetching public branches, not just the working tree.
Scan sensitive filenames and private-key, provider token, AWS key and JWT patterns; manually inspect
credential assignments and allow only explicit disposable test literals/placeholders. This bounded
review cannot prove the absence of every secret or substitute for independent security review.
Do not paste tokens or raw generated realm/config/credential files into review artifacts.

Review screenshots at full size before copying them into tracked assets. Captures use only generated
Lumen data, page sections without browser/account chrome or sign-in screens, and no auth traces.
No video, private identity import, environment configuration, database dump or browser storage is
included in the showcase commit. Synthetic run UUIDs are not credentials.

## Release-readiness checklist

- [ ] Current Python/TypeScript checks, full opt-in tests and package builds pass.
- [ ] Fresh-clone synthetic Docker journey passes on independent ports/volumes.
- [ ] Public screenshots inspected; sensitive artifacts absent from tracked files/history scan.
- [ ] Local Markdown targets/anchors, image links and README diagram validate.
- [ ] Showcase branch pushed and PR to `main` has passing hosted checks.
- [ ] Owner performs independent Claude Code review of the entire MVP plus showcase diff.
- [ ] Findings resolved and owner explicitly approves merge.
- [ ] After merge, separately approve/create `v0.1.0` tag and publish reviewed release notes.
- [ ] Decide any future hosting/security/operations work separately; no public deployment is prepared.

## Repository settings proposal

Description: **Quality engineering for software and embedded teams: Git-authored tests, immutable run contexts, guided execution and auditable release gates.**

Topics: `quality-engineering`, `test-management`, `software-testing`, `embedded-systems`, `fastapi`,
`python`, `postgresql`, `junit`, `oidc`, `portfolio-project`.

These settings are proposed for owner review; repository metadata is not changed by this pass.
Release videos could be reviewed as eventual release assets; large recordings remain outside Git.
