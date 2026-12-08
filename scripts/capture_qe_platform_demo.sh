#!/usr/bin/env bash
# Capture the synthetic QE Platform demo on your workstation.
# Read-only tour by default; optional operator mode submits one synthetic attempt.
# No upload, credential display, or cleanup of existing demo volumes.
set -euo pipefail
umask 077

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

CAPTURE_OPERATOR=false
FRESH_OPERATOR=false
for arg in "$@"; do
  case "$arg" in
    --with-operator)
      CAPTURE_OPERATOR=true
      ;;
    --fresh-operator)
      CAPTURE_OPERATOR=true
      FRESH_OPERATOR=true
      ;;
    *)
      printf 'Usage: bash scripts/capture_qe_platform_demo.sh [--with-operator | --fresh-operator]\n' >&2
      exit 2
      ;;
  esac
done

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

if [[ ! -f "$MANIFEST" || "$FRESH_OPERATOR" == true ]]; then
  if [[ "$FRESH_OPERATOR" == true && -f "$MANIFEST" ]]; then
    echo 'Appending fresh synthetic runs for a new operator capture; earlier history is preserved.'
  else
    echo 'Generating initial synthetic demonstration runs.'
  fi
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
  if [[ "$CAPTURE_OPERATOR" == true ]]; then
    echo 'Recording one synthetic operator attempt (if this run has not been used).'
    node record-operator-demo.mjs
  fi
)

printf '\nRead-only run, gate and comparison footage:\n%s\n' "$DEMO_DIR/recording"
if [[ "$CAPTURE_OPERATOR" == true ]]; then
  printf 'Synthetic operator interaction footage:\n%s\n' "$DEMO_DIR/operator-recording"
fi
echo 'Review all videos for secrets and accuracy before editing or publishing.'
echo 'No footage is uploaded or published by this script.'
