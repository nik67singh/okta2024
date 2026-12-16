#!/usr/bin/env bash
# =============================================================================
# run-sandbox.sh — Run the Okta One sandbox natively, one terminal window per
# service (macOS: iTerm2 or Terminal.app).
#
#   bash scripts/run-sandbox.sh            # start (same as `start`)
#   bash scripts/run-sandbox.sh stop       # stop the sandbox services + close their windows
#   bash scripts/run-sandbox.sh restart    # stop, then start
#
# Opens 4 windows, tiled 2x2 so each fills a quarter of the primary screen:
#   1. agent         (backend/agent)    langgraph dev                  → :2024
#   2. okta-one      (api/ + frontend/) uvicorn + next dev             → :8001 / :3000
#   3. studio-api    (Studio/apps/api)  ./start.sh                     → :8000
#   4. studio-web    (Studio/apps/web)  yarn run dev                   → :3001
#
# Prerequisites: Docker running; each project's .venv built inside this
# checkout (checked at start). AWS SSO login is only triggered if the profile
# has no valid credentials.
#
# Ports follow the layout in the local-ports notes: okta-one api is moved to
# 8001 (the Makefile default of 8000 collides with Studio's api). The launcher passes
# that address to both web clients (API_INTERNAL_URL for the okta-one frontend,
# OKTA_ONE_API_BASE_URL for Studio web), so it overrides their .env files and follows
# OKTA_ONE_API_PORT. Studio web is pinned to 3001.
#
# How `stop` stays safe: at launch each window's shell records its own pid, and
# we save "pid|start time|tty" in $STATE_DIR. `stop` only acts on a window whose
# recorded shell is still alive with the SAME start time and tty. It then kills
# that shell's process tree (never "everything on the tty") and closes only a
# window whose single tab owns that tty. Anything that no longer matches (window
# closed by hand, reboot, tty reused by an unrelated terminal) is left alone,
# and it never kills an ancestor of the `stop` command itself. You can still
# Ctrl-C a single window to stop just that service.
#
# Override via env:
#   AWS_PROFILE               (default okta-bt-sre-platform-dev)
#   OKTA_ONE_API_PORT         (default 8001)
#   SANDBOX_TERMINAL          iterm | terminal (default: iterm if running from
#                             iTerm2, otherwise Terminal.app)
#   SANDBOX_SKIP_VENV_CHECK=1 start even if a .venv belongs to another checkout
#   SANDBOX_NO_TILE=1         don't position/resize the windows
#
# Desktops (Spaces): macOS has no public API to create or target one, so the
# windows open on the current Desktop. Switch to an empty Desktop first (and make
# sure the terminal app has no windows on another Desktop, or `activate` jumps
# there), then run the script.
# =============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AWS_PROFILE="${AWS_PROFILE:-okta-bt-sre-platform-dev}"
OKTA_ONE_API_PORT="${OKTA_ONE_API_PORT:-8001}"
# Both web clients reach the Okta One API here. Exporting it per window means a changed
# OKTA_ONE_API_PORT reaches them, instead of whatever their .env files hold.
OKTA_ONE_API_URL="http://localhost:$OKTA_ONE_API_PORT"
STATE_DIR="${SANDBOX_STATE_DIR:-${TMPDIR:-/tmp}/okta-one-sandbox}"

if [ "$(uname)" != "Darwin" ]; then
  echo "This script opens macOS terminal windows; run the services manually elsewhere." >&2
  exit 1
fi

if [ -n "${SANDBOX_TERMINAL:-}" ]; then
  TERMINAL_APP="$SANDBOX_TERMINAL"
elif [ "${TERM_PROGRAM:-}" = "iTerm.app" ]; then
  TERMINAL_APP="iterm"
else
  TERMINAL_APP="terminal"
fi

# ── Venv check ───────────────────────────────────────────────────────────────
# A .venv copied from another checkout keeps that checkout's absolute paths:
# `activate` puts the other checkout's bin/ first on PATH, script shebangs name
# its interpreter, and editable installs (.pth files) import its code. The
# `cd` into this checkout then looks right while the wrong code actually runs.
# Refuse to start unless every venv is self-contained.
VENV_DIRS=(backend/agent api Studio/apps/api)

check_venvs() {
  local dir venv act declared bad=0 line problems
  for dir in "${VENV_DIRS[@]}"; do
    venv="$ROOT_DIR/$dir/.venv"
    act="$venv/bin/activate"
    problems=()
    if [ ! -f "$act" ]; then
      echo "✗ $dir/.venv is missing" >&2
      bad=1
      continue
    fi

    declared="$(sed -n "s/^VIRTUAL_ENV=['\"]\{0,1\}\([^'\"]*\)['\"]\{0,1\}$/\1/p" "$act" | head -1)"
    [ "$declared" = "$venv" ] || problems+=("activate sets VIRTUAL_ENV=$declared")

    # Console-script shebangs naming a venv interpreter elsewhere.
    while IFS= read -r line; do
      problems+=("script shebang: $line")
    done < <(head -qn1 "$venv"/bin/* 2>/dev/null \
      | grep '^#!.*/\.venv/bin/' | grep -vF "#!$venv/" | sort -u | head -3)

    # Editable installs importing code from outside this checkout.
    # (`awk 1` because .pth files have no trailing newline.)
    while IFS= read -r line; do
      problems+=("editable install: $line")
    done < <(awk 1 "$venv"/lib/python*/site-packages/_editable_impl_*.pth 2>/dev/null \
      | grep -vF "$ROOT_DIR/" | sort -u | head -3)

    if [ "${#problems[@]}" -gt 0 ]; then
      echo "✗ $dir/.venv does not belong to this checkout ($ROOT_DIR):" >&2
      printf '    %s\n' "${problems[@]}" >&2
      bad=1
    else
      echo "✓ $dir/.venv is self-contained"
    fi
  done

  if [ "$bad" -ne 0 ]; then
    cat >&2 <<EOF

Services would run code or interpreters from another checkout. Rebuild the
venvs inside this checkout (see the new-worktree skill), e.g.:
  cd api && rm -rf .venv && uv sync
  cd backend/agent && rm -rf .venv && uv venv --python 3.13 && \\
    uv pip install --python .venv/bin/python -r requirements.txt \\
    -e ../../libs/python/observability
  cd Studio/apps/api && rm -rf .venv && uv venv --python 3.13 && \\
    uv pip install --python .venv/bin/python -r requirements.txt \\
    -e ../../../libs/python/observability -e ../../../libs/python/feature-flags
Set SANDBOX_SKIP_VENV_CHECK=1 to start anyway.
EOF
    return 1
  fi
}

# ── Preflight ────────────────────────────────────────────────────────────────
preflight() {
  if [ "${SANDBOX_SKIP_VENV_CHECK:-}" = "1" ]; then
    echo "! skipping venv check (SANDBOX_SKIP_VENV_CHECK=1)"
  else
    check_venvs || exit 1
  fi

  if ! docker info >/dev/null 2>&1; then
    echo "Docker is not running. Start Docker Desktop and re-run." >&2
    exit 1
  fi
  echo "✓ Docker is running"

  if aws sts get-caller-identity --profile "$AWS_PROFILE" >/dev/null 2>&1; then
    echo "✓ AWS session valid for $AWS_PROFILE"
  else
    echo "Logging in to AWS SSO ($AWS_PROFILE)…"
    aws sso login --profile "$AWS_PROFILE"
  fi
}

# ── Process identity helpers ─────────────────────────────────────────────────
proc_start() { ps -o lstart= -p "$1" 2>/dev/null | sed 's/^ *//;s/ *$//' || true; }
proc_tty()   { ps -o tty= -p "$1" 2>/dev/null | tr -d ' ' || true; }

# descendants <pid>: all descendant pids, children before parents.
descendants() {
  local c
  for c in $(pgrep -P "$1" 2>/dev/null || true); do
    descendants "$c"
    echo "$c"
  done
}

# self_ancestors: this process and every ancestor, so `stop` can never kill the
# shell (or terminal tab) it was launched from.
self_ancestors() {
  local p=$$
  while [ -n "$p" ] && [ "$p" -gt 1 ]; do
    echo "$p"
    p="$(ps -o ppid= -p "$p" 2>/dev/null | tr -d ' ' || true)"
  done
}

# ── Window tiling ────────────────────────────────────────────────────────────
# Visible area (excludes menu bar and Dock) of the primary screen as
# "left top right bottom" in top-left-origin coordinates, as windows expect.
screen_bounds() {
  osascript -l JavaScript <<'JXA' 2>/dev/null || true
ObjC.import('AppKit');
var s = $.NSScreen.screens.objectAtIndex(0);
var f = s.frame, v = s.visibleFrame;
var l = Math.round(v.origin.x);
var t = Math.round(f.size.height - (v.origin.y + v.size.height));
l + ' ' + t + ' ' + Math.round(l + v.size.width) + ' ' + Math.round(t + v.size.height);
JXA
}

TILE_L="" TILE_T="" TILE_W="" TILE_H=""
init_tiles() {
  [ "${SANDBOX_NO_TILE:-}" = "1" ] && return 0
  local l t r b
  read -r l t r b <<< "$(screen_bounds)"
  [ -n "${b:-}" ] || { echo "! could not read screen size; windows will not be tiled" >&2; return 0; }
  TILE_L=$l TILE_T=$t TILE_W=$(( (r - l) / 2 )) TILE_H=$(( (b - t) / 2 ))
}

# ── Window launcher ──────────────────────────────────────────────────────────
# open_window <title> <slot 0-3> <shell command>   (command runs in a fresh interactive shell)
# Slots: 0 top-left, 1 top-right, 2 bottom-left, 3 bottom-right.
# The window's shell writes its own pid to a file; we then record
# "pid|start time|tty" in $STATE_DIR/<title>.state so `stop` can prove later
# that a process is still the one we launched.
open_window() {
  local title="$1" slot="$2" cmd="$3"
  local geom=()
  if [ -n "$TILE_W" ]; then
    local x1=$(( TILE_L + (slot % 2) * TILE_W )) y1=$(( TILE_T + (slot / 2) * TILE_H ))
    geom=("$x1" "$y1" "$(( x1 + TILE_W ))" "$(( y1 + TILE_H ))")
  fi
  local pidfile="$STATE_DIR/$title.pid" statefile="$STATE_DIR/$title.state"
  mkdir -p "$STATE_DIR"
  rm -f "$pidfile"
  # Record the shell's pid, set the window title, then run the command; the
  # shell stays open afterwards so a crash leaves its output on screen.
  # \$\$ is expanded by the window's own shell, not by this script.
  local full="echo \$\$ > '$pidfile'; printf '\\033]0;%s\\007' '$title'; export AWS_PROFILE='$AWS_PROFILE'; unset DEBUG; $cmd"
  if [ "$TERMINAL_APP" = "iterm" ]; then
    osascript - "$full" ${geom[@]+"${geom[@]}"} >/dev/null <<'APPLESCRIPT'
on run argv
  tell application "iTerm"
    activate
    set w to (create window with default profile)
    if (count of argv) > 1 then set bounds of w to {(item 2 of argv) as integer, (item 3 of argv) as integer, (item 4 of argv) as integer, (item 5 of argv) as integer}
    tell current session of w to write text (item 1 of argv)
  end tell
end run
APPLESCRIPT
  else
    osascript - "$full" ${geom[@]+"${geom[@]}"} >/dev/null <<'APPLESCRIPT'
on run argv
  tell application "Terminal"
    activate
    do script (item 1 of argv)
    if (count of argv) > 1 then set bounds of front window to {(item 2 of argv) as integer, (item 3 of argv) as integer, (item 4 of argv) as integer, (item 5 of argv) as integer}
  end tell
end run
APPLESCRIPT
  fi

  local pid="" i
  for i in $(seq 1 50); do
    if [ -s "$pidfile" ]; then pid="$(tr -d '[:space:]' < "$pidfile")"; break; fi
    sleep 0.2
  done
  rm -f "$pidfile"
  if [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; then
    echo "! opened $title but could not record its shell; \`stop\` will not touch it" >&2
    return 0
  fi
  echo "$pid|$(proc_start "$pid")|$(proc_tty "$pid")" > "$statefile"
  echo "✓ opened: $title (shell $pid on $(proc_tty "$pid"))"
}

# close_window_by_tty <tty name, e.g. ttys003>
# Closes only a window with exactly one tab/session that owns that tty, so a
# window holding anything else (extra tabs, your own shell) is never closed.
close_window_by_tty() {
  local tty="/dev/$1"
  [ -n "$1" ] || return 0
  if [ "$TERMINAL_APP" = "iterm" ]; then
    osascript - "$tty" >/dev/null 2>&1 <<'APPLESCRIPT' || true
on run argv
  set target to item 1 of argv
  if application "iTerm" is not running then return
  tell application "iTerm"
    repeat with w in windows
      if (count of tabs of w) is 1 then
        set t to item 1 of tabs of w
        if (count of sessions of t) is 1 then
          if tty of (item 1 of sessions of t) is target then
            close w
            return
          end if
        end if
      end if
    end repeat
  end tell
end run
APPLESCRIPT
  else
    osascript - "$tty" >/dev/null 2>&1 <<'APPLESCRIPT' || true
on run argv
  set target to item 1 of argv
  if application "Terminal" is not running then return
  tell application "Terminal"
    repeat with w in windows
      if (count of tabs of w) is 1 then
        if tty of (item 1 of tabs of w) is target then
          close w saving no
          return
        end if
      end if
    end repeat
  end tell
end run
APPLESCRIPT
  fi
}

# is_recorded_running <title>: true if $STATE_DIR/<title>.state names a shell that is still
# the one we launched (same pid, start time and tty).
is_recorded_running() {
  local statefile="$STATE_DIR/$1.state" pid lstart tty
  [ -f "$statefile" ] || return 1
  IFS='|' read -r pid lstart tty < "$statefile" || true
  [ -n "${pid:-}" ] && kill -0 "$pid" 2>/dev/null || return 1
  [ "$(proc_start "$pid")" = "$lstart" ] && [ "$(proc_tty "$pid")" = "$tty" ]
}

# Refuse to start while any recorded window is still running. Overwriting its state would
# leave `stop` knowing only the new shells, so the originals would keep running, and the new
# services would fail on ports the old ones hold.
refuse_if_running() {
  local file title running=()
  shopt -s nullglob
  for file in "$STATE_DIR"/*.state; do
    title="$(basename "$file" .state)"
    if is_recorded_running "$title"; then running+=("$title"); fi
  done
  if [ "${#running[@]}" -gt 0 ]; then
    echo "The sandbox is already running (${running[*]})." >&2
    echo "Run \`bash scripts/run-sandbox.sh stop\` first, or \`restart\` to stop and start." >&2
    exit 1
  fi
}

# ── start ────────────────────────────────────────────────────────────────────
start_sandbox() {
  refuse_if_running
  preflight
  init_tiles

  open_window "agent" 0 \
    "cd '$ROOT_DIR/backend/agent' && source .venv/bin/activate && langgraph dev"

  # api/ is a uv project with no package.json, so the frontend runs from the repo
  # root workspace (same as `npm run dev`). concurrently (a root devDependency)
  # runs both in one window, with the API on a port we choose.
  open_window "okta-one" 1 \
    "cd '$ROOT_DIR' && source api/.venv/bin/activate && npx concurrently -n api,web -c cyan,magenta -k \
\"cd api && uvicorn app.main:app --reload --reload-exclude .venv --host 0.0.0.0 --port $OKTA_ONE_API_PORT\" \
\"API_INTERNAL_URL=$OKTA_ONE_API_URL npm run dev -w frontend\""

  # Dependencies are installed when the venv is created. Starting uvicorn
  # directly avoids start.sh trying to run pip on every launch; uv-created
  # virtual environments intentionally do not include a pip executable.
  open_window "studio-api" 2 \
    "cd '$ROOT_DIR/Studio/apps/api' && source .venv/bin/activate && uvicorn main:app --host 0.0.0.0 --port 8000 --reload"

  # Studio web has no .venv of its own. `next dev` ignores NEXTAUTH_URL for its
  # port, so pin 3001 explicitly.
  open_window "studio-web" 3 \
    "cd '$ROOT_DIR/Studio/apps/web' && PORT=3001 OKTA_ONE_API_BASE_URL=$OKTA_ONE_API_URL yarn run dev"

  echo
  echo "Sandbox starting:"
  echo "  okta-one web  http://localhost:3000   api http://localhost:$OKTA_ONE_API_PORT"
  echo "  studio web    http://localhost:3001   api http://localhost:8000"
  echo "  agent         http://localhost:2024"
  echo "Stop with: bash scripts/run-sandbox.sh stop"
}

# ── stop ─────────────────────────────────────────────────────────────────────
stop_sandbox() {
  local file title pid lstart tty p victims found=0
  local ancestors
  ancestors=" $(self_ancestors | tr '\n' ' ') "
  shopt -s nullglob

  # State written by older versions (no extension) recorded only a tty and a
  # window id, which cannot be verified. Never act on it.
  for file in "$STATE_DIR"/*; do
    case "$file" in *.state|*.pid) continue ;; esac
    if [ -f "$file" ]; then
      rm -f "$file"
      echo "! discarded unverifiable state from an older version: ${file##*/}"
    fi
  done

  for file in "$STATE_DIR"/*.state; do
    found=1
    title="$(basename "$file" .state)"
    IFS='|' read -r pid lstart tty < "$file" || true
    rm -f "$file"

    if [ -z "${pid:-}" ] || ! kill -0 "$pid" 2>/dev/null; then
      echo "- $title: already gone"
      continue
    fi
    if [ "$(proc_start "$pid")" != "$lstart" ] || [ "$(proc_tty "$pid")" != "$tty" ]; then
      echo "- $title: pid $pid is no longer the shell we launched — left alone"
      continue
    fi
    if [[ "$ancestors" == *" $pid "* ]]; then
      echo "- $title: this command is running inside that window — left alone"
      continue
    fi

    # The window's shell's descendants are the services; stop those first,
    # then the shell itself. Nothing else on the tty is touched.
    victims="$(descendants "$pid" | tr '\n' ' ')"
    if [ -n "${victims// /}" ]; then
      # shellcheck disable=SC2086
      kill -TERM $victims 2>/dev/null || true
      sleep 1
      for p in $victims; do
        if kill -0 "$p" 2>/dev/null; then kill -KILL "$p" 2>/dev/null || true; fi
      done
    fi
    kill -HUP "$pid" 2>/dev/null || true
    sleep 0.3
    if kill -0 "$pid" 2>/dev/null; then kill -KILL "$pid" 2>/dev/null || true; fi

    close_window_by_tty "$tty"
    echo "✓ stopped: $title"
  done

  if [ "$found" -eq 0 ]; then
    echo "No sandbox windows recorded in $STATE_DIR — nothing to stop."
  fi
  return 0
}

# Only dispatch when executed, so the helpers can be sourced for testing.
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  case "${1:-start}" in
    start)   start_sandbox ;;
    stop)    stop_sandbox ;;
    restart) stop_sandbox; start_sandbox ;;
    *)
      echo "Usage: $0 [start|stop|restart]" >&2
      exit 2
      ;;
  esac
fi
