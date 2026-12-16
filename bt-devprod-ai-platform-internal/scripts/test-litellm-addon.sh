#!/usr/bin/env bash
# Render + invariant checks for the DPE-642 LiteLLM addon (dev + prod, no UAT).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEV_OVERLAY="${ROOT}/k8s/overlays/dev/litellm"
PROD_OVERLAY="${ROOT}/k8s/overlays/prod/litellm"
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

LITELLM_TAG="$(yq '.applications.litellm.version' "$VERSIONS")"
PGBOUNCER_TAG="$(yq '.applications.pgbouncer.version' "$VERSIONS")"

tmp_dev="$(mktemp)"
tmp_prod="$(mktemp)"
trap 'rm -f "$tmp_dev" "$tmp_prod"' EXIT

echo "=== kustomize build (dev) ==="
kustomize build "$DEV_OVERLAY" >"$tmp_dev"
assert "dev overlay renders" test -s "$tmp_dev"

echo "=== kustomize build (prod) ==="
kustomize build "$PROD_OVERLAY" >"$tmp_prod"
assert "prod overlay renders" test -s "$tmp_prod"

echo "=== kustomize build (manages-dev / manages-prod include litellm-app) ==="
assert "manages-dev kustomization lists litellm-app.yaml" \
  rg -q 'litellm-app.yaml' "${MANAGES_DEV}/kustomization.yaml"
assert "manages-prod kustomization lists litellm-app.yaml" \
  rg -q 'litellm-app.yaml' "${MANAGES_PROD}/kustomization.yaml"

for env_name in dev prod; do
  if [[ "$env_name" == "dev" ]]; then
    rendered="$tmp_dev"
    ecr="814562774165.dkr.ecr.us-west-2.amazonaws.com"
    host="llm.dev.atko.ai"
    sm="ai-platform-internal/dev/litellm"
    hpa_min=2
    hpa_max=8
    app="${MANAGES_DEV}/litellm-app.yaml"
    dest_cluster="platform-pipeline-eks-cluster-dev"
    argocd_ns="argocd-dev"
  else
    rendered="$tmp_prod"
    ecr="334360387253.dkr.ecr.us-west-2.amazonaws.com"
    host="llm.prod.atko.ai"
    sm="ai-platform-internal/prod/litellm"
    hpa_min=20
    hpa_max=60
    app="${MANAGES_PROD}/litellm-app.yaml"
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
  assert_not "${env_name}: no llm.placeholder.atko.ai" \
    rg -q 'llm.placeholder.atko.ai' "$rendered"
  assert_not "${env_name}: build-only litellm-env ConfigMap is not shipped" \
    rg -q 'name: litellm-env' "$rendered"
  assert_not "${env_name}: ecr-registry-litellm ConfigMap is not shipped" \
    rg -q 'ecr-registry-litellm' "$rendered"
  assert_not "${env_name}: prisma does not use --accept-data-loss" \
    rg -q 'accept-data-loss' "$rendered"
  assert "${env_name}: default_guardrails list enables mcp-write-guardrail" \
    rg -q 'mcp-write-guardrail' "$rendered"
  assert_not "${env_name}: default_guardrails list does not enable headroom-compression" \
    bash -c "rg -A8 'default_guardrails:' '$rendered' | rg -q '^- headroom-compression'"
  assert "${env_name}: starts via patches/litellm_entrypoint.py" \
    rg -q '/app/patches/litellm_entrypoint.py' "$rendered"
  assert "${env_name}: KB env name patch is mounted" \
    rg -q 'patch_kb_resource_names.py' "$rendered"
  assert "${env_name}: MCP OAuth limiter patch is mounted" \
    bash -c "rg -q 'patch_mcp_oauth_limits.py' '$rendered' && rg -q 'oauth_rate_limit.py' '$rendered'"
  assert "${env_name}: LITELLM_KB_ENV is ${env_name}" \
    bash -c "rg -A1 'name: LITELLM_KB_ENV' '$rendered' | rg -q 'value: ${env_name}'"
  assert "${env_name}: MCP OAuth token limiter ships disabled" \
    bash -c "rg -A1 'name: LITELLM_MCP_OAUTH_TOKEN_LIMIT_ENABLED' '$rendered' | rg -q 'value: \"false\"'"
  assert "${env_name}: mounts mcp_guardrail.py" \
    rg -q 'mountPath: /app/mcp_guardrail.py' "$rendered"
  assert "${env_name}: mounts websearch_hook.py" \
    rg -q 'mountPath: /app/websearch_hook.py' "$rendered"
  assert "${env_name}: URL allowlist includes suffix .svc.cluster.local" \
    rg -q '.svc.cluster.local' "$rendered"
  assert "${env_name}: callbacks use user attribution and SearXNG websearch hook" \
    bash -c "rg -q 'patches.user_attribution.callback' '$rendered' && rg -q 'websearch_hook.WebSearchPreInjectionHook' '$rendered'"
  assert_not "${env_name}: no Tavily search_provider" \
    rg -q 'search_provider: tavily' "$rendered"
  assert_not "${env_name}: no UAT host" \
    rg -q 'llm.uat.atko.ai' "$rendered"

  assert "${env_name}: SM paths use ${sm}" \
    rg -q "${sm}/config" "$rendered"
  assert "${env_name}: CA bundle SM path is env-scoped" \
    rg -q "${sm}/internal-ca-bundle" "$rendered"
  assert "${env_name}: VirtualService host is ${host}" \
    rg -q "llm.${env_name}.atko.ai" "$rendered"
  assert "${env_name}: PROXY_BASE_URL is https://${host}" \
    rg -q "https://${host}" "$rendered"
  assert "${env_name}: litellm image is ECR ${ecr}/litellm:${LITELLM_TAG}" \
    rg -q "${ecr}/litellm:${LITELLM_TAG}" "$rendered"
  assert "${env_name}: EXPERIMENTAL_UI_LOGIN is false" \
    bash -c "rg -A1 'name: EXPERIMENTAL_UI_LOGIN' '$rendered' | rg -q 'value: \"false\"'"
  assert "${env_name}: disable_env_credential_login is true" \
    rg -q 'disable_env_credential_login: true' "$rendered"
  assert "${env_name}: GENERIC_SCOPE matches genai (no groups)" \
    bash -c "rg -A1 'name: GENERIC_SCOPE' '$rendered' | rg -q 'openid profile email offline_access' && ! rg -A1 'name: GENERIC_SCOPE' '$rendered' | rg -q 'groups'"
  assert "${env_name}: GENERIC_CLIENT_ID comes from litellm-secrets" \
    bash -c "rg -A6 'name: GENERIC_CLIENT_ID' '$rendered' | rg -q 'key: generic_client_id'"
  assert "${env_name}: GENERIC_CLIENT_SECRET comes from litellm-secrets" \
    bash -c "rg -A6 'name: GENERIC_CLIENT_SECRET' '$rendered' | rg -q 'key: generic_client_secret'"
  assert "${env_name}: ESO maps GENERIC_CLIENT_ID from SM config JSON" \
    bash -c "rg -q 'secretKey: generic_client_id' '$rendered' && rg -q 'property: GENERIC_CLIENT_ID' '$rendered'"
  assert "${env_name}: ESO maps GENERIC_CLIENT_SECRET from SM config JSON" \
    bash -c "rg -q 'secretKey: generic_client_secret' '$rendered' && rg -q 'property: GENERIC_CLIENT_SECRET' '$rendered'"
  assert "${env_name}: GENERIC_AUTHORIZATION_ENDPOINT is Okta default AS" \
    rg -q 'https://okta.okta.com/oauth2/default/v1/authorize' "$rendered"
  assert "${env_name}: GENERIC_TOKEN_ENDPOINT is Okta default AS" \
    rg -q 'https://okta.okta.com/oauth2/default/v1/token' "$rendered"
  assert "${env_name}: GENERIC_USERINFO_ENDPOINT is Okta default AS" \
    rg -q 'https://okta.okta.com/oauth2/default/v1/userinfo' "$rendered"
  assert_not "${env_name}: no genai default team_id on SSO upsert params" \
    bash -c "rg -q 'team_id: 831c2431-b07f-401a-b9a0-e4bb686b07ec' '$rendered'"
  assert "${env_name}: pgbouncer image is ECR ${ecr}/pgbouncer:${PGBOUNCER_TAG}" \
    rg -q "${ecr}/pgbouncer:${PGBOUNCER_TAG}" "$rendered"
  assert "${env_name}: ExternalSecret apiVersion is v1" \
    rg -q 'apiVersion: external-secrets.io/v1' "$rendered"
  assert "${env_name}: pods pin karpenter.sh/nodepool: litellm" \
    rg -q 'karpenter.sh/nodepool: litellm' "$rendered"
  assert "${env_name}: pods tolerate litellm=true:NoSchedule" \
    bash -c "rg -q 'key: litellm' '$rendered' && rg -q 'value: \"true\"' '$rendered'"
  ns_wave="$(yq 'select(.kind == "Namespace") | .metadata.annotations["argocd.argoproj.io/sync-wave"]' "$rendered" | head -1)"
  assert "${env_name}: Namespace sync-wave is -10" test "$ns_wave" = "-10"

  np_wave="$(yq 'select(.kind == "NetworkPolicy") | .metadata.annotations["argocd.argoproj.io/sync-wave"]' "$rendered" | sort -u | tr '\n' ' ')"
  assert "${env_name}: NetworkPolicy sync-wave is -5" bash -c "echo '$np_wave' | rg -q -- '-5'"

  es_waves="$(yq -N 'select(.kind == "ExternalSecret") | .metadata.annotations["argocd.argoproj.io/sync-wave"]' "$rendered" | awk 'NF' | sort -u)"
  assert "${env_name}: ExternalSecret sync-wave is -2" test "$es_waves" = "-2"

  job_hook="$(yq 'select(.kind == "Job") | .metadata.annotations["argocd.argoproj.io/hook"]' "$rendered")"
  assert "${env_name}: migration Job is a Sync hook, not PreSync" test "$job_hook" = "Sync"
  assert "${env_name}: default_guardrails includes bedrock-comprehensive" \
    rg -q 'bedrock-comprehensive' "$rendered"

  got_hpa_min="$(yq 'select(.kind == "HorizontalPodAutoscaler") | .spec.minReplicas' "$rendered")"
  got_hpa_max="$(yq 'select(.kind == "HorizontalPodAutoscaler") | .spec.maxReplicas' "$rendered")"
  assert "${env_name}: HPA minReplicas is ${hpa_min}" test "$got_hpa_min" = "$hpa_min"
  assert "${env_name}: HPA maxReplicas is ${hpa_max}" test "$got_hpa_max" = "$hpa_max"
  mem_metric="$(yq 'select(.kind == "HorizontalPodAutoscaler") | .spec.metrics[] | select(.type == "ContainerResource") | .containerResource.container' "$rendered")"
  assert "${env_name}: HPA memory is ContainerResource on litellm (not pod-level)" test "$mem_metric" = "litellm"
  workers="$(yq 'select(.kind == "Deployment") | .spec.template.spec.containers[] | select(.name == "litellm") | .env[] | select(.name == "NUM_WORKERS") | .value' "$rendered")"
  mem_req="$(yq 'select(.kind == "Deployment") | .spec.template.spec.containers[] | select(.name == "litellm") | .resources.requests.memory' "$rendered")"
  mem_lim="$(yq 'select(.kind == "Deployment") | .spec.template.spec.containers[] | select(.name == "litellm") | .resources.limits.memory' "$rendered")"
  env_label="$(yq 'select(.kind == "Deployment") | .spec.template.metadata.labels.environment' "$rendered")"
  if [[ "$env_name" == "dev" ]]; then
    assert "${env_name}: NUM_WORKERS is 1" test "$workers" = "1"
    assert "${env_name}: litellm memory request is 2Gi" test "$mem_req" = "2Gi"
    assert "${env_name}: litellm memory limit is 4Gi" test "$mem_lim" = "4Gi"
  else
    assert "${env_name}: NUM_WORKERS is 4" test "$workers" = "4"
    assert "${env_name}: litellm memory request is 9Gi" test "$mem_req" = "9Gi"
    assert "${env_name}: litellm memory limit is 12Gi" test "$mem_lim" = "12Gi"
  fi
  assert "${env_name}: pod template has environment=${env_name}" test "$env_label" = "$env_name"
  assert "${env_name}: gunicorn reads NUM_WORKERS (not a hardcoded --num_workers N)" \
    rg -qF -- '--num_workers "${NUM_WORKERS}"' "$rendered"

  redis_db="$(yq 'select(.kind == "Deployment") | .spec.template.spec.containers[] | select(.name == "litellm") | .env[] | select(.name == "REDIS_DB") | .value' "$rendered")"
  assert "${env_name}: REDIS_DB is 2 (not 0/3)" test "$redis_db" = "2"
  assert "${env_name}: redis_db in config is 2" \
    rg -q 'redis_db: 2' "$rendered"
  assert "${env_name}: PeerAuthentication STRICT" \
    bash -c "rg -A15 'kind: PeerAuthentication' '$rendered' | rg -q 'mode: STRICT'"
  assert "${env_name}: DestinationRule is present" \
    rg -q 'host: litellm.litellm.svc.cluster.local' "$rendered"
  assert "${env_name}: MCP secret detection env is explicit" \
    rg -q 'name: MCP_SECRET_DETECTION_ENABLED' "$rendered"
  assert "${env_name}: kubelet NP allows Istio probe port 15020" \
    bash -c "rg -A25 'name: allow-ingress-kubelet-probes' '$rendered' | rg -q 'port: 15020'"
  assert "${env_name}: owner label present" \
    rg -q 'owner: tdi-architecture' "$rendered"
  assert "${env_name}: istio-injection enabled on namespace" \
    bash -c "rg -A25 'kind: Namespace' '$rendered' | rg -q 'istio-injection: enabled'"
  assert "${env_name}: pgbouncer sidecar present" \
    rg -q 'name: pgbouncer' "$rendered"
  assert "${env_name}: no RDS Proxy hostname" \
    bash -c "! rg -q 'rds-proxy\\|rdsproxy\\|proxy-.*rds.amazonaws.com' '$rendered'"
  assert "${env_name}: DATABASE_URL is localhost pgbouncer" \
    rg -q 'postgresql://litellm:@localhost:5432/litellm' "$rendered"
  assert "${env_name}: ArgoCD app destination cluster is ${dest_cluster}" \
    rg -q "name: ${dest_cluster}" "$app"
  assert "${env_name}: ArgoCD app lives in ${argocd_ns}" \
    bash -c "rg -A5 'kind: Application' '$app' | rg -q 'namespace: ${argocd_ns}'"
  assert "${env_name}: ArgoCD app ignores Deployment replicas (HPA)" \
    bash -c "rg -A20 'ignoreDifferences:' '$app' | rg -q '/spec/replicas'"
  if [[ "$env_name" == "dev" ]]; then
    assert "${env_name}: ArgoCD app enables automated prune+selfHeal" \
      bash -c "rg -A4 '^    automated:' '$app' | rg -q 'prune: true' && rg -A4 '^    automated:' '$app' | rg -q 'selfHeal: true'"
  else
    assert "${env_name}: ArgoCD app does not enable automated sync" \
      bash -c "! rg -q '^    automated:' '$app'"
  fi
  assert "${env_name}: ArgoCD RespectIgnoreDifferences" \
    rg -q 'RespectIgnoreDifferences=true' "$app"
  assert "${env_name}: targetRevision is feature/okta-one-bootstrap" \
    rg -q 'targetRevision: feature/okta-one-bootstrap' "$app"
  assert "${env_name}: overlay image tag matches versions.yaml litellm pin" \
    rg -q "newTag: ${LITELLM_TAG}" "${ROOT}/k8s/overlays/${env_name}/litellm/kustomization.yaml"
  assert "${env_name}: overlay pgbouncer tag matches versions.yaml" \
    rg -q "newTag: ${PGBOUNCER_TAG}" "${ROOT}/k8s/overlays/${env_name}/litellm/kustomization.yaml"
done

dev_hpa_min="$(yq 'select(.kind == "HorizontalPodAutoscaler") | .spec.minReplicas' "$tmp_dev")"
prod_hpa_min="$(yq 'select(.kind == "HorizontalPodAutoscaler") | .spec.minReplicas' "$tmp_prod")"
assert "dev HPA is smaller than prod (rehearsal, not a copy of min 20)" \
  test "$dev_hpa_min" -lt "$prod_hpa_min"

dev_replicas="$(yq 'select(.kind == "Deployment") | .spec.replicas' "$tmp_dev")"
prod_replicas="$(yq 'select(.kind == "Deployment") | .spec.replicas' "$tmp_prod")"
assert "dev replica floor is 2" test "$dev_replicas" = "2"
assert "prod replica floor is 20" test "$prod_replicas" = "20"

dev_dnd="$(yq 'select(.kind == "Deployment") | .spec.template.metadata.annotations["karpenter.sh/do-not-disrupt"]' "$tmp_dev")"
prod_dnd="$(yq 'select(.kind == "Deployment") | .spec.template.metadata.annotations["karpenter.sh/do-not-disrupt"]' "$tmp_prod")"
assert "dev omits do-not-disrupt so rehearsal nodes can drain" test "$dev_dnd" = "null"
assert "prod keeps do-not-disrupt for long SSE" test "$prod_dnd" = "true"

ca_ignore="$(yq 'select(.kind == "ExternalSecret" and .metadata.name == "litellm-internal-ca-bundle") | .metadata.annotations["argocd.argoproj.io/ignore-healthcheck"]' "$tmp_dev")"
assert "CA ExternalSecret health is ignored when PEM is missing" test "$ca_ignore" = "true"

prio="$(yq 'select(.kind == "Deployment") | .spec.template.spec.priorityClassName' "$tmp_dev")"
assert "proxy uses agents-platform-critical" test "$prio" = "agents-platform-critical"
job_prio="$(yq 'select(.kind == "Job") | .spec.template.spec.priorityClassName' "$tmp_dev")"
assert "migration Job uses agents-platform-standard" test "$job_prio" = "agents-platform-standard"
assert "no manages-uat litellm app" \
  bash -c "! test -f '${ROOT}/k8s/overlays/tooling/manages-uat/litellm-app.yaml'"
assert "no uat overlay" \
  bash -c "! test -d '${ROOT}/k8s/overlays/uat/litellm'"
assert "not registered in products.yaml" \
  bash -c "! rg -q 'slug: litellm' '${ROOT}/products.yaml'"
assert "sync-images.sh mirrors litellm" \
  rg -q 'should_sync "litellm"' "${ROOT}/scripts/sync-images.sh"

python3 - "$ROOT/k8s/base/litellm/config.yaml" <<'PY'
import sys, yaml
cfg = yaml.safe_load(open(sys.argv[1]))
assert cfg["general_settings"]["default_guardrails"] == ["bedrock-comprehensive", "mcp-write-guardrail"], cfg["general_settings"]["default_guardrails"]
assert cfg["litellm_settings"]["redis_db"] == 2
assert "headroom-compression" not in cfg["general_settings"]["default_guardrails"]
assert cfg["litellm_settings"]["callbacks"] == [
    "patches.user_attribution.callback",
    "websearch_hook.WebSearchPreInjectionHook",
]
hosts = cfg["general_settings"]["user_url_allowed_hosts"]
assert ".svc.cluster.local" in hosts and ".llm.atko.ai" in hosts, hosts
names = [m["model_name"] for m in cfg["model_list"]]
assert "claude-sonnet-5-5" in names and "gpt-6.1-sol" in names, names
sys.exit(0)
PY
assert "config.yaml parses and default_guardrails/redis_db are correct" true

python3 - "$ROOT/k8s/base/litellm/patches" <<'PY'
import os, sys
sys.path.insert(0, sys.argv[1])
import patch_kb_resource_names as p

os.environ.pop("LITELLM_KB_ENV", None)
assert p.kb_env() == ""
assert p.qualify_unique_id("a1b2c3d4") == "a1b2c3d4"
assert p.qualify_auto_kb_name("litellm-kb-a1b2c3d4") == "litellm-kb-a1b2c3d4"

os.environ["LITELLM_KB_ENV"] = "dev"
assert p.qualify_unique_id("a1b2c3d4") == "dev-a1b2c3d4"
assert p.qualify_unique_id("dev-a1b2c3d4") == "dev-a1b2c3d4"
assert p.qualify_auto_kb_name("litellm-kb-a1b2c3d4") == "litellm-kb-dev-a1b2c3d4"
assert p.qualify_auto_kb_name("litellm-kb-dev-a1b2c3d4") == "litellm-kb-dev-a1b2c3d4"
assert p.qualify_auto_kb_name("custom-ingest") == "custom-ingest"

os.environ["LITELLM_KB_ENV"] = "No Spaces!"
assert p.kb_env() == ""
sys.exit(0)
PY
assert "KB env name helpers prefix unique_id and auto KB names" true

python3 - "$ROOT/k8s/base/litellm/patches" <<'PY'
import asyncio, os, sys, types
sys.path.insert(0, sys.argv[1])
os.environ["LITELLM_KB_ENV"] = "dev"

# Same name shapes as BerriAI v1.102.1 bedrock_ingestion.py. apply() wraps the
# class methods; auto-create later calls these with unique_id / kb_name.
class BedrockRAGIngestion:
    def _create_s3_bucket(self, unique_id):
        return f"litellm-kb-{unique_id}"

    async def _create_opensearch_collection(self, unique_id, account_id, caller_arn):
        return f"litellm-kb-{unique_id}", f"arn:aoss:{unique_id}"

    async def _create_bedrock_role(self, unique_id, account_id, collection_arn):
        return f"litellm-bedrock-kb-{unique_id}"

    async def _create_knowledge_base(self, kb_name, role_arn, collection_arn):
        return kb_name

    def _create_data_source(self, kb_name):
        return f"ds-{kb_name}"

bedrock = types.ModuleType("litellm.rag.ingestion.bedrock_ingestion")
bedrock.BedrockRAGIngestion = BedrockRAGIngestion
sys.modules.update({
    "litellm": types.ModuleType("litellm"),
    "litellm.rag": types.ModuleType("litellm.rag"),
    "litellm.rag.ingestion": types.ModuleType("litellm.rag.ingestion"),
    "litellm.rag.ingestion.bedrock_ingestion": bedrock,
})

import patch_kb_resource_names as p
p._applied = False
p.apply()

obj = BedrockRAGIngestion()
unique_id = "a1b2c3d4"
kb_name = f"litellm-kb-{unique_id}"
assert obj._create_s3_bucket(unique_id) == "litellm-kb-dev-a1b2c3d4"
assert asyncio.run(obj._create_opensearch_collection(unique_id, "acct", "arn"))[0] == "litellm-kb-dev-a1b2c3d4"
assert asyncio.run(obj._create_bedrock_role(unique_id, "acct", "coll")) == "litellm-bedrock-kb-dev-a1b2c3d4"
assert asyncio.run(obj._create_knowledge_base(kb_name, "role", "coll")) == "litellm-kb-dev-a1b2c3d4"
assert obj._create_data_source(kb_name) == "ds-litellm-kb-dev-a1b2c3d4"
assert obj._create_data_source("custom-ingest") == "ds-custom-ingest"
sys.exit(0)
PY
assert "KB env patch wraps v1.102.1 auto-create method shapes" true

echo "---"
echo "${pass} passed, ${fail} failed"
[ "$fail" -eq 0 ]
