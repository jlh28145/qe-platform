# QE Platform: 3-minute portfolio walkthrough

**Status:** Recording plan, not a published video. This guide uses the existing isolated synthetic Docker demo and recording tooling. It does not authorize hosting the application or exposing generated credentials.

## Audience and point

A recruiter or engineering manager should understand one question after watching: **How do we know what was actually tested, on which build and device, and why a release gate reached its decision?**

The video demonstrates a real locally running engineering MVP, rather than a slide deck or a simulated dashboard. It deliberately avoids claiming production deployment, file storage, or independent usability certification.

## One-command local recording

On a Linux workstation with Docker/Compose v2, Python 3.12+, uv and Node 22+, from a cloned checkout:

```bash
# Read-only tour: run history, preserved gate decisions and pinned A/B comparison.
bash scripts/capture_qe_platform_demo.sh

# Record the same tour plus ONE real synthetic operator save at revision 0.
bash scripts/capture_qe_platform_demo.sh --with-operator

# Use this when the operator run was already used by another demo:
# appends fresh synthetic A/B/operator runs and records both scenes.
bash scripts/capture_qe_platform_demo.sh --fresh-operator
```

The script starts or reuses the isolated Docker demo, installs the locked frontend dependencies, and records the **read-only A/B comparison** along with the original gate/history tour. The operator mode additionally uses the project's real browser flow to select and confirm a fictional target, save one blocked result, and verify revision 1. It is **the only recording mode that changes execution history**.

The script retains existing Docker volumes and credentials. The `--fresh-operator` option explicitly invokes the full verifier again, **appending** three new synthetic runs and replacing only the private `verified-runs.json` pointers; old run history is retained. Repeating `--with-operator` with the same run ID will reuse a successful local video receipt rather than submit again. If an earlier operator attempt was saved without that receipt, the recording fails closed. Use `--fresh-operator` instead of attempting a second save on a used run.

Videos and screenshots stay Git-ignored in `.local/docker-demo/recording/` and `.local/docker-demo/operator-recording/`. The recording includes login navigation: **remove the sign-in sequence during editing** and review all frames for secrets, tokens, accidental personal paths and unrelated data. Nothing is uploaded or published automatically.

**Caution:** If an existing demo's volumes were removed but its manifest remains, the recording may fail. Do not silently regenerate the identity directory or erase its history; see [demo recovery guidance](../development/docker-demo.md). The script is not a substitute for watching, trimming, narrating and privacy-reviewing the final footage.

## Prepare a clean synthetic recording

From a **freshly cloned copy** of the repository with Docker, Git, Python 3.12+, uv and Compose v2:

```bash
uv sync --locked --python 3.12
uv run python scripts/prepare_docker_demo.py
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml up -d --build --wait --wait-timeout 240
uv run python scripts/verify_docker_demo.py
```

Use the generated demo data in `.local/docker-demo/verified-runs.json`, not guessed run IDs, and sign in with the application's `demo-admin` account. Never display or copy `.local/docker-demo/identity/credentials.json` into a recording.

The [Docker guide](../development/docker-demo.md) provides detailed sign-in/verification/stop instructions. One verifier execution appends a synthetic history; repeating it creates additional runs.

An existing read-only Playwright capture is available. On a machine with Node 22+ and Chromium:

```bash
npm ci --prefix web
cd web
npx playwright install chromium
node record-demo.mjs
cd ..
```

This saves a private WebM walkthrough plus genuine pinned A/B comparison and supporting screenshots under `.local/docker-demo/recording/`. The optional operator scene is produced separately with `record-operator-demo.mjs` using a fresh `operator_run`, **never** the historically seeded Run A. Both video files remain private until edited and reviewed. The one-command `--with-operator` or `--fresh-operator` options above orchestrate these scripts.

## Storyboard and optional voiceover

| Time | On screen | Voiceover draft |
|---|---|---|
| 0:00–0:20 | Project workspace with the synthetic runs | “A passed test isn't enough. You also need to know which instructions, build, environment, and device configuration produced that result.” |
| 0:20–0:45 | Run A: pinned plan, frozen build and target configuration | “Test definitions are authored in Git. Publishing freezes the selected instructions; each run records the configuration that was actually tested.” |
| 0:45–1:15 | Manual workflow: test steps, target selection and outcome, from a dedicated synthetic operator run | “Operators follow guided steps, confirm the target and record their outcome. New attempts append history rather than overwrite earlier observations.” |
| 1:15–1:40 | Run A attempt history and imported JUnit receipt | “Manual attempts and automated results share a traceable execution history. A retest can pass without erasing the original failure.” |
| 1:40–2:10 | Run A gate history: earlier failed gate and later pass | “Release gates preserve their policies and input revisions. A later passing decision cannot rewrite the earlier failure.” |
| 2:10–2:35 | Run A versus Run B comparison, same plan with different build/firmware | “The same plan can be executed against different configurations, and the reports explain precisely where the runs differ.” |
| 2:35–3:00 | README architecture diagram, CI status, and GitHub release page | “The engineering MVP uses FastAPI, PostgreSQL, real OIDC and CI against a database, identity provider and browser. This is a local demo, not a hosted production service.” |

These timestamps are an **editing target**, not a claim that a recording already has this duration. Adjust to actual footage. Don't narrate functionality that isn't visibly shown.

## What makes a trustworthy portfolio video

- Start on the actual project workspace; show readable text at normal desktop resolution.
- Show a real pinned build/target, the original failure, the successful retest and saved gate history.
- Distinguish the full project functionality from this particular scripted demo scenario.
- Use fictional synthetic data only. Do not show tokens, browser developer tools containing secrets, identity files, real hardware serials, proprietary code or local personal paths.
- Crop/edit only for pacing and privacy; do not fabricate application data, test outcomes or UI states.
- Add readable captions. Check playback at 1× on a laptop and phone.
- Export an MP4 when practical for broad compatibility; retain any source WebM privately.
- Describe the product as an **engineering MVP** and evidence references as metadata, not as binary upload or synchronized log/video playback.

## Publish and link only after review

1. Inspect the complete candidate video and audio for secrets and accidental background notifications.
2. Verify that the depicted run IDs and gate decisions match the captured synthetic state.
3. Publish through a platform you control or attach a reviewed, size-appropriate video to a future GitHub release.
4. Add a link near “See the workflow” in [README](../../README.md), update the GitHub repository homepage field if appropriate, and reference the video in the profile README.
5. Preserve source-commit provenance and note that the footage shows a local synthetic environment.

**Not yet done:** Creating, reviewing, uploading or publishing a video. This document provides the repeatable capture and editing plan.
