#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REPO_ROOT="$(cd "$ROOT_DIR/.." && pwd)"
COMPOSE_FILE="$ROOT_DIR/docker-compose.local.yml"
API_CONTAINER="okta-one-studio-api-local"
DB_CONTAINER="okta-one-studio-db-local"
LOCAL_DATABASE="agent_studio_local"
API_BASE_URL="http://localhost:8000"
CHECK_BODY="/tmp/okta-one-studio-api-check.out"
VERIFY_PATHS=(
  /health
  /api/skills
  /api/tools
  /api/collections
  /api/rag/collections
  /api/rag/data-sources
)
LIST_PATHS=(
  /api/skills
  /api/tools
  /api/collections
  /api/rag/collections
  /api/rag/data-sources
)

cd "$ROOT_DIR"

if ! docker info >/dev/null 2>&1; then
  echo "Docker is not running. Start Docker Desktop, then rerun this command."
  exit 1
fi

if [[ ! -f "$COMPOSE_FILE" ]]; then
  echo "Missing $COMPOSE_FILE"
  exit 1
fi

echo "Starting local DB container..."
docker compose -f "$COMPOSE_FILE" up -d db

echo "Waiting for Postgres health..."
for _ in {1..60}; do
  db_status="$(docker inspect -f '{{.State.Health.Status}}' "$DB_CONTAINER" 2>/dev/null || true)"
  if [[ "$db_status" == "healthy" ]]; then
    break
  fi
  sleep 1
done

db_status="$(docker inspect -f '{{.State.Health.Status}}' "$DB_CONTAINER" 2>/dev/null || true)"
if [[ "$db_status" != "healthy" ]]; then
  echo "Postgres did not become healthy. Recent logs:"
  docker logs --tail 80 "$DB_CONTAINER" || true
  exit 1
fi

database_exists="$(docker exec "$DB_CONTAINER" psql -U agent -d postgres -Atc \
  "SELECT 1 FROM pg_database WHERE datname = '$LOCAL_DATABASE'")"
if [[ "$database_exists" != "1" ]]; then
  echo "Creating $LOCAL_DATABASE (existing databases are preserved)..."
  docker exec "$DB_CONTAINER" createdb -U agent "$LOCAL_DATABASE"
fi

echo "Migrating and seeding local DB before starting the API..."
echo "Staging current shared Python libraries..."
rm -rf "$ROOT_DIR/apps/api/vendor/feature-flags" "$ROOT_DIR/apps/api/vendor/observability"
mkdir -p "$ROOT_DIR/apps/api/vendor"
cp -R "$REPO_ROOT/libs/python/feature-flags" "$ROOT_DIR/apps/api/vendor/feature-flags"
cp -R "$REPO_ROOT/libs/python/observability" "$ROOT_DIR/apps/api/vendor/observability"
docker compose -f "$COMPOSE_FILE" build api
docker compose -f "$COMPOSE_FILE" run --rm --no-deps api python scripts/local/init_local_db.py
docker compose -f "$COMPOSE_FILE" up -d --no-deps api

echo "Waiting for API health..."
for _ in {1..60}; do
  if curl -fsS "$API_BASE_URL/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

if ! curl -fsS "$API_BASE_URL/health" >/dev/null; then
  echo "API health check failed. Recent logs:"
  docker logs --tail 120 "$API_CONTAINER" || true
  exit 1
fi

echo "Verifying backend APIs..."
for path in "${VERIFY_PATHS[@]}"; do
  printf "  %-28s" "$path"
  status="$(curl -sS -o "$CHECK_BODY" -w '%{http_code}' "$API_BASE_URL$path")"
  if [[ "$status" == "200" ]]; then
    echo "OK"
  elif [[ "$status" == "401" && " ${LIST_PATHS[*]} " == *" $path "* ]]; then
    echo "OK (authentication required)"
  else
    echo "FAILED ($status)"
    cat "$CHECK_BODY"
    echo
    exit 1
  fi
done

echo
echo "Local backend is ready: $API_BASE_URL"
echo "DB is available on localhost:5433 (agent/localdev, database $LOCAL_DATABASE)."
