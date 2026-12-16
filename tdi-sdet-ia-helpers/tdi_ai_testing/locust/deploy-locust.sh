#!/usr/bin/env bash
set -euo pipefail

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
INVOKE_DIR="$(pwd)"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

AWS_PROFILE="okta-bt-ia-devprod-cicd"
AWS_REGION="us-west-2"
TF_DIR="$SCRIPT_DIR/terraform"
AGENT_TFVARS="$TF_DIR/agent.auto.tfvars"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
aws_cmd() {
  aws "$@" --profile="$AWS_PROFILE" --region="$AWS_REGION" --no-cli-pager
}

wait_for_stable() {
  local service=$1
  echo "⏳ Waiting for $service to stabilize..."
  aws_cmd ecs wait services-stable --cluster "$CLUSTER" --services "$service"
  echo "✅ $service is healthy"
}

# ---------------------------------------------------------------------------
# Parse flags
# ---------------------------------------------------------------------------
SKIP_BUILD=false
SKIP_INFRA=false
SKIP_COOKIE=false
TF_AUTO_APPROVE=false
AGENT="external_cs"
FIRST_DEPLOY=false
IMAGE_TAGS=("latest")

usage() {
  cat <<EOF
Usage: $0 [OPTIONS]

Options:
  --agent <name>     Agent to deploy (e.g. external_cs, okta_one)
  --skip-build       Skip Docker build/push (redeploy existing image)
  --skip-infra       Skip Terraform apply (only build + ECS redeploy)
  --skip-cookie      Skip session cookie refresh in Secrets Manager
  --auto-approve     Pass -auto-approve to Terraform apply
  --first-deploy     Skip state file existence check (use when onboarding a new agent)
  --image-tag <tag>  Tag for Docker image (omit to tag "latest"); repeatable to apply several tags
  -h, --help         Show this help

Optional native portal configuration (references only, never bearer tokens):
  TDI_LOCUST_PORTAL_SECRET_ARN         This project's Secrets Manager token ARN
  LOCUST_PORTAL_TASK_SECURITY_GROUP_ID Exact trusted portal ECS task SG
Unset variables preserve tfvars settings; explicitly empty values disable them.
Do not deploy while a run, reservation, or report finalization is active.

The HTTPS listener + OIDC SSO rule on the Locust ALB are provisioned
automatically when an issued ACM certificate exists for the Locust UI host
(<agent_slug>.tdi-locust.atko.ai); otherwise the ALB falls back to plain HTTP.
EOF
  exit 0
}

while [[ $# -gt 0 ]]; do
  case $1 in
    --agent)           AGENT="$2"; shift 2 ;;
    --skip-build)      SKIP_BUILD=true; shift ;;
    --skip-infra)      SKIP_INFRA=true; shift ;;
    --skip-cookie)     SKIP_COOKIE=true; shift ;;
    --auto-approve)    TF_AUTO_APPROVE=true; shift ;;
    --first-deploy)    FIRST_DEPLOY=true; shift ;;
    --image-tag)       IMAGE_TAGS+=("$2"); shift 2 ;;
    -h|--help)         usage ;;
    *) echo "Unknown option: $1"; usage ;;
  esac
done

export TF_DATA_DIR="$TF_DIR/.terraform-$AGENT"

_profile_vars=$(AGENT_NAME="$AGENT" LOCUST_INVOKE_DIR="$INVOKE_DIR" PYTHONPATH="$REPO_ROOT" python3 <<'EOF'
import json
import os
from pathlib import Path

from tdi_ai_testing.locust.config_loader import load_profile, load_env_overrides

invoke_dir = Path(os.environ.get("LOCUST_INVOKE_DIR") or os.getcwd())

def _resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else invoke_dir / path

load_env_overrides()
agent_name = os.environ.get("AGENT_NAME", "external_cs")
locust_base_dir = _resolve(os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent_name}/locust"))
config_path = _resolve(os.environ.get("LOCUST_CONFIG_PATH", str(locust_base_dir / "load_profile.yml")))
p = load_profile(str(config_path))

infra  = p["infrastructure"]
cpu    = infra["cpu"]
mem    = infra["memory"]
reporting = p["reporting"]
bucket    = reporting["bucket"]
prefix = reporting["prefix"]
slug = p["agent"]["slug"]
auth = p["auth"]
# secret_name/cookie_name/auth_base_url/login_url have no schema default (only
# required when auth.method == cookie), so these still need a .get() fallback.

# All secrets this agent's profile references (auth.secret_name plus each
# environment's secret), deduped, for scoping the task role's Secrets Manager
# read/write policies — distinct from SECRET_NAME_LOCATOR below, which is only
# the one secret fetched at runtime for the active auth method.
_secret_names = []
if auth.get('secret_name'):
    _secret_names.append(auth['secret_name'])
for _env in p.get('environments', []):
    if _env.get('secret'):
        _secret_names.append(_env['secret'])
_seen = set()
_unique_secret_names = [s for s in _secret_names if not (s in _seen or _seen.add(s))]

print(f"AGENT_SLUG={slug}")
print(f"QUERIES_SOURCE={p['queries_source']}")
print(f"SECRET_NAME_LOCATOR={auth.get('secret_name', '')}")
print(f"SECRET_NAME_LOCATORS_HCL='{json.dumps(_unique_secret_names)}'")
print(f"AUTH_METHOD={auth['method']}")
print(f"AUTH_BASE_URL='{auth.get('auth_base_url', '')}'")
print(f"LOGIN_URL='{auth.get('login_url', '')}'")
print(f"COOKIE_NAME='{auth.get('cookie_name', '')}'")
print(f"S3_BUCKET={bucket}")
print(f"S3_PREFIX={prefix}")
print(f"OIDC_SECRET_NAME={infra['oidc_secret_name']}")
print(f"MASTER_CPU={cpu['master']}")
print(f"WORKER_CPU={cpu['worker']}")
print(f"MASTER_MEMORY={mem['master']}")
print(f"WORKER_MEMORY={mem['worker']}")
print(f"EXPECTED_WORKERS={p['worker_pool']['expected_workers']}")
print(f"PROFILE_PATH={config_path}")

print(f"AGENT_NAME={os.environ.get("AGENT_NAME", "external_cs")}")
print(f"LOCUST_BASE_DIR={os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent_name}/locust")}")
EOF
)
eval "$_profile_vars"

SLUG_SUFFIX="${AGENT_SLUG:+-${AGENT_SLUG}}"
ECR_REPO="020125249763.dkr.ecr.us-west-2.amazonaws.com/tdi-locust${SLUG_SUFFIX}"
CLUSTER="tdi-load-test${SLUG_SUFFIX}"
MASTER_SERVICE="tdi-locust-master${SLUG_SUFFIX}"
WORKER_SERVICE="tdi-locust-worker${SLUG_SUFFIX}"

# Surface the resolved image repo to the calling GitHub Actions job (step
# summary / Slack notifications) — a no-op outside of Actions.
if [[ -n "${GITHUB_ENV:-}" ]]; then
  echo "ECR_REPO=${ECR_REPO}" >> "$GITHUB_ENV"
fi

if [[ "$AGENT_NAME" != "$AGENT" ]]; then
  AGENT="$AGENT_NAME"
fi

BACKEND_PATH="terraform/locust/${AGENT}/terraform.tfstate"

# ---------------------------------------------------------------------------
# 1. Terraform — provision/update infrastructure (state in S3)
# ---------------------------------------------------------------------------
if [[ "$SKIP_INFRA" == "false" ]]; then
  # Pass references as Terraform string arguments, not interpolated HCL. Keep
  # cookie-refresh secret_name_locators separate: those secrets allow writes.
  PORTAL_TF_VARS=()
  if [[ "${TDI_LOCUST_PORTAL_SECRET_ARN+x}" == "x" ]]; then
    PORTAL_TF_VARS+=("-var=portal_secret_arn=${TDI_LOCUST_PORTAL_SECRET_ARN}")
  fi
  if [[ "${LOCUST_PORTAL_TASK_SECURITY_GROUP_ID+x}" == "x" ]]; then
    PORTAL_TF_VARS+=("-var=portal_task_security_group_id=${LOCUST_PORTAL_TASK_SECURITY_GROUP_ID}")
  fi

  echo ""
  echo "══════════════════════════════════════════════════════════"
  echo "  🏗️  Terraform — Infrastructure (state in S3)"
  echo "══════════════════════════════════════════════════════════"
  echo ""

  LOCUST_UI_HOST="${AGENT_SLUG}.tdi-locust.atko.ai"
  CERT_COUNT=$(aws_cmd acm list-certificates \
    --certificate-statuses ISSUED \
    --query "length(CertificateSummaryList[?DomainName=='${LOCUST_UI_HOST}'])" \
    --output text 2>/dev/null || echo "0")
  if [[ "$CERT_COUNT" =~ ^[0-9]+$ ]] && [[ "$CERT_COUNT" -gt 0 ]]; then
    HAS_CERT=true
    echo "🔎 Found ACM certificate for ${LOCUST_UI_HOST} — provisioning HTTPS listener"
  else
    HAS_CERT=false
    echo "🔎 No ACM certificate found for ${LOCUST_UI_HOST} — provisioning plain HTTP listener only"
  fi

  # The OIDC rule needs BOTH the cert and a real secret name. A cert is often
  # issued days before the SSO intake form is approved, so has_sso is derived
  # separately — gating OIDC on the cert alone would break plan/apply for the
  # whole agent during that gap (the secret lookup would use a name of "").
  if [[ "$HAS_CERT" == "true" && -n "$OIDC_SECRET_NAME" ]]; then
    HAS_SSO=true
    echo "🔎 oidc_secret_name is set — provisioning the SSO (OIDC) listener rule"
  else
    HAS_SSO=false
    if [[ "$HAS_CERT" == "true" ]]; then
      echo "⚠️  oidc_secret_name is empty — skipping the SSO listener rule."
      echo "    The Locust UI will be reachable over HTTPS with no SSO until the"
      echo "    SSO app is approved and its secret name is set in the profile."
    fi
  fi

  cat > "$AGENT_TFVARS" <<EOF
agent_slug           = "${AGENT_SLUG}"
s3_report_bucket     = "${S3_BUCKET}"
s3_report_prefix     = "${S3_PREFIX}"
image_tag            = "${IMAGE_TAGS[0]}"
secret_name_locator  = "${SECRET_NAME_LOCATOR}"
secret_name_locators = ${SECRET_NAME_LOCATORS_HCL}
master_cpu           = ${MASTER_CPU}
master_memory        = ${MASTER_MEMORY}
worker_cpu           = ${WORKER_CPU}
worker_memory        = ${WORKER_MEMORY}
worker_count         = ${EXPECTED_WORKERS}
has_cert             = ${HAS_CERT}
has_sso              = ${HAS_SSO}
oidc_secret_name     = "${OIDC_SECRET_NAME}"
EOF
  trap 'rm -f "$AGENT_TFVARS"' EXIT

  pushd "$TF_DIR" > /dev/null

  STATE_BUCKET_PARAM="/tdi-locust/${AGENT}/state-bucket"
  PREV_BUCKET=$(aws_cmd ssm get-parameter --name "$STATE_BUCKET_PARAM" \
    --query "Parameter.Value" --output text 2>/dev/null || echo "")

  RECONFIGURE_FLAG=""
  if [[ -n "$PREV_BUCKET" && "$PREV_BUCKET" != "$S3_BUCKET" ]]; then
    DEST_SIZE=$(aws_cmd s3api head-object \
      --bucket "${S3_BUCKET}" --key "${BACKEND_PATH}" \
      --query ContentLength --output text 2>/dev/null || echo "0")
    if [[ "$DEST_SIZE" =~ ^[0-9]+$ ]] && [[ "$DEST_SIZE" -lt 100 ]]; then
      SRC_SIZE=$(aws_cmd s3api head-object \
        --bucket "${PREV_BUCKET}" --key "${BACKEND_PATH}" \
        --query ContentLength --output text 2>/dev/null || echo "0")
      if [[ "$SRC_SIZE" =~ ^[0-9]+$ ]] && [[ "$SRC_SIZE" -ge 100 ]]; then
        echo "📦 Report bucket changed (${PREV_BUCKET} -> ${S3_BUCKET}); copying Terraform state to the new bucket..."
        aws_cmd s3 cp "s3://${PREV_BUCKET}/${BACKEND_PATH}" "s3://${S3_BUCKET}/${BACKEND_PATH}"
        RECONFIGURE_FLAG="-reconfigure"
      else
        echo "⚠️  Report bucket changed (${PREV_BUCKET} -> ${S3_BUCKET}) but no state was found at the old location either." >&2
        echo "    Nothing to migrate — verify s3://${PREV_BUCKET}/${BACKEND_PATH} manually if this agent has deployed before." >&2
      fi
    else
      echo "ℹ️  Report bucket changed (${PREV_BUCKET} -> ${S3_BUCKET}); state already present at the new location, skipping copy."
      RECONFIGURE_FLAG="-reconfigure"
    fi
  fi

  echo "🔄 terraform init (S3 backend)..."
  terraform init -input=false \
    $RECONFIGURE_FLAG \
    -backend-config="bucket=${S3_BUCKET}" \
    -backend-config="key=${BACKEND_PATH}"

  if [[ "$FIRST_DEPLOY" == "false" ]]; then
    STATE_SIZE=$(aws_cmd s3api head-object \
      --bucket "${S3_BUCKET}" \
      --key "${BACKEND_PATH}" \
      --query ContentLength \
      --output text 2>/dev/null || echo "0")
    if [[ "$STATE_SIZE" =~ ^[0-9]+$ ]] && [[ "$STATE_SIZE" -lt 100 ]]; then
      echo "⚠️  Warning: state file at s3://${S3_BUCKET}/${BACKEND_PATH} appears empty or missing." >&2
      echo "    Verify the correct --agent flag was passed and the state exists at that path." >&2
      echo "    If this is a new agent, re-run with --first-deploy to skip this check." >&2
      exit 1
    fi
  fi

  aws_cmd ssm put-parameter --name "$STATE_BUCKET_PARAM" --value "$S3_BUCKET" \
    --type String --overwrite > /dev/null

  if aws_cmd ecr describe-repositories --repository-names "tdi-locust${SLUG_SUFFIX}" &>/dev/null; then
    if ! terraform state show aws_ecr_repository.locust &>/dev/null; then
      echo "📥 Importing existing ECR repository into state..."
      terraform import aws_ecr_repository.locust "tdi-locust${SLUG_SUFFIX}"
    fi
  fi

  OAC_NAME="tdi-locust-reports${SLUG_SUFFIX}"
  OAC_ID=$(aws_cmd cloudfront list-origin-access-controls \
    --query "OriginAccessControlList.Items[?Name=='${OAC_NAME}'].Id" \
    --output text)
  if [[ -n "$OAC_ID" ]]; then
    if ! terraform state show aws_cloudfront_origin_access_control.reports &>/dev/null; then
      echo "📥 Importing existing CloudFront OAC into state..."
      terraform import aws_cloudfront_origin_access_control.reports "$OAC_ID"
    fi
  fi

  CF_COMMENT="Locust test reports${SLUG_SUFFIX} (/${S3_PREFIX})"
  CF_ID=$(aws_cmd cloudfront list-distributions \
    --query "DistributionList.Items[?Comment=='${CF_COMMENT}'].Id" \
    --output text)
  if [[ -n "$CF_ID" ]]; then
    if ! terraform state show aws_cloudfront_distribution.reports &>/dev/null; then
      echo "📥 Importing existing CloudFront distribution into state..."
      terraform import aws_cloudfront_distribution.reports "$CF_ID"
    fi
  fi

  echo ""
  echo "📋 terraform plan..."
  terraform plan -out=tfplan -input=false "${PORTAL_TF_VARS[@]}"

  APPROVE_FLAG=""
  if [[ "$TF_AUTO_APPROVE" == "true" ]]; then
    APPROVE_FLAG="-auto-approve"
  fi

  echo ""
  echo "🚀 terraform apply..."
  if [[ -n "$APPROVE_FLAG" ]]; then
    terraform apply $APPROVE_FLAG tfplan
  else
    terraform apply tfplan
  fi

  rm -f tfplan
  popd > /dev/null

  echo ""
  echo "✅ Infrastructure up to date"
else
  # No plan/apply this run, but pull down the existing remote state so the
  # locust_web_ui_url output below still resolves against already-provisioned
  # infra instead of falling back to the placeholder message.
  pushd "$TF_DIR" > /dev/null
  terraform init -input=false \
    -backend-config="bucket=${S3_BUCKET}" \
    -backend-config="key=${BACKEND_PATH}" > /dev/null
  popd > /dev/null
fi

# ---------------------------------------------------------------------------
# 2. Docker build & push to ECR
# ---------------------------------------------------------------------------
if [[ "$SKIP_BUILD" == "false" ]]; then
  echo ""
  echo "══════════════════════════════════════════════════════════"
  echo "  🐳 Docker — Build & Push"
  echo "══════════════════════════════════════════════════════════"
  echo ""

  echo "🔨 Building Docker image (linux/amd64)..."
  docker build --platform linux/amd64 \
    --build-context tdi_ai_testing_src="$SCRIPT_DIR/.." \
    --build-arg AGENT_NAME="$AGENT" \
    --build-arg QUERIES_SOURCE="$QUERIES_SOURCE" \
    --build-arg LOCUST_BASE_DIR="$LOCUST_BASE_DIR" \
    -f "$SCRIPT_DIR/Dockerfile.locust" \
    -t tdi-locust "$INVOKE_DIR"

  echo "🏷️  Tagging image..."
  for tag in "${IMAGE_TAGS[@]}"; do
    docker tag tdi-locust "$ECR_REPO:$tag"
  done

  echo "🔑 Logging into ECR..."
  aws_cmd ecr get-login-password | docker login --username AWS --password-stdin "$ECR_REPO"

  echo "📤 Pushing image to ECR..."
  for tag in "${IMAGE_TAGS[@]}"; do
    docker push "$ECR_REPO:$tag"
  done
fi

# ---------------------------------------------------------------------------
# 3. Refresh session cookie in Secrets Manager (cookie auth only)
# ---------------------------------------------------------------------------
if [[ "$SKIP_COOKIE" == "false" && "$AUTH_METHOD" == "cookie" ]]; then
  echo ""
  echo "══════════════════════════════════════════════════════════"
  echo "  🔑 Auth — Refresh session cookie"
  echo "══════════════════════════════════════════════════════════"
  echo ""

  PYTHONPATH="$REPO_ROOT" \
  PROFILE_PATH="$PROFILE_PATH" \
  AWS_REGION="$AWS_REGION" \
  AWS_PROFILE="$AWS_PROFILE" \
  python3 "$SCRIPT_DIR/refresh_cookie.py"

  echo ""
  echo "✅ Session cookie updated"
fi

# ---------------------------------------------------------------------------
# 4. ECS redeploy — force new deployment with latest image
# ---------------------------------------------------------------------------
echo ""
echo "══════════════════════════════════════════════════════════"
echo "  🚀 ECS — Deploy Services"
echo "══════════════════════════════════════════════════════════"
echo ""

echo "🚀 Deploying master (stop-first; no active runs permitted)..."
# Also enforce stop-first on --skip-infra, including services created before the
# Terraform singleton setting. Replacing a master loses its in-memory run state.
aws_cmd ecs update-service --cluster "$CLUSTER" --service "$MASTER_SERVICE" \
  --deployment-configuration "minimumHealthyPercent=0,maximumPercent=100" \
  --force-new-deployment > /dev/null
wait_for_stable "$MASTER_SERVICE"

echo ""
echo "🚀 Deploying workers..."
aws_cmd ecs update-service --cluster "$CLUSTER" --service "$WORKER_SERVICE" --force-new-deployment > /dev/null
wait_for_stable "$WORKER_SERVICE"

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------
echo ""
echo "══════════════════════════════════════════════════════════"
echo "  🎉 Deploy complete! All services healthy."
echo "══════════════════════════════════════════════════════════"
echo ""
LOCUST_UI=$(terraform -chdir="$TF_DIR" output -raw locust_web_ui_url 2>/dev/null || echo "(run terraform output locust_web_ui_url)")
if [[ -n "${GITHUB_ENV:-}" ]]; then
  echo "LOCUST_UI=${LOCUST_UI}" >> "$GITHUB_ENV"
fi
echo "  Locust UI → ${LOCUST_UI}"
echo ""
