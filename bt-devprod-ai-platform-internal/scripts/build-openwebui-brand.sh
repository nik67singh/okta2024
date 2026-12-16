#!/usr/bin/env bash
# Build the branded OpenWebUI image (DPE-647). Does not push unless --push.
# Runtime tag is not a stock mirror — do not feed this repo to sync-images.sh.
#
# Uses a slim build context (brand assets + two scripts + retention patches).
# Do not `docker build -f docker/openwebui-brand/Dockerfile .` from the repo
# root: that ships secrets, .tmp, and the rest of the tree as context.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSIONS="${ROOT}/versions.yaml"
OW_VERSION="$(yq '.applications.openwebui.version' "$VERSIONS")"
OW_BRAND="$(yq '.applications.openwebui.brand_version' "$VERSIONS")"
OW_TAG="$(yq '.applications.openwebui.tag' "$VERSIONS")"
REGISTRY="${ECR_REGISTRY:-$(yq '.ecr.registry' "$VERSIONS")}"

PUSH=0
for arg in "$@"; do
  case "$arg" in
    --push) PUSH=1 ;;
    *) echo "unknown arg: $arg" >&2; exit 1 ;;
  esac
done

ctx="$(mktemp -d "${TMPDIR:-/tmp}/openwebui-brand.XXXXXX")"
cleanup() { rm -rf "$ctx"; }
trap cleanup EXIT
mkdir -p "${ctx}/branding" "${ctx}/scripts"
cp -a "${ROOT}/branding/openwebui-brand" "${ctx}/branding/openwebui-brand"
cp "${ROOT}/scripts/patch-openwebui-brand.sh" "${ROOT}/scripts/verify-openwebui-brand.sh" "${ctx}/scripts/"
cp -a "${ROOT}/docker/openwebui-brand/patches" "${ctx}/patches"
# Dockerfile COPY paths are relative to context; keep the same layout.
cp "${ROOT}/docker/openwebui-brand/Dockerfile" "${ctx}/Dockerfile"

BASE_IMAGE="${OPENWEBUI_BASE_IMAGE:-ghcr.io/open-webui/open-webui:${OW_VERSION}}"
echo "Building openwebui:${OW_TAG} (FROM ${BASE_IMAGE}, brand ${OW_BRAND})"
echo "Slim context: ${ctx}"
docker build \
  --platform linux/arm64 \
  --build-arg "OPENWEBUI_VERSION=${OW_VERSION}" \
  --build-arg "OPENWEBUI_BASE_IMAGE=${BASE_IMAGE}" \
  --build-arg "OPENWEBUI_BRAND_VERSION=${OW_BRAND}" \
  -f "${ctx}/Dockerfile" \
  -t "${REGISTRY}/openwebui:${OW_TAG}" \
  "${ctx}"

if [[ "$PUSH" -eq 1 ]]; then
  docker push "${REGISTRY}/openwebui:${OW_TAG}"
fi
