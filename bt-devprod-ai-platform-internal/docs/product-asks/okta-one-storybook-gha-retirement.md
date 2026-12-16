# Product ask / reply — okta-one Storybook PR previews (restore via Argo)

**Audience:** okta-one frontend / design / product  
**Sender:** DevProd  
**Date:** 2026-07-17  
**Updated:** 2026-08-25 — GHA already removed (DPE-485); restore via Argo; URL `https://storybook-pr-<N>.dev.atko.ai`; product config in `cicd/ci.yaml`  
**Related:** [DevProd workstream](../tickets/okta-one-storybook-argo-port.md); [SRE ask](../sre-asks/okta-one-storybook-preview.md); [Jira index](../tickets/okta-one-storybook-jira-index.md)

## Their ask (summary)

Legacy GHA workflow `.github/workflows/storybook-preview.yml` deployed per-PR Storybook to `langsmith-new` / `okta-one-dev`. Previews are used for pre-merge design review. The workflow broke (URL posted, ALB not resolving) on legacy cluster infra DevProd no longer supports.

They asked for:

1. `okta-one-dev` (or equivalent) on the new cluster with RBAC/ingress for ephemeral Helm  
2. ECR `okta-one-dev-storybook-preview` (or equivalent) reachable from the new cluster  
3. `github-runner-oidc-role` updated (or replaced) to deploy to the new cluster  
4. Guidance on cluster / namespace / ingress class changes for the GHA workflow  

## What already happened in okta-one

- GHA workflow **deleted** (`0958196d` / DPE-485 — migrating to platform Argo)  
- `infra/helm/storybook-preview/` **already gone**  
- `frontend/Dockerfile.storybook` (+ stories) **kept**  

So there is currently **no** automated Storybook preview path. DevProd is restoring it on the new platform.

## DevProd decision

We did **not** retarget GHA onto the new cluster. Storybook PR previews return via **Argo Events + Argo Workflows**. No `github-runner-oidc-role` changes.

UX for reviewers: a PR comment with a VPN-reachable Storybook link when frontend files change; cleanup when the PR closes.

### URL / ALB change (intentional)

Legacy posted a **raw internal ALB hostname** and created a **new ALB per PR**. On the new platform we will **not** do that.

| | Legacy | New |
|---|---|---|
| Link | `http://internal-….elb.amazonaws.com` | `https://storybook-pr-<N>.dev.atko.ai` |
| Load balancer | One ALB per open Storybook PR | Shared platform ALB → Istio gateway |
| Time to first useful link | Often waits on ALB provisioning | Waits on image build + pod ready only |

Same outcome for design review; better cost/latency; one small habit change (bookmark the `storybook-pr-N` host pattern).

## Mapping: request → new world

| They asked | New world |
|---|---|
| Cluster `langsmith-new` | `platform-pipeline-eks-cluster-dev` |
| Namespace `okta-one-dev` | `okta-one-storybook` (dedicated shared ns; not `okta-one-dev`) |
| ECR `okta-one-dev-storybook-preview` | `okta-one/storybook-preview` in account `814562774165` |
| Update `github-runner-oidc-role` | **No** — GHA already gone; dedicated Argo StorybookAutomation IAM |
| Ingress / workflow env guidance | GHA deleted; routing via Istio VirtualService on shared ALB |

## What stays the same for you

- Trigger: PRs that touch paths you declare (default `frontend/**` via `cicd/ci.yaml` `storybook.watchPaths`)  
- Artifact: static Storybook via `frontend/Dockerfile.storybook` (+ stories)  
- One preview environment per PR; torn down on close  
- Comment marker `<!-- storybook-preview -->` (upsert on update, delete on close)  
- VPN / internal access path (not a public internet Storybook)  

## What changes for you

| Change | Detail |
|---|---|
| CI system | Argo Workflows on tooling cluster (GHA already removed) |
| Preview URL | `https://storybook-pr-<N>.dev.atko.ai` (not raw ELB) |
| **Config home** | Top-level `storybook:` in **`cicd/ci.yaml`** (enable/paths/dockerfile) — **not** a `services:` entry |
| **Initial land (DPE-485)** | **DevProd** authors the okta-one PR for `cicd/ci.yaml` `storybook:` **and** any Dockerfile fixes for Argo/kaniko; **after that** you own toggles + Dockerfile/stories |
| Helm chart location | Platform repo `k8s/charts/storybook-preview/` (`infra/helm/` already gone) |
| Namespace name | `okta-one-storybook` on the new cluster |
| Status checks | May show `ci/storybook-preview` from Argo |

## What you do **not** need to do

- Add Storybook as a normal `services:` row in `cicd/ci.yaml`  
- Maintain OIDC / runner IAM for Storybook deploy  
- Delete the GHA workflow again (already done)  
- Edit platform `products.yaml` to turn Storybook on/off  

## Slack / Jira reply (copy-paste)

> Thanks for the write-up — agreed design review lost Storybook when the legacy `langsmith-new` path died. The GHA workflow is already removed (DPE-485); we’re restoring previews on the new platform via Argo Workflows (not by retargeting GHA / `github-runner-oidc-role`).
>
> **Targets:**
> - Cluster: `platform-pipeline-eks-cluster-dev`
> - Namespace: `okta-one-storybook`
> - ECR: `okta-one/storybook-preview`
> - Preview URL: `https://storybook-pr-<N>.dev.atko.ai` on the **shared** platform ALB / Istio gateway
> - **Your config:** top-level `storybook:` in `cicd/ci.yaml` (enabled / dockerfile / watchPaths) — not a long-lived service entry. DevProd lands the initial `cicd/ci.yaml` block **and** any Dockerfile Argo/kaniko fixes under DPE-485; after that you own toggles + Dockerfile/stories without a platform registry change.
>
> **Intentional change from legacy:** no per-PR ALB / raw `*.elb.amazonaws.com` links.
>
> **You own after cutover:** `frontend/Dockerfile.storybook` + stories + ci.yaml toggles.  
> **Already gone:** GHA workflow + `infra/helm/storybook-preview/`. Please scrub punch-list text that still calls Storybook helm okta-one-owned.
>
> Tracking: DPE-485 + SRE ask for ECR/IAM + DNS/ACM. We’ll ping when smoke-tests are ready.

## Cutover checklist (okta-one repo)

- [x] GHA workflow deleted (DPE-485)  
- [x] `infra/helm/storybook-preview/` gone  
- [ ] DevProd (DPE-485): verify/fix `frontend/Dockerfile.storybook` for Argo/kaniko (+ dockerignore / Storybook app config as needed)  
- [ ] DevProd (DPE-485): add `storybook:` block to `cicd/ci.yaml` (+ schema comment)  
- [ ] Update docs that still describe GHA Storybook / raw ALB URLs / okta-one-owned Storybook helm  
- [ ] Brief designers: `https://storybook-pr-<N>.dev.atko.ai` when Argo path is live  
