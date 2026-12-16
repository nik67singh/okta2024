# DevProd — Restore okta-one Storybook PR previews via Argo (GHA already removed)

**Audience:** DevProd  
**Type:** Epic / workstream planning doc (source for DPE Jira tickets)  
**Date:** 2026-07-17  
**Updated:** 2026-08-25 — ALB: shared + DNS; GHA already gone; product config in `cicd/ci.yaml`; DevProd lands ci.yaml + Dockerfile on DPE-485  
**Owner (DevProd):** @andrew.hummel  
**Related:** Product ask (broken legacy GHA on `langsmith-new`); [SRE ask](../sre-asks/okta-one-storybook-preview.md); [product reply draft](../product-asks/okta-one-storybook-gha-retirement.md); [Jira index](./okta-one-storybook-jira-index.md)

## Problem

okta-one used a GitHub Actions workflow (`.github/workflows/storybook-preview.yml`) that deployed per-PR Storybook previews to the **legacy** `langsmith-new` cluster / `okta-one-dev` namespace. Designers and product use those links for pre-merge frontend review.

That path broke (preview URL posted, ALB not resolving) on infrastructure DevProd no longer owns. Storybook was **never** in the original okta-one → platform CI/CD scope; it stayed okta-one-owned GHA + Helm.

**Current okta-one state (as of 2026-08):**
- GHA workflow **already deleted** (`0958196d` / DPE-485 — “Migrating to platform Argo deployment”)
- `infra/helm/storybook-preview/` **already gone** (with the broader `infra/` cleanup)
- `frontend/Dockerfile.storybook` (+ stories) **still present** — DevProd verifies/fixes for Argo under DPE-485; product owns afterward

Pre-merge Storybook review is therefore **missing** until the Argo path lands. This workstream restores it; it is not “delete GHA” anymore.

## Goal

Restore pre-merge Storybook review on the **new** platform (GHA already retired):

1. Frontend-touching PR opens/updates → Argo Workflow builds Storybook image → ephemeral Helm release on **dev** workload cluster  
2. Workflow posts a **Storybook Preview** link on the PR  
3. PR close → Helm uninstall + ECR tag cleanup + comment removal  

**Out of scope:** adding a long-lived `storybook` service to `cicd/ci.yaml`, updating `github-runner-oidc-role`, preserving legacy raw `*.elb.amazonaws.com` URLs, Studio’s separate `Studio/apps/storybook` tree (legacy GHA only covered **frontend** Storybook).

## Ingress / ALB direction (decided)

**Do not** recreate legacy one-internal-ALB-per-PR.

| | Legacy GHA | New platform (this workstream) |
|---|---|---|
| Load balancer | New internal ALB per PR | **Shared** `ai-platform-internal-dev` ALB → Istio ingress gateway |
| URL in PR comment | `http://internal-….elb.amazonaws.com` | `https://storybook-pr-<N>.dev.atko.ai` |
| Routing | Hostless ALB Ingress on the Storybook Service | Istio `VirtualService` on `agents-gateway` |
| Cold start | Minutes (ALB provision) | Pod/rollout ready only (ALB already exists) |

Dev ALB Ingress already has host `*.dev.atko.ai` → `istio-ingressgateway` (`k8s/overlays/dev/ingress/alb-ingress.yaml`). `storybook-pr-<N>.dev.atko.ai` fits that wildcard; per-PR routing is a VirtualService, not a new ALB.

**Rationale:** reviewers need a stable VPN link, not raw ELB hostnames. Per-PR ALBs are cost, quota, and latency debt the shared platform ingress avoids.

## Locked behavior

| Concern | Spec |
|---|---|
| Trigger | `pull_request` opened / synchronize / reopened when changed files include `frontend/**`; destroy on `closed` |
| Deploy shape | Standalone Helm release `storybook-pr-<N>` = Deployment + Service + **VirtualService** (not a per-PR ALB Ingress) |
| URL | `https://storybook-pr-<N>.dev.atko.ai` (VPN / internal ALB path, same trust boundary as other `*.dev.atko.ai` hosts) |
| Image | `frontend/Dockerfile.storybook` from okta-one repo root; tag `storybook-pr-<N>-<sha_short>` (ECR cleanup must match this prefix; legacy GHA used `pr-<N>-<sha>-<attempt>`) |
| Build platform | `linux/amd64` (match legacy `docker buildx --platform linux/amd64`) |
| Chart ownership | Platform repo `k8s/charts/storybook-preview/` (re-author from last known okta-one chart in git history; Ingress → VirtualService). Preserve prior resource requests/limits (≈50m/64Mi req, 100m/128Mi lim) unless sizing is revisited. |
| Cluster | `platform-pipeline-eks-cluster-dev` (not `langsmith-new`) |
| Namespace | `okta-one-storybook` (shared; equivalent of legacy `okta-one-dev` for this use case — **not** `okta-one-dev`) |
| ECR | `814562774165.dkr.ecr.us-west-2.amazonaws.com/okta-one/storybook-preview` |
| Env | Dev only |

## Namespace / mesh

Prefer **`okta-one-storybook` with Istio injection enabled** (gateway → VirtualService → mesh Service). NetworkPolicies should allow ingress from `istio-ingress` (same as `product-namespace` chart).

Legacy “escape the mesh for target-type:ip ALB” is **no longer required** under the shared-hostname model.

## Architecture

```text
GitHub PR (frontend/**)
  → Argo Events Sensor (tooling)
  → ClusterWorkflowTemplate agents-pipeline-storybook
       deploy: path-filter → clone okta-one → kaniko → helm upgrade
            → wait Deployment ready → PR comment https://storybook-pr-<N>.dev.atko.ai
       destroy: helm uninstall → ECR cleanup → delete comment
  → dev cluster ns okta-one-storybook
       VirtualService host storybook-pr-<N>.dev.atko.ai → nginx Service
  → shared ALB (*.dev.atko.ai) → istio-ingressgateway
```

Reuse **workflow mechanics** from existing CWTs where useful (kaniko, GitHub App comment/status, assume-role → kubeconfig shape). Storybook uses a dedicated `okta-one-StorybookAutomation-dev` role and `okta-one-storybook` namespace only — do not share this identity with other product automation roles. **Do not** use AppSet for v1 (imperative Helm keeps lifecycle simple). **Do not** poll Ingress for a new ALB hostname.

## Ownership split (product config vs platform machinery)

| Concern | Owner | Where |
|---|---|---|
| Initial `storybook:` block + schema comment | **DevProd** (DPE-485 okta-one PR); product owns toggles after | `okta-one/cicd/ci.yaml` top-level `storybook:` |
| Initial Dockerfile verify/fix for Argo/kaniko | **DevProd** (same okta-one PR); product owns stories + later Dockerfile edits | `frontend/Dockerfile.storybook` |
| Sensors, CWT, mutex, PR comments, destroy | **DevProd** | platform workflow-templates + sensor chart |
| Helm chart + `okta-one-storybook` ns | **DevProd** | platform charts / manages-dev |
| ECR + StorybookAutomation IAM + DNS/ACM | **SRE** | [sre-ask](../sre-asks/okta-one-storybook-preview.md) |

**Not** a `services:` entry in ci.yaml (wrong lifecycle). **No** fat `storybook:` config in platform `products.yaml` — CWT **discover-after-clone**: read `cicd/ci.yaml`; if `storybook.enabled != true` or block missing → skip deploy.

### Product `cicd/ci.yaml` schema

```yaml
# Ephemeral PR Storybook preview (Argo). Not a deployable service.
storybook:
  enabled: true
  dockerfile: frontend/Dockerfile.storybook
  watchPaths:
    - frontend/
  # optional — platform defaults if omitted:
  # ecrRepo: okta-one/storybook-preview   # default: {slug}/storybook-preview
  # hostPattern: storybook-pr-{n}.dev.atko.ai
  # resources:
  #   requests: { cpu: 50m, memory: 64Mi }
  #   limits:   { cpu: 100m, memory: 128Mi }
```

## DevProd work breakdown

### DPE-A — Chart + namespace substrate
- Re-author `k8s/charts/storybook-preview/` from last okta-one chart in git history (path already deleted on main)
- Replace ALB `Ingress` with Istio `VirtualService` (gateway + host `storybook-pr-<N>.dev.atko.ai`), matching `next-app` / platform gateway conventions
- Defaults: new ECR path, `namespace: okta-one-storybook`, prior CPU/memory requests/limits, `agents-platform-best-effort` PriorityClass, owner labels
- ArgoCD Application (dev) for Namespace + NetworkPolicies (+ quota/limitrange), **with** istio-injection (mesh-friendly)
- Wire into `k8s/overlays/tooling/manages-dev/`
- Confirm no extra ALB Ingress rule needed beyond existing `*.dev.atko.ai` (document if an explicit host rule is desired for clarity)

### DPE-B — Workflow + Sensors
- CWT `agents-pipeline-storybook` (`deploy` / `destroy`) in `k8s/charts/agents-platform-workflow-templates/`
- Products-driven Sensors `sensor-storybook-deploy.yaml` / `sensor-storybook-destroy.yaml` (PR open/sync/reopen/close for product repo)
- **Deploy setup:** clone → resolve `cicd/ci.yaml` (respect `ci-path` / products.yaml `path:`) → parse `storybook:` → if disabled/absent **skip**; else path-filter via `watchPaths`, kaniko **`linux/amd64`**, tag `storybook-pr-<N>-<sha_short>`, helm (optional resource overrides from ci.yaml), comment fixed HTTPS URL from `hostPattern` (default `storybook-pr-{n}.dev.atko.ai`)
- Mutex / concurrency per `storybook-pr-<N>`
- Marker-based PR comment upsert/delete (`<!-- storybook-preview -->`); comment steps best-effort
- On deploy failure: failure signal on PR (comment and/or `ci/storybook-preview`)
- Chart-only platform changes do not refresh open PRs until next watchPath-matching push

### DPE-C — Product contract + cutover + validation
- **DevProd** okta-one PR: add `storybook:` to `cicd/ci.yaml` + schema comment; verify/fix `frontend/Dockerfile.storybook` for Argo/kaniko (`linux/amd64`, monorepo context, public.ecr bases); scrub stale GHA/helm ownership docs
- After SRE ask lands: sync tooling + smoke-test
- Reply to product ticket with URL / ownership facts (product owns Dockerfile/stories + ci.yaml toggles going forward)

## Dependencies

| Dependency | Owner | Doc |
|---|---|---|
| ECR `okta-one/storybook-preview` (+ cache if needed) | SRE | [okta-one-storybook-preview.md](../sre-asks/okta-one-storybook-preview.md) |
| Dedicated IAM/RBAC: `okta-one-StorybookAutomation-dev` → helm in `okta-one-storybook` only | SRE | same |
| Confirm DNS/ACM/Gateway cover `storybook-pr-*.dev.atko.ai` | SRE | same |
| Initial `cicd/ci.yaml` `storybook:` + Dockerfile land | **DevProd** on DPE-485 (okta-one PR) | product repo |

## Acceptance criteria

- [ ] PR matching `watchPaths` gets a workflow run and VPN-reachable `https://storybook-pr-<N>.dev.atko.ai`  
- [ ] **No new ALB** per Storybook PR (shared platform ALB only)  
- [ ] PR outside `watchPaths` / `storybook.enabled: false` skips deploy  
- [ ] PR close removes Helm release, ECR tags (`storybook-pr-<N>-*`), and marker comment  
- [ ] Concurrent PRs get distinct hosts/releases without ALB proliferation  
- [ ] No reliance on `github-runner-oidc-role`  
- [ ] Image `linux/amd64`; toggling ci.yaml `enabled`/paths does not require a platform `products.yaml` edit  

## Implementation checklist

1. File SRE ask / BTI from [okta-one-storybook-preview.md](../sre-asks/okta-one-storybook-preview.md)  
2. Create `k8s/charts/storybook-preview/` (git history; VirtualService; resource defaults)  
3. Dev ArgoCD Application for `okta-one-storybook` ns + netpols  
4. Implement `agents-pipeline-storybook` CWT reading **`cicd/ci.yaml` `storybook:`** (skip-if-disabled)  
5. Publish/sync workflow-templates chart  
6. Products-driven storybook Sensors  
7. Wire StorybookAutomation role ARN in CWT values  
8. okta-one PR (DevProd): `storybook:` in `cicd/ci.yaml` + schema docs; Dockerfile verify/fix for kaniko; scrub stale punch-list  
9. Wait for SRE ECR + IAM/RBAC (+ DNS/ACM if needed)  
10. Sync + smoke-test throwaway frontend PR  
11. Product handoff / close with cluster/ns/ECR/hostname facts  

## Non-goals / later

- Fat `storybook:` block in platform `products.yaml`  
- Storybook as `services:` / Image Updater / env Rollout  
- OCI-publish chart; UAT/prod Storybook; per-PR ALBs  
- Studio `Studio/apps/storybook` in the same block  
- Thin `products.yaml` boolean gate (multi-product optimization later)  
