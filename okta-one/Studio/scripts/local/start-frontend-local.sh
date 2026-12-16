#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WEB_DIR="$ROOT_DIR/apps/web"
API_BASE_URL="http://localhost:8000"

cd "$ROOT_DIR"

if ! curl -fsS "$API_BASE_URL/health" >/dev/null 2>&1; then
  echo "Local backend is not reachable at $API_BASE_URL."
  echo "Run: npm run backend-local"
  exit 1
fi

if [[ ! -f "$WEB_DIR/.env.local" ]]; then
  echo "Missing $WEB_DIR/.env.local"
  exit 1
fi

if ! grep -q '^FASTAPI_BASE_URL=http://localhost:8000$' "$WEB_DIR/.env.local"; then
  echo "Warning: apps/web/.env.local should contain FASTAPI_BASE_URL=http://localhost:8000"
fi

echo "Generating OpenAPI spec from the local backend..."
cd "$WEB_DIR"
npm run api:spec

echo "Generating TypeScript API client and models..."
npm run api:generate

echo "Starting local frontend at http://localhost:3000 ..."
npm run dev
