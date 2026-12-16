#!/usr/bin/env bash
set -euo pipefail

BUCKET="${S3_PACKAGE_BUCKET:-tdi-ai-testing-packages}"
PROFILE="${AWS_PROFILE:-okta-bt-ia-devprod-cicd}"
REGION="${AWS_REGION:-us-west-2}"
VERSION="${1:-$(grep '^version' pyproject.toml | sed 's/.*"\(.*\)"/\1/')}"

echo "=== Building tdi-ai-testing v${VERSION} ==="
rm -rf dist/
python -m build

echo "=== Uploading to s3://${BUCKET}/tdi-ai-testing/${VERSION}/ ==="
aws s3 cp dist/ "s3://${BUCKET}/tdi-ai-testing/${VERSION}/" \
  --recursive --profile "${PROFILE}" --region "${REGION}"

echo "=== Updating latest/ ==="
aws s3 cp dist/ "s3://${BUCKET}/tdi-ai-testing/latest/" \
  --recursive --profile "${PROFILE}" --region "${REGION}"

echo "=== Updating versions.json ==="
MANIFEST="/tmp/versions.json"
aws s3 cp "s3://${BUCKET}/tdi-ai-testing/versions.json" "${MANIFEST}" \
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
aws s3 cp "${MANIFEST}" "s3://${BUCKET}/tdi-ai-testing/versions.json" \
  --profile "${PROFILE}" --region "${REGION}"

echo ""
echo "=== Done ==="
echo "Consumers install with:"
echo "  pip install \"https://s3.${REGION}.amazonaws.com/${BUCKET}/tdi-ai-testing/${VERSION}/tdi_ai_testing-${VERSION}-py3-none-any.whl\""
echo ""
echo "Or latest:"
echo "  pip install \"https://s3.${REGION}.amazonaws.com/${BUCKET}/tdi-ai-testing/latest/tdi_ai_testing-${VERSION}-py3-none-any.whl\""
