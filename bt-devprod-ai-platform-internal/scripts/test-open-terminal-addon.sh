#!/usr/bin/env bash
# Render + invariant checks for the DPE-649 open-terminal addon (dev + prod, no UAT).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEV_OVERLAY="${ROOT}/k8s/overlays/dev/open-terminal"
PROD_OVERLAY="${ROOT}/k8s/overlays/prod/open-terminal"
VERSIONS="${ROOT}/versions.yaml"
MANAGES_DEV="${ROOT}/k8s/overlays/tooling/manages-dev"
MANAGES_PROD="${ROOT}/k8s/overlays/tooling/manages-prod"

pass=0
fail=0

assert() {
  local desc="$1"
  shift
  if "$@"; then
    echo "PASS: $desc"
    pass=$((pass + 1))
  else
    echo "FAIL: $desc"
    fail=$((fail + 1))
  fi
}

assert_not() {
  local desc="$1"
  shift
  if "$@"; then
    echo "FAIL: $desc"
    fail=$((fail + 1))
  else
    echo "PASS: $desc"
    pass=$((pass + 1))
  fi
}

OT_TAG="$(yq '.applications.open-terminal.version' "$VERSIONS")"

tmp_dev="$(mktemp)"
tmp_prod="$(mktemp)"
trap 'rm -f "$tmp_dev" "$tmp_prod"' EXIT

echo "=== kustomize build (dev) ==="
kustomize build "$DEV_OVERLAY" >"$tmp_dev"
assert "dev overlay renders" test -s "$tmp_dev"

echo "=== kustomize build (prod) ==="
kustomize build "$PROD_OVERLAY" >"$tmp_prod"
assert "prod overlay renders" test -s "$tmp_prod"

assert "manages-dev lists open-terminal-app.yaml" \
  rg -q 'open-terminal-app.yaml' "${MANAGES_DEV}/kustomization.yaml"
assert "manages-prod lists open-terminal-app.yaml" \
  rg -q 'open-terminal-app.yaml' "${MANAGES_PROD}/kustomization.yaml"

for env_name in dev prod; do
  if [[ "$env_name" == "dev" ]]; then
    rendered="$tmp_dev"
    ecr="814562774165.dkr.ecr.us-west-2.amazonaws.com"
    cors="https://chat.dev.atko.ai"
    sm="ai-platform-internal/dev/open-terminal/api-key"
    app="${MANAGES_DEV}/open-terminal-app.yaml"
    dest_cluster="platform-pipeline-eks-cluster-dev"
    argocd_ns="argocd-dev"
  else
    rendered="$tmp_prod"
    ecr="334360387253.dkr.ecr.us-west-2.amazonaws.com"
    cors="https://chat.atko.ai"
    sm="ai-platform-internal/prod/open-terminal/api-key"
    app="${MANAGES_PROD}/open-terminal-app.yaml"
    dest_cluster="platform-pipeline-eks-cluster-prod"
    argocd_ns="argocd-prod"
  fi

  echo "=== invariants (${env_name}) ==="
  assert_not "${env_name}: no leftover ENV SM segment" \
    rg -q 'ai-platform-internal/ENV/' "$rendered"
  assert_not "${env_name}: no REPLACE_ECR_REGISTRY" \
    rg -q 'REPLACE_ECR_REGISTRY' "$rendered"
  assert_not "${env_name}: no genai ECR account" \
    rg -q '753968715979' "$rendered"
  assert_not "${env_name}: does not create the litellm Namespace" \
    bash -c "rg -A2 'kind: Namespace' '$rendered' | rg -q 'name: litellm'"

  assert "${env_name}: SM path is ${sm}" \
    rg -q "${sm}" "$rendered"
  assert "${env_name}: CORS origin is ${cors}" \
    rg -q "${cors}" "$rendered"
  assert "${env_name}: image is ECR ${ecr}/open-terminal:${OT_TAG}" \
    rg -q "${ecr}/open-terminal:${OT_TAG}" "$rendered"
  assert "${env_name}: pods pin karpenter.sh/nodepool: litellm" \
    rg -q 'karpenter.sh/nodepool: litellm' "$rendered"
  assert "${env_name}: EFS PVC is 50Gi RWX Prune=false" \
    bash -c "rg -q 'name: open-terminal-data-pvc' '$rendered' && rg -q 'storage: 50Gi' '$rendered' && rg -q 'Prune=false' '$rendered'"
  assert "${env_name}: ArgoCD app destination cluster is ${dest_cluster}" \
    rg -q "name: ${dest_cluster}" "$app"
  assert "${env_name}: ArgoCD app lives in ${argocd_ns}" \
    bash -c "rg -A5 'kind: Application' '$app' | rg -q 'namespace: ${argocd_ns}'"
  assert "${env_name}: ArgoCD app does not enable automated sync" \
    bash -c "! rg -q 'automated:' '$app'"
  assert "${env_name}: targetRevision is feature/okta-one-bootstrap" \
    rg -q 'targetRevision: feature/okta-one-bootstrap' "$app"
done

assert "no manages-uat open-terminal app" \
  bash -c "! test -f '${ROOT}/k8s/overlays/tooling/manages-uat/open-terminal-app.yaml'"
assert "sync-images.sh mirrors open-terminal" \
  rg -q 'should_sync "open-terminal"' "${ROOT}/scripts/sync-images.sh"

echo "---"
echo "${pass} passed, ${fail} failed"
[ "$fail" -eq 0 ]
