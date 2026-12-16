#!/bin/bash
#
# publish-helm-charts.sh
#
# Package and publish Helm charts to private OCI repositories in ECR.
# Mirrors external: scripts/publish-helm-charts.sh
#
# Usage: publish-helm-charts.sh [appconfig-agent] [ai-agent] [next-app] [migration-job] [worker] [mcp-server]
#   If no charts are specified, all seven are published (appconfig-agent first —
#   it's the shared library chart consumed by ai-agent/next-app).
#
# Required env vars:
#   ECR_REGISTRY (e.g. 414348678967.dkr.ecr.us-west-2.amazonaws.com)
# Optional env vars:
#   AWS_REGION        (default: us-west-2)
#   FORCE_REPUBLISH   (default: false) — delete existing immutable tag before push
#

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
AWS_REGION="${AWS_REGION:-us-west-2}"
ECR_REGISTRY="${ECR_REGISTRY:-}"
FORCE_REPUBLISH="${FORCE_REPUBLISH:-false}"
CHARTS_DIR="$REPO_ROOT/k8s/charts"
PKG_DIR="$REPO_ROOT/.tmp/helm-packages"

if [[ -z "$ECR_REGISTRY" ]]; then
  echo "Error: ECR_REGISTRY is required"
  exit 1
fi

command -v helm >/dev/null 2>&1 || { echo "Error: helm is required"; exit 1; }
command -v aws  >/dev/null 2>&1 || { echo "Error: aws cli is required"; exit 1; }

mkdir -p "$PKG_DIR"
rm -f "$PKG_DIR"/*.tgz

echo "Logging in to OCI registry: $ECR_REGISTRY"
aws ecr get-login-password --region "$AWS_REGION" | helm registry login --username AWS --password-stdin "$ECR_REGISTRY"

publish_chart() {
  local chart_name="$1"
  local chart_path="$CHARTS_DIR/$chart_name"
  local chart_version
  local pkg_file

  chart_version="$(helm show chart "$chart_path" | awk -F': ' '/^version:/ {print $2}')"
  if [[ -z "$chart_version" ]]; then
    echo "Error: failed to read chart version for $chart_name"
    exit 1
  fi

  # Vendor any file:// library dependencies (e.g. the appconfig-agent library
  # chart, DPE-447) into charts/ so the published .tgz is self-contained.
  # No-op for charts without a `dependencies:` block.
  if grep -q '^dependencies:' "$chart_path/Chart.yaml" 2>/dev/null; then
    echo "Resolving dependencies for $chart_name..."
    # --skip-refresh: our only dependency is the local file:// appconfig-agent
    # library chart — no remote repo fetch is needed, and refreshing all
    # configured repos can fail in a clean CI runner.
    helm dependency update --skip-refresh "$chart_path" >/dev/null
  fi

  echo "Packaging chart: $chart_name@$chart_version"
  helm package "$chart_path" --destination "$PKG_DIR" >/dev/null
  pkg_file="$PKG_DIR/${chart_name}-${chart_version}.tgz"
  if [[ ! -f "$pkg_file" ]]; then
    echo "Error: packaged chart not found: $pkg_file"
    exit 1
  fi

  if aws ecr describe-images \
       --repository-name "helm/$chart_name" \
       --image-ids imageTag="$chart_version" \
       --region "$AWS_REGION" \
       --output text >/dev/null 2>&1; then
    if [[ "$FORCE_REPUBLISH" == "true" ]]; then
      echo "Deleting existing chart tag helm/$chart_name:$chart_version (FORCE_REPUBLISH)..."
      aws ecr batch-delete-image \
        --repository-name "helm/$chart_name" \
        --image-ids imageTag="$chart_version" \
        --region "$AWS_REGION" \
        >/dev/null
    else
      echo "Chart $chart_name@$chart_version already exists in ECR (immutable), skipping push."
      return 0
    fi
  fi

  echo "Pushing chart: $chart_name@$chart_version"
  helm push "$pkg_file" "oci://$ECR_REGISTRY/helm"
}

CHARTS=("$@")
if [[ ${#CHARTS[@]} -eq 0 ]]; then
  # appconfig-agent first: the shared library chart (DPE-447), published so
  # cross-repo consumers (rag-platform, mcp-service) can depend on it via OCI.
  CHARTS=("appconfig-agent" "ai-agent" "next-app" "migration-job" "worker" "mcp-server" "cronjob")
fi

for chart in "${CHARTS[@]}"; do
  case "$chart" in
    appconfig-agent|ai-agent|next-app|migration-job|worker|mcp-server|cronjob) publish_chart "$chart" ;;
    *) echo "Error: unknown chart '$chart' (valid: appconfig-agent, ai-agent, next-app, migration-job, worker, mcp-server, cronjob)"; exit 1 ;;
  esac
done

echo "Helm OCI chart publish complete."
