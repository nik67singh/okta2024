# Runbook: Karpenter not provisioning — pods Pending

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** shared
**Severity:** P0
**Related code:** `k8s/base/karpenter/nodepool-*.yaml`, `k8s/base/karpenter/ec2nodeclass.yaml`, `k8s/charts/ai-agent/values.yaml`

---

## Ownership & triage banner

> **Who fixes this:** Karpenter provisions ARM64 Graviton (Bottlerocket) nodes per NodePool.
> Pools are **tainted**; pods must tolerate a pool's taint and select it.
> **Triage rule:** if a pod lacks the toleration / `karpenter.sh/nodepool` selector → **DevProd**
> (chart/AppSet). If NodePool limits are exhausted, subnet discovery tags are missing, or there's no
> capacity → **SRE** (NodePools/limits/tags/IAM). On internal, NodePools/EC2NodeClass are SRE-owned
> in `bt-sre-platform-pipeline`.

---

## Symptom

```
0/N nodes are available: N node(s) had untolerated taint {ai-agents: true} ...
```
or Karpenter logs:
```
no nodepool found / no subnets matched selector / limit reached for nodepool "<name>"
```
or `Insufficient capacity` for a specific instance family.

---

## Quick triage

1. **Why Pending:** `kubectl --context k-<x>-<env> -n <ns> describe pod <pod> | sed -n '/Events:/,$p'` — `untolerated taint` (DevProd) vs nothing scheduled at all.
2. **Karpenter view:** `kubectl --context k-<x>-<env> -n kube-system logs deploy/karpenter | tail -50` — `limit reached` / `no subnets` / `insufficient capacity` (SRE).
3. **Nodes/claims:** `kubectl --context k-<x>-<env> get nodeclaims,nodes -L karpenter.sh/nodepool`.

---

## Root-cause classes

1. **Dedicated-pool taint without pod toleration** — pools `ai-agents` / `agents-platform` / `platform` are `NoSchedule`. Chart tolerations: external `litellm-infra-external/k8s/charts/ai-agent/values.yaml` (both `ai-agents` and `agents-platform`); internal `bt-devprod-ai-platform-internal/k8s/charts/ai-agent/values.yaml` (`ai-agents` only). Pools in `bt-sre-platform-pipeline/k8s/base/karpenter/nodepool-*.yaml`.
2. **NodePool CPU/memory limits exhausted** — internal `ai-agents` cpu `256`/mem `1Ti`; external `agents-platform` cpu `1024`/mem `4Ti`; `default` cpu `120`.
3. **Missing `karpenter.sh/discovery` subnet tags** — `ec2nodeclass.yaml` `subnetSelectorTerms`; nodes never launch, "no subnets found".
4. **Bootstrap MNG `CriticalAddonsOnly` blocks general workloads** — only the bootstrap managed node group exists and Karpenter hasn't filled the `default` pool yet (see `docs/sre-asks/prod-karpenter-nodepool-bootstrap.md`).
5. **Control-plane addons lack the platform-pool toleration (internal)** — internal istiod/LangSmith expect an untainted `default` pool (`bt-sre-platform-pipeline/k8s/base/addons/istio-istiod-values.yaml`).
6. **Instance family unavailable in AZ** — agent pools prefer m7g/m8g; transient AWS capacity gaps.

---

## Platform variants

| Aspect | External | Internal |
|---|---|---|
| Agent pool taint key | `ai-agents` + `agents-platform` (migrating) | `ai-agents` |
| NodePool / EC2NodeClass owner | same repo (`litellm-infra-external/k8s/base/karpenter`) | **SRE** (`bt-sre-platform-pipeline`) |
| Agent pool limits | cpu 1024 / mem 4Ti | cpu 256 / mem 1Ti |

> See RB‑16 (migration dual-taint gap) when cs-external pods go Pending after a pool rename.

---

## Diagnosis

### 1. Is it a toleration problem? (DevProd)
```bash
kubectl --context k-<x>-<env> -n <ns> get pod <pod> -o jsonpath='{.spec.tolerations}'
kubectl --context k-<x>-<env> get nodepool <pool> -o jsonpath='{.spec.template.spec.taints}'
```
Mismatch ⇒ add toleration + `nodeSelector: karpenter.sh/nodepool: <pool>` to the chart/AppSet.

### 2. Is the pool out of room? (SRE)
```bash
kubectl --context k-<x>-<env> get nodepool <pool> -o jsonpath='{.status.resources}'
```
Compare against `spec.limits`. At/over limit ⇒ SRE raises limits after cost review.

### 3. Can Karpenter find subnets/capacity? (SRE)
Karpenter logs for `no subnets` (tags) or `insufficient capacity` (broaden families / AZs).

---

## Fix options

### Option 1 — Add toleration + nodepool selector (Owner: DevProd)
Update `k8s/charts/ai-agent/values.yaml` / AppSet `nodePool` override; commit to `<BRANCH>`.

### Option 2 — Raise NodePool limits (Owner: SRE)
Increase `spec.limits` after cost review; re-apply.

### Option 3 — Fix subnet discovery tags / EC2NodeClass (Owner: SRE)
Apply `karpenter.sh/discovery` tags; fix EC2NodeClass selectors/role per env.

### Option 4 — Broaden instance families / AZs (Owner: SRE)
Add families or relax AZ constraints for transient capacity gaps.

---

## Verification

- A NodeClaim is created and a node joins; the Pending pod schedules and becomes Ready.
- `kubectl get nodepool <pool>` resources are below limits.

---

## Escalation / handoff

- Page: DevProd if toleration/selector; SRE for limits/tags/capacity.
- Attach: pod `describe` Events, Karpenter logs, NodePool status.

---

## References

- External: `litellm-infra-external/k8s/base/karpenter/*.yaml`, `k8s/charts/ai-agent/values.yaml`, `k8s/overlays/*/karpenter/`
- Internal: `bt-sre-platform-pipeline/k8s/base/karpenter/*.yaml`, `bt-devprod-ai-platform-internal/k8s/charts/ai-agent/values.yaml`, `docs/sre-asks/prod-karpenter-nodepool-bootstrap.md`
- Related runbooks: RB‑17 (node not joining / CNI taint), RB‑05 (ESO pods Pending)
