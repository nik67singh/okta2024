# CLAUDE.md

This file provides guidance to Claude Code when working with this repository.

## Project Overview

Infrastructure for deploying **okta-one** (the first product on the internal AI agent platform) using Kubernetes (EKS) and GitOps. Designed to host additional AI-agent products over time — see `README.md` for the multi-product framing.

DevProd scope is CI/CD only: ArgoCD, Argo Workflows, Argo Events, Helm charts, and Kubernetes manifests. All cluster infrastructure (EKS, networking, IAM, DNS) is owned by SRE — see [BTI-1545](https://oktainc.atlassian.net/browse/BTI-1545).

**Services deployed (okta-one):**
- `okta-one/api` — FastAPI backend (Python 3.12)
- `okta-one/frontend` — Next.js frontend (Node 20)
- `okta-one/backend/agent` — LangGraph agent (LangSmith PATCH deploy, not a standard k8s Rollout)

**Domains:**
- Dev: `one.dev.atko.ai`
- UAT: `one.uat.atko.ai`
- Prod: `one.atko.ai` (out of scope until SRE delivers prod cluster)

Tooling-cluster shared infra hostnames: `argo.tooling.atko.ai`, `workflows.atko.ai`, `argo-events.tooling.atko.ai` (delegated zones — see BTI-1545 Ask 8).

## AWS Accounts & kubectl Contexts

| Environment | AWS Profile | Account | Region | Hosts |
|-------------|-------------|---------|--------|-------|
| Dev / UAT | `okta-bt-bt-sre-platform-dev` | `814562774165` | `us-west-2` | dev + uat EKS workload clusters |
| Prod | `okta-bt-bt-sre-platform-prod` | `334360387253` | `us-west-2` | prod EKS workload cluster |
| Tooling | `okta-bt-bt-sre-platform-tooling` | `414348678967` | `us-west-2` | tooling EKS cluster (ArgoCD sub-instances, Argo Workflows, Argo Events) |

The `AWS Profile` column values are the literal AWS CLI profile names — pass them as `--profile <name>` or set `AWS_PROFILE=<name>` before running any `aws` / `tofu` / `eksctl` / `argocd` command that touches that environment. SRE owns the underlying account provisioning ([BTI-1545](https://oktainc.atlassian.net/browse/BTI-1545)); DevProd consumes via these profiles.

```bash
# Examples
AWS_PROFILE=okta-bt-bt-sre-platform-tooling aws eks list-clusters --region us-west-2
AWS_PROFILE=okta-bt-bt-sre-platform-dev aws ecr describe-repositories --region us-west-2
aws sts get-caller-identity --profile okta-bt-bt-sre-platform-prod
```

Local zshrc kubectl-context aliases (each alias also implies its corresponding AWS profile):

| Alias | Cluster | AWS Profile |
|-------|---------|-------------|
| `k-int-tooling` | `platform-pipeline-eks-cluster-tooling` | `okta-bt-bt-sre-platform-tooling` |
| `k-int-dev` | `platform-pipeline-eks-cluster-dev` | `okta-bt-bt-sre-platform-dev` |
| `k-int-uat` | `platform-pipeline-eks-cluster-uat` | `okta-bt-bt-sre-platform-dev` |
| `k-int-prod` | `platform-pipeline-eks-cluster-prod` (when provisioned) | `okta-bt-bt-sre-platform-prod` |

When the user says "switch to dev/uat/prod/tooling", run the corresponding `k-int-*` alias AND export the matching `AWS_PROFILE` before any AWS CLI calls in that turn.

## ArgoCD Sub-instances

ArgoCD sub-instances in the tooling cluster manage the workload clusters (one sub-instance per env):

| Namespace | Manages | Access (port-forward until ingress) |
|-----------|---------|--------------------------------------|
| `argocd-dev` | dev cluster | `https://argo.dev.atko.ai` (VPN) or `kubectl port-forward svc/argocd-dev-server -n argocd-dev 8080:80` |
| `argocd-uat` | uat cluster | `https://argo.uat.atko.ai` (VPN) or `kubectl port-forward svc/argocd-uat-server -n argocd-uat 8081:80` |

```bash
# Dev ArgoCD login
kubectl --context k-int-tooling port-forward svc/argocd-dev-server -n argocd-dev 8080:80 &
argocd login localhost:8080 --username admin \
  --password $(kubectl --context k-int-tooling get secret -n argocd-dev argocd-dev-initial-admin-secret \
    -o jsonpath='{.data.password}' | base64 -d) --plaintext

# UAT ArgoCD login
kubectl --context k-int-tooling port-forward svc/argocd-uat-server -n argocd-uat 8081:80 &
argocd login localhost:8081 --username admin \
  --password $(kubectl --context k-int-tooling get secret -n argocd-uat argocd-uat-initial-admin-secret \
    -o jsonpath='{.data.password}' | base64 -d) --plaintext
```

## Layout

```
.
├── helm-versions.yaml              Central chart-version registry
├── versions.yaml                   Per-product container image tag pins (updated by pipeline)
├── k8s/
│   ├── base/                       Product-agnostic, env-agnostic shared resources
│   │   ├── argo-events/            Helm values + EventBus + Sensors
│   │   ├── argo-workflows/         Helm values
│   │   ├── argo-workflows-templates/ ClusterWorkflowTemplates (BTDSO-164056)
│   │   ├── argocd/                 Cluster secrets, GitHub-App ExternalSecrets
│   │   ├── istio/                  Shared Gateway
│   │   └── network-policies/       Cross-namespace netpols
│   ├── charts/
│   │   ├── ai-agent/               Generic FastAPI agent chart
│   │   ├── next-app/               Next.js chart (BTDSO-164054)
│   │   └── product-namespace/      Generic platform-level chart (Namespace + LimitRange + ResourceQuota), products-driven via products.yaml — one chart instance per env renders ALL products' platform resources (BTDSO-164055)
│   └── overlays/
│       └── tooling/                Sub-instance Helm values, Argo Workflows + Events overlays, per-env Application manifests in manages-{dev,uat}/
├── scripts/                        Helper scripts (ecr-login, sync-images, etc.)
└── docs/
    ├── tickets/                    Ticket planning docs
    └── runbooks/                   Operational runbooks
```

## Multi-product model

> **Canonical architecture reference — read this before adding ANY new resource, AppSet, chart, sensor, pipeline, or Terraform module.**
>
> This repo (BTDSO-164048 epic) is being built out using the **same products-driven architecture** as the sister external repo `litellm-infra-external`. The full design — primitives, hardenings, decision rationale, anti-patterns, and onboarding steps — lives in:
>
> **`/Users/andrew.hummel/github/repos/devops/litellm-infra-external/docs/SERVICE-PREFIX-RENAME-PLAN.md`**
>
> Specifically, sections that govern this repo's structure:
> - **`Multi-product platform model`** (line ~432) — what each product owns vs shares
> - **`What makes the platform multi-product`** (line ~495) — the 8 primitives (registry, AppSet plugin, AppSet matrix, namespaces+labels, parameterized Terraform, generic Argo Workflows templates, observability `product` label, per-product secret/SSM scoping)
> - **`Single source of truth: products.yaml`** (line ~646) — anything that fans out across products reads from this file
> - **`Pre-work hardenings`** (line ~697) — the playbook for de-hardcoding any single-product references (chart values, AppSets, NetworkPolicies, ACM certs, NLB Service chart, Image Updater chart, sensor chart, observability dashboards, scaling profiles, PriorityClass, KEDA queries, sandbox AppSet, PostgreSQL/Redis isolation tiers)
> - **`Onboarding a new product`** (line ~2198) — the cumulative effect: PR to `products.yaml` + new repo from template + first push fans out the rest
>
> **Architectural rule for this repo:** every new manifest, chart, AppSet, sensor, pipeline template, or Terraform resource introduced for `okta-one` must be authored to be **products.yaml-driven from day one** — never hardcode `okta-one` in templates, AppSet generators, NetworkPolicy selectors, IAM policies, ECR paths, secret prefixes, observability filters, scaling configs, or pipeline parameters. Use a product slug parameter or `for_each`/AppSet matrix over the registry. The external repo paid the migration cost to refactor `ai-agents` → multi-product after the fact; this repo must not repeat that mistake.
>
> When in doubt about a pattern, check the external repo first — the equivalent file/concept almost certainly already exists there in its products-driven form.

Per-product items: ECR namespace `<product>/<service>`, Secrets Manager runtime path `ai-platform-internal/<env>/<product>/<svc>`, GitHub webhook secret, DNS record `<product>.<env>.atko.ai`. Onboarding a new product is **products.yaml-driven** — adding an entry there is the only YAML edit required for namespace + LimitRange + ResourceQuota (rendered by the `product-namespace` chart). Per-product Sensors fan out via the same pattern via the products-driven sensor chart (BTDSO-164056). Never hand-author per-product directories under `k8s/base/apps/<product>/` — that pattern is intentionally not used here.

Platform infra is shared: ArgoCD sub-instances, Argo Workflows + Events, Karpenter, Istio, External Secrets, generic Helm charts (`ai-agent`, `next-app`), generic pipeline templates (`agents-pipeline-{deploy,pr}.yaml`).

A `products.yaml` registry at the repo root is the single source of truth for which products are onboarded — `okta-one` is the first entry. Generic pipeline templates take a `product` parameter; per-product Sensors thread it through. AppSets fan out via product × service generators. Terraform `for_each`s over the product list. NetworkPolicies use `agents-platform: "true"` namespace label selectors, not name selectors.

## Two-file CI/CD contract: platform `products.yaml` + per-product `cicd/ci.yaml`

The platform's appset-plugin reads from **two** sources to generate ArgoCD Applications:

| File | Lives in | Owns |
|------|----------|------|
| `products.yaml` | THIS repo (platform) | The product registry: slug, repo URL, namespace, public subdomain(s), AWS account IDs, secrets prefix |
| `cicd/ci.yaml` | EACH product repo | That product's services list + per-service config (port, ingress, env vars, ssmAppPrefix, connections, compute, rollout) + product-level Karpenter `nodepool:` block |

**Wiring flow (per product):** `products.yaml` entry → appset-plugin fetches `<repo>/cicd/ci.yaml` → AppSet matrix generates `<product-slug>-<service>` ArgoCD Applications → generic Helm chart consumes service config → per-service ArgoCD Application syncs to the right env's workload cluster.

**For `okta-one`:**
- Product registry entry: `products.yaml` here (TO BE AUTHORED — platform-side scaffolding tracked under BTDSO-164048).
- Service manifest: `okta-one/cicd/ci.yaml` in the `okta-one` repo (TO BE AUTHORED — the okta-one repo's `CLAUDE.md` flags this and points back at the canonical template).
- Canonical template for what `cicd/ci.yaml` looks like: `/Users/andrew.hummel/github/repos/devops/ai-agents-external/cicd/ci.yaml`. That file documents every supported field inline (`name`, `type`, `path`, `target`, `helmChart`, `port`, `ingress`, `subdomain`, `env`, `envOverrides`, `ssmAppPrefix`, `connections`, `compute`, `rollout`, top-level `sharedDirs`, `nodepool`).

**Special case to resolve when authoring `okta-one/cicd/ci.yaml`:** `backend/agent` is a LangGraph agent that deploys via LangSmith PATCH API, NOT a standard k8s Rollout. Either define a new `type` value (e.g. `langgraph-agent`) and add a corresponding pipeline branch in `agents-pipeline-deploy.yaml`, or omit the agent from `cicd/ci.yaml` entirely and wire it through a separate dedicated Sensor + workflow. Decide before authoring — do not silently treat it as a `service` and have the chart try to render a Rollout.

**Anti-pattern to avoid:** Do NOT inline okta-one service definitions into platform-repo AppSets, ApplicationSets, or kustomize overlays here. The platform repo defines GENERIC AppSets parameterized by product; the product list comes from `products.yaml`; per-product service lists come from each product repo's `cicd/ci.yaml`. Anything else recreates the single-tenant hardcoding the external repo paid to migrate away from.

### Open question: product ↔ repo cardinality

Whether the internal AI agent ecosystem lands as **one repo per product** (like `ai-agents-external` on the external side) or **multiple agents bundled into one repo** (e.g., `okta-one` itself contains several agents) is not yet decided. The platform-side architecture handles both topologies — but be deliberate when authoring `products.yaml` and reading each product's `cicd/ci.yaml`:

- **One repo per product (most likely case):** `products.yaml` has N entries, each with its own `repo:`, `namespace:`, `publicSubdomain:`, `secretsPrefix:`. The appset-plugin fetches `cicd/ci.yaml` from each repo independently. This is the external precedent — `cs-external` is one product, one repo, and its services (`api`, `backend`, `mcp-server`, `idgw`) live under that single product slug.
- **Multiple agents in one repo (e.g., `okta-one` as a multi-agent monorepo):** Two options:
  - **(a) Single product slug, multiple services:** `cicd/ci.yaml` lists each agent as a `service` entry. Same pattern as the external precedent — agents are services that share one namespace, one ECR namespace, one secrets prefix. Best when the agents are tightly coupled (share auth, share data plane, deploy together).
  - **(b) Multiple product slugs pointing at the same repo:** `products.yaml` has multiple entries with the same `repo:` but different `slug:`/`namespace:`/etc. Requires the appset-plugin to support a `path:` parameter (which subdirectory of the repo holds that product's `cicd/ci.yaml`). Best when each agent is independently owned, deployed, and isolated. **Not supported out-of-box** by the external appset-plugin — needs platform-side work before adopting.

**This repo is responsible for automating CI/CD in both topologies.** When a new agent or product is added, the first design question is "is this a new entry in `products.yaml`, a new service inside an existing product's `cicd/ci.yaml`, or both?" Answer that BEFORE writing any YAML.

## ArgoCD branch sync convention

Every ArgoCD `Application`, `ApplicationSet`, and `argocd-image-updater` write-back in this repo pins to the **`feature/okta-one-bootstrap`** branch — NOT `main` and NOT `HEAD`. The full okta-one buildout (BTDSO-164048 epic) lands as commits on this branch; ArgoCD on the tooling cluster syncs from it for the duration of the buildout. Same model as the external platform's `feat/litellm-external-initial-setup` branch.

```yaml
# Required for every git-sourced Application / ApplicationSet:
spec:
  source:                                   # or sources[N]: for multi-source
    repoURL: https://github.com/atko-bt/bt-devprod-ai-platform-internal.git
    targetRevision: feature/okta-one-bootstrap     # ← pin this
```

Switch to `targetRevision: main` only after the feature branch is merged. Do that as a single sweep PR — `find k8s -name '*.yaml' -exec grep -l 'feature/okta-one-bootstrap' {} \;` then mass replace.

Helm-repo-sourced Applications (`repoURL: https://argoproj.github.io/argo-helm`) are NOT affected — those use chart versions pinned in `helm-versions.yaml`, not git refs.

## Notes

- Use **kubectl** with explicit `--context` flag — never rely on current context.
- All Helm chart versions are pinned in `helm-versions.yaml`.
- Container image versions are pinned in `versions.yaml`.
- The LangGraph agent (`backend/agent`) is NOT a Kubernetes Rollout — it deploys via LangSmith PATCH API.
- **SRE owns** (provisioned in [`atko-bt/bt-sre-platform-pipeline`](https://github.com/atko-bt/bt-sre-platform-pipeline)): EKS clusters (K8s 1.35, Bottlerocket arm64 v1.59.0), Karpenter (`default`/`platform`/`ai-agents` NodePools + EC2NodeClass), VPC + subnets + IAM roles, DNS zones + ACM certs, AWS Load Balancer Controller, External Secrets Operator (+ `aws-secrets-manager` ClusterSecretStore), Istio (base + istiod in `istio-system`; IngressGateway data plane + `agents-gateway` Gateway CRD in `istio-ingress` — split from control plane per Istio data/control-plane-separation pattern), Fluent Bit (→ CloudWatch), `k8s-monitoring` Grafana Alloy (→ Grafana Cloud), kube-prometheus-stack, Kyverno + cluster policies, CrowdStrike, Qualys.
- **DevProd owns** (this repo): all manifests, Helm values, ArgoCD config (root + sub-instances), Argo Workflows + Events, Argo Rollouts, pipeline templates, the `ai-agent` and `next-app` Helm charts, `products.yaml` registry, per-product overlays. Do NOT install anything in the SRE-owned list above — consume only.
- **Kyverno cluster policies in Enforce mode** that gate our pods: `restrict-image-registries` (must pull from ECR / `public.ecr.aws` / `ghcr.io` — okta-one's namespace is NOT in the exclude list), `require-network-policy` (every workload namespace must have a NetworkPolicy before pods schedule — chart's `network-policy.yaml` satisfies), `disallow-host-namespaces`, `disallow-privileged-containers`, `restrict-cluster-admin-binding`, `restrict-rbac-wildcards`. `require-owner-label` is currently audit-mode but will switch to Enforce; chart already sets `owner: tdi-architecture`.
- ExternalSecret manifests use `apiVersion: external-secrets.io/v1` (the v1beta1 endpoint is registered but not served on this cluster).
