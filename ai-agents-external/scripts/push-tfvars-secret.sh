#!/bin/bash
# =============================================================================
# push-tfvars-secret.sh
#
# Push terraform.tfvars to AWS Secrets Manager so the Argo Workflows CI pipeline
# can fetch it before running tofu plan/apply, producing an accurate plan.
#
# The secret is stored at:
#   ai-agents-external-<env>/terraform-tfvars  (us-west-2)
#
# Usage:
#   ./scripts/push-tfvars-secret.sh --env dev
#   ./scripts/push-tfvars-secret.sh --env uat
#   ./scripts/push-tfvars-secret.sh --env prod
#
# AWS profile defaults:
#   dev/uat -> okta-bt-genai-external-dev
#   prod    -> okta-bt-genai-external-prod
#
# Override with: AWS_PROFILE=<profile> ./scripts/push-tfvars-secret.sh --env dev
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
AWS_REGION="us-west-2"
ENV=""

while [[ $# -gt 0 ]]; do
  case $1 in
    --env) ENV="$2"; shift 2 ;;
    *) echo "Unknown argument: $1"; exit 1 ;;
  esac
done

if [[ -z "$ENV" ]]; then
  echo "Usage: $0 --env <dev|uat|prod>"
  exit 1
fi

TFVARS_PATH="$REPO_ROOT/infra/environments/$ENV/terraform.tfvars"
if [[ ! -f "$TFVARS_PATH" ]]; then
  echo "Error: $TFVARS_PATH not found"
  exit 1
fi

case "$ENV" in
  dev|uat) DEFAULT_PROFILE="okta-bt-genai-external-dev" ;;
  prod)    DEFAULT_PROFILE="okta-bt-genai-external-prod" ;;
  *)       echo "Unknown environment: $ENV"; exit 1 ;;
esac

export AWS_PROFILE="${AWS_PROFILE:-$DEFAULT_PROFILE}"
SECRET_NAME="ai-agents-external-${ENV}/terraform-tfvars"

echo "Environment : $ENV"
echo "Profile     : $AWS_PROFILE"
echo "Secret name : $SECRET_NAME"
echo "Source file : $TFVARS_PATH"
echo ""

if aws secretsmanager describe-secret \
     --secret-id "$SECRET_NAME" \
     --region "$AWS_REGION" \
     --no-cli-pager \
     --output text >/dev/null 2>&1; then
  echo "Secret exists — updating..."
  aws secretsmanager put-secret-value \
    --secret-id "$SECRET_NAME" \
    --secret-string "file://$TFVARS_PATH" \
    --region "$AWS_REGION" \
    --no-cli-pager
  echo "✓ Updated $SECRET_NAME"
else
  echo "Secret does not exist — creating..."
  aws secretsmanager create-secret \
    --name "$SECRET_NAME" \
    --description "terraform.tfvars for the $ENV environment. Fetched by CI before tofu plan/apply. Update with scripts/push-tfvars-secret.sh." \
    --secret-string "file://$TFVARS_PATH" \
    --region "$AWS_REGION" \
    --no-cli-pager
  echo "✓ Created $SECRET_NAME"
fi
