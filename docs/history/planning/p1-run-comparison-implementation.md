# P1 read-only run comparison increment

Date: 2026-11-27. Follows Docker demo packaging commit `32e5363`.

Added an authenticated same-project comparison API and a viewer-accessible project workspace form.
Run list controls select actual IDs/displayed revisions; omitted revisions resolve to latest and
results fill the actual watermarks. The normalized response retains both underlying reports,
source digests, exact context differences, case selection/outcome/definition changes and an outer
comparison digest. No migration, new write permission or historical mutation is introduced.

Targets align by registry identity; object paths use escaped JSON Pointer segments. Null/absent,
boolean/numeric distinctions and array ordering are preserved. Independent capture wrappers are
not mistaken for environment differences. Definition changes remain explicit and no transition
is advertised as an automatic regression or release decision. A self-comparison with two omitted
revisions reuses one watermark even when an execution writer commits between report reads.

ADR-0021 and the comparison guide document reproducibility, authorization, separate capture points,
case-across-target limitations and deferred filtering/coverage/analytics work. The actual Docker
verifier now checks comparison totals and build differences, and the demo walkthrough includes it.
Evidence uploads/alignment, manual correction history and production deployment remain separate.

Verification:

- Full suite: **326 passed**, one existing upstream TestClient deprecation warning, 107.75 seconds.
  Actual PostgreSQL, Keycloak and all nine Chromium scenarios were enabled. An earlier full run
  terminated with signal 15 before results; a fresh isolated-database rerun completed successfully.
- Eight targeted comparison tests passed, covering pinned revisions after retests/Git outage,
  concurrent self-comparison, selection/definition changes, HTTP authorization/revision errors,
  null/absent/type distinctions, JSON Pointer escaping and array order.
- The actual viewer browser selected left/right runs, reviewed outcome/context differences,
  selected a historical revision and passed 390px viewport overflow checks. The screenshot was
  visually inspected. All producer data uses DOM text rendering.
- Ruff lint/format, strict mypy, TypeScript, Prettier, source/wheel and Docker builds passed.
  The rebuilt isolated Docker demo passed its actual PKCE/API verifier including comparison totals
  and context differences. The original synthetic snapshot digest remains unchanged.
- No migration or original development database write occurred. Verification writes used disposable
  schemas and separate synthetic Docker-demo runs. The updated Docker demo stays available on 58101.

Hosted CI results are checked after pushing the commit.
