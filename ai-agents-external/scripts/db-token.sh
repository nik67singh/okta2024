#!/usr/bin/env bash
# Generate a short-lived RDS IAM auth token for the developer_readonly Aurora user.
# Sources credentials from local/aws.env (written by local/ada.sh) — no hardcoded
# profile names, works with any AWS profile the developer has configured.
#
# Usage:  scripts/db-token.sh <dev|uat|prod>
#
# Paste the printed token as the password in your DB IDE.
# The proxy keeps connections alive past the 15-minute expiry — only refresh when
# your IDE reconnects from scratch.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AWS_ENV_FILE="$REPO_ROOT/local/aws.env"

# AWS account IDs
ACCOUNT_NONPROD="334602727034"  # dev + uat
ACCOUNT_PROD="322533970781"     # prod

info() { echo "  $*" >&2; }

# Source whatever credentials exist, then validate them.
# If missing or expired, run ada.sh and re-source.
if [[ -f "$AWS_ENV_FILE" ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$AWS_ENV_FILE"
  set +a
fi

if ! aws sts get-caller-identity --output text > /dev/null 2>&1; then
  "$REPO_ROOT/local/ada.sh" >&2
  echo >&2
  set -a
  # shellcheck source=/dev/null
  source "$AWS_ENV_FILE"
  set +a
fi

ENV="${1:-}"

case "$ENV" in
  dev)
    ROLE_ARN="arn:aws:iam::${ACCOUNT_NONPROD}:role/ai-agents-external-langgraph-config-dev-developer-db-access"
    PROXY="ai-agents-external-langgraph-config-proxy-dev.proxy-cbewm6g4mxol.us-west-2.rds.amazonaws.com"
    ;;
  uat)
    ROLE_ARN="arn:aws:iam::${ACCOUNT_NONPROD}:role/ai-agents-external-langgraph-config-uat-developer-db-access"
    PROXY="ai-agents-external-langgraph-config-proxy-uat.proxy-cbewm6g4mxol.us-west-2.rds.amazonaws.com"
    ;;
  prod)
    ROLE_ARN="arn:aws:iam::${ACCOUNT_PROD}:role/ai-agents-external-langgraph-config-prod-developer-db-access"
    PROXY="ai-agents-external-langgraph-config-proxy-prod.proxy-cxo6ausg0s71.us-west-2.rds.amazonaws.com"
    ;;
  *)
    echo "Usage: $0 <dev|uat|prod>" >&2
    exit 1
    ;;
esac

# The developer-db-access role only trusts SSO sessions from its own account.
# If current credentials belong to a different account, re-authenticate first.
EXPECTED_ACCOUNT=$(echo "$ROLE_ARN" | cut -d: -f5)
CURRENT_ACCOUNT=$(aws sts get-caller-identity --query Account --output text 2>/dev/null || echo "unknown")
if [[ "$CURRENT_ACCOUNT" != "$EXPECTED_ACCOUNT" ]]; then
  info "Current credentials are for account $CURRENT_ACCOUNT; $ENV requires $EXPECTED_ACCOUNT."
  info "Re-authenticating — select your $ENV account when prompted..."
  "$REPO_ROOT/local/ada.sh" >&2
  echo >&2
  set -a
  # shellcheck source=/dev/null
  source "$AWS_ENV_FILE"
  set +a
fi

info "Assuming developer-db-access role..."
read -r KEY SECRET TOKEN <<< "$(
  aws sts assume-role \
    --role-arn "$ROLE_ARN" \
    --role-session-name "db-access-$(whoami)" \
    --query 'Credentials.[AccessKeyId,SecretAccessKey,SessionToken]' \
    --output text
)"

info "Generating auth token for $ENV..."
DB_TOKEN="$(
  AWS_ACCESS_KEY_ID="$KEY" \
  AWS_SECRET_ACCESS_KEY="$SECRET" \
  AWS_SESSION_TOKEN="$TOKEN" \
  aws rds generate-db-auth-token \
    --hostname "$PROXY" \
    --port 5432 \
    --username developer_readonly \
    --region us-west-2
)"

echo >&2
echo "  Connection details:" >&2
echo "    Host:     $PROXY" >&2
echo "    Port:     5432" >&2
echo "    Database: langgraph_config" >&2
echo "    Username: developer_readonly" >&2
echo "    SSL mode: require" >&2
echo >&2
echo "  Copy the token below and paste it as the Password:" >&2
echo "  (token expires in 15 min — re-run this script if your IDE reconnects)" >&2
echo >&2

echo "$DB_TOKEN"
