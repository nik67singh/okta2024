# SRE Ask — Storybook PR preview substrate (shared ALB + DNS hostname)

**Priority:** High — pre-merge design review for okta-one frontend has no Storybook path (legacy GHA on `langsmith-new` removed; Argo restore pending).  
**Status:** Draft — for SRE review / BTI ticket  
**Date:** 2026-07-17  
**Updated:** 2026-08-25 — GHA already removed (DPE-485); restore via Argo; shared ALB + DNS  
**Requester:** DevProd (@andrew.hummel)  
**Repo to edit (expected):** [`atko-bt/bt-sre-platform-pipeline`](https://github.com/atko-bt/bt-sre-platform-pipeline)  
**Related DevProd plan:** [okta-one-storybook-argo-port.md](../tickets/okta-one-storybook-argo-port.md)  
**Jira index:** [okta-one-storybook-jira-index.md](../tickets/okta-one-storybook-jira-index.md)

## Context

okta-one historically deployed ephemeral per-PR Storybook via GitHub Actions to legacy `langsmith-new` / `okta-one-dev`, with **one internal ALB per PR** and a raw ELB URL in the PR comment. That GHA workflow has already been deleted (DPE-485); the Helm chart under `infra/` is gone; `frontend/Dockerfile.storybook` remains. Previews are offline until the Argo path lands.

DevProd is restoring Storybook via Argo Events + Argo Workflows on the tooling cluster, deploying to **platform-dev**. Product enablement/paths live in okta-one `cicd/ci.yaml` `storybook:` (not platform `products.yaml`). We are **not** asking SRE to extend `github-runner-oidc-role`.

**Ingress decision:** do **not** recreate per-PR ALBs. Previews will use the **existing shared internal ALB** (`ai-platform-internal-dev` → Istio ingress gateway) and deterministic hostnames:

```text
https://storybook-pr-<N>.dev.atko.ai
```

Dev ALB Ingress already includes host `*.dev.atko.ai` → `istio-ingressgateway` in DevProd’s `k8s/overlays/dev/ingress/alb-ingress.yaml`.

## Asks

### 1. ECR repository (dev / nonprod account `814562774165`)

Create:

| Repository | Purpose |
|---|---|
| `okta-one/storybook-preview` | Storybook nginx images tagged `storybook-pr-<N>-<sha_short>` (amd64) |
| `okta-one/storybook-preview-cache` (optional) | Kaniko cache, if required by existing okta-one cache convention |

Mirror config of existing sibling `okta-one/*` ECR repos (e.g. `okta-one/frontend`): tag mutability, scan-on-push, encryption, cluster/node pull policy.

**Not needed:** tooling-account `helm/storybook-preview` OCI repo for v1 (chart is git-path from the platform repo).

### 2. IAM + EKS RBAC for Argo Workflows → ephemeral Helm (Storybook-only)

Dedicated Storybook identity only. Do **not** extend or reuse other product automation roles for this path.

Tooling workflows run as `argo-workflows-sa`, then assume a **Storybook-specific** workload-account role and `aws eks update-kubeconfig` against `platform-pipeline-eks-cluster-dev`.

**Create** (names negotiable; intent is Storybook-scoped):

| Resource | Suggested name | Purpose |
|---|---|---|
| IAM role | `okta-one-StorybookAutomation-dev` | Assumed by tooling Argo Workflows for Storybook deploy/destroy only |
| EKS access entry + K8s RBAC | bound to that role | Namespace-scoped rights on `okta-one-storybook` only |
| `sts:AssumeRole` | from tooling `ai-platform-internal-argo-workflows-tooling` (or equivalent) | Workflows may assume the Storybook role |

That assumed identity needs to:

- `helm upgrade --install` / `helm uninstall` release `storybook-pr-*` in namespace `okta-one-storybook`
- create/update/delete Deployment, Service, **VirtualService**, and related chart objects in that namespace
- `get`/`list`/`watch` Deployment (readiness wait) — **not** polling a new ALB Ingress hostname

Also ensure the tooling workflow role can **push** to `okta-one/storybook-preview` in `814562774165`. If an existing ECR push statement already covers `okta-one/*`, that is fine; the **assume-role automation identity** for Helm must still be the Storybook-specific role above.

### 3. DNS / ACM / Gateway confirmation for `storybook-pr-*.dev.atko.ai`

Please confirm:

1. **DNS:** `*.dev.atko.ai` (or equivalent) resolves to the platform-dev Istio/ALB ingress path.  
2. **ACM:** TLS cert on that listener covers `storybook-pr-<N>.dev.atko.ai` (single-label wildcard `*.dev.atko.ai`).  
3. **Istio Gateway (`agents-gateway`):** hosts allowlist (if any) permits `storybook-pr-*.dev.atko.ai` or a broad `*.dev.atko.ai`.  
4. **No new ALB** and **no new per-PR load balancers** are required for this feature.

If anything is missing, extend DNS/ACM/Gateway for `storybook-pr-*.dev.atko.ai` — **not** provision ALBs per Storybook PR.

### 4. Namespace (FYI — DevProd-owned)

DevProd will create `okta-one-storybook` via ArgoCD:

- Istio injection **enabled** (gateway → VirtualService → mesh Service)
- NetworkPolicies allowing ingress from `istio-ingress` (Kyverno `require-network-policy`)
- Do **not** create `okta-one-dev` on the new cluster

Call out if SRE requires additional labels/taints for this namespace.

## Explicit non-asks

- Do **not** update `github-runner-oidc-role` / ARC runner permissions for Storybook — GHA path is already deleted.  
- Do **not** create namespace `okta-one-dev` on the new cluster.  
- Do **not** enable or size for **per-PR internal ALBs** for Storybook.  
- Do **not** reuse other product automation roles / RBAC for Storybook Helm; use `okta-one-StorybookAutomation-dev` (or equivalent) only.  
- UAT/prod Storybook previews — out of scope.

## Target values (for tickets / runbooks)

| Item | Value |
|---|---|
| AWS account | `814562774165` (`okta-bt-bt-sre-platform-dev`) |
| Region | `us-west-2` |
| Cluster | `platform-pipeline-eks-cluster-dev` |
| Namespace | `okta-one-storybook` |
| ECR | `okta-one/storybook-preview` |
| Public URL pattern | `https://storybook-pr-<N>.dev.atko.ai` |
| Ingress path | Shared ALB → Istio gateway → VirtualService (DevProd chart) |
| Deployer | Argo Workflows on tooling (`platform-pipeline-eks-cluster-tooling`) |
| Automation role | `okta-one-StorybookAutomation-dev` |

## Verification (after delivery)

```bash
export AWS_PROFILE=okta-bt-bt-sre-platform-dev

# ECR exists
aws ecr describe-repositories --repository-names okta-one/storybook-preview --region us-west-2

# DNS / TLS (wildcard *.dev.atko.ai should answer)
dig +short storybook-pr-0.dev.atko.ai
curl -sI "https://storybook-pr-0.dev.atko.ai" | head -5   # may 404 until a release exists; TLS + route matter

# After DevProd syncs ns Application:
kubectl --context k-int-dev get ns okta-one-storybook

# After a smoke-test PR (DevProd) — expect ZERO new ALBs for that PR:
kubectl --context k-int-dev get ingress -A | grep -i storybook || true
kubectl --context k-int-dev get virtualservice -n okta-one-storybook
# PR comment should be https://storybook-pr-<N>.dev.atko.ai
```

## References

- Legacy workflow (already deleted, DPE-485): was `okta-one/.github/workflows/storybook-preview.yml`  
- Shared ALB wildcard: `k8s/overlays/dev/ingress/alb-ingress.yaml` (`*.dev.atko.ai`)  
- DevProd plan: [okta-one-storybook-argo-port.md](../tickets/okta-one-storybook-argo-port.md)  
