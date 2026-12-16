#!/usr/bin/env bash
# =============================================================================
# install-local.sh — one-time host dependencies for `make local-up`.
#
#   make install
#
# Installs what the launcher needs on the host (the app itself runs in Docker):
#   - brew tools: uv, awscli, libpq (psql)
#   - npm workspaces (api, frontend, npm_libs/*) at the repo root
#   - root .venv (Python 3.12) with the agent requirements + observability lib
#
# Safe to re-run: anything already installed and healthy is left alone.
# A broken .venv (missing packages, or base Python removed by a brew upgrade)
# is rebuilt.
# =============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT_VENV="$ROOT_DIR/.venv"
HOST_PYTHON="$ROOT_VENV/bin/python"

c_blue=$'\033[36m'; c_green=$'\033[32m'; c_yellow=$'\033[33m'; c_red=$'\033[31m'; c_off=$'\033[0m'
step() { echo "${c_blue}▶ $*${c_off}"; }
ok()   { echo "${c_green}  ✓ $*${c_off}"; }
warn() { echo "${c_yellow}  ! $*${c_off}"; }
die()  { echo "${c_red}  ✗ $*${c_off}" >&2; exit 1; }

cd "$ROOT_DIR"

# ── 1. brew tools ─────────────────────────────────────────────────────────────
step "Checking brew tools"
command -v brew >/dev/null || die "Homebrew not found — install it from https://brew.sh and re-run."
_brew_missing=()
command -v uv   >/dev/null || _brew_missing+=(uv)
command -v aws  >/dev/null || _brew_missing+=(awscli)
command -v psql >/dev/null || _brew_missing+=(libpq)
if [ "${#_brew_missing[@]}" -gt 0 ]; then
  warn "Installing: ${_brew_missing[*]}"
  brew install "${_brew_missing[@]}"
fi
if ! command -v psql >/dev/null; then
  # libpq is keg-only, so psql is not on PATH until linked.
  brew link --force libpq >/dev/null
fi
command -v psql >/dev/null || die "psql still not on PATH — add $(brew --prefix)/bin to PATH and re-run."
ok "uv, aws, psql present"

command -v docker >/dev/null || warn "docker not found — install Docker Desktop before 'make local-up'."
command -v npm    >/dev/null || die "npm not found — install Node.js 22.23.4+ (e.g. via nvm) and re-run."
# frontend/package.json engines: node >=22.23.4
node -e 'const [a,b,c]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&(b>23||(b===23&&c>=4)))?0:1)' \
  || die "Node.js 22.23.4+ is required, found $(node --version) — switch versions (e.g. nvm use 22) and re-run."

# ── 2. npm workspaces ─────────────────────────────────────────────────────────
step "Installing npm dependencies"
if ! npm install --no-audit --no-fund; then
  die "npm install failed. If it is an Artifactory auth error, run:
    export NPM_TOKEN=\"\$(ocm auth artifactory)\"
    npm config set //artifactory.es.atko.services/artifactory/api/npm/npm-okta-master/:_authToken \"\$NPM_TOKEN\"
    npm config set //artifactory.es.atko.services/artifactory/api/npm/npm-okta-master/:always-auth true
  then re-run 'make install'."
fi
ok "npm dependencies installed"

# ── 3. Root .venv ─────────────────────────────────────────────────────────────
step "Ensuring root virtualenv ($ROOT_VENV)"
_venv_ok() {
  [ -x "$HOST_PYTHON" ] && "$HOST_PYTHON" -c 'import fastembed, psycopg, spacy, observability' >/dev/null 2>&1
}
if _venv_ok; then
  ok "Root .venv already healthy"
else
  if [ -e "$ROOT_VENV" ] || [ -L "$ROOT_VENV" ]; then
    # Generated and gitignored, so it is safe to replace. `uv venv --clear`
    # refuses dirs without pyvenv.cfg, hence rm.
    warn "Existing .venv is broken or incomplete — rebuilding it."
    rm -rf "$ROOT_VENV"
  fi
  uv venv "$ROOT_VENV" --python 3.12
  uv pip install --python "$HOST_PYTHON" -r backend/agent/requirements.txt
  uv pip install --python "$HOST_PYTHON" -e libs/python/observability
  _venv_ok || die "Root .venv still cannot import fastembed, psycopg, spacy and observability after install."
  ok "Root .venv ready"
fi

echo
echo "Done. Next: make local-ada, then make local-up."
