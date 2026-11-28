# Browse and create runs without Swagger

Open http://127.0.0.1:8001/ui/ in a regular browser and sign in. The local demo project key is
lumen-demo. Click Browse project if needed. All authorized roles can open listed runs directly;
no UUID copying is needed. Load more runs uses bounded UUID-order pagination, not a latest-first
activity feed. The header shows your verified project role after a project loads.

## Create a run

Sign in as demo-author or demo-admin. Below the run list:

1. Choose an existing published plan under Create a frozen run.
2. Choose an environment profile. The form is built from that plan's pinned Git commit.
3. Replace example values with your actual fictional build/platform values.
4. For device context, Add registered target and select the registry item and target profile.
   Enter firmware/board/mode values for this run. Remove target returns to software-only context;
   for the Lumen profile also choose platform=software when creating a software run.
5. Review all values and check the confirmation box.
6. Click Create frozen run. The application opens the returned execution screen.

A new deliberate creation makes a new run even with identical values. To recover an uncertain
save, use Retry same run creation; it keeps the original UUID and input. Reload and sign-in retain
that pending request in this tab. Do not discard and recreate until checking the list for an
already saved run. Never enter credentials in build/target metadata. Sign out clears pending
creation data. Other accounts may replay existing run submissions according to the original
create-run contract, but cannot change their attribution or frozen context.

If no plan is available, an author must first publish one using publication.md. If there are no
registered targets, register one using runs.md, or use target-free software context. These source
setup operations remain APIs. Existing local fixtures already have the published smoke plan and
fictional Lumen target. Complex JSON Schema features may require API tools; the guided form
supports nested objects, strings, finite numbers, safe integers, booleans and scalar enums.

## Setup and verification

No new migration beyond 0005 is needed. Build/restart after source changes:

```bash
npm ci --prefix web
npm --prefix web run check
npm --prefix web run build
set -a; source .env; set +a
source .local/identity/env.sh
source .local/run-demo/env.sh
uv run uvicorn qe_platform.api:app --host 127.0.0.1 --port 8001 --no-access-log
```

Stop the existing API before starting another on the same port. See execution-ui.md for identity
setup. Tests require a fresh disposable database and optional local Keycloak/Chromium; they never
write to your existing run. The browser harness exercises project listing, typed profile fields,
actual creation, a lost response, reload and duplicate-free receipt replay.
