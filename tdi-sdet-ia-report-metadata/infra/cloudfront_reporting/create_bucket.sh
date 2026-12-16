#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# CloudFront Reporting — create a new S3 bucket for report storage
# =============================================================================
# Usage:
#   ./infra/cloudfront_reporting/create_bucket.sh --bucket <name>
#
# Plain `aws s3api create-bucket` call — no Terraform involved. This only
# creates the bucket itself; run create_distribution.sh afterward to front
# it with a CloudFront distribution + signing key.
#
# Options:
#   --bucket <name>   S3 bucket name to create (required)
#   -h, --help        Show this help
# =============================================================================

AWS_PROFILE="okta-bt-ia-devprod-cicd"
AWS_REGION="us-west-2"

BUCKET=""

usage() { sed -n '4,16p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bucket) BUCKET="$2"; shift 2 ;;
    -h|--help) usage 0 ;;
    *) echo "Unknown option: $1" >&2; usage 1 ;;
  esac
done

if [[ -z "$BUCKET" ]]; then
  echo "❌ --bucket is required" >&2
  usage 1
fi

aws_cmd() {
  aws "$@" --profile="$AWS_PROFILE" --region="$AWS_REGION" --no-cli-pager
}

echo "══════════════════════════════════════════════════════════"
echo "  🪣 Creating S3 bucket: ${BUCKET}"
echo "══════════════════════════════════════════════════════════"

if CREATE_ERR="$(aws_cmd s3api create-bucket --bucket "$BUCKET" \
  --create-bucket-configuration "LocationConstraint=${AWS_REGION}" 2>&1)"; then
  echo ""
  echo "✅ Bucket created: ${BUCKET}"
else
  if echo "$CREATE_ERR" | grep -qE "BucketAlreadyExists|BucketAlreadyOwnedByYou"; then
    echo "❌ Bucket name '${BUCKET}' not available — a bucket with this name already exists (S3 bucket names are globally unique). Try a different name." >&2
  else
    echo "❌ Failed to create bucket '${BUCKET}':" >&2
    echo "$CREATE_ERR" >&2
  fi
  exit 1
fi
