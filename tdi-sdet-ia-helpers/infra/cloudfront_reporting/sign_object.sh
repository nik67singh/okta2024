#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# CloudFront Reporting — sign an existing S3 object and print a time-limited
# CloudFront URL for it
# =============================================================================
# Usage:
#   ./infra/cloudfront_reporting/sign_object.sh --s3-uri <s3://bucket/key> [options]
#
# Plain `aws s3api`/`aws secretsmanager` + this repo's existing CloudFront
# signer (tdi_ai_testing.tools.upload_report_to_s3.generate_cloudfront_signed_url)
# — no Terraform involved.
#
# The CloudFront signing secret is auto-discovered from the bucket name: every
# distribution created by create_distribution.sh registers a secret named
# Cloudfront_S3_Distribution_<DistributionId>_<Bucket>, so this looks up
# secrets matching that prefix and picks the one ending in "_<bucket>".
# Pass --cloudfront-secret-name to skip discovery (required if a bucket has
# more than one such secret, or one that doesn't follow the naming convention).
#
# Options:
#   --s3-uri <uri>                   S3 URI of the object to sign, e.g.
#                                     s3://my-bucket/path/to/report.html (required)
#   --cloudfront-secret-name <name>  Secrets Manager secret to use, skipping
#                                     auto-discovery (optional)
#   --region <region>                AWS region (default: us-west-2)
#   -h, --help                       Show this help
# =============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

AWS_PROFILE="okta-bt-ia-devprod-cicd"
SECRET_PREFIX="Cloudfront_S3_Distribution_"

S3_URI=""
SECRET_NAME=""
REGION="us-west-2"

usage() { sed -n '4,26p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --s3-uri) S3_URI="$2"; shift 2 ;;
    --cloudfront-secret-name) SECRET_NAME="$2"; shift 2 ;;
    --region) REGION="$2"; shift 2 ;;
    -h|--help) usage 0 ;;
    *) echo "Unknown option: $1" >&2; usage 1 ;;
  esac
done

if [[ -z "$S3_URI" ]]; then
  echo "❌ --s3-uri is required" >&2
  usage 1
fi

if [[ ! "$S3_URI" =~ ^s3://([^/]+)/(.+)$ ]]; then
  echo "❌ --s3-uri must look like s3://<bucket>/<key> (got '${S3_URI}')" >&2
  exit 1
fi
BUCKET="${BASH_REMATCH[1]}"
OBJECT_KEY="${BASH_REMATCH[2]}"

aws_cmd() {
  aws "$@" --profile="$AWS_PROFILE" --region="$REGION" --no-cli-pager
}

echo "══════════════════════════════════════════════════════════"
echo "  🔏 Signing s3://${BUCKET}/${OBJECT_KEY}"
echo "══════════════════════════════════════════════════════════"

if ! HEAD_ERR="$(aws_cmd s3api head-object --bucket "$BUCKET" --key "$OBJECT_KEY" 2>&1)"; then
  echo "❌ Object not found: s3://${BUCKET}/${OBJECT_KEY}" >&2
  echo "   AWS error: ${HEAD_ERR}" >&2
  exit 1
fi

if [[ -z "$SECRET_NAME" ]]; then
  echo ""
  echo "🔎 Looking up CloudFront signing secret for bucket '${BUCKET}'..."

  MATCHES_JSON="$(aws_cmd secretsmanager list-secrets \
    --filters "Key=name,Values=${SECRET_PREFIX}" \
    --query "SecretList[].Name" --output json)"

  MATCH_STATUS="ok"
  SECRET_NAME="$(python3 -c "
import json, sys
matches = json.loads(sys.argv[1])
bucket = sys.argv[2]
hits = [name for name in matches if name.endswith('_' + bucket)]
if len(hits) == 1:
    print(hits[0])
elif len(hits) == 0:
    print('none')
else:
    print('multiple:' + ','.join(hits))
" "$MATCHES_JSON" "$BUCKET")" || MATCH_STATUS="error"

  if [[ "$MATCH_STATUS" == "error" || -z "$SECRET_NAME" || "$SECRET_NAME" == "none" ]]; then
    echo "❌ No CloudFront signing secret found for bucket '${BUCKET}' (looked for '${SECRET_PREFIX}*_${BUCKET}')." >&2
    echo "   Pass --cloudfront-secret-name explicitly if this bucket's secret doesn't follow that naming convention." >&2
    exit 1
  fi
  if [[ "$SECRET_NAME" == multiple:* ]]; then
    echo "❌ Multiple CloudFront signing secrets found for bucket '${BUCKET}':" >&2
    echo "   ${SECRET_NAME#multiple:}" >&2
    echo "   Pass --cloudfront-secret-name to pick one." >&2
    exit 1
  fi

  echo "   Found: ${SECRET_NAME}"
fi

echo ""
echo "🔑 Generating CloudFront signed URL (secret: ${SECRET_NAME})..."

# object key / secret name are passed via env, not interpolated into the
# Python source, so a crafted input value can't break out into code.
export CFR_OBJECT_KEY="$OBJECT_KEY"
export CFR_SECRET_NAME="$SECRET_NAME"
export CFR_REGION="$REGION"

if ! SIGN_RESULT="$(cd "$REPO_ROOT" && python3 -c "
import json, os, sys
from tdi_ai_testing.tools.upload_report_to_s3 import generate_cloudfront_signed_url

try:
    result = generate_cloudfront_signed_url(
        object_key=os.environ['CFR_OBJECT_KEY'],
        secret_name=os.environ['CFR_SECRET_NAME'],
        region=os.environ['CFR_REGION'],
    )
except Exception as exc:
    print(json.dumps({'error': str(exc)}))
    sys.exit(1)

print(json.dumps(result))
")"; then
  unset CFR_OBJECT_KEY CFR_SECRET_NAME CFR_REGION
  echo "❌ Failed to generate CloudFront signed URL:" >&2
  echo "$SIGN_RESULT" >&2
  exit 1
fi
unset CFR_OBJECT_KEY CFR_SECRET_NAME CFR_REGION

SIGNED_URL="$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['signed_url'])" "$SIGN_RESULT")"
EXPIRES_AT="$(python3 -c "import json,sys; print(json.loads(sys.argv[1])['expires_at_utc'])" "$SIGN_RESULT")"

echo ""
echo "✅ Signed URL generated (expires ${EXPIRES_AT})"
echo "SIGNED_URL=${SIGNED_URL}" >> "${GITHUB_OUTPUT:-/dev/null}"
echo "EXPIRES_AT=${EXPIRES_AT}" >> "${GITHUB_OUTPUT:-/dev/null}"
echo "SECRET_NAME=${SECRET_NAME}" >> "${GITHUB_OUTPUT:-/dev/null}"
echo ""
echo "${SIGNED_URL}"
