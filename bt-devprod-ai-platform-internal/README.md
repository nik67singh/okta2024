# bt-devprod-ai-platform-internal

CI/CD backbone for Okta's **internal** AI agent platform. This repo owns the GitOps configuration, shared Helm charts, Argo Workflows pipeline templates, and ArgoCD scaffolding that internal AI agent products deploy against. The underlying infrastructure (EKS clusters, networking, IAM, DNS, ACM, NodePools, ESO controller) is provisioned and operated by SRE — DevProd's scope is everything that lives in this repository.

This repo is for **internal, employee-facing AI agents** owned by Okta product teams. External, customer-facing AI agents are handled by the sister repo [`litellm-infra-external`](https://github.com/atko-bt/litellm-infra-external) on a separate pipeline.

## Multi-Product Platform Model

The internal platform is designed to host multiple AI agent products from different Okta teams under a shared substrate. The first product onboarded is **`okta-one`** (FastAPI api + Next.js frontend + LangGraph agent). Subsequent products plug in by adding a `products.yaml` entry, a `cicd/ci.yaml` in their app repo, and per-product Sensors — no platform-side authoring required.

| Shared platform (this repo) | Per-product (declared by each product) |
|---|---|
| ArgoCD substrate (instance + sub-instances) | GitHub repo with `cicd/ci.yaml` service manifest |
| Argo Workflows + Argo Events (tooling cluster) | Kubernetes namespace `<product>` |
| Argo Rollouts canary patterns | ECR namespace path `<product>/<service>` |
| Argo Image Updater (auto-bump dev image tags) | Secrets Manager prefix `ai-platform-internal/<env>/<product>/` |
| Generic Helm charts (`ai-agent`, `next-app`, `mcp-server`) | Public subdomain `<product>.<env>.atko.ai` |
| Generic, product-parameterized pipeline templates | Per-product Argo Events `Sensor` (filters its own webhook) |

A `products.yaml` registry at the repo root is the single source of truth for which products are onboarded. The ApplicationSet plugin, ArgoCD app-of-apps chain, and CI all read from it.

## Integrated Repositories

| Repository | Responsibility | Pipeline |
|---|---|---|
| `atko-bt/bt-devprod-ai-platform-internal` (this) | Platform CI/CD config, shared Helm charts, Argo Events/Workflows/CD substrate | `ai-platform-internal-pipeline` |
| `atko-bt/okta-one` | First product — api, frontend, agent | `agents-pipeline` (parameterized `product=okta-one`) |
| Future product repos | Each owns a `cicd/ci.yaml` declaring services + chart bindings | `agents-pipeline` (parameterized) |

## Domain Layout

| Hostname | Purpose | Account |
|---|---|---|
| `one.dev.atko.ai` | okta-one app — dev | dev/UAT account |
| `one.uat.atko.ai` | okta-one app — UAT | dev/UAT account |
| `one.atko.ai` | okta-one app — prod (apex) | prod account |
| `*.tooling.atko.ai` | Shared tooling-cluster services (Argo webhooks, ArgoCD UIs, future Workflows UI, Grafana) | tooling account |

Per-product subdomains follow `<product>.<env>.atko.ai` (apex `<product>.atko.ai` for prod). Shared tooling-cluster subdomains live under a delegated `tooling.atko.ai` zone.

## AWS Accounts

| Environment | Account ID | AWS Profile |
|---|---|---|
| Tooling (Argo Workflows, ArgoCD sub-instances) | `414348678967` | `okta-bt-bt-sre-platform-tooling` |
| Dev + UAT workloads | `814562774165` | `okta-bt-bt-sre-platform-dev` |
| Prod workloads | `334360387253` | `okta-bt-bt-sre-platform-prod` |

DevProd holds `DeveloperReadOnly` on dev/UAT/prod workload clusters and power user on tooling. All deploys to workload clusters flow through ArgoCD GitOps — there is no kubectl write path from a developer laptop.

## EKS Clusters

Three workload tiers managed by SRE. All run Kubernetes 1.35+ on ARM64 Graviton nodes (Bottlerocket) with Karpenter autoscaling.

| Cluster | Account | kubectl alias |
|---|---|---|
| `platform-pipeline-eks-cluster-tooling` | `414348678967` | `k-int-tooling` |
| `platform-pipeline-eks-cluster-dev` | `814562774165` | `k-int-dev` |
| `platform-pipeline-eks-cluster-uat` | `814562774165` | `k-int-uat` |
| `platform-pipeline-eks-cluster-prod` | `334360387253` | `k-int-prod` |

EKS API endpoints are private-only. Access from corp VPN over Transit Gateway. See [`CLAUDE.md`](CLAUDE.md) for kubectl context aliases and ArgoCD UI access patterns.

## Platform Services

| Service | Purpose | Owner |
|---|---|---|
| **ArgoCD (sub-instance per env)** | GitOps controller — one sub-instance per workload env, all running in tooling cluster, each managing one remote cluster | DevProd |
| **Argo Workflows** | CI/CD pipeline execution (tooling cluster) | DevProd |
| **Argo Events** | GitHub webhook → Sensor → Workflow trigger (tooling cluster, JetStream EventBus) | DevProd |
| **Argo Rollouts** | Progressive delivery (canary with Istio traffic splitting) on workload clusters | DevProd |
| **Argo Image Updater** | Auto-bump image tags from ECR to git for dev environments | DevProd |
| **Istio** | Service mesh — traffic management, mTLS, canary traffic splitting | SRE installs; DevProd defines Gateway/VirtualService |
| **Karpenter** | Node autoscaling | SRE |
| **External Secrets Operator** | Sync AWS Secrets Manager → Kubernetes | SRE installs; DevProd defines `ExternalSecret` resources |
| **AWS Load Balancer Controller** | ALB ingress provisioning | SRE |
| **Kyverno** | Cluster admission policy enforcement | SRE manages policies; DevProd applies PolicyExceptions for ArgoCD wildcard RBAC |

## Architecture

```mermaid
flowchart LR
  subgraph REPOS["Source Repos"]
    R0["bt-devprod-ai-platform-internal"]
    R1["okta-one"]
    R2["future product N"]
  end

  subgraph EVENTS["Event Routing<br/>(Tooling Cluster)"]
    GH["GitHub App<br/>Webhooks"]
    ES["EventSource"]
    SP["sensor-ai-platform"]
    S1["sensor-okta-one"]
    SN["sensor-product-N"]
  end

  subgraph PIPELINES["Argo Workflows<br/>(Tooling Cluster)"]
    WP["ai-platform-internal<br/>-pipeline"]
    WG["agents-pipeline<br/>(generic, parameterized)"]
  end

  subgraph ARTIFACTS["Artifacts"]
    ECR["ECR Images<br/>+ Helm OCI Charts"]
  end

  subgraph GITOPS["GitOps<br/>(Tooling → Workload)"]
    IU["Image Updater"]
    AC["ArgoCD<br/>argocd-{dev,uat,prod}"]
    K8S["EKS<br/>dev / uat / prod"]
  end

  R0 --> GH
  R1 --> GH
  R2 --> GH
  GH --> ES
  ES --> SP --> WP
  ES --> S1 --> WG
  ES --> SN --> WG
  WP --> ECR
  WG --> ECR
  ECR --> IU --> AC --> K8S

  classDef repo fill:#4f46e5,stroke:#312e81,stroke-width:2px,color:#fff
  classDef events fill:#0f766e,stroke:#134e4a,stroke-width:2px,color:#fff
  classDef pipeline fill:#166534,stroke:#14532d,stroke-width:2px,color:#fff
  classDef artifact fill:#b45309,stroke:#78350f,stroke-width:2px,color:#fff
  classDef gitops fill:#7c3aed,stroke:#4c1d95,stroke-width:2px,color:#fff

  class R0,R1,R2 repo
  class GH,ES,SP,S1,SN events
  class WP,WG pipeline
  class ECR artifact
  class IU,AC,K8S gitops
```

## CI/CD Overview

GitHub App webhooks → Argo Events EventSource (tooling cluster) → per-repo Sensor filter → Argo Workflows (parameterized by `product` slug) → ECR push → Image Updater auto-bumps dev tag in git → ArgoCD sub-instance syncs → workload cluster.

### Pipeline Templates

App-repo templates are **generic and product-parameterized** — one set serves every product on this platform via a `product` workflow input:

| Template | Trigger | Actions |
|---|---|---|
| `agents-pipeline-pr` | App-repo PR (any product) | lint, test, docker build (no push), validate manifests |
| `agents-pipeline-deploy` | App-repo push to `main` (any product) | docker build + push to ECR, ArgoCD sync to dev, db migrations, rollout wait |
| `agents-pipeline-langsmith-deploy` | Opt-in step for LangGraph services (e.g., okta-one's `agent`) | LangSmith deploy via PATCH API |
| `ai-platform-internal-pipeline-pr` | This repo's PRs | kubeconform, helm template render, version-bump check |
| `ai-platform-internal-pipeline-deploy` | This repo's push to `main` | publish OCI Helm charts, sync container images |

Sensors stay **per-product** (each filters its own webhook by `body.repository.full_name`). Onboarding a new product = adding a Sensor + a `products.yaml` entry + a `cicd/ci.yaml` in the product repo. No new pipeline template authoring required.

### Environment Promotion

| Git Ref (product repo) | Environment |
|---|---|
| `refs/heads/main` | dev (auto via Image Updater + ArgoCD sync) |
| `refs/tags/vX.Y.Z-rcN` | UAT (Image Updater picks up the matching tag pattern) |
| `refs/tags/vX.Y.Z` | prod (manual ArgoCD UI sync — admin-approved) |

The pipeline waits for rollout completion in dev only. UAT/prod canary promotion is operator-driven after sync.

### ApplicationSet Plugin

Each product repo contains a `cicd/ci.yaml` service manifest declaring its services, the Helm chart each uses, build context, and per-env runtime config. Example (okta-one):

```yaml
project: okta-one
ecrBaseUri: 814562774165.dkr.ecr.us-west-2.amazonaws.com
services:
  - name: api
    type: ai-agent
    chart: { repo: oci://.../helm, name: ai-agent, version: 1.0.0 }
  - name: frontend
    type: next-app
    chart: { repo: oci://.../helm, name: next-app, version: 1.0.0 }
  - name: agent
    type: langsmith-agent      # deployed via LangSmith PATCH, not k8s Rollout
```

ArgoCD Applications for these services are auto-generated by a matrix `ApplicationSet` backed by the `appset-plugin` service. The plugin parses `cicd/ci.yaml` and returns one Application definition per service × cluster combination. The ApplicationSet runs in each ArgoCD sub-instance (dev/uat/prod).

### Canary Deployments

AI agent services use Argo Rollouts with Istio VirtualService traffic splitting and Prometheus-backed AnalysisTemplates as a quality gate. Specific weight steps and pause durations are tuned per environment and per product based on traffic profile and risk tolerance — dev is fast, UAT and prod take progressively longer.

The pipeline waits for rollout completion in dev only. UAT/prod canary promotion is operator-driven after sync.

### ArgoCD Sub-Instance Architecture

ArgoCD runs as separate sub-instances in the **tooling cluster**, each managing one remote workload cluster:

| Namespace | Manages | Cluster |
|---|---|---|
| `argocd-dev` | Dev EKS cluster | `814562774165` |
| `argocd-uat` | UAT EKS cluster | `814562774165` |
| `argocd-prod` | Prod EKS cluster | `334360387253` |

Sub-instance Helm values live in `k8s/overlays/tooling/argocd-instances/{dev,uat,prod}/values.yaml`. All ArgoCD management traffic flows from tooling outward — workload clusters have no ArgoCD controller of their own.

**How sub-instances connect to remote clusters:** each sub-instance authenticates to its target cluster via the Kubernetes API using **EKS Pod Identity**. The application-controller pod runs with an IAM role provided by Pod Identity (mapped via an EKS access entry on the target cluster). ArgoCD uses an `exec` credential plugin (`aws eks get-token`) to obtain short-lived bearer tokens. API traffic routes from the tooling VPC → Transit Gateway → target cluster's private EKS API endpoint.

### ArgoCD Branch Sync Convention

Every git-sourced ArgoCD `Application`, `ApplicationSet`, and Image Updater write-back currently pins to **`feature/okta-one-bootstrap`** for the duration of the platform buildout. Switches to `main` only after the feature branch is merged. See [`CLAUDE.md`](CLAUDE.md) for the convention.

### Image Updater Deployment Flow

1. CI pipeline pushes a new image tag to ECR
2. Image Updater (running in each ArgoCD sub-instance) polls ECR every ~20s
3. On detecting a new tag, Image Updater commits the updated tag to git on the pinned branch
4. ArgoCD detects the drift and auto-syncs the Application
5. The Rollout controller picks up the new image and executes the canary steps

### Secret Management

Secrets are stored in **AWS Secrets Manager** and synced into Kubernetes by the **External Secrets Operator** (SRE-managed). Each application defines an `ExternalSecret` resource that maps a Secrets Manager path to a Kubernetes `Secret`. The ESO `ClusterSecretStore` (`aws-secrets-manager`) authenticates to AWS via Pod Identity.

Path conventions:

| Path | Scope | Account |
|---|---|---|
| `ai-platform-internal-tooling/<component>/<purpose>` | Tooling-cluster shared (ArgoCD GitHub App, Okta SSO, ECR Helm pull, Slack webhook) | tooling |
| `ai-platform-internal-tooling/argocd-{dev,uat,prod}/{admin-password,okta-credentials,helm-oci-repo}` | Per-sub-instance | tooling |
| `ai-platform-internal/<env>/<product>/<service-or-integration>` | Per-product runtime secrets | dev/UAT or prod |
| `ai-platform-internal-tooling/github-webhook/<repo>` | GitHub webhook signing secrets, per-repo keys | tooling |

`ExternalSecret` manifests use `apiVersion: external-secrets.io/v1` (the v1beta1 endpoint is registered but not served on this cluster). No secrets are stored in git.

## Helm Charts

Shared charts published as OCI to private ECR (`<account>.dkr.ecr.us-west-2.amazonaws.com/helm/<chart>`):

| Chart | Purpose |
|---|---|
| `ai-agent` | Full AI agent deployment — Rollout, Service, HPA, ExternalSecret, Istio VirtualService, AuthorizationPolicy, AnalysisTemplate, canary VirtualService |
| `next-app` | Next.js frontend deployment — same structure as `ai-agent`, tuned for Node runtime |
| `mcp-server` | MCP server deployment (same structure as `ai-agent`) |

Charts are versioned in `k8s/charts/<name>/Chart.yaml`. The CI pipeline fails if chart content changes without a version bump.

## Layout

```
.
├── helm-versions.yaml                     Helm chart version registry — single source of truth
├── versions.yaml                          Per-product container image tag pins (updated by Image Updater)
├── products.yaml                          Per-product registry consumed by AppSet plugin + automation
├── k8s/
│   ├── base/
│   │   ├── apps/<product>/                Per-product namespace + network policy + ExternalSecrets
│   │   ├── argo-events/                   EventBus, EventSource, Sensors, ESO bindings, Helm values
│   │   ├── argo-workflows/                Helm values + RBAC + cron jobs
│   │   ├── argo-workflows-templates/      ClusterWorkflowTemplates (generic + per-repo)
│   │   ├── argocd/
│   │   │   ├── applications/              Base ArgoCD Applications synced to dev/UAT/prod via manages-{env}/
│   │   │   ├── policy-exceptions.yaml     Kyverno PolicyException for ArgoCD wildcard ClusterRoles
│   │   │   └── project.yaml               AppProject `ai-platform-internal`
│   │   ├── istio/                         Shared Gateway
│   │   └── network-policies/              Cross-namespace netpols
│   ├── charts/
│   │   ├── ai-agent/                      Generic AI agent Helm chart
│   │   ├── next-app/                      Generic Next.js frontend Helm chart
│   │   └── mcp-server/                    Generic MCP server Helm chart
│   └── overlays/
│       ├── tooling/
│       │   ├── argocd/                    Root-app + per-sub-instance Applications + Image Updater
│       │   ├── argocd-instances/{dev,uat,prod}/   Sub-instance Helm values
│       │   ├── manages-{dev,uat,prod}/    Wrapper Applications that route base Applications to the right cluster
│       │   ├── argo-workflows/            Tooling overlay patches
│       │   └── argo-events/               Tooling overlay patches (EventSource, ingress)
│       ├── dev/
│       │   ├── apps/<product>/            Per-product dev Helm values + ExternalSecret patches
│       │   └── argocd/                    Per-cluster ApplicationSets (dev)
│       ├── uat/                           Same shape as dev
│       └── prod/                          Same shape as dev
├── docker/                                argo-ci pre-baked CI image (mirrors litellm-infra-external/docker/)
├── docs/
│   ├── tickets/                           Implementation planning docs
│   └── runbooks/                          Operational runbooks
└── scripts/                               Helper scripts (ECR auth, image sync, chart publish)
```

## UIs

All UIs use Okta SSO once configured. Until ingress lands, access is via `kubectl port-forward`. See [`CLAUDE.md`](CLAUDE.md) for port-forward commands.

| UI | URL |
|---|---|
| ArgoCD (tooling) | `https://argo.tooling.atko.ai` |
| ArgoCD (dev) | `https://argo.dev.atko.ai` |
| ArgoCD (UAT) | `https://argo.uat.atko.ai` |
| ArgoCD (prod) | `https://argo.atko.ai` |
| Argo Workflows | `https://workflows.atko.ai` |
| Argo Rollouts dashboard | `kubectl port-forward` only (per-cluster) |
| Argo Rollouts dashboard | `kubectl port-forward` only (per-cluster) |

## Operational Verification

After a push or PR event, verify in this order:

1. **EventSource + Sensor healthy** — check `argo-events` namespace in the tooling cluster; confirm the relevant sensor shows no errors
2. **Workflow started** — confirm a workflow instance appeared in `argo-workflows` with the expected template label
3. **Pipeline actions completed** — for push: ECR image tag published, optional Helm chart version bumped
4. **Image Updater picked up the tag** — check Image Updater logs in the relevant ArgoCD sub-instance namespace
5. **ArgoCD application synced** — confirm the `Application` is `Synced` in the ArgoCD UI
6. **Rollout progressed** — for AI agent services, check Argo Rollouts; dev should reach `Healthy` immediately, UAT/prod will pause at canary weights

```bash
# Quick health check (switch context first: k-int-dev / k-int-uat / k-int-prod)
kubectl get eventsource,sensor -n argo-events --context k-int-tooling
kubectl get workflows -n argo-workflows --context k-int-tooling --sort-by=.metadata.creationTimestamp | tail -5
kubectl get rollouts -n okta-one --context k-int-dev
```

## Ownership

| Layer | Owned by |
|---|---|
| EKS clusters, Karpenter NodePools, EC2NodeClasses | SRE |
| VPC, networking, Transit Gateway, security groups | SRE |
| IAM roles, Pod Identity associations, EKS access entries | SRE |
| DNS (Route53 zones, NS delegation), ACM certificates | SRE |
| External Secrets Operator (controller install) | SRE |
| Kyverno (controller + base policies) | SRE |
| Istio (`istiod` install, ingressgateway) | SRE |
| AWS Load Balancer Controller | SRE |
| Cluster-level CNI / VPC CNI configuration | SRE |
| ArgoCD sub-instances + per-cluster routing | DevProd (this repo) |
| Argo Workflows / Argo Events / Argo Rollouts / Image Updater | DevProd (this repo) |
| Helm charts (`ai-agent`, `next-app`, `mcp-server`) | DevProd (this repo) |
| Pipeline templates + per-product Sensors | DevProd (this repo) |
| Per-product Kubernetes manifests + Helm values | DevProd (this repo) |
| ExternalSecret resources | DevProd (this repo) |
| Kyverno PolicyExceptions for ArgoCD ClusterRoles | DevProd (this repo, applied to SRE-managed ns) |

DevProd does **not** own infrastructure provisioning. There is no Terraform / OpenTofu in this repo — SRE manages all AWS resource creation through their own `bt-sre-platform-pipeline` repo.

## Contributing

Branch off `main` (or the active feature branch — currently `feature/okta-one-bootstrap`). PR requires CI green:

- `kubeconform` validates all rendered Kubernetes manifests
- `helm template` validates Helm chart values
- `helm chart version-bump check` ensures chart content changes carry a version bump

Pipeline mirrors the external platform's pattern. Once a PR merges, the deploy pipeline ships changes to the appropriate environment automatically (dev) or via tag (UAT/prod).

See [`CLAUDE.md`](CLAUDE.md) for development command reference.
