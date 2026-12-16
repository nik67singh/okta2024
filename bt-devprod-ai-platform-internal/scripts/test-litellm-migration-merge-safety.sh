#!/usr/bin/env bash
# Merge-safety checks for DPE-642/643/647/649 addons.
# What actually auto-syncs on merge to feature/okta-one-bootstrap is
# manages-{dev,prod}-app, which only creates Application CRs.
# Dest-dev LiteLLM may auto-sync (prune+selfHeal) after DPE-644 first-sync.
# Dest-prod LiteLLM, OpenWebUI, and open-terminal stay automated-off.
# All three keep CreateNamespace=false.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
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

tmp_dev="$(mktemp)"
tmp_prod="$(mktemp)"
trap 'rm -f "$tmp_dev" "$tmp_prod"' EXIT

echo "=== kustomize build manages-dev / manages-prod (what Argo auto-syncs) ==="
kustomize build "$MANAGES_DEV" >"$tmp_dev"
assert "manages-dev overlay renders" test -s "$tmp_dev"
kustomize build "$MANAGES_PROD" >"$tmp_prod"
assert "manages-prod overlay renders" test -s "$tmp_prod"

for env_name in dev prod; do
  if [[ "$env_name" == "dev" ]]; then
    rendered="$tmp_dev"
    argocd_ns="argocd-dev"
  else
    rendered="$tmp_prod"
    argocd_ns="argocd-prod"
  fi
  echo "=== manages-${env_name} payload ==="
  kinds="$(yq '.kind' "$rendered" | awk 'NF' | sort -u | tr '\n' ' ')"
  echo "  kinds: ${kinds}"
  assert_not "manages-${env_name}: does not ship workload Deployments" \
    bash -c "echo '$kinds' | rg -q 'Deployment'"
  assert_not "manages-${env_name}: does not ship a litellm Namespace" \
    bash -c "yq 'select(.kind == \"Namespace\") | .metadata.name' '$rendered' | rg -q '^litellm$'"
  assert_not "manages-${env_name}: does not ship PVCs (would hit tooling cluster)" \
    bash -c "echo '$kinds' | rg -q 'PersistentVolumeClaim'"

  for app in litellm openwebui open-terminal; do
    q="select(.kind == \"Application\" and .metadata.name == \"${app}\")"
    assert "manages-${env_name}: includes Application/${app}" \
      bash -c "yq '${q} | .metadata.name' '$rendered' | rg -q '^${app}$'"
    auto="$(yq "${q} | .spec.syncPolicy.automated" "$rendered")"
    if [[ "$env_name" == "dev" && "$app" == "litellm" ]]; then
      prune="$(yq "${q} | .spec.syncPolicy.automated.prune" "$rendered")"
      heal="$(yq "${q} | .spec.syncPolicy.automated.selfHeal" "$rendered")"
      assert "manages-${env_name}: ${app} automated prune+selfHeal" \
        bash -c "[[ '$prune' == 'true' && '$heal' == 'true' ]]"
    else
      assert "manages-${env_name}: ${app} automated sync is null/absent" \
        bash -c "[[ '$auto' == 'null' || -z '$auto' ]]"
    fi
    create_ns="$(yq "${q} | .spec.syncPolicy.syncOptions[]" "$rendered" | rg 'CreateNamespace=' || true)"
    assert "manages-${env_name}: ${app} CreateNamespace=false" \
      test "$create_ns" = "CreateNamespace=false"
    rev="$(yq "${q} | .spec.source.targetRevision" "$rendered")"
    assert "manages-${env_name}: ${app} pins feature/okta-one-bootstrap" \
      test "$rev" = "feature/okta-one-bootstrap"
    dest_ns="$(yq "${q} | .spec.destination.namespace" "$rendered")"
    assert "manages-${env_name}: ${app} destination ns is litellm" \
      test "$dest_ns" = "litellm"
    app_ns="$(yq "${q} | .metadata.namespace" "$rendered")"
    assert "manages-${env_name}: ${app} CR lives in ${argocd_ns}" \
      test "$app_ns" = "$argocd_ns"
    proj="$(yq "${q} | .spec.project" "$rendered")"
    assert "manages-${env_name}: ${app} uses project ai-platform-internal" \
      test "$proj" = "ai-platform-internal"
  done
done

echo "=== python compile (patches + guardrail + hook) ==="
assert "litellm patches compile" \
  python3 -m py_compile \
    "${ROOT}/k8s/base/litellm/patches/litellm_entrypoint.py" \
    "${ROOT}/k8s/base/litellm/patches/_patchlib.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_ssl_trust.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_url_allowlist.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_kb_resource_names.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_jwt_team_sync.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_jwt_email_fallback.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_mcp_oauth_discovery.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_mcp_oauth_limits.py" \
    "${ROOT}/k8s/base/litellm/patches/oauth_rate_limit.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_mcp_identity.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_mcp_routing.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_mcp_cold_routing.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_mcp_stream_drain.py" \
    "${ROOT}/k8s/base/litellm/patches/mcp_asgi_bridge.py" \
    "${ROOT}/k8s/base/litellm/patches/_mcp_auth_common.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_router_config.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_gunicorn_drain.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_claude_observability.py" \
    "${ROOT}/k8s/base/litellm/patches/patch_claude_transport.py" \
    "${ROOT}/k8s/base/litellm/patches/inference_stream.py" \
    "${ROOT}/k8s/base/litellm/patches/user_attribution.py" \
    "${ROOT}/k8s/base/litellm/mcp_guardrail.py" \
    "${ROOT}/k8s/base/litellm/websearch_hook.py"
assert_not "ID-JAG discovery does not import dest-absent patch_okta_id_jag" \
  rg -q 'from patch_okta_id_jag import' \
    "${ROOT}/k8s/base/litellm/patches/patch_mcp_oauth_discovery.py"

echo "=== AppProject allows platform repo + wildcard ns ==="
assert "AppProject sourceRepos includes platform git" \
  rg -q 'bt-devprod-ai-platform-internal.git' \
    "${ROOT}/k8s/charts/agents-platform-appproject/values.yaml"
assert "AppProject destinations use namespace wildcard" \
  rg -q "namespace: '\\*'" "${ROOT}/k8s/charts/agents-platform-appproject/templates/appproject.yaml"

echo "=== Image Updater / products.yaml / UAT do not target these addons ==="
assert_not "image-updater-cr (dev) does not mention openwebui" \
  rg -q 'openwebui' "${ROOT}/k8s/overlays/tooling/manages-dev/image-updater-cr.yaml"
assert_not "image-updater-cr (prod) does not mention openwebui" \
  rg -q 'openwebui' "${ROOT}/k8s/overlays/tooling/manages-prod/image-updater-cr.yaml"
assert_not "image-updater-cr (dev) does not mention open-terminal" \
  rg -q 'open-terminal' "${ROOT}/k8s/overlays/tooling/manages-dev/image-updater-cr.yaml"
assert_not "image-updater-cr (prod) does not mention open-terminal" \
  rg -q 'open-terminal' "${ROOT}/k8s/overlays/tooling/manages-prod/image-updater-cr.yaml"
assert_not "products.yaml has no litellm/openwebui/open-terminal slug" \
  rg -q '^  - slug: (litellm|openwebui|open-terminal)$' "${ROOT}/products.yaml"
assert_not "no uat litellm/openwebui/open-terminal apps" \
  bash -c "ls '${ROOT}/k8s/overlays/tooling/manages-uat/' | rg -q 'litellm-app|openwebui-app|open-terminal-app'"

echo "=== workload overlays have no leftover placeholders ==="
for overlay in \
  "${ROOT}/k8s/overlays/dev/litellm" \
  "${ROOT}/k8s/overlays/prod/litellm" \
  "${ROOT}/k8s/overlays/dev/openwebui" \
  "${ROOT}/k8s/overlays/prod/openwebui" \
  "${ROOT}/k8s/overlays/dev/open-terminal" \
  "${ROOT}/k8s/overlays/prod/open-terminal"; do
  rendered="$(mktemp)"
  kustomize build "$overlay" >"$rendered"
  name="$(basename "$(dirname "$overlay")")/$(basename "$overlay")"
  assert "${name} overlay renders" test -s "$rendered"
  assert_not "${name}: no REPLACE_ECR leftover" rg -q 'REPLACE_ECR' "$rendered"
  assert_not "${name}: no PLACEHOLDER leftover" rg -q 'PLACEHOLDER' "$rendered"
  rm -f "$rendered"
done

echo "=== brand scripts are executable and --help works ==="
assert "patch-openwebui-brand.sh --help" \
  bash -c "'${ROOT}/scripts/patch-openwebui-brand.sh' --help >/dev/null"

echo "---"
echo "${pass} passed, ${fail} failed"
[ "$fail" -eq 0 ]
