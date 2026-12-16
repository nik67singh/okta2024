#!/usr/bin/env bash
# Build + publish the External CS bot test package (tdi-ai-testing-external-cs) to S3.
# Mirrors scripts/publish_to_s3.sh (framework). Run from the repo root.
#
#   ./scripts/publish_external_cs_to_s3.sh [version]
#
# Consumers install the framework first, then this bot package (its tdi-ai-testing
# dependency is on S3, not PyPI, so it won't auto-resolve):
#   pip install ".../tdi-ai-testing/latest/tdi_ai_testing-<v>-py3-none-any.whl"
#   pip install ".../tdi-ai-testing-external-cs/latest/tdi_ai_testing_external_cs-<v>-py3-none-any.whl"
set -euo pipefail

PKG="tdi-ai-testing-external-cs"
BUILD_DIR="packaging/external_cs"
DIST_DIR="dist_external_cs"
BUCKET="${S3_PACKAGE_BUCKET:-tdi-ai-testing-packages}"
PROFILE="${AWS_PROFILE:-okta-bt-ia-devprod-cicd}"
REGION="${AWS_REGION:-us-west-2}"
VERSION="${1:-$(grep '^version' "${BUILD_DIR}/pyproject.toml" | sed 's/.*"\(.*\)"/\1/')}"

echo "=== Building ${PKG} v${VERSION} ==="
# Clean the dist + the setuptools staging dir. build/lib/ is copied into
# incrementally and never prunes deleted files, so a stale copy would ship.
rm -rf "${DIST_DIR}" "${BUILD_DIR}/build"
# Wheel-only: the build config in ${BUILD_DIR} discovers bot_tests.external_cs from the
# repo root (where = ["../.."]); an sdist would try to copy across that boundary.
python -m build --wheel "${BUILD_DIR}" --outdir "${DIST_DIR}"

echo "=== Uploading to s3://${BUCKET}/${PKG}/${VERSION}/ ==="
aws s3 cp "${DIST_DIR}/" "s3://${BUCKET}/${PKG}/${VERSION}/" \
  --recursive --profile "${PROFILE}" --region "${REGION}"

echo "=== Updating latest/ ==="
aws s3 cp "${DIST_DIR}/" "s3://${BUCKET}/${PKG}/latest/" \
  --recursive --profile "${PROFILE}" --region "${REGION}"

echo "=== Updating versions.json ==="
MANIFEST="/tmp/${PKG}-versions.json"
aws s3 cp "s3://${BUCKET}/${PKG}/versions.json" "${MANIFEST}" \
  --profile "${PROFILE}" --region "${REGION}" 2>/dev/null || echo '{"versions":[],"latest":""}' > "${MANIFEST}"

python3 -c "
import json
with open('${MANIFEST}') as f:
    data = json.load(f)
v = '${VERSION}'
if v not in data['versions']:
    data['versions'].append(v)
data['latest'] = v
with open('${MANIFEST}', 'w') as f:
    json.dump(data, f, indent=2)
print(f'versions.json updated: {data}')
"
aws s3 cp "${MANIFEST}" "s3://${BUCKET}/${PKG}/versions.json" \
  --profile "${PROFILE}" --region "${REGION}"

echo ""
echo "=== Done ==="
echo "Consumers install (framework first, then bot):"
echo "  pip install \"https://s3.${REGION}.amazonaws.com/${BUCKET}/tdi-ai-testing/latest/tdi_ai_testing-<v>-py3-none-any.whl\""
echo "  pip install \"https://s3.${REGION}.amazonaws.com/${BUCKET}/${PKG}/${VERSION}/tdi_ai_testing_external_cs-${VERSION}-py3-none-any.whl\""
