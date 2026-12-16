# Observability Install Runbook — Grafana + Splunk

DevProd-side runbook for Grafana metrics (ArgoCD-managed on internal;
already running on external) and Splunk logs (manual helm on both platforms)
on every cluster in scope:

- **Internal** (this repo): tooling, dev, uat, prod (4 clusters)
- **External** (litellm-infra-external): tooling, dev, uat, prod (4 clusters)

ArgoCD owns Grafana `k8s-monitoring` on internal (via `grafana-monitoring`
Application) and external (via `helm-addons` child app). ArgoCD also owns
prerequisite manifests (namespace, ExternalSecrets, NetworkPolicies, Kyverno
PolicyExceptions). Splunk `splunk-otel-collector` is installed manually via
`helm upgrade --install`, fed by values files from the BTOBS-owned
[`bto-eks-observability`](https://github.com/atko-bt/bto-eks-observability)
repo.

---

## Prerequisites (one-time, both repos)

### 1. BTOBS-side prerequisites

Before any `helm install`:

- [ ] BTOBS provisions Grafana Cloud Prod stack token (single token shared across all 8 clusters)
- [ ] BTOBS provisions Splunk indexes:
  - `okta-one-{tooling,dev,uat,prod}` (internal)
  - `cs-external-{tooling,dev,uat,prod}` (external)
- [ ] BTOBS provisions Splunk HEC tokens (one per index, or shared per env — confirm)
- [ ] BTOBS shares all credentials via 1Password (vault TBD)

### 2. AWS Secrets Manager seeding (per env, both repos)

The ExternalSecret manifests in this repo (and the equivalent on external)
read from these SM keys. SRE must create the SM secrets with the right
schema before the ExternalSecrets sync.

**Internal SM paths:**

| Env | Account | SM key path | Fields |
|---|---|---|---|
| dev     | 814562774165 | `ai-platform-internal-dev/grafana-cloud-token`     | `token`, `metricsUsername`, `logsUsername`, `otlpUsername`, `fleetUsername` |
| uat     | 814562774165 | `ai-platform-internal-uat/grafana-cloud-token`     | same |
| prod    | 334360387253 | `ai-platform-internal-prod/grafana-cloud-token`    | same |
| tooling | 414348678967 | `ai-platform-internal-tooling/grafana-cloud-token` | same |
| dev     | 814562774165 | `ai-platform-internal-dev/splunk-hec-token`        | `token` |
| uat     | 814562774165 | `ai-platform-internal-uat/splunk-hec-token`        | same |
| prod    | 334360387253 | `ai-platform-internal-prod/splunk-hec-token`       | same |
| tooling | 414348678967 | `ai-platform-internal-tooling/splunk-hec-token`    | same |

**External SM paths** (existing, just need Splunk additions):

| Env | Account | SM key path | Status |
|---|---|---|---|
| dev/uat/prod  | 334602727034 / 322533970781 | `litellm-external-{env}/grafana-cloud-token`            | already populated |
| tooling       | 318492844013 | `ai-platform-external-tooling/grafana-cloud-token`             | already populated |
| dev/uat/prod  | 334602727034 / 322533970781 | `litellm-external-{env}/splunk-hec-token`               | NEW — provision with `token` |
| tooling       | 318492844013 | `ai-platform-external-tooling/splunk-hec-token`                | NEW — provision with `token` |

> SRE-asks doc tracking the SM provisioning: `docs/sre-asks/observability-sm-secrets.md` (TODO).

### 3. ArgoCD sync (internal only — external uses the same model)

Verify these Applications are Synced + Healthy on each sub-instance:

| Sub-instance | Application | What it deploys |
|---|---|---|
| argocd       | `monitoring-secrets`     | tooling cluster: monitoring NS + ExternalSecrets + NetPols + Kyverno exceptions |
| argocd       | `grafana-monitoring`     | tooling cluster: grafana/k8s-monitoring Alloy (via helm-addons) |
| argocd-dev   | `monitoring-secrets-dev` | dev cluster: monitoring prerequisites |
| argocd-dev   | `grafana-monitoring`     | dev cluster: grafana/k8s-monitoring Alloy |
| argocd-uat   | `monitoring-secrets-uat` | uat cluster: same |
| argocd-uat   | `grafana-monitoring`     | uat cluster: grafana/k8s-monitoring Alloy |
| argocd-prod  | `monitoring-secrets-prod`| prod cluster: same |
| argocd-prod  | `grafana-monitoring`     | prod cluster: grafana/k8s-monitoring Alloy |

```bash
# Spot-check on the workload cluster (dev shown):
kubectl --context k-int-dev -n monitoring get externalsecret
# Expect 6 ExternalSecrets all status=SecretSynced (not SecretSyncedError).
kubectl --context k-int-dev -n monitoring get secret grafana-cloud-credentials splunk-hec-credentials
# Expect both secrets present, type Opaque.
```

If any ExternalSecret reports `SecretSyncedError`, the SM secret hasn't
been seeded yet — back to step 2.

---

## Internal — Grafana (ArgoCD) + Splunk (manual helm)

Repeat per cluster. Order: **tooling → dev → uat → prod**. Soak each for
~24h before moving to the next env.

### Grafana — ArgoCD sync (no manual helm)

After pushing `feature/okta-one-bootstrap`, ArgoCD reconciles automatically.
Force-refresh if needed:

```bash
# Tooling (main argocd namespace):
kubectl --context k-int-tooling -n argocd annotate application monitoring-secrets argocd.argoproj.io/refresh=hard --overwrite
kubectl --context k-int-tooling -n argocd annotate application grafana-monitoring argocd.argoproj.io/refresh=hard --overwrite

# Workload (sub-instance namespace shown for dev):
kubectl --context k-int-tooling -n argocd-dev annotate application monitoring-secrets-dev argocd.argoproj.io/refresh=hard --overwrite
kubectl --context k-int-tooling -n argocd-dev annotate application grafana-monitoring argocd.argoproj.io/refresh=hard --overwrite
```

Verify Grafana pods (no `alloy-logs` — logs go to Splunk):

```bash
kubectl --context k-int-<env> -n monitoring get pods
# Expect: alloy-metrics-0, alloy-singleton-*, alloy-receiver-*,
#         kube-state-metrics, node-exporter — all Running
```

### Splunk — manual helm install

```bash
export CLUSTER_CTX=k-int-tooling                 # k-int-{tooling,dev,uat,prod}
export VALUES_DIR=/path/to/bto-eks-observability/<dev-or-prod>/<acct>/<cluster>
# Examples:
#   tooling: prod/414348678967/platform-pipeline-eks-cluster-tooling
#   dev:     dev/814562774165/platform-pipeline-eks-cluster-dev
#   uat:     dev/814562774165/platform-pipeline-eks-cluster-uat
#   prod:    prod/334360387253/platform-pipeline-eks-cluster-prod

helm repo add splunk-otel-collector-chart https://signalfx.github.io/splunk-otel-collector-chart
helm repo update

# Verify secret exists (synced by monitoring-secrets ArgoCD app):
kubectl --context "$CLUSTER_CTX" -n monitoring get secret splunk-hec-credentials

helm --kube-context "$CLUSTER_CTX" upgrade --install splunk-otel-collector \
  splunk-otel-collector-chart/splunk-otel-collector \
  --version 0.153.1 \
  --namespace monitoring \
  --values "$VALUES_DIR/splunk-values.yaml" \
  --wait \
  --timeout 300s
```

### Verification (per cluster)

```bash
# Pods up
kubectl --context $CLUSTER_CTX -n monitoring get pods
# Expect:
#   grafana-k8s-monitoring-alloy-metrics-0          Running
#   grafana-k8s-monitoring-alloy-receiver-*         Running (DS)
#   grafana-k8s-monitoring-alloy-singleton-*        Running
#   grafana-k8s-monitoring-alloy-operator-*         Running
#   grafana-k8s-monitoring-kube-state-metrics-*     Running
#   grafana-k8s-monitoring-node-exporter-*          Running (DS)
#   splunk-otel-collector-agent-*                   Running (DS)

# Metrics → Grafana Cloud
# In Grafana Cloud (oktatdi.grafana.net), Explore → Prometheus datasource:
#   {cluster="<CLUSTER_NAME>"}
# Expect samples flowing within 1–2 min.

# Logs → Splunk
# In Splunk (okta-bt.splunkcloud.com):
#   index=<okta-one-{env} OR cs-external-{env}> earliest=-15m | head 50
# Expect log events with k8s.* metadata.
```

---

## External — install on each cluster

Same flow, different repo + cluster contexts. External adds an extra step:
**disable alloy-logs (Loki) after Splunk parity is validated** — see
[`external-splunk-transition.md`](./external-splunk-transition.md) for the
soak/cutover procedure.

```bash
# k-ext-{tooling,dev,uat,prod}
export CLUSTER_CTX=k-ext-dev
export VALUES_DIR=/path/to/bto-eks-observability/dev/334602727034/litellm-external-eks-cluster-dev

# Same helm commands as internal — values files differ per cluster.
helm --kube-context "$CLUSTER_CTX" upgrade --install grafana-k8s-monitoring \
  grafana/k8s-monitoring \
  --version 3.8.4 \
  --namespace monitoring \
  --values "$VALUES_DIR/grafana-values.yaml" \
  --wait --timeout 300s

helm --kube-context "$CLUSTER_CTX" upgrade --install splunk-otel-collector \
  splunk-otel-collector-chart/splunk-otel-collector \
  --version 0.153.1 \
  --namespace monitoring \
  --values "$VALUES_DIR/splunk-values.yaml" \
  --wait --timeout 300s
```

> Grafana Alloy is already installed on all 4 external clusters (verified
> 2026-06-16). The `helm upgrade --install` is essentially a no-op for that
> chart — it picks up any value drift if BTOBS edits the values files.
> Splunk OTEL is brand-new on external; this is the first install.

---

## Rollback (per cluster, per chart)

```bash
# Roll back to previous helm revision
helm --kube-context $CLUSTER_CTX -n monitoring rollback grafana-k8s-monitoring
helm --kube-context $CLUSTER_CTX -n monitoring rollback splunk-otel-collector

# Or uninstall entirely
helm --kube-context $CLUSTER_CTX -n monitoring uninstall splunk-otel-collector
helm --kube-context $CLUSTER_CTX -n monitoring uninstall grafana-k8s-monitoring
```

---

## Decommissioning Fluent Bit (internal, future)

SRE-managed Fluent Bit ships logs to CloudWatch on all 4 internal clusters
today. Once Splunk OTEL is verified for ≥2 weeks across all envs, file an
SRE-ask to disable Fluent Bit (or leave it as a CloudWatch backup,
depending on cost tradeoff).

---

## Decommissioning Loki / alloy-logs (external)

After Splunk soaks for ≥1 week per env, disable alloy-logs in
`bto-eks-observability/<env>/<acct>/<cluster>/grafana-values.yaml` and
re-run `helm upgrade`. See [`external-splunk-transition.md`](./external-splunk-transition.md).

---

## Cross-reference

- BTOBS info packet (internal): [`btobs-onboarding-info-packet.md`](./btobs-onboarding-info-packet.md)
- External transition runbook: [`external-splunk-transition.md`](./external-splunk-transition.md)
- BTSRE User Guide — Grafana Alloy: <https://oktainc.atlassian.net/wiki/spaces/BTSRE/pages/?>
- BTSRE User Guide — Splunk OTEL: <https://oktainc.atlassian.net/wiki/spaces/BTSRE/pages/?>
- bto-eks-observability repo: <https://github.com/atko-bt/bto-eks-observability>
