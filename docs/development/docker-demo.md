# Isolated portfolio demo

This opt-in Compose stack uses its own PostgreSQL/Keycloak volumes, generated private credentials,
Git source and loopback ports. It does not use `.env`, `.local/identity`, or your existing Run A.
Defaults are API **58101** and Keycloak **58180**. Docker with Compose v2, Git, Python 3.12+ and uv
are required. Node is built into the Docker build; host Node is needed only for optional recording.
Linux/Docker and this Linux host’s Docker Desktop shared-checkout path have been exercised.
Docker Desktop must share the checkout path; `/tmp` bind mounts may be rejected. macOS/Windows
remain unverified. This is local development packaging, not production deployment.

## Prepare and start

From a fresh clone, switch to `chore/portfolio-showcase-v0.1` until it is merged into main.
From the repository root:

```bash
uv sync --locked --python 3.12
uv run python scripts/prepare_docker_demo.py
# This check intentionally avoids printing resolved secrets.
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml config --quiet
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml up -d --build --wait --wait-timeout 240
```

Generate inputs only once. The generator refuses to overwrite an existing directory. Subsequent
starts reuse the existing private files and immutable history. To choose unused ports before first
setup, pass `--api-port PORT --idp-port PORT`. Always use that directory's `compose.env` and the same
Compose project name; use `-p UNIQUE_NAME` on every Compose command if running another isolated demo.
Stop on preparation errors; do not delete or regenerate credentials for existing volumes.

Startup waits for PostgreSQL, applies migrations in a one-shot container, waits for Keycloak, starts
the API, and checks readiness through the proxy. A one-shot identity-input container copies the
private realm import into a Docker volume readable by Keycloak's UID without making passwords
world-readable on the host. The API uses your generated UID/GID to read the pinned Git bind mount.
The mount is read-only; uncommitted working-tree changes are not published.

Open [demo workspace](http://127.0.0.1:58101/ui/) or [API documentation](http://127.0.0.1:58101/docs).
Custom ports change these links. The provider discovery endpoint is
[local realm discovery](http://127.0.0.1:58180/realms/qe-local/.well-known/openid-configuration).
Application users belong to `qe-local`; the master/admin console is not the application sign-in.

## Verify and seed the demonstration

```bash
uv run python scripts/verify_docker_demo.py
```

This explicitly appends synthetic demo data through the real authenticated API. It performs PKCE
sign-in, publishes/replays a pinned plan, registers a fictional beacon, creates two independent
runs with different build/firmware contexts, records/replays a failed manual result, imports one
mapped automated result, evaluates failure, retests successfully, then evaluates pass. It checks
the earlier failure receipt remains unchanged and revision-pinned JSON/Markdown reports agree.
It also verifies anonymous publication is denied. No database/authentication bypass is used.

Successful verification writes `.local/docker-demo/verified-runs.json` with the origin and actual
run IDs. **These are existing server IDs**, not placeholders to generate yourself. Every verification
invocation creates new synthetic runs/target; it never erases old ones. Partial failed verification
may leave synthetic history; retrying verification creates another set. Existing plan publication
is replayed using its retained submission UUID.

## Browser walkthrough

1. Open the workspace. Sign in as **demo-admin** using its generated password from
   `.local/docker-demo/identity/credentials.json`, viewed locally. Do not paste this file into chat.
2. Select `lumen-demo`. Open Run A using `run_a` from `verified-runs.json` (the project list also
   contains the newly created runs). The URL is `ORIGIN/runs/RUN_UUID/execute`.
3. Review the frozen build A and firmware A and the two currently passing cases at revision 4.
4. Scroll to **Attempt history**. The original failed manual result and later passing retest both
   remain present. **Automated imports** contains the successful matched JUnit receipt.
5. Scroll to **Release gate evaluations**. Evaluation 1 is Fail at revision 3 and marked historical;
   Evaluation 2 is Pass at revision 4. Inspect the first decision: its stored device outcome remains
   failed. A gate does not change execution revisions or approve deployment.
6. Download JSON and Markdown from **Run summary**. Both bind revision 4 and its content digest.
7. Open Run B using `run_b`. It shares the published plan but has build/firmware B, revision 0,
   and both cases `not_run`. Results and contexts from Run A have not leaked into it.
8. Return to the project workspace and choose Run A as left comparison and Run B as right.
   Compare their pinned revisions: both share a plan, while build/firmware and case outcomes differ.
   Clear or set revisions explicitly to inspect historical points without changing either run.
9. Switch accounts to **demo-executor** to see result entry but no gate-evaluation action;
   **demo-viewer** can inspect history without writing. Passwords are from this demo's directory.

The generated realm has author/executor/viewer/admin accounts. Admin includes evaluation permission;
reviewer permission is supported but no separate reviewer password is generated. For creating more
runs, use the author/admin project workspace and its guided profile forms. The API source points to
`.local/docker-demo/definitions/source`; edits require a new Git commit and publication, preserving
previous snapshots.

## Optional recorded tour

After successful verification, install Node 22+, web dependencies and Chromium, then:

```bash
npm ci --prefix web
cd web
npx playwright install chromium
node record-demo.mjs
cd ..
```

For an explicit keyboard-only technician write demonstration, first run the verifier for a fresh
operator run, then `node record-operator-demo.mjs` from web/. It records one blocked attempt in
that dedicated run; see [operator acceptance](../release/demo-acceptance.md).

The read-only Chromium tour signs in as demo-admin, inspects the retained failure and later pass,
downloads Markdown, and opens the independent Run B. WebM recording, screenshots and report are
saved privately under `.local/docker-demo/recording/`. They are ignored by Git. Review artifacts
before sharing; they contain synthetic account IDs and results. No trace/storage-state/token file
is exported. The video captures page content, including masked sign-in fields, not browser chrome.
A new invocation records another tour using the latest verified run IDs.

## Stop, resume and diagnostics

```bash
# Retains all demo volumes/history and generated credentials.
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml stop
# Resume existing containers, rerunning health/migration dependencies as needed.
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml up -d --wait --wait-timeout 240
# Safe status/diagnostics; do not print resolved environment/config.
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml ps
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml logs --tail 80 api migrate proxy
```

Use `up`, rather than individually restarting Keycloak, because the API/proxy share its network
namespace. `down` removes containers/network while retaining volumes. Do not use `down -v` unless
you intentionally want to destroy this demo's immutable history. Keep the private input directory
with its matching volumes; moving it requires updating paths/configuration, not replacing secrets.

The API listens only on container loopback. The proxy and Keycloak share that network namespace;
only the proxy API port and issuer port are published on host `127.0.0.1`. The proxy strips forwarded
identity/address headers and the API disables proxy-header trust. Host headers still pass the
existing development-host check; verified bearer tokens remain mandatory. Docker administrators
and members of the private demo network are trusted local operators. Do not attach untrusted
containers or expose the ports on a public interface. Query access logging is disabled to avoid
recording one-time authorization codes. This does not replace production TLS, secrets management,
network isolation, runtime database roles or an operational backup/restore process.

## If sign-in or startup fails

- Wait for `up --wait` to succeed before opening the app; inspect `ps` and the bounded service logs above.
- Start sign-in from the application. `demo-admin` is a realm user, not a Keycloak master administrator.
  Use the matching generated password, never the username as OAuth client ID.
- If sign-in expires, select **Switch account / sign in again** and retry the original pending delivery.
  Do not reuse old callback URLs or paste bearer tokens into Swagger/chat.
- Resolve occupied ports with a fresh directory and distinct `--api-port` / `--idp-port` values;
  do not stop unrelated services or reset existing volumes.
- For Docker Desktop mount-denied errors, move/clone into an explicitly shared directory before
  generating inputs. Paths are absolute; preserve existing credentials/volumes if relocating an existing demo.

For public still-image capture, use [the reviewed capture procedure](../assets/showcase/README.md).
