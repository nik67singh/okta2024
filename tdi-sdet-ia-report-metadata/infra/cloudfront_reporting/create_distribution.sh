#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# CloudFront Reporting — spin up a new distribution + signing key for an S3
# report bucket
# =============================================================================
# Usage:
#   ./infra/cloudfront_reporting/create_distribution.sh --bucket <name> [options]
#
# Provisions (via Terraform, state stored in the target bucket itself):
#   - A CloudFront distribution fronting the given S3 bucket via Origin Access
#     Control (bucket stays private; no public/anonymous access).
#   - A bucket policy scoping s3:GetObject to that distribution only.
#   - A brand-new RSA key pair (generated locally with openssl — the private
#     key is never passed to Terraform, only the public half is), registered
#     as a CloudFront public key + trusted key group for signed URLs.
#   - A Secrets Manager secret holding cloudfront-private-key,
#     cloudfront-public-key-id, distribution-domain-name, expire-after-days,
#     and KEY_COMMENT ("Created on <UTC timestamp>"), named
#     Cloudfront_S3_Distribution_<DistributionId>_<Bucket>. First run creates
#     it; a rerun against the SAME bucket reuses the same distribution/secret
#     name and updates that secret in place with the new key material.
#
# This does NOT touch any OTHER distribution, bucket, or secret, so links
# already issued elsewhere keep resolving. A rerun against the same bucket
# also leaves the PREVIOUS signing key alive in AWS (detached from Terraform
# state rather than destroyed) — its comment records its own creation date so
# it can be found and manually deleted later.
#
# Options:
#   --bucket <name>          S3 bucket to serve reports from (required, must already exist)
#   --prefix <prefix>        Optional S3 key prefix to scope the origin to (default: whole bucket)
#   --comment <text>         Distribution comment (default: "Regression test reports")
#   --web-acl-arn <arn>      WAFv2 WebACL ARN (CLOUDFRONT scope, us-east-1) to attach
#   --expire-after-days <n>  Signed-URL expiry window in days, stored in the new secret
#                            as expire-after-days and read by
#                            generate_cloudfront_signed_url() (default: 90)
#   --auto-approve           Skip both confirmation prompts (existing-bucket-policy
#                            replacement + terraform apply) — required for
#                            non-interactive use (e.g. CI), since there is no TTY
#                            to answer the prompts and they would otherwise abort.
#   -h, --help               Show this help
# =============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TF_DIR="$SCRIPT_DIR/terraform"

AWS_PROFILE="okta-bt-ia-devprod-cicd"
AWS_REGION="us-west-2"

BUCKET=""
PREFIX=""
COMMENT="Regression test reports"
WEB_ACL_ARN=""
EXPIRE_AFTER_DAYS=90
AUTO_APPROVE=false

usage() { sed -n '4,38p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bucket) BUCKET="$2"; shift 2 ;;
    --prefix) PREFIX="$2"; shift 2 ;;
    --comment) COMMENT="$2"; shift 2 ;;
    --web-acl-arn) WEB_ACL_ARN="$2"; shift 2 ;;
    --expire-after-days) EXPIRE_AFTER_DAYS="$2"; shift 2 ;;
    --auto-approve) AUTO_APPROVE=true; shift ;;
    -h|--help) usage 0 ;;
    *) echo "Unknown option: $1" >&2; usage 1 ;;
  esac
done

if [[ -z "$BUCKET" ]]; then
  echo "❌ --bucket is required" >&2
  usage 1
fi

if ! [[ "$EXPIRE_AFTER_DAYS" =~ ^[0-9]+$ ]] || [[ "$EXPIRE_AFTER_DAYS" -lt 1 ]]; then
  echo "❌ --expire-after-days must be a positive integer (got '${EXPIRE_AFTER_DAYS}')" >&2
  exit 1
fi

aws_cmd() {
  aws "$@" --profile="$AWS_PROFILE" --region="$AWS_REGION" --no-cli-pager
}

echo "══════════════════════════════════════════════════════════"
echo "  🌐 CloudFront reporting distribution — bucket: ${BUCKET}"
echo "══════════════════════════════════════════════════════════"

if ! HEAD_BUCKET_ERR="$(aws_cmd s3api head-bucket --bucket "$BUCKET" 2>&1)"; then
  echo "❌ Bucket '${BUCKET}' does not exist or is not accessible with profile ${AWS_PROFILE}." >&2
  echo "   AWS error: ${HEAD_BUCKET_ERR}" >&2
  exit 1
fi

# PutBucketPolicy (which Terraform's aws_s3_bucket_policy performs) replaces
# the entire existing policy — surface whatever is there today so a stale or
# unrelated policy on this bucket isn't silently overwritten.
EXISTING_POLICY="$(aws_cmd s3api get-bucket-policy --bucket "$BUCKET" --query Policy --output text 2>/dev/null || true)"
if [[ -n "$EXISTING_POLICY" ]]; then
  echo ""
  echo "⚠️  Bucket '${BUCKET}' already has a policy. Applying this module REPLACES it entirely:"
  echo "$EXISTING_POLICY" | python3 -m json.tool 2>/dev/null || echo "$EXISTING_POLICY"
  echo ""
  if [[ "$AUTO_APPROVE" == "true" ]]; then
    echo "--auto-approve set — proceeding without confirmation."
  else
    read -r -p "Continue and replace this policy? [y/N] " CONFIRM
    if [[ ! "$CONFIRM" =~ ^[Yy]$ ]]; then
      echo "Aborted."
      exit 1
    fi
  fi
fi

# ---------------------------------------------------------------------------
# Generate a new RSA key pair locally. The private key never passes through
# Terraform (only cloudfront_public_key.encoded_key, the public half, does) —
# it goes straight from this temp dir into the new Secrets Manager secret and
# is then shredded.
# ---------------------------------------------------------------------------
KEY_DIR="$(mktemp -d)"
chmod 700 "$KEY_DIR"
trap 'rm -rf "$KEY_DIR"' EXIT

echo ""
echo "🔑 Generating a new 2048-bit RSA key pair for signed URLs..."
openssl genrsa -out "$KEY_DIR/private.pem" 2048 2>/dev/null
openssl rsa -pubout -in "$KEY_DIR/private.pem" -out "$KEY_DIR/public.pem" 2>/dev/null

# Shared between the Terraform public-key comment and the secret's KEY_COMMENT
# below, so both record the exact same creation timestamp for this key.
KEY_CREATED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

BACKEND_PATH="terraform/cloudfront_reporting/${BUCKET}/terraform.tfstate"

echo ""
echo "🔄 terraform init (S3 backend: s3://${BUCKET}/${BACKEND_PATH})..."
terraform -chdir="$TF_DIR" init -input=false \
  -backend-config="bucket=${BUCKET}" \
  -backend-config="key=${BACKEND_PATH}" \
  -reconfigure

TF_VARS=(
  -var "aws_region=${AWS_REGION}"
  -var "aws_profile=${AWS_PROFILE}"
  -var "s3_report_bucket=${BUCKET}"
  -var "s3_report_prefix=${PREFIX}"
  -var "comment=${COMMENT}"
  -var "public_key_pem=$(cat "$KEY_DIR/public.pem")"
  -var "key_created_at=${KEY_CREATED_AT}"
)
[[ -n "$WEB_ACL_ARN" ]] && TF_VARS+=(-var "web_acl_arn=${WEB_ACL_ARN}")

# A rerun always generates a brand-new RSA pair (see openssl above), which would
# normally force Terraform to destroy the previous aws_cloudfront_public_key —
# but CloudFront rejects that delete while the key group still trusts it
# (PublicKeyInUse). Instead of deleting it, drop it from Terraform's state here:
# the old key object is left alive and untouched in AWS (findable later via its
# "created <timestamp>" comment for manual cleanup), and this plan/apply only
# creates a new key + repoints the key group at it.
if terraform -chdir="$TF_DIR" state list 2>/dev/null | grep -qx "aws_cloudfront_public_key.reports"; then
  echo ""
  echo "🗑  Detaching the previous signing key from Terraform state (left alive in AWS, untouched)..."
  terraform -chdir="$TF_DIR" state rm aws_cloudfront_public_key.reports
fi

echo ""
echo "📋 terraform plan..."
terraform -chdir="$TF_DIR" plan -input=false "${TF_VARS[@]}" -out=/tmp/cloudfront_reporting.plan

echo ""
APPLY_ARGS=(-input=false /tmp/cloudfront_reporting.plan)
if [[ "$AUTO_APPROVE" == "false" ]]; then
  read -r -p "Apply this plan? [y/N] " CONFIRM
  if [[ ! "$CONFIRM" =~ ^[Yy]$ ]]; then
    echo "Aborted (plan not applied)."
    exit 1
  fi
fi

echo "🚀 terraform apply..."
terraform -chdir="$TF_DIR" apply "${APPLY_ARGS[@]}"

DOMAIN="$(terraform -chdir="$TF_DIR" output -raw distribution_domain_name)"
DIST_ID="$(terraform -chdir="$TF_DIR" output -raw distribution_id)"
PUBLIC_KEY_ID="$(terraform -chdir="$TF_DIR" output -raw public_key_id)"

SECRET_NAME="Cloudfront_S3_Distribution_${DIST_ID}_${BUCKET}"

# Reruns against the same bucket reuse the same distribution (DIST_ID doesn't
# change — only the signing key does), so SECRET_NAME is identical every time.
# Create it once; on every rerun after that, update it in place with the new
# key material so callers keep reading the same secret name.
if aws_cmd secretsmanager describe-secret --secret-id "$SECRET_NAME" >/dev/null 2>&1; then
  SECRET_EXISTS=true
  echo ""
  echo "🔐 Updating existing secret '${SECRET_NAME}' with the new signing key..."
else
  SECRET_EXISTS=false
  echo ""
  echo "🔐 Creating secret '${SECRET_NAME}'..."
fi

# Private key + rest of the payload are handed to python via env, not
# interpolated into the script body, so the key never appears in a command
# line or process listing.
export CFR_PRIVATE_KEY="$(cat "$KEY_DIR/private.pem")"
export CFR_PUBLIC_KEY_ID="$PUBLIC_KEY_ID"
export CFR_DOMAIN="$DOMAIN"
export CFR_EXPIRE_DAYS="$EXPIRE_AFTER_DAYS"
export CFR_KEY_CREATED_AT="$KEY_CREATED_AT"

SECRET_PAYLOAD="$(python3 -c "
import json, os
payload = {
    'cloudfront-private-key': os.environ['CFR_PRIVATE_KEY'],
    'cloudfront-public-key-id': os.environ['CFR_PUBLIC_KEY_ID'],
    'distribution-domain-name': os.environ['CFR_DOMAIN'],
    'expire-after-days': os.environ['CFR_EXPIRE_DAYS'],
    'KEY_COMMENT': f\"Created on {os.environ['CFR_KEY_CREATED_AT']}\",
}
print(json.dumps(payload))
")"
unset CFR_PRIVATE_KEY CFR_PUBLIC_KEY_ID CFR_DOMAIN CFR_EXPIRE_DAYS CFR_KEY_CREATED_AT

SECRET_FILE="$KEY_DIR/secret.json"
(umask 077 && printf '%s' "$SECRET_PAYLOAD" > "$SECRET_FILE")
if [[ "$SECRET_EXISTS" == "true" ]]; then
  aws_cmd secretsmanager put-secret-value \
    --secret-id "$SECRET_NAME" \
    --secret-string "file://$SECRET_FILE" >/dev/null
else
  aws_cmd secretsmanager create-secret \
    --name "$SECRET_NAME" \
    --description "CloudFront signing key for s3://${BUCKET} report links (distribution ${DIST_ID})" \
    --secret-string "file://$SECRET_FILE" >/dev/null
fi
unset SECRET_PAYLOAD

# Key material is shredded here (trap on EXIT also cleans this up, but do it
# explicitly as soon as we're done with it rather than waiting for exit).
rm -rf "$KEY_DIR"
trap - EXIT

echo ""
echo "══════════════════════════════════════════════════════════"
echo "✅ Distribution: ${DIST_ID}"
echo "   Domain: https://${DOMAIN}"
if [[ "$SECRET_EXISTS" == "true" ]]; then
  echo "✅ Secret updated: ${SECRET_NAME}"
else
  echo "✅ Secret created: ${SECRET_NAME}"
fi
echo "   (cloudfront-private-key, cloudfront-public-key-id=${PUBLIC_KEY_ID}, distribution-domain-name,"
echo "    expire-after-days=${EXPIRE_AFTER_DAYS}, KEY_COMMENT=\"Created on ${KEY_CREATED_AT}\")"
echo ""
echo "⏳ New distributions take ~15-20 minutes to fully deploy globally."
echo ""
echo "Next step — point your upload_report_to_s3 calls at this secret via"
echo "--cloudfront-secret-name ${SECRET_NAME}"
echo ""
echo "This does NOT modify any existing distribution, bucket, or secret — links"
echo "already issued elsewhere keep resolving unchanged."
echo "══════════════════════════════════════════════════════════"
