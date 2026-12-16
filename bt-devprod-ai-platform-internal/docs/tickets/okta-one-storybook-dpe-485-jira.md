# DPE-485 — Jira description (updated 2026-08-25)

**Ticket:** [DPE-485](https://oktainc.atlassian.net/browse/DPE-485)  
**Summary (suggested):** Restore okta-one Storybook PR previews via Argo (GHA already removed)  
**Paste below into the Jira description** (replace the current body).

> **Correction (2026-09-09, PR #100 review):** every `linux/amd64` reference below
> is superseded — `agents-pipeline-storybook`'s kaniko build targets
> **`linux/arm64`**, matching this cluster's Bottlerocket arm64 nodes and the
> `storybook-preview` chart's own `kubernetes.io/arch: arm64` nodeSelector. An
> amd64 image would not run on the scheduled nodes. This snapshot is left as-is
> below (matches the original Jira text); the implementation intentionally
> deviates. Update the live Jira ticket text separately if this snapshot is
> re-synced.

This ticket is the **full DevProd workstream** (chart, ns, Sensors, CWT, okta-one `cicd/ci.yaml` + Dockerfile land, smoke, handoff). SRE is a separate BTI. DevProd authors the initial okta-one PR for `cicd/ci.yaml` `storybook:` **and** any `frontend/Dockerfile.storybook` fixes needed for Argo/kaniko. Product owns stories + future Dockerfile/`watchPaths`/enable toggles **after** that land.

Planning docs (remote, `feature/okta-one-bootstrap`):
- [DevProd workstream](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/tickets/okta-one-storybook-argo-port.md)
- [Ticket index](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/tickets/okta-one-storybook-jira-index.md)
- [SRE ask](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/sre-asks/okta-one-storybook-preview.md)
- [Product reply](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/product-asks/okta-one-storybook-gha-retirement.md)

---

## Background

okta-one used a legacy GitHub Actions workflow (`.github/workflows/storybook-preview.yml`) that deployed per-PR Storybook previews to the legacy `langsmith-new` cluster / `okta-one-dev` namespace. Designers and product use those links for pre-merge frontend review. That path broke (preview URL posted, ALB never resolved) on infrastructure DevProd no longer owns. Storybook was never in the original okta-one → platform CI/CD scope; it stayed okta-one-owned GHA + Helm.

**Current okta-one state:**
- GHA workflow **already deleted** (`0958196d` / this ticket’s early cutover — “Migrating to platform Argo deployment”)
- `infra/helm/storybook-preview/` **already gone**
- `frontend/Dockerfile.storybook` (+ stories) **still present**

Pre-merge Storybook review is therefore **missing** until the Argo path lands. This story **restores** Storybook previews on the DevProd platform (Argo-native). It is not “delete GHA” anymore.

Full plan: [okta-one-storybook-argo-port.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/tickets/okta-one-storybook-argo-port.md).

## What you are doing (all DevProd)

1. Re-author Storybook Helm chart in the platform repo (VirtualService, not per-PR ALB Ingress).
2. Stand up mesh-enabled ns `okta-one-storybook` on platform-dev.
3. Add CWT `agents-pipeline-storybook` + products-driven Sensors; workflow **reads product `cicd/ci.yaml` `storybook:`** (discover-after-clone; skip if disabled/absent) — **not** a fat block in platform `products.yaml`.
4. Okta-one PR (DevProd): land `cicd/ci.yaml` `storybook:` + schema comment; verify/fix `frontend/Dockerfile.storybook` for Argo/kaniko (`linux/amd64`, build context, ECR-public bases); scrub stale docs.
5. Smoke-test after SRE BTI; product handoff with new URL pattern.

## Steps

1. **(chart)** Re-author `k8s/charts/storybook-preview/` from the last okta-one chart in git history (path already gone on main). Replace ALB Ingress with Istio VirtualService (`agents-gateway`, host `storybook-pr-<N>.dev.atko.ai`). Defaults: ECR `okta-one/storybook-preview`, `namespace: okta-one-storybook`, prior resources (≈50m/64Mi req, 100m/128Mi lim), best-effort PriorityClass, owner labels.

2. **(namespace)** Dev ArgoCD Application for `okta-one-storybook` Namespace + mesh-friendly NetworkPolicies (ingress from `istio-ingress`), `istio-injection` enabled. Wire into `k8s/overlays/tooling/manages-dev/`.

3. **(workflow)** CWT `agents-pipeline-storybook` (`deploy` / `destroy`) in `k8s/charts/agents-platform-workflow-templates/`:
   - clone product repo → read `cicd/ci.yaml` `storybook:` (respect `ci-path` / products.yaml `path:`)
   - if `enabled != true` or block missing → **skip** (success, no preview)
   - else path-filter via `watchPaths` → kaniko **`linux/amd64`** of `dockerfile` → tag `storybook-pr-<N>-<sha_short>` → helm upgrade → wait Deployment ready → PR comment
   - destroy: uninstall + ECR cleanup `storybook-pr-<N>-*` + delete marker comment
   - deploy failure → visible PR signal; comment upsert best-effort

4. **(sensors)** Products-driven `sensor-storybook-deploy.yaml` / `sensor-storybook-destroy.yaml` (PR opened/synchronize/reopened/closed for product repo). Path gating is **ci.yaml `watchPaths`**, not hardcoded only in the Sensor.

5. **(comment)** Marker `<!-- storybook-preview -->` upsert/delete; URL from `hostPattern` (default `https://storybook-pr-<N>.dev.atko.ai`); mutex per `storybook-pr-<N>`.

6. **(okta-one product repo — DevProd lands)** Single okta-one PR covering:
   - top-level `cicd/ci.yaml` `storybook:` (see Notes) + header schema comment
   - `frontend/Dockerfile.storybook`: keep present; **fix if needed** so kaniko/`linux/amd64` builds cleanly (context = monorepo root, public.ecr bases, any dockerignore/Storybook build quirks)
   - scrub `cicd/README.md` / punch-list text that still says Storybook helm is okta-one-owned or describes GHA
   - After merge: product owns stories + future Dockerfile/`watchPaths`/enable toggles (no platform `products.yaml` edit)

7. **(smoke)** After SRE BTI (ECR + IAM/RBAC + DNS/ACM/Gateway), sync tooling manifests; smoke-test throwaway frontend PR; verify `enabled: false` skips.

8. **(handoff)** Reply to product ticket: [okta-one-storybook-gha-retirement.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/product-asks/okta-one-storybook-gha-retirement.md).

## Acceptance criteria

- [ ] PR matching `watchPaths` → workflow + VPN-reachable `https://storybook-pr-<N>.dev.atko.ai`
- [ ] No new ALB per Storybook PR (shared platform ALB only)
- [ ] Outside watchPaths / `storybook.enabled: false` → skip deploy
- [ ] PR close removes Helm release, ECR tags, marker comment
- [ ] Concurrent PRs → distinct hosts/releases, no ALB sprawl
- [ ] Image `linux/amd64`; deploy failure leaves a PR signal
- [ ] No `github-runner-oidc-role`; no fat Storybook config in platform `products.yaml`
- [ ] okta-one `cicd/ci.yaml` contains the `storybook:` contract (DevProd-authored initial land)
- [ ] `frontend/Dockerfile.storybook` builds under Argo/kaniko (DevProd verified/fixed on this ticket)

## Notes

- **Cluster:** `platform-pipeline-eks-cluster-dev`; **dev only**.
- **Namespace:** `okta-one-storybook` (not `okta-one-dev`).
- **Ingress:** shared `*.dev.atko.ai` ALB → istio-ingressgateway → VirtualService (not per-PR ALB).
- **Identity:** `okta-one-StorybookAutomation-dev` + ECR `814562774165.dkr.ecr.us-west-2.amazonaws.com/okta-one/storybook-preview`. Do not reuse other product automation roles; do not update `github-runner-oidc-role`.
- **v1:** imperative Helm (no AppSet).
- **Config home:** product `cicd/ci.yaml` `storybook:` — **not** a `services:` entry; **not** platform `products.yaml` fat block.
- **Out of scope:** Studio `Studio/apps/storybook`; UAT/prod Storybook; per-PR ALBs; raw ELB URLs; long-lived Storybook Rollout.
- **SRE dependency (separate BTI):** [okta-one-storybook-preview.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/sre-asks/okta-one-storybook-preview.md). Steps 1–2 parallel; e2e smoke needs SRE.
- **Ownership:** This DPE ticket = all DevProd implementation above, **including** the okta-one `cicd/ci.yaml` + Dockerfile land PR. SRE = BTI only. After cutover, product maintains Dockerfile/stories + future ci.yaml toggles.

### okta-one `cicd/ci.yaml` `storybook:` block (step 6)

```yaml
# Ephemeral PR Storybook preview (Argo). Not a deployable service.
storybook:
  enabled: true
  dockerfile: frontend/Dockerfile.storybook
  watchPaths:
    - frontend/
  # optional overrides — platform defaults if omitted:
  # ecrRepo: okta-one/storybook-preview
  # hostPattern: storybook-pr-{n}.dev.atko.ai
  # resources:
  #   requests: { cpu: 50m, memory: 64Mi }
  #   limits:   { cpu: 100m, memory: 128Mi }
```
