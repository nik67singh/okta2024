#!/bin/bash
# Creates and uploads the spaCy en_core_web_md model zip to S3.
#
# The zip is structured so that extracting it to ~/.cache/spacy yields:
#   ~/.cache/spacy/en_core_web_md/   (model files: meta.json, config.cfg, etc.)
#
# Usage:
#   AWS_PROFILE=<profile> ./upload_spacy_model_to_s3.sh
#   AWS_PROFILE=<profile> SPACY_MODEL_VERSION=3.8.0 S3_BUCKET=tdi-ai-engineering-artifacts ./upload_spacy_model_to_s3.sh

set -euo pipefail

SPACY_MODEL_NAME="en_core_web_md"
SPACY_MODEL_VERSION="${SPACY_MODEL_VERSION:-3.8.0}"
S3_BUCKET="${S3_BUCKET:-tdi-ai-engineering-artifacts}"
S3_KEY="spacy/${SPACY_MODEL_NAME}-${SPACY_MODEL_VERSION}.zip"
WHL_URL="https://github.com/explosion/spacy-models/releases/download/${SPACY_MODEL_NAME}-${SPACY_MODEL_VERSION}/${SPACY_MODEL_NAME}-${SPACY_MODEL_VERSION}-py3-none-any.whl"

WORKDIR=$(mktemp -d)
trap 'rm -rf "$WORKDIR"' EXIT

echo "==> Working directory: $WORKDIR"
echo "==> Downloading ${SPACY_MODEL_NAME}-${SPACY_MODEL_VERSION}.whl from GitHub..."
pip download --no-deps --dest "$WORKDIR" "$WHL_URL"

echo "==> Extracting model files from .whl..."
# A .whl is a zip — extract it directly
unzip -q "$WORKDIR/${SPACY_MODEL_NAME}-${SPACY_MODEL_VERSION}-py3-none-any.whl" -d "$WORKDIR/extracted"

# The .whl contains en_core_web_md/en_core_web_md-x.x.x/ — find the actual model data dir
MODEL_DATA_DIR=$(find "$WORKDIR/extracted/${SPACY_MODEL_NAME}" -maxdepth 1 -type d -name "${SPACY_MODEL_NAME}-*")
echo "==> Model data dir: $MODEL_DATA_DIR"

# Build the cache structure: en_core_web_md/ at the root of the zip
# so that unzip -d ~/.cache/spacy yields ~/.cache/spacy/en_core_web_md/
STAGE_DIR="$WORKDIR/stage/${SPACY_MODEL_NAME}"
mkdir -p "$STAGE_DIR"
cp -r "$MODEL_DATA_DIR"/. "$STAGE_DIR/"

echo "==> Verifying meta.json exists..."
[[ -f "$STAGE_DIR/meta.json" ]] || { echo "ERROR: meta.json not found in model dir"; exit 1; }

echo "==> Creating zip..."
ZIP_PATH="$WORKDIR/${SPACY_MODEL_NAME}-${SPACY_MODEL_VERSION}.zip"
cd "$WORKDIR/stage"
zip -qr "$ZIP_PATH" "${SPACY_MODEL_NAME}/"

echo "==> Uploading to s3://${S3_BUCKET}/${S3_KEY}..."
if [[ -n "${AWS_PROFILE:-}" ]]; then
  aws s3 cp "$ZIP_PATH" "s3://${S3_BUCKET}/${S3_KEY}" --profile "$AWS_PROFILE"
else
  aws s3 cp "$ZIP_PATH" "s3://${S3_BUCKET}/${S3_KEY}"
fi

echo "==> Done: s3://${S3_BUCKET}/${S3_KEY}"
