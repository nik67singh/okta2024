#!/bin/bash

# =============================================================================
# AI Testing Framework — AWS Login & Environment Setup
# =============================================================================
# Usage:
#   source ./scripts/aws_login.sh                         # interactive (prompts for profile)
#   source ./scripts/aws_login.sh --profile <AWS_PROFILE>  # non-interactive
#   source ./scripts/aws_login.sh --profile <AWS_PROFILE> --ssm-tunnel  # + RDS tunnel
#   ./scripts/aws_login.sh --profile <AWS_PROFILE>         # login only (no shell export persistence)
#
# This script:
#   1. Authenticates via AWS SSO
#   2. Verifies credentials with STS
#   3. Optionally opens an SSM port-forward tunnel to the RDS database
# =============================================================================

set -euo pipefail

# ── Defaults ──────────────────────────────────────────────────────────────────
DEFAULT_PROFILE="okta-bt-ia-devprod-cicd"
AWS_REGION="${AWS_REGION:-us-west-2}"
SSM_TUNNEL=false
RDS_HOST=""
RDS_PORT="5432"
LOCAL_PORT="5433"
SSM_INSTANCE_ID=""

# ── Colors ────────────────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'  # No Color

# ── Helper Functions ──────────────────────────────────────────────────────────
info()    { echo -e "${CYAN}ℹ  $*${NC}"; }
success() { echo -e "${GREEN}✅ $*${NC}"; }
warn()    { echo -e "${YELLOW}⚠️  $*${NC}"; }
error()   { echo -e "${RED}❌ $*${NC}"; exit 1; }

usage() {
    echo ""
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --profile <name>      AWS SSO profile name (default: ${DEFAULT_PROFILE})"
    echo "  --region  <region>    AWS region (default: ${AWS_REGION})"
    echo "  --ssm-tunnel          Open SSM port-forward to RDS after login"
    echo "  --rds-host <host>     RDS hostname (required with --ssm-tunnel)"
    echo "  --rds-port <port>     RDS port (default: 5432)"
    echo "  --local-port <port>   Local port for tunnel (default: 5433)"
    echo "  --instance-id <id>    SSM instance ID for tunnel"
    echo "  -h, --help            Show this help message"
    echo ""
    echo "Examples:"
    echo "  source $0 --profile okta-bt-genai-infra-dev"
    echo "  source $0 --profile okta-bt-genai-infra-prod --ssm-tunnel --rds-host mydb.rds.amazonaws.com --instance-id i-0abc123"
    echo "  $0 --profile okta-bt-genai-infra-dev"
    echo ""
}

# ── Parse Arguments ───────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case "$1" in
        --profile)      AWS_PROFILE="$2"; shift 2 ;;
        --region)       AWS_REGION="$2"; shift 2 ;;
        --ssm-tunnel)   SSM_TUNNEL=true; shift ;;
        --rds-host)     RDS_HOST="$2"; shift 2 ;;
        --rds-port)     RDS_PORT="$2"; shift 2 ;;
        --local-port)   LOCAL_PORT="$2"; shift 2 ;;
        --instance-id)  SSM_INSTANCE_ID="$2"; shift 2 ;;
        -h|--help)      usage; exit 0 ;;
        *)              error "Unknown option: $1" ;;
    esac
done

# If no profile was passed via flag, prompt interactively
if [ -z "${AWS_PROFILE:-}" ]; then
    echo ""
    echo "========================================"
    echo "  AI Testing Framework — AWS Login"
    echo "========================================"
    echo ""
    echo "Available profiles (commonly used):"
    echo "  1) okta-bt-ia-devprod-cicd"
    echo "  2) okta-bt-ia-devprod-cicd"
    echo ""
    read -rp "Enter AWS profile name [${DEFAULT_PROFILE}]: " input_profile
    AWS_PROFILE="${input_profile:-$DEFAULT_PROFILE}"
fi

# Detect if script is being sourced (works in both bash and zsh)
IS_SOURCED=false
if [ -n "${ZSH_VERSION:-}" ]; then
    # zsh
    [[ "${ZSH_EVAL_CONTEXT}" == *:file ]] && IS_SOURCED=true
elif [ -n "${BASH_VERSION:-}" ]; then
    # bash
    [[ "${BASH_SOURCE[0]}" != "${0}" ]] && IS_SOURCED=true
fi

export AWS_PROFILE
export AWS_DEFAULT_REGION="${AWS_REGION}"

# ── Step 1: AWS SSO Login ─────────────────────────────────────────────────────
echo ""
info "Logging in via AWS SSO  (profile: ${AWS_PROFILE}, region: ${AWS_REGION})"
echo ""

if aws sts get-caller-identity --profile "${AWS_PROFILE}" &>/dev/null; then
    success "Already authenticated — SSO session still valid."
else
    info "Opening browser for SSO login..."
    aws sso login --profile "${AWS_PROFILE}"
fi

# ── Step 2: Verify Credentials ───────────────────────────────────────────────
echo ""
info "Verifying AWS credentials..."

IDENTITY=$(aws sts get-caller-identity --profile "${AWS_PROFILE}" --output json 2>&1) \
    || error "Failed to verify credentials. Please check your profile name and try again."

ACCOUNT=$(echo "${IDENTITY}" | python3 -c "import sys,json; print(json.load(sys.stdin)['Account'])" 2>/dev/null || echo "unknown")
ARN=$(echo "${IDENTITY}" | python3 -c "import sys,json; print(json.load(sys.stdin)['Arn'])" 2>/dev/null || echo "unknown")

success "Authenticated successfully"
echo "    Account : ${ACCOUNT}"
echo "    ARN     : ${ARN}"
echo "    Profile : ${AWS_PROFILE}"
echo "    Region  : ${AWS_REGION}"

# ── Step 3 (optional): SSM Tunnel to RDS ─────────────────────────────────────
if [ "${SSM_TUNNEL}" = true ]; then
    echo ""
    if [ -z "${RDS_HOST}" ] || [ -z "${SSM_INSTANCE_ID}" ]; then
        error "--ssm-tunnel requires both --rds-host and --instance-id"
    fi

    info "Opening SSM port-forward tunnel..."
    echo "    Remote  : ${RDS_HOST}:${RDS_PORT}"
    echo "    Local   : localhost:${LOCAL_PORT}"
    echo "    Instance: ${SSM_INSTANCE_ID}"
    echo ""
    warn "Tunnel will run in the background. Use 'kill %1' or close this terminal to stop."
    echo ""

    aws ssm start-session \
        --profile "${AWS_PROFILE}" \
        --region "${AWS_REGION}" \
        --target "${SSM_INSTANCE_ID}" \
        --document-name AWS-StartPortForwardingSessionToRemoteHost \
        --parameters "{\"host\":[\"${RDS_HOST}\"],\"portNumber\":[\"${RDS_PORT}\"],\"localPortNumber\":[\"${LOCAL_PORT}\"]}" &

    sleep 2
    success "SSM tunnel opened  →  localhost:${LOCAL_PORT}  ⇒  ${RDS_HOST}:${RDS_PORT}"
fi

# ── Step 4: Export for child processes ────────────────────────────────────────
echo ""
echo "========================================"
echo "  Environment variables exported:"
echo "========================================"
echo "  AWS_PROFILE=${AWS_PROFILE}"
echo "  AWS_DEFAULT_REGION=${AWS_REGION}"
echo ""

if [ "${IS_SOURCED}" = false ]; then
    warn "Script was executed, not sourced — exports do not persist in your parent shell."
    echo "To persist for your current shell, run:"
    echo "  source ./scripts/aws_login.sh --profile ${AWS_PROFILE}"
    echo "Or export manually before tests:"
    echo "  export AWS_PROFILE=${AWS_PROFILE}"
    echo "  export AWS_DEFAULT_REGION=${AWS_REGION}"
    echo ""
fi

echo "You can now run tests:"
echo "  pytest -v -s tdi_ai_testing/smoke/ --agent=test_agent"
echo "  pytest -v -s tdi_ai_testing/integration/ --agent=test_agent"
echo "  pytest -v -s bot_tests/test_agent/openevals/ --agent=test_agent"
echo "  pytest -v -s tdi_ai_testing/performance/"
echo "  python -m tdi_ai_testing.cli load"
echo ""
success "AWS login complete — ready to test! 🚀"
