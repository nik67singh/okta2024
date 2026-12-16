#!/bin/bash
# Build and push the LangGraph agent image to ECR.
#
# Handles both fastembed and spaCy model caching from S3.
#
# Local usage (requires AWS_PROFILE):
#   IMAGE_URI=<uri> AWS_PROFILE=<profile> AWS_REGION=<region> ./build.sh
#   e.g. IMAGE_URI=050752611625.dkr.ecr.us-west-2.amazonaws.com/dev/okta-one:latest \
#        AWS_PROFILE=okta-bt-genai-infra-dev AWS_REGION=us-west-2 ./build.sh
#
# CI usage (OIDC credentials already configured; models fetched from S3):
#   IMAGE_URI=<uri> AWS_REGION=<region> FASTEMBED_S3_URI=s3://... SPACY_S3_URI=s3://... ./build.sh

set -euo pipefail

IMAGE_URI=${IMAGE_URI:?"IMAGE_URI is required"}
ECR_REGISTRY=$(echo "$IMAGE_URI" | cut -d'/' -f1)
AWS_REGION=${AWS_REGION:?"AWS_REGION is required"}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_DIR="$(dirname "$SCRIPT_DIR")"

# ECR auth — skipped in CI where OIDC credentials are already configured
if [[ -n "${AWS_PROFILE:-}" ]]; then
  echo "==> Authenticating with ECR ($ECR_REGISTRY) in region $AWS_REGION using profile $AWS_PROFILE"
  aws ecr get-login-password \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE" \
    | docker login --username AWS --password-stdin "$ECR_REGISTRY"
else
  echo "==> Skipping ECR auth (OIDC credentials assumed)"
fi

# fastembed cache — download from S3 if not present locally
FASTEMBED_CACHE=${FASTEMBED_CACHE_PATH:-$HOME/.cache/fastembed}
if [[ ! -d "$FASTEMBED_CACHE" ]]; then
  if [[ -n "${FASTEMBED_S3_URI:-}" ]]; then
    if ! command -v unzip &>/dev/null; then
      echo "ERROR: unzip is not installed — required to extract model caches"
      exit 1
    fi
    echo "==> Downloading fastembed cache from $FASTEMBED_S3_URI"
    TMPZIP=$(mktemp /tmp/fastembed.XXXXXX.zip)
    aws s3 cp "$FASTEMBED_S3_URI" "$TMPZIP"
    mkdir -p "$(dirname "$FASTEMBED_CACHE")"
    unzip -o "$TMPZIP" -d "$(dirname "$FASTEMBED_CACHE")"
    rm -f "$TMPZIP"
  else
    echo "ERROR: fastembed model cache not found at $FASTEMBED_CACHE"
    echo "Set FASTEMBED_CACHE_PATH, ensure ~/.cache/fastembed exists, or set FASTEMBED_S3_URI"
    exit 1
  fi
fi

# spaCy cache — download from S3 if not present locally
SPACY_CACHE=${SPACY_CACHE_PATH:-$HOME/.cache/spacy}
if [[ ! -d "$SPACY_CACHE" ]]; then
  if [[ -n "${SPACY_S3_URI:-}" ]]; then
    if ! command -v unzip &>/dev/null; then
      echo "ERROR: unzip is not installed — required to extract model caches"
      exit 1
    fi
    echo "==> Downloading spaCy model from $SPACY_S3_URI"
    TMPZIP=$(mktemp /tmp/spacy.XXXXXX.zip)
    aws s3 cp "$SPACY_S3_URI" "$TMPZIP"
    mkdir -p "$SPACY_CACHE"
    unzip -o "$TMPZIP" -d "$SPACY_CACHE"
    rm -f "$TMPZIP"
    echo "==> spaCy model extracted to $SPACY_CACHE"
  else
    echo "ERROR: spaCy model cache not found at $SPACY_CACHE and no SPACY_S3_URI set"
    echo "Set SPACY_CACHE_PATH, ensure ~/.cache/spacy exists, or set SPACY_S3_URI"
    exit 1
  fi
fi

cleanup() {
  echo "==> Cleaning up"
  rm -rf "$AGENT_DIR/fastembed_cache"
  rm -rf "$AGENT_DIR/spacy_cache"
  if [[ -f "$AGENT_DIR/.env.bkp" ]]; then
    echo "==> Restoring .env"
    mv "$AGENT_DIR/.env.bkp" "$AGENT_DIR/.env"
  fi
}
trap cleanup EXIT

# langgraph.json references "env": ".env", which causes langgraph build to bake
# local-only values into the image. Hide it temporarily so only dockerfile_lines
# values make it into the image; cleanup restores it.
[[ -f "$AGENT_DIR/.env" ]] && mv "$AGENT_DIR/.env" "$AGENT_DIR/.env.bkp"

echo "==> Staging fastembed model cache from $FASTEMBED_CACHE"
rm -rf "$AGENT_DIR/fastembed_cache"
cp -r "$FASTEMBED_CACHE" "$AGENT_DIR/fastembed_cache"

# Stage spaCy cache if available
if [[ -d "$SPACY_CACHE" ]]; then
  echo "==> Staging spaCy model cache from $SPACY_CACHE"
  rm -rf "$AGENT_DIR/spacy_cache"
  cp -r "$SPACY_CACHE" "$AGENT_DIR/spacy_cache"
else
  echo "==> No spaCy cache to stage (skipping)"
fi

echo "==> Building LangGraph image: $IMAGE_URI"
cd "$AGENT_DIR"
langgraph build -t "$IMAGE_URI" --platform linux/amd64

echo "==> Pushing image: $IMAGE_URI"
docker push "$IMAGE_URI"

echo "==> Done: $IMAGE_URI"
