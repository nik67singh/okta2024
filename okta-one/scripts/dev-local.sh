#!/usr/bin/env bash
# =============================================================================
# dev-local.sh — One-command local bring-up for okta-one (full dev parity).
#
#   npm run dev:local            # bring up everything
#   npm run dev:local -- --seed  # also pull skill seed data from dev Aurora
#
# What this starts (one Docker Compose stack — mirrors okta-one-dev topology):
#   Pod: frontend       → http://localhost:3000   (Next.js, built from source)
#   Pod: api            → http://localhost:8000   (FastAPI middleware)
#   Pod: agent          → http://localhost:2024   (LangGraph dev runtime)
#   Pod: mcp-kendra     → http://localhost:8080   (kendra-mcp v1, ECR)
#   Pod: mcp-kendra-v2  → http://localhost:8082   (kendra-mcp v2, ECR — preferred)
#   Pod: mcp-servicenow → http://localhost:8084   (servicenow-mcp, ECR → dev SN)
#   Pod: mcp-workday    → http://localhost:8085   (workday-mcp, ECR → dev Workday)
#   Pod: mcp-websearch  → http://localhost:8081   (websearch_mcp_server, ECR)
#   Infra: redis        → localhost:6379
#   Infra: postgres     → localhost:5433  (pgvector, agent skills DB)
#
# All MCP servers target dev backends (dev ServiceNow, dev Workday, dev Kendra).
# Inbound JWT auth is disabled on every MCP container for local dev.
# After seeding, agent_tools.tool_server_url rows are rewritten to point to
# the local containers so the agent routes through local MCP pods.
#
# Prerequisites (one-time):
#   1. `make local-ada` — AWS SSO for both accounts (secrets come from
#      Secrets Manager; no .env files to create)
#   3. VPN connected (SWG) for dev Aurora access and AWS API calls
#
# Override any config variable via environment before running.
# =============================================================================
set -euo pipefail

# ── Config (override via env) ─────────────────────────────────────────────────
# AWS_PROFILE: use the env var if set, otherwise find the first profile in
# ~/.aws/config that targets account 814562774165 (the okta-bt-sre-platform-dev
# account). This makes the script work regardless of what the teammate named
# their SSO profile.
_detect_aws_profile() {
  # If already set by the env, honour it.
  [ -n "${AWS_PROFILE:-}" ] && { echo "$AWS_PROFILE"; return; }
  # Walk profiles in config file looking for the right account.
  local target_account="814562774165"
  while IFS= read -r line; do
    if [[ "$line" =~ ^\[profile\ (.+)\]$ ]]; then _prof="${BASH_REMATCH[1]}"; fi
    if [[ "$line" =~ sso_account_id && "$line" =~ $target_account ]]; then
      echo "$_prof"; return
    fi
  done < "${AWS_CONFIG_FILE:-$HOME/.aws/config}" 2>/dev/null
  # Fallback to the canonical name.
  echo "okta-bt-sre-platform-dev"
}
AWS_PROFILE="$(_detect_aws_profile)"
AWS_REGION="${AWS_REGION:-us-west-2}"
# App images (api, agent, frontend) live in the new account.
ECR_REGISTRY="${ECR_REGISTRY:-814562774165.dkr.ecr.us-west-2.amazonaws.com}"
# MCP server images still live in the old account (050752611625 / okta-bt-genai-infra-dev).
MCP_ECR_REGISTRY="${MCP_ECR_REGISTRY:-050752611625.dkr.ecr.us-west-2.amazonaws.com}"
_detect_mcp_aws_profile() {
  [ -n "${MCP_AWS_PROFILE:-}" ] && { echo "$MCP_AWS_PROFILE"; return; }
  local old_account="050752611625"
  local _prof=""
  while IFS= read -r line; do
    if [[ "$line" =~ ^\[profile\ (.+)\]$ ]]; then _prof="${BASH_REMATCH[1]}"; fi
    if [[ "$line" =~ sso_account_id && "$line" =~ $old_account ]]; then
      echo "$_prof"; return
    fi
  done < "${AWS_CONFIG_FILE:-$HOME/.aws/config}" 2>/dev/null
  echo "okta-bt-genai-infra-dev"
}
MCP_AWS_PROFILE="$(_detect_mcp_aws_profile)"
FASTEMBED_CACHE_PATH="${FASTEMBED_CACHE_PATH:-$HOME/.cache/fastembed}"
CA_BUNDLE="${CA_BUNDLE:-/tmp/okta-one-corp-ca.pem}"
# Same default as frontend/Dockerfile's ARG and cicd/ci.yaml's dev buildArgs —
# the "Try Dex on Slack" link and /slack/connected both read this at build
# time (NEXT_PUBLIC_*), but `next dev` below never goes through the
# Dockerfile, so it needs its own default or the link renders `app=undefined`.
NEXT_PUBLIC_SLACK_APP_ID="${NEXT_PUBLIC_SLACK_APP_ID:-A0C1WL5HPRS}"

DEV_DB_URL="${DEV_DB_URL:-}"

LOCAL_DB_URL="postgresql://agent:localdev@localhost:5433/agent"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPTS_DIR="$ROOT_DIR/scripts"
AGENT_DIR="$ROOT_DIR/backend/agent"
API_DIR="$ROOT_DIR/api"
COMPOSE_FILE="$SCRIPTS_DIR/docker-compose.local.yml"

DO_SEED=0
DETACH=0
for arg in "$@"; do
  case "$arg" in
    --seed)   DO_SEED=1 ;;
    --detach) DETACH=1 ;;   # start Next.js in the background and return the prompt
  esac
done
LOCALDEV_DIR="$ROOT_DIR/.localdev"
FRONTEND_LOG="$LOCALDEV_DIR/frontend.log"

# ── Pretty logging ────────────────────────────────────────────────────────────
c_blue=$'\033[36m'; c_green=$'\033[32m'; c_yellow=$'\033[33m'; c_red=$'\033[31m'; c_off=$'\033[0m'
step() { echo "${c_blue}▶ $*${c_off}"; }
ok()   { echo "${c_green}  ✓ $*${c_off}"; }
warn() { echo "${c_yellow}  ! $*${c_off}"; }
die()  { echo "${c_red}  ✗ $*${c_off}" >&2; exit 1; }

cd "$ROOT_DIR"

# ── 1. Tooling ────────────────────────────────────────────────────────────────
step "Checking required tools"
command -v docker  >/dev/null || die "docker not found — install Docker Desktop."
command -v uv      >/dev/null || die "uv not found — run: make install"
command -v aws     >/dev/null || die "aws not found — run: make install"
command -v psql    >/dev/null || die "psql not found — run: make install"
command -v npm     >/dev/null || die "npm not found — install Node.js 22.23.4+ and add it to PATH."
[ -d "$ROOT_DIR/node_modules" ] || die "npm dependencies not installed — run: make install"
ok "docker, uv, aws, psql present"

# ── 2. Docker daemon ──────────────────────────────────────────────────────────
step "Ensuring Docker is running"
if ! docker info >/dev/null 2>&1; then
  warn "Docker daemon not running — launching Docker Desktop…"
  open -a Docker || die "Could not launch Docker Desktop."
  for _ in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 2; done
  docker info >/dev/null 2>&1 || die "Docker did not become ready in time."
fi
ok "Docker is running"

# ── 3. Env files ──────────────────────────────────────────────────────────────
# No env files are needed: secrets come from Secrets Manager (step 8) and
# non-secret settings are committed in scripts/local/*.defaults.env.
# api/.env and backend/agent/.env are optional per-developer overrides.
step "Checking env files"
for _f in "$API_DIR/.env" "$AGENT_DIR/.env"; do
  [ -f "$_f" ] && warn "Using overrides from ${_f#$ROOT_DIR/}"
done
ok "Env files OK (none required)"

# ── 4. Host Python environment (model preparation + seed scripts) ────────────
# Reuse the repository environment instead of creating backend/agent/.venv.
# The application runtime still uses the Python version baked into Docker;
# this interpreter is only for host-side setup helpers.
step "Checking repository virtualenv"
ROOT_VENV="$ROOT_DIR/.venv"
HOST_PYTHON="$ROOT_VENV/bin/python"
_venv_setup_hint="$(cat <<MSG

  Fix it with:  make install
MSG
)"
if [ ! -d "$ROOT_VENV" ]; then
  die "Root virtualenv not found at $ROOT_VENV (the launcher only uses the repo-root .venv, not api/.venv or backend/agent/.venv).$_venv_setup_hint"
fi
if [ ! -x "$HOST_PYTHON" ]; then
  # Usually a venv whose base Python was upgraded or removed (e.g. brew upgrade).
  die "$ROOT_VENV exists but $HOST_PYTHON is missing or broken (points to: $(readlink "$HOST_PYTHON" 2>/dev/null || echo nothing)).$_venv_setup_hint"
fi
_venv_missing="$("$HOST_PYTHON" - <<'PY' 2>&1
import importlib
missing = []
for mod in ("fastembed", "psycopg", "spacy"):
    try:
        importlib.import_module(mod)
    except Exception as exc:
        missing.append(f"{mod} ({type(exc).__name__}: {exc})")
print("; ".join(missing))
PY
)" || _venv_missing="python failed to run: $_venv_missing"
[ -z "$_venv_missing" ] \
  || die "Root virtualenv at $ROOT_VENV cannot import: $_venv_missing$_venv_setup_hint"
ok "Using repository virtualenv ($HOST_PYTHON)"

# ── 5. Corp CA bundle ─────────────────────────────────────────────────────────
step "Ensuring corporate CA bundle"
if [ -d "$CA_BUNDLE" ]; then
  rmdir "$CA_BUNDLE" 2>/dev/null \
    || die "CA_BUNDLE path is a non-empty directory: $CA_BUNDLE"
  warn "Removed empty directory at CA bundle path: $CA_BUNDLE"
fi
if [ ! -s "$CA_BUNDLE" ]; then
  security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain > "$CA_BUNDLE" 2>/dev/null || true
  security find-certificate -a -p /Library/Keychains/System.keychain >> "$CA_BUNDLE" 2>/dev/null || true
  "$HOST_PYTHON" - "$CA_BUNDLE" <<'PY' || true
import certifi, sys
with open(sys.argv[1], 'a') as f:
    f.write('\n'); f.write(open(certifi.where()).read())
PY
fi
ok "CA bundle ready ($CA_BUNDLE)"

export AWS_CA_BUNDLE="$CA_BUNDLE" SSL_CERT_FILE="$CA_BUNDLE" REQUESTS_CA_BUNDLE="$CA_BUNDLE"
export AWS_PROFILE AWS_REGION FASTEMBED_CACHE_PATH

# Source DB for --seed. Fetch it only after configuring AWS CLI TLS.
# Can be overridden by setting DEV_DB_URL in the environment before running.
if [ -z "$DEV_DB_URL" ]; then
  _SECRET_ERR_FILE=$(mktemp)
  _DEV_SECRET=$(aws secretsmanager get-secret-value \
    --secret-id "okta-one/dev/db-app-team-credentials" \
    --profile "$AWS_PROFILE" --region "$AWS_REGION" \
    --query SecretString --output text 2>"$_SECRET_ERR_FILE" || true)
  if [ -n "$_DEV_SECRET" ]; then
    DEV_DB_URL=$(printf '%s' "$_DEV_SECRET" \
      | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['connection_strings']['agent'])" 2>"$_SECRET_ERR_FILE" || true)
  fi
  unset _DEV_SECRET
  # Keep the real error so die() below can show why the lookup failed.
  SECRET_LOOKUP_ERR=$(tail -n 3 "$_SECRET_ERR_FILE" | tr -d '\r')
  rm -f "$_SECRET_ERR_FILE"
fi

# ── 6. Model caches (fastembed + spaCy) — downloaded to host, mounted in container ──
step "Ensuring local spaCy model is cached"
mkdir -p "$FASTEMBED_CACHE_PATH"

# fastembed model is fetched in step 7c (needs the MCP-account AWS creds).

# spaCy model — download to agent/spacy_cache/ so Docker can mount it at
# /api/.cache/spacy/en_core_web_md (matching SPACY_MODEL_PATH in the container)
SPACY_CACHE_DIR="$AGENT_DIR/spacy_cache"
mkdir -p "$SPACY_CACHE_DIR"
if [ ! -d "$SPACY_CACHE_DIR/en_core_web_md" ]; then
  warn "Downloading spaCy en_core_web_md model…"
  # Ensure model is installed in the venv first
  if ! "$HOST_PYTHON" -c "import en_core_web_md" >/dev/null 2>&1; then
    "$HOST_PYTHON" -m spacy download en_core_web_md
  fi
  # Copy the model package into spacy_cache/ so Docker can mount it
  SPACY_PKG=$("$HOST_PYTHON" -c \
    'import en_core_web_md, pathlib; print(pathlib.Path(en_core_web_md.__file__).parent)')
  cp -r "$SPACY_PKG" "$SPACY_CACHE_DIR/en_core_web_md"
fi
ok "spaCy model cached at host path"

# ── 7. AWS credentials ────────────────────────────────────────────────────────
step "Checking AWS credentials ($AWS_PROFILE)"
if ! aws sts get-caller-identity --profile "$AWS_PROFILE" >/dev/null 2>&1; then
  warn "Not logged in — starting AWS SSO login…"
  aws sso login --profile "$AWS_PROFILE"
fi

# Confirm the active session targets the correct account.
# okta-one runs in 814562774165 (okta-bt-sre-platform-dev). Using a different
# account (e.g. the old okta-bt-genai-infra-dev / 050752611625) will cause ECR
# pulls, Secrets Manager lookups, and Bedrock calls to silently fail or 403.
_EXPECTED_ACCOUNT="814562774165"
_ACTUAL_ACCOUNT=$(aws sts get-caller-identity --profile "$AWS_PROFILE" \
  --query Account --output text 2>/dev/null)
if [ "$_ACTUAL_ACCOUNT" != "$_EXPECTED_ACCOUNT" ]; then
  die "$(cat <<MSG

  Wrong AWS account.

  Profile '$AWS_PROFILE' is authenticated against account $_ACTUAL_ACCOUNT
  but okta-one requires account $_EXPECTED_ACCOUNT (okta-bt-sre-platform-dev).

  To fix:
    1. Request access to account $_EXPECTED_ACCOUNT in Okta AWS SSO
       (ask SRE / #bt-sre-platform — role needed: DeveloperReadOnly or higher).
    2. Once access is granted, run:
         aws sso login --profile okta-bt-sre-platform-dev
    3. Re-run this script.

  If you already have access but your config is missing the profile, add it:
    ~/.aws/config should contain:
      [profile okta-bt-sre-platform-dev]
      sso_session   = okta-bt
      sso_account_id = $_EXPECTED_ACCOUNT
      sso_role_name  = DeveloperReadOnly
      region        = us-west-2
MSG
)"
fi

ok "AWS credentials valid (account $_ACTUAL_ACCOUNT)"

# Export temporary STS credentials from the SSO session so containers receive
# AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN directly.
# This avoids the ~/.aws profile lookup that breaks inside ECR images running
# as non-root users (where ~/.aws resolves to a different HOME than /root).
step "Exporting temporary AWS credentials for containers"
eval "$(aws configure export-credentials --profile "$AWS_PROFILE" --format env 2>/dev/null)" \
  || die "Could not export STS credentials — ensure the SSO session is active."
export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
ok "Temporary credentials exported (valid for this shell session)"

# Kendra is hosted in the old genai-infra account. Export that profile under
# MCP_AWS_* names so only Kendra MCP containers receive those credentials.
step "Checking Kendra MCP AWS credentials ($MCP_AWS_PROFILE)"
if ! aws sts get-caller-identity --profile "$MCP_AWS_PROFILE" >/dev/null 2>&1; then
  warn "Not logged in — starting AWS SSO login…"
  aws sso login --profile "$MCP_AWS_PROFILE"
fi

_MCP_EXPECTED_ACCOUNT="050752611625"
_MCP_ACTUAL_ACCOUNT=$(aws sts get-caller-identity --profile "$MCP_AWS_PROFILE" \
  --query Account --output text 2>/dev/null)
if [ "$_MCP_ACTUAL_ACCOUNT" != "$_MCP_EXPECTED_ACCOUNT" ]; then
  die "Profile '$MCP_AWS_PROFILE' targets account $_MCP_ACTUAL_ACCOUNT; Kendra requires $_MCP_EXPECTED_ACCOUNT."
fi

_mcp_aws_exports=$(aws configure export-credentials \
  --profile "$MCP_AWS_PROFILE" --format env 2>/dev/null) \
  || die "Could not export Kendra MCP credentials — ensure the SSO session is active."
eval "$(printf '%s\n' "$_mcp_aws_exports" | sed 's/^export AWS_/export MCP_AWS_/')"
unset _mcp_aws_exports
export MCP_AWS_ACCESS_KEY_ID MCP_AWS_SECRET_ACCESS_KEY MCP_AWS_SESSION_TOKEN
ok "Kendra MCP credentials exported (account $_MCP_ACTUAL_ACCOUNT)"

# ── 7c. fastembed model cache ─────────────────────────────────────────────────
# Huggingface downloads fail behind the corporate TLS proxy, so the model comes
# from a pre-built zip in S3 (MCP account). It is fetched once into
# $FASTEMBED_CACHE_PATH (mounted read-only into the agent container) and then
# verified with HF_HUB_OFFLINE=1 so nothing ever calls Huggingface.
FASTEMBED_S3_URI="${FASTEMBED_S3_URI:-s3://tdi-ai-engineering-artifacts/fastembed.zip}"
step "Ensuring fastembed model is cached ($FASTEMBED_CACHE_PATH)"
_fastembed_ready() {
  HF_HUB_OFFLINE=1 FASTEMBED_CACHE_PATH="$FASTEMBED_CACHE_PATH" "$HOST_PYTHON" - >/dev/null 2>&1 <<'PY'
from fastembed import TextEmbedding
list(TextEmbedding("sentence-transformers/all-MiniLM-L6-v2").embed(["warmup"]))
PY
}
if _fastembed_ready; then
  ok "fastembed model already cached"
else
  warn "fastembed model not cached — downloading $FASTEMBED_S3_URI"
  _fe_tmp="$(mktemp -d)"
  aws s3 cp "$FASTEMBED_S3_URI" "$_fe_tmp/fastembed.zip" \
    --profile "$MCP_AWS_PROFILE" --region "$AWS_REGION" --only-show-errors \
    || die "Could not download $FASTEMBED_S3_URI with profile $MCP_AWS_PROFILE."
  # The zip has a top-level fastembed/ directory; merge its contents into the cache.
  unzip -q -o "$_fe_tmp/fastembed.zip" -x '__MACOSX/*' -d "$_fe_tmp"
  mkdir -p "$FASTEMBED_CACHE_PATH"
  cp -R "$_fe_tmp/fastembed/." "$FASTEMBED_CACHE_PATH/"
  rm -rf "$_fe_tmp"
  _fastembed_ready || die "fastembed model still not loadable from $FASTEMBED_CACHE_PATH after extracting the S3 zip."
  ok "fastembed model downloaded from S3"
fi

# ── 8. Pre-fetch MCP required secrets from Secrets Manager ───────────────────
# The servicenow and workday MCP containers crash at startup if their
# required env vars are missing — they don't do lazy Secrets Manager loading.
# We fetch them here and inject them as env vars into the compose stack.
#
# New account (814562774165) consolidates config into ai-platform-internal/dev/okta-one/api
# (JSON secret). The old per-resource secrets no longer exist in this account.
step "Fetching MCP server secrets from Secrets Manager"

# Single fetch — JSON secret containing ServiceNow instance, Workday, and resource indicators.
_api_config_raw=$(aws secretsmanager get-secret-value \
  --secret-id "ai-platform-internal/dev/okta-one/api" \
  --profile "$AWS_PROFILE" --region "$AWS_REGION" \
  --query SecretString --output text 2>/dev/null || true)
_parse_api_val() {
  echo "$_api_config_raw" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('$1',''))" 2>/dev/null || true
}

# servicenow-mcp: SN_INSTANCE from consolidated secret.
# SERVICENOW_INSTANCE is stored as full URL ("https://xxx.service-now.com") — extract subdomain only.
# The MCP server builds "https://{SN_INSTANCE}.service-now.com/..." internally.
export SN_INSTANCE="${SN_INSTANCE:-$(echo "$_api_config_raw" | python3 -c \
  "import json,sys,re; u=json.load(sys.stdin).get('SERVICENOW_INSTANCE',''); h=re.sub(r'^https?://','',u).rstrip('/'); print(h.replace('.service-now.com',''))" 2>/dev/null || true)}"

# Catalog credentials still live in the old account (050752611625) — fetch with MCP_AWS_PROFILE.
_sn_catalog_raw=$(aws secretsmanager get-secret-value \
  --secret-id "servicenow-mcp/catalog-creds" \
  --profile "$MCP_AWS_PROFILE" --region "$AWS_REGION" \
  --query SecretString --output text 2>/dev/null || true)
export SN_CATALOG_USER="${SN_CATALOG_USER:-$(echo "$_sn_catalog_raw" | python3 -c \
  "import json,sys; d=json.load(sys.stdin); print(d.get('SN_CATALOG_USER',''))" 2>/dev/null || true)}"
export SN_CATALOG_PASSWORD="${SN_CATALOG_PASSWORD:-$(echo "$_sn_catalog_raw" | python3 -c \
  "import json,sys; d=json.load(sys.stdin); print(d.get('SN_CATALOG_PASSWORD',''))" 2>/dev/null || true)}"

[ -n "$SN_INSTANCE" ] && ok "ServiceNow secrets loaded (SN_INSTANCE=$SN_INSTANCE)" \
  || warn "SN_INSTANCE not found — mcp-servicenow will not start. Set SN_INSTANCE manually."

# workday-mcp: all fields now in the consolidated JSON secret.
export WORKDAY_TENANT="${WORKDAY_TENANT:-$(_parse_api_val WORKDAY_TENANT)}"
_wd_host="$(_parse_api_val WORKDAY_API_HOST)"
export WORKDAY_API_HOST="${WORKDAY_API_HOST:-$_wd_host}"
export WORKDAY_BASE_URL="${WORKDAY_BASE_URL:-${_wd_host:+https://$_wd_host}}"

[ -n "$WORKDAY_TENANT" ] && ok "Workday secrets loaded (WORKDAY_TENANT=$WORKDAY_TENANT)" \
  || warn "WORKDAY_TENANT not found — mcp-workday will not start correctly."

# Connector STS resource indicators for the API — also in the consolidated secret.
# Inject the real dev values so POST /api/v1/connectors/{id}/link returns 200 instead of 502.
export WORKDAY_RESOURCE_INDICATOR="${WORKDAY_RESOURCE_INDICATOR:-$(_parse_api_val WORKDAY_RESOURCE_INDICATOR)}"
export SERVICENOW_RESOURCE_INDICATOR="${SERVICENOW_RESOURCE_INDICATOR:-$(_parse_api_val SERVICENOW_RESOURCE_INDICATOR)}"

[ -n "$WORKDAY_RESOURCE_INDICATOR" ] && ok "Connector resource indicators loaded" \
  || warn "WORKDAY_RESOURCE_INDICATOR not found — connector linking will 502."

# App secrets, shared with deployed dev, so nobody has to create a .env file.
# A non-empty value in the optional api/.env or backend/agent/.env still wins
# (compose's environment: block passes these).
_agent_config_raw=$(aws secretsmanager get-secret-value \
  --secret-id "ai-platform-internal/dev/okta-one/agent" \
  --profile "$AWS_PROFILE" --region "$AWS_REGION" \
  --query SecretString --output text 2>/dev/null || true)
_json_val() {  # $1 = raw JSON secret, $2 = key; dicts are re-serialised as JSON
  echo "$1" | python3 -c "import json,sys; v=json.load(sys.stdin).get('$2',''); print(v if isinstance(v,str) else json.dumps(v))" 2>/dev/null || true
}
_file_val() {  # $1 = env file, $2 = key; last definition wins, like compose
  local val
  val=$(grep -E "^$2=" "$1" 2>/dev/null | tail -1 | cut -d= -f2- || true)
  # Strip outer quotes if present (handles both "..." and '...')
  val="${val%\"}"
  val="${val#\"}"
  val="${val%\'}"
  val="${val#\'}"
  echo "$val"
}
_shared_secret() {  # $1 = var, $2 = env file, $3 = raw JSON secret, $4 = secret name (for messages)
  local val
  val="$(_file_val "$2" "$1")"
  if [ -n "${val//[[:space:]]/}" ]; then
    ok "$1 from ${2#$ROOT_DIR/}"
  else
    val="$(_json_val "$3" "$1")"
    [ -n "$val" ] || die "$1 not found in $4 — set it in ${2#$ROOT_DIR/} and re-run."
    ok "$1 from Secrets Manager ($4)"
  fi
  export "$1"="$val"
}
# The dev Okta web app allows http://localhost:3000/api/auth/callback, so local
# login uses the same app and session keys as deployed dev.
for _k in OKTA_CLIENT_ID OKTA_CLIENT_SECRET OKTA_PRIVATE_JWK OKTA_PRINCIPAL_ID \
          OKTA_AGENT_PRIVATE_JWK SESSION_SECRET TOKEN_SECRET; do
  _shared_secret "$_k" "$API_DIR/.env" "$_api_config_raw" "ai-platform-internal/dev/okta-one/api"
done
_shared_secret LANGSMITH_API_KEY "$AGENT_DIR/.env" "$_agent_config_raw" "ai-platform-internal/dev/okta-one/agent"

# Bedrock guardrail — same id/version deployed dev uses, so local never drifts
# when a new guardrail version is published. Override both in backend/agent/.env.
_gr_secret="okta-one/dev/agent/bedrock-guardrails-config"
if [ -n "$(_file_val "$AGENT_DIR/.env" GUARDRAIL_VERSION | tr -d '[:space:]')" ]; then
  export GUARDRAIL_IDENTIFIER="$(_file_val "$AGENT_DIR/.env" GUARDRAIL_IDENTIFIER)"
  export GUARDRAIL_VERSION="$(_file_val "$AGENT_DIR/.env" GUARDRAIL_VERSION)"
  ok "Guardrail from backend/agent/.env (version $GUARDRAIL_VERSION)"
else
  _gr_raw=$(aws secretsmanager get-secret-value --secret-id "$_gr_secret" \
    --profile "$AWS_PROFILE" --region "$AWS_REGION" \
    --query SecretString --output text 2>/dev/null || true)
  _gr_id="$(_json_val "$_gr_raw" BEDROCK_GUARDRAIL_ID)"
  export GUARDRAIL_VERSION="$(_json_val "$_gr_raw" BEDROCK_GUARDRAIL_VERSION)"
  [ -n "$_gr_id" ] && [ -n "$GUARDRAIL_VERSION" ] \
    || die "Guardrail id/version not found in $_gr_secret — set GUARDRAIL_IDENTIFIER and GUARDRAIL_VERSION in backend/agent/.env and re-run."
  export GUARDRAIL_IDENTIFIER="arn:aws:bedrock:$AWS_REGION:$_EXPECTED_ACCOUNT:guardrail/$_gr_id"
  ok "Guardrail from Secrets Manager ($_gr_id, version $GUARDRAIL_VERSION)"
fi

# ── 9. ECR login — new account (app images: api, agent, frontend) ─────────────
step "Logging in to ECR ($ECR_REGISTRY)"
aws ecr get-login-password --profile "$AWS_PROFILE" --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "$ECR_REGISTRY" 2>&1 | grep -v "^WARNING" || true
ok "ECR login complete ($ECR_REGISTRY)"

# ── 9b. ECR login — old account (MCP server images) ──────────────────────────
# MCP servers (kendra, servicenow, workday, websearch) are still built and
# published from the ai-agents repo into the old account's ECR (050752611625).
step "Logging in to MCP ECR ($MCP_ECR_REGISTRY) using profile $MCP_AWS_PROFILE"
aws ecr get-login-password --profile "$MCP_AWS_PROFILE" --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "$MCP_ECR_REGISTRY" 2>&1 | grep -v "^WARNING" || true
ok "MCP ECR login complete ($MCP_ECR_REGISTRY)"

# ── 9a. Minimal AWS config for the agent container ───────────────────────────
# The agent image has no ~/.aws directory. botocore raises ProfileNotFound when
# AWS_PROFILE is set to a name that isn't in any config file — even when explicit
# AWS_ACCESS_KEY_ID/SECRET/TOKEN env vars are present. We write a stub config
# with the correct profile entry (no credentials — those come from env vars).
mkdir -p "$SCRIPTS_DIR/.aws-local"
cat > "$SCRIPTS_DIR/.aws-local/config" << AWSCFG
[profile $AWS_PROFILE]
region = $AWS_REGION

[default]
region = $AWS_REGION
AWSCFG
ok "Minimal AWS config written for agent container"

# ── 9. Stop legacy infra stacks (prevent port conflicts) ─────────────────────
# The old dev-local.sh started Redis via api/docker-compose.yml and Postgres
# via backend/agent/docker-compose.yml. If those containers are still running
# they own ports 6379 and 5433, which the new unified compose tries to bind.
step "Stopping legacy infra stacks (if running)"
docker compose -f "$API_DIR/docker-compose.yml"   down 2>/dev/null || true
docker compose -f "$AGENT_DIR/docker-compose.yml" down 2>/dev/null || true
ok "Legacy stacks stopped"

# ── 10. Start full stack ──────────────────────────────────────────────────────
step "Starting full stack via Docker Compose (all pods)"

# Clear native processes left by an interrupted or older local-dev run. This
# targets only this workspace's Next lock and exact Compose log command.
bash "$SCRIPTS_DIR/stop-local.sh" --host-only

# Build application images from local source (frontend runs natively for HMR)
docker compose -f "$COMPOSE_FILE" build --parallel api agent

# Pull MCP server images from ECR
docker compose -f "$COMPOSE_FILE" pull \
  mcp-kendra mcp-kendra-v2 mcp-servicenow mcp-workday mcp-websearch

# Stop the frontend container if it's running from a previous stack run.
# next dev runs natively below and needs port 3000 free.
docker compose -f "$COMPOSE_FILE" stop frontend 2>/dev/null || true
docker compose -f "$COMPOSE_FILE" rm -f frontend 2>/dev/null || true

# Bring backend services up (detached — frontend runs natively below).
# --remove-orphans cleans up any containers from a previous partial run.
docker compose -f "$COMPOSE_FILE" up -d --remove-orphans \
  redis postgres api agent \
  mcp-kendra mcp-kendra-v2 mcp-servicenow mcp-workday mcp-websearch

ok "All containers started (detached)"

# ── 11. Wait for postgres to be ready ─────────────────────────────────────────
step "Waiting for local postgres to accept connections"
for i in $(seq 1 30); do
  docker exec okta-one-local-db pg_isready -U agent >/dev/null 2>&1 && break
  sleep 2
done
docker exec okta-one-local-db pg_isready -U agent >/dev/null 2>&1 \
  || die "Postgres did not become ready in time."
ok "Postgres ready (:5433)"

# ── 11. Skills schema ─────────────────────────────────────────────────────────
step "Ensuring skills schema on the local DB"
if [ -n "$(psql "$LOCAL_DB_URL" -tAc "SELECT to_regclass('public.skill');" 2>/dev/null | tr -d '[:space:]')" ]; then
  # Tables exist — but views may be stale if create_skills_schema.sql changed.
  # Ensure columns referenced by the views exist before refreshing them, so
  # existing DBs created before a column was added don't cause view refresh to fail.
  psql "$LOCAL_DB_URL" -v ON_ERROR_STOP=1 -q <<'SQL'
DO $$ BEGIN ALTER TABLE skill_category ADD COLUMN priority INTEGER; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE skill ADD COLUMN a2a_config JSONB; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'utterance_type_enum') THEN
        CREATE TYPE utterance_type_enum AS ENUM ('utterance', 'topic');
    END IF;
END $$;
SQL
  # Always re-apply CREATE OR REPLACE VIEW statements so view columns stay in sync.
  python3 - "$AGENT_DIR/scripts/create_skills_schema.sql" "$LOCAL_DB_URL" <<'PY'
import re, subprocess, sys
sql = open(sys.argv[1]).read()
match = re.search(r'(CREATE OR REPLACE VIEW .+)', sql, re.DOTALL)
if match:
    subprocess.run(
        ["psql", sys.argv[2], "-v", "ON_ERROR_STOP=1", "-q", "-c", match.group(1)],
        check=True
    )
PY
  ok "Schema already present (views refreshed)"
else
  psql "$LOCAL_DB_URL" -v ON_ERROR_STOP=1 -q -f "$AGENT_DIR/scripts/create_skills_schema.sql"
  ok "Schema applied"
fi

# Apply schema columns added after the original create_skills_schema.sql was
# Auto-sync schema: compare dev Aurora column definitions against the local DB
# and add any missing columns — no manual patch list to maintain.
step "Applying schema patches (auto-sync from dev Aurora)"
if [ -n "${DEV_DB_URL:-}" ]; then
  "$HOST_PYTHON" - "$DEV_DB_URL" "$LOCAL_DB_URL" <<'PY'
"""
Compare dev Aurora column definitions against local Postgres.
For every column that exists in dev but not in local, emit an
idempotent ALTER TABLE ADD COLUMN and apply it to local.

Constraint expressions (CHECK, DEFAULT) are not replicated — we just
add the column as nullable so INSERTs succeed. The app always sets real
values; the local DB only needs structural compatibility.
"""
import sys, re
try:
    import psycopg
except ImportError:
    print("  ! psycopg not available — skipping auto-sync, falling back to static patches")
    sys.exit(0)

dev_url, local_url = sys.argv[1], sys.argv[2]

TABLES = [
    "agent_tools", "documentcollections", "kendraindex", "kendradatasources",
    "skill_category", "skill", "skill_tool_config", "skill_utterance",
]

def get_columns(conn, tables):
    """Return {table: {col: (data_type, maxlen, udt_name)}} for the given tables."""
    placeholders = ",".join(["%s"] * len(tables))
    with conn.cursor() as cur:
        cur.execute(f"""
            SELECT table_name, column_name, data_type, character_maximum_length, udt_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name IN ({placeholders})
            ORDER BY table_name, ordinal_position
        """, tables)
        result = {}
        for table, col, dtype, maxlen, udt_name in cur.fetchall():
            result.setdefault(table, {})[col] = (dtype, maxlen, udt_name)
    return result

def pg_type(dtype, maxlen, udt_name):
    """Map information_schema data_type back to a usable Postgres type."""
    if dtype == "character varying":
        return f"VARCHAR({maxlen})" if maxlen else "TEXT"
    if dtype == "character":
        return f"CHAR({maxlen})" if maxlen else "CHAR"
    if dtype.upper() == "USER-DEFINED":
        # Enum or other user-defined type — use the actual type name directly.
        return udt_name
    mapping = {
        "integer": "INTEGER", "bigint": "BIGINT", "smallint": "SMALLINT",
        "boolean": "BOOLEAN", "text": "TEXT", "jsonb": "JSONB", "json": "JSON",
        "uuid": "UUID", "timestamp without time zone": "TIMESTAMP",
        "timestamp with time zone": "TIMESTAMPTZ", "date": "DATE",
        "numeric": "NUMERIC", "double precision": "DOUBLE PRECISION",
        "real": "REAL", "bytea": "BYTEA",
    }
    return mapping.get(dtype, dtype.upper())

try:
    dev_conn   = psycopg.connect(dev_url,   connect_timeout=10)
    local_conn = psycopg.connect(local_url, connect_timeout=10)
except Exception as e:
    print(f"  ! Schema auto-sync: could not connect ({e}) — skipping")
    sys.exit(0)

dev_cols   = get_columns(dev_conn,   TABLES)
local_cols = get_columns(local_conn, TABLES)

dev_conn.close()

alters = []
for table in TABLES:
    dev_table   = dev_cols.get(table, {})
    local_table = local_cols.get(table, {})
    for col, (dtype, maxlen, udt_name) in dev_table.items():
        if col not in local_table:
            pg_t = pg_type(dtype, maxlen, udt_name)
            alters.append(
                f"DO $$ BEGIN ALTER TABLE {table} ADD COLUMN {col} {pg_t}; "
                f"EXCEPTION WHEN duplicate_column THEN NULL; END $$;"
            )

# Always ensure category_id is nullable (dev source has draft skills with NULL).
alters.append(
    "DO $$ BEGIN ALTER TABLE skill ALTER COLUMN category_id DROP NOT NULL; "
    "EXCEPTION WHEN others THEN NULL; END $$;"
)

if not alters:
    print("  Schema already in sync — no new columns to add")
    local_conn.close()
    sys.exit(0)

print(f"  Adding {len(alters)-1} missing column(s):")
with local_conn.cursor() as cur:
    for stmt in alters:
        col_match = re.search(r'ADD COLUMN (\w+)', stmt)
        tbl_match = re.search(r'ALTER TABLE (\w+)', stmt)
        if col_match and tbl_match:
            print(f"    + {tbl_match.group(1)}.{col_match.group(1)}")
        cur.execute(stmt)
local_conn.commit()
local_conn.close()
print("  Schema sync complete")
PY
  ok "Schema patches applied (auto-sync)"
else
  # No DEV_DB_URL — fall back to static patches for offline / first-run
  warn "DEV_DB_URL not set — applying static schema patches"
  psql "$LOCAL_DB_URL" -v ON_ERROR_STOP=1 -q <<'SQL'
DO $$ BEGIN ALTER TABLE agent_tools ADD COLUMN status TEXT NOT NULL DEFAULT 'active'; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE agent_tools ADD COLUMN hitl_rules JSONB NOT NULL DEFAULT '[]'; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE skill ADD COLUMN a2a_config JSONB; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE skill ADD COLUMN allow_ask_user BOOLEAN NOT NULL DEFAULT true; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE skill ADD COLUMN collection_source VARCHAR(20); EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE skill ALTER COLUMN category_id DROP NOT NULL; EXCEPTION WHEN others THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE skill_tool_config ADD COLUMN requires_hitl BOOLEAN NOT NULL DEFAULT false; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
DO $$ BEGIN ALTER TABLE skill_category ADD COLUMN priority INTEGER; EXCEPTION WHEN duplicate_column THEN NULL; END $$;
SQL
  ok "Schema patches applied (static fallback)"
fi

# ── 12. Seed skill data from dev Aurora (requires VPN) ───────────────────────
# Runs with --seed, and automatically on a fresh machine whose local DB has no
# skills — otherwise the agent can only give generic fallback answers.
if [ "$DO_SEED" != "1" ] && ! psql "$LOCAL_DB_URL" -tAc "SELECT 1 FROM skill LIMIT 1;" 2>/dev/null | grep -q 1; then
  warn "Local DB has no skills — seeding from dev Aurora (first run)."
  DO_SEED=1
fi
if [ "$DO_SEED" = "1" ]; then
  if [ -n "$DEV_DB_URL" ]; then
    step "Seeding skill data from new dev Aurora (DEV_DB_URL)"
  else
    die "Could not read the dev Aurora URL from Secrets Manager (okta-one/dev/db-app-team-credentials).
  Check that the VPN is connected and profile $AWS_PROFILE can read that secret, then re-run.
  To use a different source DB, export DEV_DB_URL first (template: scripts/seed.env.sample).
  Underlying error: ${SECRET_LOOKUP_ERR:-<none — secret fetched but 'connection_strings.agent' was missing/empty>}"
  fi
  ( cd "$AGENT_DIR"
    USE_LOCAL_DB= DATABASE_URI="$DEV_DB_URL" DB_HOST="" DB_SECRET_NAME="" \
      PYTHONPATH=. "$HOST_PYTHON" scripts/local/generate_seed.py
  )
  psql "$LOCAL_DB_URL" -v ON_ERROR_STOP=1 -q -f "$AGENT_DIR/scripts/local/seed_data.sql"
  ok "Seed data applied ($(psql "$LOCAL_DB_URL" -tAc "SELECT count(*) FROM skill WHERE status = 'active' AND deleted_at IS NULL;") active skills)"
fi

# ── 13. Rewrite agent_tools MCP URLs to local containers ──────────────────────
# After seeding, the agent_tools table has URLs pointing to the dev cluster mesh
# (http://mcp.okta-one-dev.atko.ai/*) or the old ALB
# (http://internal-enhanced-kendra-mcp-alb-*). Rewrite them to the local
# container hostnames so the agent routes to the local MCP pods.
step "Rewriting agent_tools.tool_server_url to local MCP containers"
psql "$LOCAL_DB_URL" -v ON_ERROR_STOP=1 -q <<'SQL'
UPDATE agent_tools
SET tool_server_url = CASE
  WHEN tool_server_url LIKE '%/kendra/v2/mcp%'   THEN 'http://mcp-kendra-v2:8080/kendra/v2/mcp'
  WHEN tool_server_url LIKE '%/kendra/mcp%'       THEN 'http://mcp-kendra:8080/kendra/mcp'
  -- servicenow-mcp runs via uvicorn with mcp.http_app(path="/servicenow/mcp") —
  -- the Okta JWT middleware is only active on this app (not _mcp.run()).
  WHEN tool_server_url LIKE '%/servicenow/mcp%'   THEN 'http://mcp-servicenow:8084/servicenow/mcp'
  WHEN tool_server_url LIKE '%/workday/mcp%'      THEN 'http://mcp-workday:8085/workday/mcp'
  WHEN tool_server_url LIKE '%/websearch/mcp%'    THEN 'http://mcp-websearch:8081/websearch/mcp'
  ELSE tool_server_url
END
WHERE tool_server_url LIKE '%/kendra/%'
   OR tool_server_url LIKE '%/servicenow/%'
   OR tool_server_url LIKE '%/workday/%'
   OR tool_server_url LIKE '%/websearch/%';
SQL
ok "agent_tools URLs rewritten to local containers"

# ── 14. Wait for application health checks ────────────────────────────────────
step "Waiting for services to become healthy (this may take up to 2 minutes)"
wait_healthy() {
  local name="$1" url="$2" retries="${3:-20}"
  for i in $(seq 1 "$retries"); do
    if curl -sf "$url" >/dev/null 2>&1; then
      ok "$name is up ($url)"
      return 0
    fi
    sleep 3
  done
  warn "$name did not pass health check at $url — check: docker logs $name"
}
wait_healthy "api"            "http://localhost:8000/api/v1/health"
wait_healthy "agent"          "http://localhost:2024/ok"
wait_healthy "mcp-kendra"     "http://localhost:8080/kendra/health"
wait_healthy "mcp-kendra-v2"  "http://localhost:8082/kendra/v2/health"
wait_healthy "mcp-servicenow" "http://localhost:8084/servicenow/health"
wait_healthy "mcp-workday"    "http://localhost:8085/workday/health"
wait_healthy "mcp-websearch"  "http://localhost:8081/health"

# ── 15. Summary ───────────────────────────────────────────────────────────────
cat <<BANNER

${c_green}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  okta-one local stack is running (full dev parity)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${c_off}

  Frontend (next dev, HMR)  http://localhost:3000
  API (FastAPI)             http://localhost:8000/docs
  Agent (LangGraph)  http://localhost:2024 / LangSmith Studio

  MCP servers (dev backends, auth disabled locally):
    kendra v1      http://localhost:8080/kendra/mcp
    kendra v2      http://localhost:8082/kendra/v2/mcp
    servicenow     http://localhost:8084/servicenow/mcp
    workday        http://localhost:8085/workday/mcp
    websearch      http://localhost:8081/websearch/mcp

  Dex MCP endpoint (Okta OAuth):
    dex            http://localhost:8000/mcp

  Useful commands:
    docker compose -f scripts/docker-compose.local.yml logs -f
    docker compose -f scripts/docker-compose.local.yml logs -f agent
    docker compose -f scripts/docker-compose.local.yml down

  Stop frontend/logs:  Ctrl+C (foreground) · make local-logs to follow (detached)
  Stop all containers: make local-down

BANNER

# ── 16. Start Next.js dev server (native, for HMR) ───────────────────────────
step "Starting Next.js dev server (native — http://localhost:3000)"
if [ "$DETACH" = "1" ]; then
  # Detached: run next dev in its own session so it survives this shell, and
  # write its output to .localdev/frontend.log. stop-local.sh finds it via the
  # .next/dev/lock file, so `make local-down` stops it.
  mkdir -p "$LOCALDEV_DIR"
  cd "$ROOT_DIR/frontend"
  nohup env API_INTERNAL_URL="http://localhost:8000" COOKIE_DOMAIN="" \
    npm run dev > "$FRONTEND_LOG" 2>&1 < /dev/null &
  _fe_pid=$!
  for _ in $(seq 1 60); do
    curl -s -o /dev/null http://localhost:3000/ && break
    kill -0 "$_fe_pid" 2>/dev/null || die "Next.js exited during startup — see ${FRONTEND_LOG#$ROOT_DIR/}"
    sleep 1
  done
  curl -s -o /dev/null http://localhost:3000/ \
    || die "Next.js did not answer on http://localhost:3000 — see ${FRONTEND_LOG#$ROOT_DIR/}"
  ok "Frontend running in the background (log: ${FRONTEND_LOG#$ROOT_DIR/})"
  echo
  echo "  Follow logs:  make local-logs        Stop everything:  make local-down"
  exit 0
fi
# Tail Docker backend logs in the background so they stay visible alongside
# the Next.js output. Killed automatically when this shell exits.
docker compose -f "$COMPOSE_FILE" logs -f --tail=20 \
  api agent mcp-kendra mcp-kendra-v2 mcp-servicenow mcp-workday mcp-websearch &
DOCKER_LOGS_PID=$!
cleanup_local_logs() {
  kill "$DOCKER_LOGS_PID" 2>/dev/null || true
  wait "$DOCKER_LOGS_PID" 2>/dev/null || true
}
trap cleanup_local_logs EXIT INT TERM

# Run next dev with env vars pointing at the local Docker stack.
cd "$ROOT_DIR/frontend"
env \
  API_INTERNAL_URL="http://localhost:8000" \
  COOKIE_DOMAIN="" \
  NEXT_PUBLIC_SLACK_APP_ID="$NEXT_PUBLIC_SLACK_APP_ID" \
  npm run dev
