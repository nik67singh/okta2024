# Runbook: ArgoCD sub-instance can't reach workload cluster

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** shared
**Severity:** P0
**Updated:** 2026-06-23
**Related code:** `infra/.../access-entries.tf`, `k8s/overlays/tooling/argocd-instances/<env>/values.yaml`

---

## Ownership & triage banner

> **Who fixes this:** the ArgoCD sub-instances run in the tooling cluster and reach each
> workload cluster's **private** EKS API over Transit Gateway, authenticating with **EKS Pod
> Identity** mapped to an **EKS access entry**. A break is almost always in that auth/registration path.
> **Triage rule:** if the IAM role / Pod Identity association / EKS access entry is missing or wrong → **SRE** (Terraform). If the `clusterCredentials` server/CA/key in the sub-instance Helm values is stale or mismatched → **DevProd**.

---

## Symptom

Applications in `argocd-{dev,uat,prod}` fail to sync to the remote cluster:

```
Unable to connect to cluster: the server has asked for the client to provide credentials
```
or
```
Unable to load data: error getting cached app managed resources: ... 401 Unauthorized
```
or, after an EKS rebuild/rotation:
```
x509: certificate signed by unknown authority
```

The sub-instance UI may show the target cluster as **"Unknown"**.

---

## Quick triage

1. **Is it auth or registration?** In the ArgoCD UI (Settings → Clusters) check whether the
   cluster shows `Successful` vs `Failed`/`Unknown`. Unknown ⇒ `clusterCredentials` key/name
   mismatch (DevProd). Failed with 401 ⇒ token/access-entry (SRE).
2. **Controller token:** `kubectl --context k-<x>-tooling -n argocd-<env> logs deploy/argocd-<env>-application-controller | grep -i "get-token\|exec\|denied"` — look for `aws eks get-token` failures.
3. **Access entry present:** `aws --profile <tooling-profile> eks list-access-entries --cluster-name <workload-cluster>` — the tooling ArgoCD role ARN must be listed.

---

## Root-cause classes

1. **Missing/incorrect EKS access entry on the workload cluster** — `litellm-infra-external/infra/modules/eks/access-entries.tf` (`tooling_argocd` entry + `AmazonEKSClusterAdminPolicy`); role ARNs threaded via `infra/environments/{dev,uat,prod}/main.tf` (`tooling_argocd_role_arn`) and `infra/environments/tooling/main.tf` (`argocd_cluster_targets`). Internal: SRE-owned, referenced in `bt-devprod-ai-platform-internal/k8s/overlays/tooling/argocd/argocd-instance-dev.yaml` (BTI‑1545).
2. **Pod Identity association missing / bound to wrong SA** — `litellm-infra-external/infra/stacks/argo-workflows/argocd-cluster-roles.tf` associates the role to SAs `argocd-application-controller` and `argocd-server` in `argocd-{env}`. A chart `nameOverride` that changes SA names without updating the PIA breaks auth.
3. **Stale cluster endpoint / CA** — `k8s/overlays/tooling/argocd-instances/<env>/values.yaml` (`clusterCredentials.<key>.server`, `.caData`) not refreshed after `tofu output`.
4. **`clusterCredentials` key ≠ Application `destination.name`** — see Platform variants.
5. **NetworkPolicy blocks the Pod Identity agent or remote EKS API** — `litellm-infra-external/k8s/overlays/tooling/network-policies/netpol-argocd-subinstances.yaml` (`allow-egress-pod-identity` → `169.254.170.23:80`, `allow-egress-k8s-api`); internal mirror under `k8s/overlays/tooling/argocd-instances/<env>/network-policies.yaml`.

---

## Platform variants

| Aspect | External | Internal |
|---|---|---|
| `clusterCredentials` map key / `destination.name` | short: `dev` | full name: `platform-pipeline-eks-cluster-dev` |
| Who owns access entries / PIA | same repo (`litellm-infra-external/infra`) | **SRE** (`bt-sre-platform-pipeline`) |

> **Internal:** a common trap is copying an external Application that uses `destination.name: dev`. Internal destinations must use the full cluster name. The cluster shows "Unknown" and never syncs.

---

## Diagnosis

### 1. Confirm the cluster registration
```bash
kubectl --context k-<x>-tooling -n argocd-<env> get secret -l argocd.argoproj.io/secret-type=cluster -o name
```
Inspect the cluster secret's `server` and `name` and compare against `tofu output` / the workload cluster's real endpoint.

### 2. Confirm Pod Identity is delivering credentials
```bash
kubectl --context k-<x>-tooling -n argocd-<env> exec deploy/argocd-<env>-application-controller -- \
  sh -c 'aws sts get-caller-identity'
```
Should return the `*-argocd-<env>` role. If it returns the node role or errors, the PIA is missing/misbound (SRE).

### 3. Confirm the access entry on the workload cluster
```bash
aws --profile <tooling-profile> eks describe-access-entry \
  --cluster-name <workload-cluster> --principal-arn <argocd-env-role-arn>
```
Missing ⇒ SRE adds the access entry + `AmazonEKSClusterAdminPolicy` association.

### 4. Rule out NetworkPolicy
```bash
kubectl --context k-<x>-tooling -n argocd-<env> get networkpolicy
```
Confirm egress to `169.254.170.23:80` (Pod Identity agent) and to the EKS API (443) is allowed.

---

## Fix options

### Option 1 — Refresh stale cluster credentials (Owner: DevProd)
Update `server`/`caData`/key in `k8s/overlays/tooling/argocd-instances/<env>/values.yaml` from current `tofu output`, commit to `<BRANCH>`, sync the sub-instance.

### Option 2 — Restore the access entry / Pod Identity association (Owner: SRE)
Re-apply Terraform so the access entry maps the `*-argocd-<env>` role to cluster-admin and the PIA targets the correct SA/namespace.

### Option 3 — Fix destination naming mismatch (Owner: DevProd)
Align Application `destination.name` with the `clusterCredentials` key (full cluster name on internal).

### Option 4 — Open NetworkPolicy egress (Owner: DevProd)
Add the missing egress rule in the sub-instance network-policy overlay.

---

## Verification

- ArgoCD UI → Settings → Clusters shows `Successful`.
- A previously-stuck Application transitions to `Synced`/`Healthy`.
- `aws sts get-caller-identity` from the controller pod returns the expected `*-argocd-<env>` role.

---

## Escalation / handoff

- Page: DevProd first (triage). Hand to SRE if step 2 or 3 fails (IAM/access-entry).
- Attach: controller logs, `describe-access-entry` output, the cluster secret's `name`/`server`.

---

## References

- External: `litellm-infra-external/infra/modules/eks/access-entries.tf`, `infra/stacks/argo-workflows/argocd-cluster-roles.tf`, `k8s/overlays/tooling/argocd-instances/<env>/values.yaml`, `k8s/overlays/tooling/network-policies/netpol-argocd-subinstances.yaml`
- Internal: `bt-devprod-ai-platform-internal/k8s/overlays/tooling/argocd/argocd-instance-dev.yaml`, `k8s/overlays/tooling/argocd-instances/<env>/values.yaml`; access entries / PIA in `bt-sre-platform-pipeline`
- Related runbooks: RB‑02 (ApplicationSet), RB‑03 (Image Updater), RB‑15 (branch pinning)
