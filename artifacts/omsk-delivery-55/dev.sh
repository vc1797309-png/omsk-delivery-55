#!/usr/bin/env bash
set -euo pipefail

: "${PORT:?PORT must be supplied by the artifact workflow}"
: "${BASE_PATH:?BASE_PATH must be supplied by the artifact workflow}"

pnpm run build

cd backend
export APP_BASE_PATH="${APP_BASE_PATH:-$BASE_PATH}"
export STATIC_DIR="$PWD/../dist/public"
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --no-access-log
