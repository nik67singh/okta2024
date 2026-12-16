# Platform Parameters — External vs Internal

Single source of truth for the values that differ between the two AI-agent platforms.
Runbooks reference these by placeholder (`<CTX>`, `<ACCT>`, `<SM_PREFIX>`, `<BRANCH>`)
instead of hardcoding them. Update here, not in every runbook.

See the repo glossary: **external** = `litellm-infra-external` + `ai-agents-external`;
**internal** = `bt-devprod-ai-platform-internal` + `okta-one`, with infra in `bt-sre-platform-pipeline`.

---

## kubectl context aliases (`<CTX>`)

| Tier | External | Internal |
|---|---|---|
| Tooling | `k-ext-tooling` | `k-int-tooling` |
| Dev | `k-ext-dev` | `k-int-dev` |
| UAT | `k-ext-uat` | `k-int-uat` |
| Prod | `k-ext-prod` | `k-int-prod` |

EKS API endpoints are **private-only** on both platforms — access via corp VPN over Transit Gateway.

> **`k-<platform>-<env>` is a local convention, not a given.** Every runbook uses contexts like
> `k-ext-dev` / `k-int-prod` (and the placeholder `<CTX>`). These are **kubectl context aliases you
> create on your own machine** — they are not distributed and may not exist in your kubeconfig yet.
> If `kubectl --context k-int-dev ...` errors with `context "k-int-dev" does not exist`, set them up below.

### Setting up the `k-<platform>-<env>` aliases

**Prerequisites**

1. **Corp VPN connected** — EKS API endpoints are private-only; without VPN over Transit Gateway the calls time out.
2. **AWS SSO profiles configured** for each account (see the AWS accounts table for profile names), then log in:
   ```bash
   aws sso login --profile <profile>
   ```

**Create the contexts** (`update-kubeconfig --alias` writes the cluster/user/context entry and names the context with the alias). Region is `us-west-2` for both platforms.

External:
```bash
aws eks update-kubeconfig --profile okta-bt-genai-external-tooling --region us-west-2 \
  --name ai-platform-external-eks-cluster-tooling --alias k-ext-tooling
aws eks update-kubeconfig --profile okta-bt-genai-external-dev --region us-west-2 \
  --name litellm-external-eks-cluster-dev --alias k-ext-dev
aws eks update-kubeconfig --profile okta-bt-genai-external-dev --region us-west-2 \
  --name litellm-external-eks-cluster-uat --alias k-ext-uat
aws eks update-kubeconfig --profile okta-bt-genai-external-prod --region us-west-2 \
  --name litellm-external-eks-cluster-prod --alias k-ext-prod
```

Internal:
```bash
aws eks update-kubeconfig --profile okta-bt-bt-sre-platform-tooling --region us-west-2 \
  --name platform-pipeline-eks-cluster-tooling --alias k-int-tooling
aws eks update-kubeconfig --profile okta-bt-bt-sre-platform-dev --region us-west-2 \
  --name platform-pipeline-eks-cluster-dev --alias k-int-dev
aws eks update-kubeconfig --profile okta-bt-bt-sre-platform-dev --region us-west-2 \
  --name platform-pipeline-eks-cluster-uat --alias k-int-uat
aws eks update-kubeconfig --profile okta-bt-bt-sre-platform-prod --region us-west-2 \
  --name platform-pipeline-eks-cluster-prod --alias k-int-prod
```

(Dev and UAT share one account/profile on both platforms — they differ only by cluster name.)

**Verify**
```bash
kubectl config get-contexts | grep -E 'k-ext|k-int'
kubectl --context k-int-tooling get ns          # should list namespaces, not time out
```

**Notes**
- The alias only renames the *context*; if you omit `--alias`, kubectl uses the long ARN-style
  context name and the runbook `--context k-*-*` flags won't match.
- DevProd has `DeveloperReadOnly` on internal workload clusters (dev/uat/prod) and power user on
  tooling — there is no `kubectl` write path to workload clusters; changes flow through ArgoCD.
- Canonical, fuller setup (kubeconfig, ArgoCD CLI login): external
  `litellm-infra-external/docs/KUBECTL-AND-ARGOCD-SETUP.md`; internal `bt-devprod-ai-platform-internal/CLAUDE.md`.

## AWS accounts (`<ACCT>`)

| Scope | External | Internal |
|---|---|---|
| Tooling | `318492844013` | `414348678967` |
| Dev + UAT workloads | `334602727034` | `814562774165` |
| Prod workloads | `322533970781` | `334360387253` |
| AWS profile (tooling) | `okta-bt-genai-external-tooling` | `okta-bt-bt-sre-platform-tooling` |
| AWS profile (dev/uat) | `okta-bt-genai-external-dev` | `okta-bt-bt-sre-platform-dev` |
| AWS profile (prod) | `okta-bt-genai-external-prod` | `okta-bt-bt-sre-platform-prod` |

## EKS clusters

| Tier | External | Internal |
|---|---|---|
| Tooling | `ai-platform-external-eks-cluster-tooling` | `platform-pipeline-eks-cluster-tooling` |
| Dev | `litellm-external-eks-cluster-dev` | `platform-pipeline-eks-cluster-dev` |
| UAT | `litellm-external-eks-cluster-uat` | `platform-pipeline-eks-cluster-uat` |
| Prod | `litellm-external-eks-cluster-prod` | `platform-pipeline-eks-cluster-prod` |

## ArgoCD sub-instances (all run in the tooling cluster)

| Namespace | Manages |
|---|---|
| `argocd-dev` | dev workload cluster |
| `argocd-uat` | uat workload cluster |
| `argocd-prod` | prod workload cluster |

| UI | External | Internal |
|---|---|---|
| Tooling | `https://argo.tooling.agents.okta.com` | `https://argo.tooling.atko.ai` |
| Dev | `https://argo.dev.agents.okta.com` | `https://argo.dev.atko.ai` |
| UAT | `https://argo.uat.agents.okta.com` | `https://argo.uat.atko.ai` |
| Prod | `https://argo.agents.okta.com` | `https://argo.atko.ai` |
| Argo Workflows | `https://workflows.agents.okta.com` | `https://workflows.atko.ai` |

## Secrets Manager path prefixes (`<SM_PREFIX>`)

| Scope | External | Internal |
|---|---|---|
| Per-env workload secrets | `litellm-external-<env>/<service>` | `ai-platform-internal/<env>/<product>/<service>` |
| Tooling-shared | `ai-platform-external-tooling/<component>` | `ai-platform-internal-tooling/<component>` |
| GitHub webhook | `litellm-external/argo-events/github-webhook` | `ai-platform-internal-tooling/argo-events/github-webhook` |
| appset-plugin token | `ai-platform-external-tooling/appset-plugin/credentials` | `ai-platform-internal-tooling/appset-plugin/credentials` |

All `ExternalSecret` resources use `apiVersion: external-secrets.io/v1` (the `v1beta1` endpoint is registered but not served). ESO refresh interval is `1h` unless overridden.

## GitOps bootstrap branch (`<BRANCH>`)

| | External | Internal |
|---|---|---|
| Pinned branch | `feat/litellm-external-initial-setup` | `feature/okta-one-bootstrap` |
| Plugin fallback env var | `PLATFORM_FALLBACK_BRANCH` (same default) | `PLATFORM_FALLBACK_BRANCH` (same default) |

> Both platforms currently pin git-sourced ArgoCD `Application`/`ApplicationSet` and Image Updater write-back to a feature branch for the buildout. They retarget to `main` only after the feature branch merges.

## Cluster-credential key convention (ArgoCD `clusterCredentials` map)

| | External | Internal |
|---|---|---|
| Map key / `destination.name` | short: `dev` | full cluster name: `platform-pipeline-eks-cluster-dev` |

This difference is a common copy-paste trap — see RB‑01.

## Ownership model

| | External | Internal |
|---|---|---|
| Infra (clusters, Karpenter, IAM, DNS, ESO/Istio/Kyverno controllers) | `litellm-infra-external` (same team) | **SRE** — `bt-sre-platform-pipeline` |
| CI/CD config (ArgoCD, Workflows, charts, ExternalSecret resources, manifests) | `litellm-infra-external` (same team) | **DevProd** — `bt-devprod-ai-platform-internal` |

> On **external**, infra and CI/CD live in one repo/team — the SRE/DevProd split in runbooks still tells you the *fix layer* (IAM/cluster vs manifest), even if the same team owns both. On **internal**, the split is also an org boundary.

## Behavioral asymmetries (call these out in runbooks)

| Behavior | External | Internal |
|---|---|---|
| WAF default-block on ALBs | **Yes** | No |
| Canary Prometheus AnalysisTemplate enabled | Only on UAT/prod **legacy** `ai-agents` apps | No (disabled all envs) |
| Postsync test failure deletes ECR tags to force rollback | No (abort step commented out) | **Yes** (UAT/prod) |
| Pipeline runs `tofu apply` | Yes | No (no Terraform in repo) |
| ciRef pinning model | Global (one ApplicationSet param) | Per-product (`products-ci-refs` ConfigMap) |
| Multi-product (`products.yaml`) | Transitioning | Yes (okta-one first) |

## Repo roots

| Platform | CI/CD platform repo | App repo(s) | Infra repo |
|---|---|---|---|
| External | `litellm-infra-external/` | `ai-agents-external/` | (same repo: `infra/`) |
| Internal | `bt-devprod-ai-platform-internal/` | `okta-one/` | `bt-sre-platform-pipeline/` |
