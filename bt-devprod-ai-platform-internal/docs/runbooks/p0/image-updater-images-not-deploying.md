# Runbook: Images build but never deploy (Image Updater)

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** shared
**Severity:** P0
**Related code:** `k8s/base/helm-addons/argocd-image-updater.yaml`, `k8s/overlays/tooling/.../image-updater-cr.yaml`

---

## Ownership & triage banner

> **Who fixes this:** a single ArgoCD Image Updater controller (in `argocd`, watching
> `argocd-{dev,uat,prod}`) polls ECR ~every 20s and writes the new tag **in-cluster**
> (`applicationsAPIKind: kubernetes`), not to git.
> **Triage rule:** if Image Updater can't read ECR (cross-account assume-role / Pod Identity / repo
> policy) → **SRE** (IAM). If it can read ECR but the tag is ignored (CR `namePattern`/`allowTags`,
> CR namespace) → **DevProd**.

---

## Symptom

CI pushed a new image tag (visible in the ECR console), but the workload still runs the old image.
Image Updater logs show:

```
could not get tags ... no basic auth credentials
```
or
```
error: assume-role failed for arn:aws:iam::<acct>:role/...-argocd-image-updater-<env>
```
or it runs cleanly but logs `no applications found matching ...` (CR mismatch).

> Note: an Application showing **OutOfSync on the helm image parameter while running the new image**
> is *expected* (in-cluster write-back). That is **not** this runbook — see RB‑22.

---

## Quick triage

1. **Controller logs:** `kubectl --context k-<x>-tooling -n argocd logs deploy/argocd-image-updater --tail=200 | grep -iE "error|denied|no basic auth|assume"`.
2. **Does it see the Application at all?** Same logs — `processing application <name>` lines per env.
3. **Tag actually in ECR with the expected pattern?** Confirm the pushed tag matches `allowTags` for that env (SHA for dev, `v*.*.*-rc*` for uat, `v*.*.*` for prod).

---

## Root-cause classes

1. **Cross-account assume-role / Pod Identity failure** — `litellm-infra-external/infra/stacks/argo-workflows/argocd-image-updater.tf`; assume-role wrapper scripts in `k8s/overlays/tooling/helm-addons/kustomization.yaml` (nonprod/prod ECR). Internal SRE ask: `bt-devprod-ai-platform-internal/docs/sre-asks/image-updater-pia.md`.
2. **Workload-account role trust or ECR repo policy missing** — `litellm-infra-external/infra/stacks/eks/argocd.tf` (`image_updater_external_principal_arns`).
3. **New product ECR repo not in the IAM policy** — IAM ARNs are driven by `product_slugs` / `products.yaml`; Terraform must be re-applied after a registry change (SRE).
4. **ImageUpdater CR missing or `namePattern` mismatch** — internal per-product CRs in `k8s/overlays/tooling/manages-<env>/image-updater-cr.yaml`; external legacy CRs in `k8s/overlays/tooling/argocd/image-updater-cr.yaml` (product AppSet currently paused).
5. **`allowTags` regexp mismatch per env** — dev SHA `^[0-9a-f]{40}$` (internal `(-dev)?`), uat `v*.*.*-rc*`, prod `v*.*.*`.
6. **CR in the wrong namespace** — CRs must live in `argocd-<env>`; the controller is namespace-scoped (`watch.namespaces: argocd-dev,argocd-uat,argocd-prod`).

---

## Platform variants

| Aspect | External | Internal |
|---|---|---|
| Onboarding model | static CRs + a paused product AppSet | manual CR per product in `manages-<env>/image-updater-cr.yaml` |
| ECR registries | tooling + cross-account nonprod/prod | tooling + cross-account nonprod/prod |

---

## Diagnosis

### 1. Confirm ECR read works from the controller
```bash
kubectl --context k-<x>-tooling -n argocd logs deploy/argocd-image-updater --tail=300 \
  | grep -iE "tags|assume|denied"
```
Auth errors ⇒ SRE (root cause 1/2/3).

### 2. Confirm the CR matches the Application
```bash
kubectl --context k-<x>-tooling -n argocd-<env> get imageupdater -o yaml | grep -A3 namePattern
```
Compare `namePattern`/image list against the Application name and image. Wrong namespace ⇒ controller won't see it (root cause 6).

### 3. Confirm the tag pattern
Check the pushed tag against `allowTags` for the env (root cause 5).

---

## Fix options

### Option 1 — Add/repair IAM for cross-account ECR (Owner: SRE)
Re-apply Terraform so the tooling Image Updater role can `sts:AssumeRole` into `*-argocd-image-updater-<env>` and the workload ECR repo policy trusts it; include new product repos.

### Option 2 — Fix the ImageUpdater CR (Owner: DevProd)
Correct `namePattern`/`allowTags`, place the CR in `argocd-<env>`, commit to `<BRANCH>`.

### Option 3 — Force a poll (Owner: on-call)
Restart the controller to trigger an immediate poll:
```bash
kubectl --context k-<x>-tooling -n argocd rollout restart deploy/argocd-image-updater
```

---

## Verification

- Image Updater logs `updated image tag for application <name>`.
- The Application's running image matches the new ECR tag; Rollout picks it up.

---

## Escalation / handoff

- Page: DevProd (triage). Hand to SRE on any assume-role / ECR `AccessDenied`.
- Attach: controller logs, the CR YAML, the ECR tag + repo ARN.

---

## References

- Both: `k8s/base/helm-addons/argocd-image-updater.yaml`
- External: `litellm-infra-external/infra/stacks/argo-workflows/argocd-image-updater.tf`, `infra/stacks/eks/argocd.tf`, `k8s/overlays/tooling/argocd/image-updater-cr.yaml`, `k8s/overlays/tooling/helm-addons/kustomization.yaml`
- Internal: `bt-devprod-ai-platform-internal/k8s/overlays/tooling/manages-<env>/image-updater-cr.yaml`, `docs/sre-asks/image-updater-pia.md`
- Related runbooks: RB‑04 (wait-for-sync race), RB‑22 (expected OutOfSync), RB‑24 (ciRef)
