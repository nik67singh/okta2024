#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="$ROOT_DIR/scripts/docker-compose.local.yml"
FRONTEND_LOCK="$ROOT_DIR/frontend/.next/dev/lock"

stop_pids() {
  local label="$1"
  shift
  [ "$#" -eq 0 ] && return
  echo "Stopping $label ($*)"
  kill "$@" 2>/dev/null || true
  for _ in $(seq 1 20); do
    local running=()
    local pid
    for pid in "$@"; do
      kill -0 "$pid" 2>/dev/null && running+=("$pid")
    done
    [ "${#running[@]}" -eq 0 ] && return
    sleep 0.1
  done
  kill -KILL "$@" 2>/dev/null || true
}

lock_pids=()
if command -v lsof >/dev/null 2>&1; then
  while IFS= read -r pid; do
    [ -n "$pid" ] && lock_pids+=("$pid")
  done < <(lsof -t "$FRONTEND_LOCK" 2>/dev/null || true)
fi
if [ "${#lock_pids[@]}" -gt 0 ]; then
  stop_pids "Next.js dev server" "${lock_pids[@]}"
fi

log_pids=()
while IFS= read -r pid; do
  [ -n "$pid" ] && log_pids+=("$pid")
done < <(pgrep -f "docker compose -f $COMPOSE_FILE logs -f" 2>/dev/null || true)
if [ "${#log_pids[@]}" -gt 0 ]; then
  stop_pids "Docker log followers" "${log_pids[@]}"
fi

rm -f "$FRONTEND_LOCK"

if [ "${1:-}" != "--host-only" ]; then
  docker compose -f "$COMPOSE_FILE" down --remove-orphans
fi