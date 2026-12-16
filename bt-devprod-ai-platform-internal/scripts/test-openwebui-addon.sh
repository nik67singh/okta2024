#!/usr/bin/env bash
# Render + invariant checks for the DPE-647 OpenWebUI addon (dev + prod, no UAT).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEV_OVERLAY="${ROOT}/k8s/overlays/dev/openwebui"
PROD_OVERLAY="${ROOT}/k8s/overlays/prod/openwebui"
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

PGBOUNCER_TAG="$(yq '.applications.pgbouncer.version' "$VERSIONS")"
TIKA_TAG="$(yq '.applications.tika.tag' "$VERSIONS")"
SEARXNG_TAG="$(yq '.applications.searxng.tag' "$VERSIONS")"

tmp_dev="$(mktemp)"
tmp_prod="$(mktemp)"
trap 'rm -f "$tmp_dev" "$tmp_prod"' EXIT

echo "=== kustomize build (dev) ==="
kustomize build "$DEV_OVERLAY" >"$tmp_dev"
assert "dev overlay renders" test -s "$tmp_dev"

echo "=== kustomize build (prod) ==="
kustomize build "$PROD_OVERLAY" >"$tmp_prod"
assert "prod overlay renders" test -s "$tmp_prod"

echo "=== manages include openwebui-app ==="
assert "manages-dev lists openwebui-app.yaml" \
  rg -q 'openwebui-app.yaml' "${MANAGES_DEV}/kustomization.yaml"
assert "manages-prod lists openwebui-app.yaml" \
  rg -q 'openwebui-app.yaml' "${MANAGES_PROD}/kustomization.yaml"

for env_name in dev prod; do
  if [[ "$env_name" == "dev" ]]; then
    rendered="$tmp_dev"
    ecr="814562774165.dkr.ecr.us-west-2.amazonaws.com"
    host="chat.dev.atko.ai"
    sm="ai-platform-internal/dev/openwebui"
    hpa_min=2
    hpa_max=8
    gallery_sched='0 6 * * 0'
    skills_sched='20 6 * * 0'
    model_sched='40 6 * * 0'
    ow_tag='v0.11.4-okta-brand.33'
    app="${MANAGES_DEV}/openwebui-app.yaml"
    dest_cluster="platform-pipeline-eks-cluster-dev"
    argocd_ns="argocd-dev"
  else
    rendered="$tmp_prod"
    ecr="334360387253.dkr.ecr.us-west-2.amazonaws.com"
    host="chat.atko.ai"
    sm="ai-platform-internal/prod/openwebui"
    hpa_min=24
    hpa_max=200
    gallery_sched='*/15 * * * *'
    skills_sched='*/15 * * * *'
    model_sched='17 * * * *'
    ow_tag='v0.11.4-okta-brand.32'
    app="${MANAGES_PROD}/openwebui-app.yaml"
    dest_cluster="platform-pipeline-eks-cluster-prod"
    argocd_ns="argocd-prod"
  fi

  echo "=== invariants (${env_name}) ==="
  assert_not "${env_name}: no leftover ENV SM segment" \
    rg -q 'ai-platform-internal/ENV/' "$rendered"
  assert_not "${env_name}: no PLACEHOLDER" \
    rg -q 'PLACEHOLDER' "$rendered"
  assert_not "${env_name}: no REPLACE_ECR_REGISTRY" \
    rg -q 'REPLACE_ECR_REGISTRY' "$rendered"
  assert_not "${env_name}: no REPLACE_REDIS_HOST" \
    rg -q 'REPLACE_REDIS_HOST' "$rendered"
  assert "${env_name}: web search engine is searxng" \
    bash -c "rg -A1 'name: WEB_SEARCH_ENGINE' '$rendered' | rg -q 'value: searxng'"
  assert_not "${env_name}: Tavily is not the web search engine" \
    bash -c "rg -A1 'name: WEB_SEARCH_ENGINE' '$rendered' | rg -q tavily"
  assert_not "${env_name}: no genai ECR account" \
    rg -q '753968715979' "$rendered"
  assert_not "${env_name}: no UAT host" \
    rg -q 'chat.uat.atko.ai' "$rendered"
  assert_not "${env_name}: no password DATABASE_URL secret key" \
    rg -q 'db_connection_string' "$rendered"
  assert_not "${env_name}: does not create the litellm Namespace" \
    bash -c "rg -A2 'kind: Namespace' '$rendered' | rg -q 'name: litellm'"

  assert "${env_name}: SM paths use ${sm}" \
    rg -q "${sm}/" "$rendered"
  assert "${env_name}: DB secret is openwebui-database-url" \
    rg -q "${sm}/openwebui-database-url" "$rendered"
  assert "${env_name}: Redis URLs come from SM redis-url + websocket-redis-url" \
    bash -c "rg -q '${sm}/redis-url' '$rendered' && rg -q '${sm}/websocket-redis-url' '$rendered'"
  assert "${env_name}: OIDC secret is oidc-config" \
    rg -q "${sm}/oidc-config" "$rendered"
  assert "${env_name}: session key is webui-secret-key" \
    rg -q "${sm}/webui-secret-key" "$rendered"
  assert "${env_name}: Google Drive key is google-drive-api-key" \
    rg -q "${sm}/google-drive-api-key" "$rendered"
  assert_not "${env_name}: no GitOps-invented SM names" \
    bash -c "rg -q '${sm}/database-url' '$rendered' || rg -q '${sm}/redis-auth-token' '$rendered' || rg -q '${sm}/secret-key' '$rendered' || rg -q '${sm}/oauth' '$rendered'"
  assert "${env_name}: VirtualService host is ${host}" \
    rg -q "${host}" "$rendered"
  assert "${env_name}: OIDC logout post_logout_redirect_uri is https://${host}" \
    bash -c "rg -A1 'name: WEBUI_AUTH_SIGNOUT_REDIRECT_URL' '$rendered' | rg -q 'value: https://${host}$'"
  assert "${env_name}: branded image is ECR ${ecr}/openwebui:${ow_tag}" \
    rg -q "${ecr}/openwebui:${ow_tag}" "$rendered"
  assert "${env_name}: pgbouncer sidecar image pinned" \
    rg -q "${ecr}/pgbouncer:${PGBOUNCER_TAG}" "$rendered"
  assert "${env_name}: tika image pinned" \
    rg -q "${ecr}/tika:${TIKA_TAG}" "$rendered"
  assert "${env_name}: searxng image pinned" \
    rg -q "${ecr}/searxng:${SEARXNG_TAG}" "$rendered"
  assert "${env_name}: DATABASE_URL is localhost pgbouncer" \
    rg -q 'postgresql://openwebui:@localhost:5432/openwebui' "$rendered"
  assert "${env_name}: pods pin karpenter.sh/nodepool: litellm" \
    rg -q 'karpenter.sh/nodepool: litellm' "$rendered"
  assert "${env_name}: ExternalSecret apiVersion is v1" \
    rg -q 'apiVersion: external-secrets.io/v1' "$rendered"
  assert "${env_name}: OpenWebUI DestinationRule is present" \
    bash -c "rg -A8 'kind: DestinationRule' '$rendered' | rg -q 'name: openwebui'"
  assert "${env_name}: Tika DestinationRule is present" \
    bash -c "rg -A8 'kind: DestinationRule' '$rendered' | rg -q 'name: tika'"
  assert "${env_name}: EFS PVC is 50Gi RWX Prune=false" \
    bash -c "rg -q 'name: openwebui-data-pvc' '$rendered' && rg -q 'storage: 50Gi' '$rendered' && rg -q 'Prune=false' '$rendered'"
  assert "${env_name}: migration Job is a Sync hook, not PreSync" \
    bash -c "yq 'select(.kind == \"Job\" and .metadata.name == \"openwebui-db-migration\") | .metadata.annotations[\"argocd.argoproj.io/hook\"]' '$rendered' | rg -q '^Sync$'"
  got_hpa_min="$(yq 'select(.kind == "HorizontalPodAutoscaler" and .metadata.name == "openwebui") | .spec.minReplicas' "$rendered")"
  got_hpa_max="$(yq 'select(.kind == "HorizontalPodAutoscaler" and .metadata.name == "openwebui") | .spec.maxReplicas' "$rendered")"
  assert "${env_name}: HPA minReplicas is ${hpa_min}" test "$got_hpa_min" = "$hpa_min"
  assert "${env_name}: HPA maxReplicas is ${hpa_max}" test "$got_hpa_max" = "$hpa_max"
  got_gallery_sched="$(yq 'select(.kind == "CronJob" and .metadata.name == "openwebui-gallery-sync") | .spec.schedule' "$rendered")"
  got_skills_sched="$(yq 'select(.kind == "CronJob" and .metadata.name == "openwebui-gallery-skills-sync") | .spec.schedule' "$rendered")"
  got_model_sched="$(yq 'select(.kind == "CronJob" and .metadata.name == "openwebui-model-settings-sync") | .spec.schedule' "$rendered")"
  assert "${env_name}: gallery-sync CronJob is ${gallery_sched}" test "$got_gallery_sched" = "$gallery_sched"
  assert "${env_name}: gallery-skills-sync CronJob is ${skills_sched}" test "$got_skills_sched" = "$skills_sched"
  assert "${env_name}: model-settings-sync CronJob is ${model_sched}" test "$got_model_sched" = "$model_sched"
  assert "${env_name}: ArgoCD app destination cluster is ${dest_cluster}" \
    rg -q "name: ${dest_cluster}" "$app"
  assert "${env_name}: ArgoCD app lives in ${argocd_ns}" \
    bash -c "rg -A5 'kind: Application' '$app' | rg -q 'namespace: ${argocd_ns}'"
  if [[ "$env_name" == "dev" ]]; then
    assert "${env_name}: ArgoCD app enables automated sync" \
      bash -c "rg -A4 'syncPolicy:' '$app' | rg -q 'automated:'"
  else
    assert "${env_name}: ArgoCD app does not enable automated sync" \
      bash -c "! rg -q 'automated:' '$app'"
  fi
  assert "${env_name}: targetRevision is feature/okta-one-bootstrap" \
    rg -q 'targetRevision: feature/okta-one-bootstrap' "$app"
  assert "${env_name}: terminal-bootstrap Job is present" \
    rg -q 'name: openwebui-terminal-bootstrap' "$rendered"
done

dev_hpa_min="$(yq 'select(.kind == "HorizontalPodAutoscaler" and .metadata.name == "openwebui") | .spec.minReplicas' "$tmp_dev")"
prod_hpa_min="$(yq 'select(.kind == "HorizontalPodAutoscaler" and .metadata.name == "openwebui") | .spec.maxReplicas' "$tmp_prod")"
assert "dev HPA is smaller than prod (rehearsal, not a copy of min 24)" \
  test "$dev_hpa_min" -lt 24

assert "no manages-uat openwebui app" \
  bash -c "! test -f '${ROOT}/k8s/overlays/tooling/manages-uat/openwebui-app.yaml'"
assert "no uat overlay" \
  bash -c "! test -d '${ROOT}/k8s/overlays/uat/openwebui'"
assert "not registered in products.yaml" \
  bash -c "! rg -q 'slug: openwebui' '${ROOT}/products.yaml'"
assert "brand Dockerfile exists" \
  test -f "${ROOT}/docker/openwebui-brand/Dockerfile"
assert "Aeonik Regular is present for the brand build" \
  test -f "${ROOT}/branding/openwebui-brand/Aeonik/Aeonik-Regular.otf"
assert "sync-images.sh does not mirror the branded openwebui tag as stock" \
  bash -c "! rg -q 'should_sync \"openwebui\"' '${ROOT}/scripts/sync-images.sh'"

echo "---"
echo "${pass} passed, ${fail} failed"
[ "$fail" -eq 0 ]
