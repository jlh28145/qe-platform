#!/usr/bin/env bash
# Capture the existing, read-only, synthetic QE Platform demo on your own workstation.
# No upload, credential display, account mutation, or cleanup of existing demo volumes.
set -euo pipefail
umask 077

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    printf 'Missing required command: %s\n' "$1" >&2
    exit 1
  fi
}

for command in git docker uv node npm npx; do
  require_command "$command"
done

docker compose version >/dev/null

NODE_MAJOR="$(node -p 'Number(process.versions.node.split(".")[0])')"
if [[ "$NODE_MAJOR" -lt 22 ]]; then
  echo 'Node.js 22 or newer is required for the recording workflow.' >&2
  exit 1
fi

DEMO_DIR="$REPO_ROOT/.local/docker-demo"
ENV_FILE="$DEMO_DIR/compose.env"
MANIFEST="$DEMO_DIR/verified-runs.json"

if [[ ! -f "$ENV_FILE" ]]; then
  if [[ -e "$DEMO_DIR" ]]; then
    echo 'Demo directory exists but compose.env is missing; refusing to overwrite it.' >&2
    exit 1
  fi
  echo 'Creating a new isolated synthetic Docker demo.'
  uv sync --locked --python 3.12
  uv run python scripts/prepare_docker_demo.py
fi

# Never print or expand private Compose settings in a log.
docker compose --env-file "$ENV_FILE" -f compose.demo.yaml config --quiet
echo 'Starting the local-only Docker demo (existing volumes are retained).'
docker compose --env-file "$ENV_FILE" -f compose.demo.yaml up -d --build --wait --wait-timeout 240

if [[ ! -f "$MANIFEST" ]]; then
  echo 'Generating synthetic demonstration runs (one-time for this demo directory).'
  uv sync --locked --python 3.12
  uv run python scripts/verify_docker_demo.py
else
  echo 'Reusing existing verified synthetic run IDs; no new history will be generated.'
fi

echo 'Installing the locked frontend dependencies and Chromium browser.'
npm ci --prefix web
(
  cd web
  npx playwright install chromium
  node record-demo.mjs
)

printf '\nA private WebM recording and screenshots are saved in:\n%s\n' "$DEMO_DIR/recording"
echo 'Review the recording for secrets and accuracy before editing or publishing.'
echo 'This command does not upload or publish the video.'
