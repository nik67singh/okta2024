# SRE ask: LangSmith / Istio platform-pool hardening (internal)

**Tracking:** BTI-1545 (SRE umbrella) — new sub-ticket TBD  
**Status:** Draft — for SRE review  
**Severity:** P1 — LangSmith tracing outages and Istio webhook failures on dev/uat under Karpenter pressure  
**Repo:** [`atko-bt/bt-sre-platform-pipeline`](https://github.com/atko-bt/bt-sre-platform-pipeline)  
**Reference impl:** [`litellm-infra-external/k8s/base/karpenter/`](https://github.com/atko-bt/litellm-infra-external/tree/main/k8s/base/karpenter) + [`litellm-infra-external/k8s/base/addons/istio-istiod-values.yaml`](https://github.com/atko-bt/litellm-infra-external/blob/main/k8s/base/addons/istio-istiod-values.yaml)  
**DevProd companion PR:** pins LangSmith ClickHouse to `platform` pool + deploys PriorityClass tiers (this repo)

## Summary

External (`litellm-infra-external`) does not hit the LangSmith ClickHouse / Istio webhook incidents we saw on internal because **stateful and control-plane workloads are isolated on the on-demand `platform` NodePool**, while bursty LangSmith queue workers stay on `default`. Internal currently piles ClickHouse, istiod, and HPA-scaled queue pods onto the same spot-tolerant `default` pool.

DevProd is aligning Helm values with external (ClickHouse → `platform`, PriorityClasses). **SRE must size and harden the platform pool and istiod placement** — otherwise the ClickHouse pin will Pending until Karpenter can provision a platform node in the PVC's AZ.

## Will the ClickHouse platform pin hit the AZ issue again?

**No — not if the platform pool is configured like external.** The prior failure was misread as "platform pool can't follow AZ-pinned PVCs." What actually happened:

1. ClickHouse PVC is bound to a volume in e.g. `us-west-2b` (normal for gp3 + WaitForFirstConsumer).
2. DevProd pinned ClickHouse to `pool: platform`.
3. A **platform node already existed in `us-west-2a`** (from other controllers), but **no platform node in `us-west-2b`**.
4. The scheduler correctly **rejected** the wrong-AZ node (`didn't match PersistentVolume's node affinity`).
5. ClickHouse stayed **Pending** until Karpenter provisioned a **new** platform node in `us-west-2b`.
6. UAT had **zero platform nodes** and a **small platform CPU limit (32)** — Karpenter never caught up before Argo timed out.

External avoids this because:

| Mechanism | External | Internal (today) |
|---|---|---|
| Platform pool AZs | `us-west-2a`, `us-west-2b`, `us-west-2c` | Same (already in SRE base) |
| Karpenter behavior | Provisions platform node **in PVC zone** when pod is Pending | Same controller — works once pool has headroom |
| Platform CPU limit | **64** CPU / **128Gi** mem | **32** CPU / **64Gi** mem |
| Instance sizes | `xlarge` + **`2xlarge`** (ClickHouse 8Gi req / 16Gi limit) | `xlarge` only |
| ClickHouse isolation | On platform, on-demand | Was on default (spot + consolidation) |

**Expected rollout behavior after DevProd merges:** ClickHouse may sit `Pending` for 1–3 minutes while Karpenter launches a platform node in the PVC's AZ. That is **transient and correct**. It becomes a **blocker** only if platform pool limits are exhausted or subnet tags are missing — both SRE-owned.

**Do not** revert ClickHouse to `default` to avoid a brief Pending window. That recreates the competition with `langsmith-queue` HPA and spot preemption.

## What we need (SRE)

### 1. Raise and right-size the `platform` NodePool

Port external's platform pool sizing into `bt-sre-platform-pipeline/k8s/base/karpenter/nodepool-platform.yaml`:

| Field | Current (internal) | Requested (match external) |
|---|---|---|
| `limits.cpu` | `32` | **`64`** |
| `limits.memory` | `64Gi` | **`128Gi`** |
| `instance-size` | `xlarge` | **`xlarge`, `2xlarge`** |
| Comments | controllers only | explicitly include **LangSmith ClickHouse** |

External reference: `litellm-infra-external/k8s/base/karpenter/nodepool-platform.yaml` lines 14–18, 64–65, 66–70.

Apply to **dev, uat, prod** workload clusters (same base; env overlays if any).

### 2. Pin istiod to the `platform` pool (HA)

Port external istiod values into `bt-sre-platform-pipeline/k8s/base/addons/istio-istiod-values.yaml`:

| Setting | Current (internal) | Requested (external) |
|---|---|---|
| `autoscaleMin` | `1` | **`2`** |
| `nodeSelector` | `kubernetes.io/arch: arm64` only | **`pool: platform`** + arch |
| `tolerations` | none | **`platform=true:NoSchedule`** |
| Pod anti-affinity | **preferred** (soft) | **required** (hard, different nodes) |

External reference: `litellm-infra-external/k8s/base/addons/istio-istiod-values.yaml` lines 34–85.

This directly fixes `failed calling webhook "namespace.sidecar-injector.istio.io": no endpoints available for service "istiod"` when a lone istiod pod is preempted or consolidated off a default-pool spot node.

### 3. (Optional, recommended) Default pool instance-family guard

External UAT patches `default` to memory-balanced families only (`m7g`, `m8g`, `r7g`, `r8g`) — excluding `c7g` xlarge (8 GiB), which OOMs under dense platform pods.

Reference: `litellm-infra-external/k8s/overlays/uat/karpenter/nodepool-patch.yaml`.

Internal `default` still allows `c7g` + spot + `WhenEmptyOrUnderutilized` consolidation every 5m. Not blocking for this ask, but reduces default-pool churn for LangSmith queue/ingest workers that remain there.

### 4. (Optional) Default-pool warm capacity

External runs overprovisioner pause pods on dedicated pools (`overprovisioner-ai-agents`, tooling `overprovisioner-ci`). Internal workload clusters have no default-pool overprovisioner. Consider 1–2 warm `default` nodes worth of headroom if cost allows — reduces queue HPA scale-up latency. Lower priority than items 1–2.

## What DevProd owns (NOT in this ask)

Already in flight on `feature/okta-one-bootstrap`:

- `k8s/base/addons/langsmith-values.yaml` — ClickHouse `nodeSelector: pool: platform` + tolerations (mirrors external)
- `k8s/base/scheduling/priority-classes.yaml` — `agents-platform-{critical,standard,best-effort}` PriorityClasses
- `k8s/overlays/{dev,uat}/addons/langsmith-values.yaml` — queue/ingest HPA `maxReplicas: 8` (internal volume cap)
- ArgoCD Applications `platform-scheduling-{dev,uat,prod}` — sync PriorityClasses to workload clusters

Chart `priorityClassName` wiring on ai-agent/next-app services is a follow-up DevProd ticket once PriorityClasses exist.

## Verification (post-SRE deploy)

Run on **uat** first (where the incident occurred):

```bash
# 1. Platform pool has headroom and multi-AZ nodes available
kubectl --context k-int-uat get nodepool platform -o yaml | yq '.spec.limits, .spec.template.spec.requirements[] | select(.key == "topology.kubernetes.io/zone")'

# 2. ClickHouse schedules on platform node in PVC's AZ
kubectl --context k-int-uat -n langchain get pod langsmith-clickhouse-0 -o wide
kubectl --context k-int-uat get pv -o custom-columns=NAME:.metadata.name,ZONE:.spec.nodeAffinity.required.nodeSelectorTerms[0].matchExpressions[0].values[0]

# 3. istiod HA on platform
kubectl --context k-int-uat -n istio-system get pod -l app=istiod -o wide

# 4. Under load: queue scales on default, ClickHouse stays Running on platform
kubectl --context k-int-uat -n langchain get hpa,deploy langsmith-queue
```

**Success criteria:**

- ClickHouse `2/2 Running` on a node with `pool=platform` label in the same AZ as its PV
- istiod `2/2 Running` on distinct platform nodes
- LangSmith UI tracing projects load under normal uat traffic
- No Argo `langsmith` Application stuck `waiting for healthy state of StatefulSet/langsmith-clickhouse` beyond a short Karpenter provision window

## Order of operations

1. **SRE merges platform pool sizing + istiod pin** (can land before or with DevProd Helm changes)
2. **DevProd merges ClickHouse platform pin + PriorityClasses**
3. Sync `platform-scheduling-{env}` then `langsmith-{env}` on uat; watch ClickHouse Pending → Running (expect &lt;5 min)
4. Repeat on dev; prod when cluster is schedulable (see [`prod-karpenter-nodepool-bootstrap.md`](prod-karpenter-nodepool-bootstrap.md))

## Cross-references

- Incident context: LangSmith UAT "tracing projects" failure — ClickHouse Pending on default pool under queue HPA + spot pressure
- Runbook: [`docs/runbooks/p0/karpenter-pods-pending-not-provisioning.md`](../runbooks/p0/karpenter-pods-pending-not-provisioning.md) (item 5: internal istiod lacks platform toleration)
- Original LangSmith infra ask: [`langsmith-platform-infra.md`](langsmith-platform-infra.md) — line 105 assumed existing platform pool was sufficient without sizing for ClickHouse
