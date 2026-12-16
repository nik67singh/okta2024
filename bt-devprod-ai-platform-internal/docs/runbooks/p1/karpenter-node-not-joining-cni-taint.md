# Runbook: Karpenter node not joining (CNI startup taint)

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** SRE
**Severity:** P1
**Related code:** `k8s/base/karpenter/vpc-cni-taint-remover.yaml`, `ec2nodeclass.yaml`, `karpenter-values.yaml`

---

## Ownership & triage banner

> **Who fixes this:** SRE. New Karpenter nodes carry a CNI startup taint (`cni-not-ready`) that a
> DaemonSet removes once VPC CNI / prefix delegation is warm. If the taint never clears or IP
> assignment fails, nodes are Ready but pods stay Pending.
> **Triage rule:** SRE (VPC CNI addon, taint-remover, NodeRepair, instance-size constraints).
> DevProd's only role is confirming it's *not* a missing toleration (that's RB‑06).

---

## Symptom

A node is `Ready` but app pods stay Pending; or the NodeClaim shows:
```
Initialized=False / NetworkingReady=False
```
Pod events:
```
failed to assign an IP address to container
```
The startup taint `node.cilium.io/...` or `karpenter.sh/...cni-not-ready` lingers past ~10 min.

---

## Quick triage

1. **Taint still on node:** `kubectl --context k-<x>-<env> get node <node> -o jsonpath='{.spec.taints}'`.
2. **NodeClaim conditions:** `kubectl --context k-<x>-<env> get nodeclaim <nc> -o jsonpath='{.status.conditions}'`.
3. **Taint-remover DS health:** `kubectl --context k-<x>-<env> -n kube-system get ds | grep -i cni`.

---

## Root-cause classes

1. **CNI startup taint never cleared** — `litellm-infra-external/k8s/base/karpenter/vpc-cni-taint-remover.yaml` (3-phase IPAM/NPA checks, 10-min fail-fast → NodeRepair); `karpenter-values.yaml` `nodeRepair: true`.
2. **Pod IP exhaustion / prefix-delegation race on small instances** — small instances excluded in `nodepool.yaml`; `ec2nodeclass.yaml` `maxPods: 110`; VPC CNI env (`ENABLE_PREFIX_DELEGATION`, `WARM_PREFIX_TARGET`, `MINIMUM_IP_TARGET`) in `infra/modules/eks/main.tf`.
3. **EC2NodeClass placeholders not env-patched** — wrong role/cluster discovery tag (`bt-sre-platform-pipeline/k8s/base/karpenter/ec2nodeclass.yaml`); nodes join NotReady.
4. **Bottlerocket AMI / Qualys arm64 regression** — AMI pin note in `ec2nodeclass.yaml` (avoid 1.58.0; pin `v1.59.0*`); DaemonSet ImagePull/overlayfs errors.

---

## Diagnosis

### 1. Is the taint stuck or IP assignment failing?
```bash
kubectl --context k-<x>-<env> describe node <node> | sed -n '/Taints/,/Conditions/p'
kubectl --context k-<x>-<env> -n kube-system logs ds/<cni-taint-remover> --tail=50
```

### 2. Check VPC CNI / aws-node
```bash
kubectl --context k-<x>-<env> -n kube-system logs ds/aws-node -c aws-node --tail=80 | grep -i "ip\|prefix"
```

### 3. Confirm EC2NodeClass + AMI
Validate the EC2NodeClass role/discovery tags are env-correct and the AMI isn't a known-bad build.

---

## Fix options (all SRE)

### Option 1 — Let NodeRepair recycle the node
If the taint-remover hit its 10-min fail-fast, NodeRepair should replace the node. Confirm a healthy replacement joins.

### Option 2 — Fix VPC CNI / prefix delegation
Tune `WARM_PREFIX_TARGET`/`MINIMUM_IP_TARGET`, ensure secondary `/18` subnets have capacity; restart `aws-node` if wedged.

### Option 3 — Correct EC2NodeClass placeholders
Patch role/cluster discovery tags per env; re-apply.

### Option 4 — Pin a known-good Bottlerocket AMI
Avoid the regressed build; pin the working AMI family.

---

## Verification

- The startup taint clears; NodeClaim `Initialized=True`, `NetworkingReady=True`.
- Pending pods schedule onto the new node and get IPs.

---

## Escalation / handoff

- Page: SRE (this is infra-owned end-to-end).
- Attach: node taints, NodeClaim conditions, taint-remover + aws-node logs.

---

## References

- External: `litellm-infra-external/k8s/base/karpenter/{vpc-cni-taint-remover,ec2nodeclass,nodepool}.yaml`, `k8s/base/addons/karpenter-values.yaml`, `infra/modules/eks/main.tf`
- Internal: `bt-sre-platform-pipeline/k8s/base/karpenter/ec2nodeclass.yaml`, `docs/sre-asks/prod-karpenter-nodepool-bootstrap.md`
- Related runbooks: RB‑06 (pods Pending — toleration/limits), RB‑05 (ESO pods Pending)
