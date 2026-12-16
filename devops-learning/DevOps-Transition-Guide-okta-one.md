# DevOps Transition Guide — Kubernetes, ArgoCD, AWS/Terraform via okta-one

> **What this is:** a 4-week, hands-on path into DevOps work on our internal AI agent platform. It's taught through the
> real **okta-one** deployment, and every concept points at the file that implements it.
>
> **Built from** (as of 2026-10-09):
> - `atko-bt/bt-devprod-ai-platform-internal`, branch `feature/okta-one-bootstrap`
> - `atko-bt/okta-one`, branch `main`
> - `atko-bt/bt-sre-platform-pipeline`, branch `main`
> - `atko-bt/bt-sre-platform-service-catalog`, branch `main`
>
> **Pace:** about 8–10 hours a week for 4 weeks.

---

## Contents

- [How to use this guide](#how-to-use-this-guide)
- [The big picture: one commit's journey](#the-big-picture-one-commits-journey)
- [Who owns what](#who-owns-what)
- [Repos, clusters and accounts](#repos-clusters-and-accounts)
- [Docs that are out of date](#docs-that-are-out-of-date-read-before-you-start)
- [4-week plan](#4-week-plan)
- [Module 0 — Access and tools](#module-0--access-and-tools-week-1-3h)
- [Module 1 — Kubernetes through okta-one](#module-1--kubernetes-through-okta-one-weeks-12-12h)
- [Module 2 — GitOps with ArgoCD and the Argo family](#module-2--gitops-with-argocd-and-the-argo-family-weeks-23-12h)
- [Module 3 — AWS and Terraform behind okta-one](#module-3--aws-and-terraform-behind-okta-one-weeks-34-12h)
- [Module 4 — Capstone: trace and triage](#module-4--capstone-trace-and-triage-week-4-5h)
- [Appendix A — Glossary](#appendix-a--glossary)
- [Appendix B — Read-only command cheat-sheet](#appendix-b--read-only-command-cheat-sheet)
- [Appendix C — Link index](#appendix-c--link-index)

---

## How to use this guide

Every concept is taught in the same four steps:

1. **Concept:** plain English, plus a Java, Selenium or pytest analogy where one helps.
2. **Where it lives in okta-one:** a link to the real file and a short excerpt.
3. **Exercise:** always read-only. Every exercise has a **"no access yet"** path that only needs GitHub.
4. **Self-check:** a few questions, with answers at the end of each module.

**Golden rule:** nothing you run against a shared cluster or AWS account should change anything. On this platform,
changes reach clusters only through **git** (GitOps, Module 2) or through **SRE's Terraform pipeline** (Module 3).
There's no "kubectl write" path from a laptop, by design.

> ⛔ **Never run these against shared clusters or accounts**
> - `kubectl apply / edit / patch / delete / annotate / scale / rollout restart`
> - `kubectl argo rollouts promote / abort / undo`, and the ArgoCD UI **Sync**, **Delete** or **Rollback** buttons
> - `argo submit / resubmit / retry / stop`
> - `terraform plan`, `apply` or `destroy` inside the SRE repos with their real backends. Even `plan` takes the shared state lock.
> - `aws secretsmanager get-secret-value` and `kubectl get secret -o yaml`. Both reveal secrets.
>
> **Why:** git is the source of truth. ArgoCD's `selfHeal` reverts manual edits anyway, so a manual change only
> causes confusion or an incident.

---

## The big picture: one commit's journey

This is the whole guide in one picture. By week 4 you should be able to explain every line of it.

```text
You merge a PR into atko-bt/okta-one (branch main)
   │  GitHub App webhook
   ▼
TOOLING cluster  platform-pipeline-eks-cluster-tooling        (AWS account 414348678967)
   │  Argo Events    : EventSource "github" → EventBus (NATS JetStream) → Sensor "okta-one-branch-push"
   │  Argo Workflows : agents-pipeline-push-router → agents-pipeline-deploy (a DAG of container steps)
   │                   kaniko builds the image → pushes ECR  okta-one/api:<git-sha>   (account 814562774165)
   │  Image Updater  : sees the new tag → sets image.tag on the ArgoCD Application "okta-one-api"
   │  ArgoCD "argocd-dev" sub-instance : renders Helm chart "ai-agent" → applies it to the remote cluster
   ▼
DEV cluster  platform-pipeline-eks-cluster-dev                (AWS account 814562774165)
   │  namespace okta-one : Rollout okta-one-api → ReplicaSet → Pods (app + istio-proxy + sidecars)
   │  Argo Rollouts swaps old pods for new · Istio routes https://one.dev.atko.ai
   ▼
Pipeline step "postsync-hook" runs the SDET regression suite against dev   ← your team's tests

Underneath all of it: VPC, EKS, IAM, ECR, Aurora, Secrets Manager — created by SRE Terraform
(bt-sre-platform-pipeline + bt-sre-platform-service-catalog)
```

---

## Who owns what

| Layer | Owner | Repo | Tooling |
|---|---|---|---|
| AWS accounts, VPC, subnets, Transit Gateway | SRE | Account-vending repo (not covered here; consumed as inputs) | Terraform |
| EKS clusters, node IAM, Karpenter IAM, KMS, EKS access entries, controller Pod Identity | SRE | [bt-sre-platform-pipeline](https://github.com/atko-bt/bt-sre-platform-pipeline) | Terraform |
| okta-one's own AWS resources: ECR repos, app IAM roles and Pod Identity, Aurora, Secrets Manager, DNS/ACM | SRE | [bt-sre-platform-service-catalog](https://github.com/atko-bt/bt-sre-platform-service-catalog) | Terraform |
| Cluster add-ons: Istio, External Secrets Operator, Kyverno, Karpenter NodePools, AWS LB controller | SRE | bt-sre-platform-pipeline (`k8s/` and `scripts/`) | Helm / kubectl |
| ArgoCD, Argo Workflows/Events/Rollouts, Image Updater, shared Helm charts, `products.yaml` | **DevProd (our team)** | [bt-devprod-ai-platform-internal](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap) | Helm, Kustomize, ArgoCD |
| okta-one's service list and per-service config | okta-one team | [okta-one/cicd/ci.yaml](https://github.com/atko-bt/okta-one/blob/main/cicd/ci.yaml) | YAML |

**Key takeaway:** DevProd (us) owns *how things are deployed* (Kubernetes and Argo). SRE owns *the AWS infrastructure
they run on* (Terraform). Module 3 covers both: reading SRE's Terraform, and practising Terraform yourself.

---

## Repos, clusters and accounts

### Which branch to read

| Repo | Branch | Why that branch |
|---|---|---|
| bt-devprod-ai-platform-internal | `feature/okta-one-bootstrap` | ArgoCD syncs from this branch, not `main`, during the buildout |
| okta-one | `main` | The platform reads `cicd/ci.yaml` from `main`. Your local `develop` checkout is months behind, so use GitHub. |
| bt-sre-platform-pipeline | `main` | Terraform: cluster level |
| bt-sre-platform-service-catalog | `main` | Terraform: okta-one's own AWS resources |

### Clusters

| Cluster | AWS account | AWS profile name | What runs there |
|---|---|---|---|
| `platform-pipeline-eks-cluster-tooling` | 414348678967 | `okta-bt-bt-sre-platform-tooling` | ArgoCD (`argocd-dev`, `argocd-uat`, `argocd-prod`), Argo Workflows, Argo Events, Image Updater, appset-plugin |
| `platform-pipeline-eks-cluster-dev` | 814562774165 | `okta-bt-bt-sre-platform-dev` | okta-one dev (namespace `okta-one`) → `https://one.dev.atko.ai` |
| `platform-pipeline-eks-cluster-uat` | 814562774165 (same account as dev) | `okta-bt-bt-sre-platform-dev` | okta-one UAT → `https://one.uat.atko.ai` |
| `platform-pipeline-eks-cluster-prod` | 334360387253 | `okta-bt-bt-sre-platform-prod` | okta-one prod → `https://one.atko.ai` |

> ℹ️ **Internal vs external platform.** okta-one runs on the **internal** platform (`*.atko.ai`). There is a sister
> **external** platform (`*.agents.okta.com`, repo `litellm-infra-external`) with the same design in different AWS accounts.
> The Argo Workflows UI you can already open, `workflows.agents.okta.com`, is the external one. It's still useful for learning,
> because it runs the same kind of pipeline templates.

---

## Docs that are out of date (read before you start)

> ⚠️ Some repo docs describe the *intended* design, not what the code does today. This guide follows the **code**.
>
> | The doc says | What the code actually does |
> |---|---|
> | "The agent deploys via LangSmith PATCH" | `agent` is a normal `ai-agent` Helm Rollout, plus a generated `okta-one-agent-queue`. LangSmith is only used for tracing. |
> | "Canary 25%/2h in UAT, 10%/24h in prod, auto-abort on bad metrics" | The appset-plugin default is `setWeight: 100` for dev, UAT and prod, and `analysis.enabled: false`. Rollouts go all at once, with **no automatic rollback**. |
> | "Prod is a manual ArgoCD sync" | Prod services auto-sync too. The human gate is **cutting the `vX.Y.Z` tag**. |
> | "Image Updater commits the new tag to git" / "the pipeline updates versions.yaml" | Image Updater patches the `image.tag` Helm parameter on the **live Application**, in the cluster. `versions.yaml` only holds bootstrap pins. |
> | `okta-one/infra/` in the okta-one repo | A legacy alpha setup (different AWS account, plain Deployment, secrets made by hand). Use it only as a "simple version" to compare against. |
> | A few runbook commands | The appset-plugin runs in namespace `appset-plugin`, not `argocd`. The wait-for-sync timeout is 300s, not 120s. The Image Updater CR is now annotation-driven. |

---

## 4-week plan

### Week 1 (~9h)
- [ ] Read this page and send the access requests on day 1 (they can take a while)
- [ ] Module 0 (access and tools)
- [ ] Module 1, sections 1.0–1.5 (namespace → scaling)
- [ ] 30-minute tour of `workflows.agents.okta.com` (guided version in Module 2, exercise 2.8)

### Week 2 (~9h)
- [ ] Module 1, sections 1.6–1.10, including the `helm template` exercise
- [ ] kubectl drill on dev (if your access has landed)
- [ ] Module 2, stops 2.1–2.5 (GitOps, Application, app-of-apps, sub-instances, AppProject)

### Week 3 (~9h)
- [ ] Module 2, stops 2.6–2.10 (ApplicationSet, sync, CI, CD, promotion) and the 5 runbooks
- [ ] Module 3 Part A, sections 3.1–3.4 (Terraform basics, layering, state, AWS concept map)

### Week 4 (~9h)
- [ ] Module 3 Part A, sections 3.5–3.8, plus the AWS CLI tour
- [ ] Module 3 Part B: the Terraform lab (plan → apply → change → destroy)
- [ ] Module 4 capstones; book a shadowing session with the DevProd owner

---

## Module 0 — Access and tools (Week 1, ~3h)

### What you have today (checked on your laptop, 2026-10-09)

| Item | Status | What it means |
|---|---|---|
| kubectl v1.36.1 | ✅ installed | Ready to use |
| kubectl contexts | ❌ none | You can't reach any cluster yet (`kubectl config get-contexts` is empty) |
| AWS profiles for 414348678967 / 814562774165 | ❌ none | Needed for both kubectl and the AWS CLI |
| helm, argocd, argo, kubectl-argo-rollouts, k9s | ⚠️ missing | Install them (below) |
| terraform v1.16.3 | ✅ installed | Ready for Module 3 Part B |
| PowerUser on `okta-bt-ia-devprod-cicd` (020125249763) | ✅ have | Possible Terraform practice account (Module 3 Part B). **Check with your manager first.** |
| `workflows.agents.okta.com` | ✅ have | External sister platform. Good for an Argo Workflows UI tour now. |

### Access to request

- [ ] AWS SSO **DeveloperReadOnly** on dev/UAT account 814562774165 (later also prod 334360387253)
- [ ] AWS SSO on tooling account 414348678967 (read-only is enough for learning)
- [ ] Okta SSO for the ArgoCD UIs `argo.dev.atko.ai` / `argo.uat.atko.ai` and the Workflows UI `workflows.atko.ai`
- [ ] Corporate VPN. The EKS API endpoints are private-only and reached over the Transit Gateway.

> ⚠️ **I'm not sure of the exact request process.** The platform README says *"DevProd holds DeveloperReadOnly on
> dev/UAT/prod workload clusters and power user on tooling"*, so there is an existing DevProd group that grants these roles.
> Ask your manager or the DevProd lead which Okta group or access-request form adds you to it.

Once you're granted read-only, you'll be able to view the cluster but not change it. That's set in SRE's Terraform
([access-entries.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/modules/eks/access-entries.tf)), which maps the
DeveloperReadOnly SSO role to the AWS-managed `AmazonEKSViewPolicy`. You'll read that file again in Module 3.

### Set up AWS profiles (once access is granted)

The interactive wizard is the easiest route. Its account and role picker also shows you exactly what access you have.

```bash
aws configure sso
# Pick account 814562774165 + role DeveloperReadOnly → name the profile: okta-bt-bt-sre-platform-dev
# Run it again for 414348678967                     → name the profile: okta-bt-bt-sre-platform-tooling
```

The result in `~/.aws/config` should look roughly like this. Reuse the `sso_session` you already use for `okta-bt-ia-devprod-cicd`.

```ini
[profile okta-bt-bt-sre-platform-dev]
sso_session    = YOUR_EXISTING_SSO_SESSION
sso_account_id = 814562774165
sso_role_name  = DeveloperReadOnly
region         = us-west-2
```

### Connect kubectl

```bash
aws sso login --profile okta-bt-bt-sre-platform-dev

aws eks update-kubeconfig --region us-west-2 \
  --name platform-pipeline-eks-cluster-dev     --profile okta-bt-bt-sre-platform-dev
aws eks update-kubeconfig --region us-west-2 \
  --name platform-pipeline-eks-cluster-tooling --profile okta-bt-bt-sre-platform-tooling

# Every command in this guide uses these two variables — put them in ~/.zshrc
export DEV_CTX=arn:aws:eks:us-west-2:814562774165:cluster/platform-pipeline-eks-cluster-dev
export TOOLING_CTX=arn:aws:eks:us-west-2:414348678967:cluster/platform-pipeline-eks-cluster-tooling
```

- **Why no `--alias`:** SRE's repo notes that aliased contexts cause TLS handshake timeouts against the private EKS
  endpoint. Keep the default ARN-named contexts. (The repo docs mention aliases like `k-int-dev`; those are someone's
  personal shell setup, not something you have.)
- **Why always pass `--context`:** it removes any chance of running a command against the wrong cluster. The
  platform docs make the same rule.

### "Does my access work?" checklist

```bash
aws sts get-caller-identity --profile okta-bt-bt-sre-platform-dev   # shows your DeveloperReadOnly role
kubectl config get-contexts                                         # both ARN contexts listed
kubectl --context $DEV_CTX get namespace okta-one                   # STATUS: Active
kubectl --context $DEV_CTX auth can-i --list -n okta-one            # mostly get / list / watch
kubectl --context $DEV_CTX auth can-i delete pods -n okta-one       # expect: no
```

### Install the tools

```bash
brew install helm argocd argo k9s
brew install argoproj/tap/kubectl-argo-rollouts   # Argo Rollouts kubectl plugin
```

`k9s` is an optional terminal UI that's handy for browsing a cluster. Use it read-only, the same as kubectl.

---

## Module 1 — Kubernetes through okta-one (Weeks 1–2, ~12h)

**Why this order:** ArgoCD creates okta-one's objects in a fixed order, using *sync waves*: lower numbers go first.
This module teaches the objects in that same order, so the learning path matches the order they appear in the cluster.

```text
wave -5  Migration Jobs (PreSync hook)        → 1.8
wave -3  Namespace, SecretStore               → 1.1, 1.4
wave -2  LimitRange, ResourceQuota, ExternalSecret → 1.1, 1.4, 1.5
wave -1  NetworkPolicy, PeerAuthentication, ServiceAccount → 1.1, 1.4
wave  1  Service                              → 1.3
wave  2  VirtualService, PodDisruptionBudget  → 1.5, 1.9
wave  3  Rollout (→ ReplicaSet → Pods)        → 1.2
wave  4  HorizontalPodAutoscaler              → 1.5
```

### 1.0 Where okta-one's config comes from (two files)

**Concept.** All the Kubernetes YAML okta-one gets comes from **two small files**. A *generator* (the appset-plugin,
Module 2) reads them, and shared Helm charts turn them into Kubernetes objects. It's like a data-driven test: one
generic test method (the chart) plus a data provider (these files) produces many concrete tests.

| File | Lives in | Says |
|---|---|---|
| [products.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/products.yaml) | Platform repo | "okta-one exists": namespace, AWS accounts, secrets prefix, quotas, node pool |
| [cicd/ci.yaml](https://github.com/atko-bt/okta-one/blob/main/cicd/ci.yaml) | okta-one repo | "okta-one has these services": api, frontend, agent, migrations, each with port, env vars, replicas |

Excerpt from `products.yaml` (comments removed):

```yaml
  - slug: okta-one
    repo: atko-bt/okta-one
    namespace: okta-one
    publicSubdomain:
      - one
    nonprodAccountId: "814562774165"   # dev + UAT clusters live here
    prodAccountId: "334360387253"      # prod cluster lives here
    secretsPrefix: okta-one
    nodePool: ai-agents
    quotas:
      dev:
        requests: { cpu: "50", memory: 288Gi }
        limits:   { cpu: "320", memory: 512Gi }
        pods: "150"
```

Excerpt from `okta-one/cicd/ci.yaml` (api service, trimmed):

```yaml
services:
  - name: api
    type: service
    helmChart: ai-agent          # ← which shared chart renders it
    port: 8000
    ingress: true
    subdomain: api.one
    env:
      LOG_LEVEL: INFO
    envOverrides:
      dev:
        ENVIRONMENT: development
        AWS_SECRET_NAME: "ai-platform-internal/dev/okta-one/api"
    connections: [db]
    compute:
      minReplicas: 2
      maxReplicas: 5
```

| Service in ci.yaml | Helm chart | Becomes | Reachable at |
|---|---|---|---|
| `api` (FastAPI) | `ai-agent` | Rollout `okta-one-api` | `api.one.dev.atko.ai` + in-cluster `okta-one-api.okta-one.svc.cluster.local:8000` |
| `frontend` (Next.js) | `next-app` | Rollout `okta-one-frontend` | `one.dev.atko.ai` |
| `agent` (LangGraph) | `ai-agent` | Rollouts `okta-one-agent` + `okta-one-agent-queue` | Mesh-only, in-cluster |
| `migrations` (type: job) | `migration-job` | Jobs `okta-one-db-migrations-agent` / `-middleware` | n/a |

**Naming rule:** service `api` → ArgoCD app, Helm release and object names `okta-one-api` → ECR repo `okta-one/api` →
secret `ai-platform-internal/<env>/okta-one/api`. Once you know this pattern, you can find anything.

### 1.1 Namespace and guardrails

**Concept.** A **Namespace** is a folder inside the cluster. Names only have to be unique within it, and you can attach
rules to it. Four kinds of rule are attached to okta-one's namespace:

- **LimitRange:** default CPU/memory for any container that doesn't declare its own.
- **ResourceQuota:** the total budget for the whole namespace, so one product can't starve its neighbours.
- **NetworkPolicy:** a firewall between pods. okta-one starts from **default-deny**, then allows only what it needs.
- **PeerAuthentication (Istio):** all pod-to-pod traffic must use mutual TLS (`STRICT`).

**Where it lives.** One chart, [product-namespace](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/k8s/charts/product-namespace/templates),
renders these objects for **every** product in `products.yaml`.
- [namespace.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/product-namespace/templates/namespace.yaml): note the labels. `istio-injection: enabled` makes Istio add a proxy to every pod.

  ```yaml
  apiVersion: v1
  kind: Namespace
  metadata:
    name: {{ $namespace }}
    labels:
      agents-platform: "true"
      istio-injection: enabled
    annotations:
      argocd.argoproj.io/sync-wave: "-3"
  ```

- [resource-quota.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/product-namespace/templates/resource-quota.yaml): reads `quotas.<env>` straight from products.yaml.

  ```yaml
  {{- $quotas := index $product.quotas $env }}
  apiVersion: v1
  kind: ResourceQuota
  metadata:
    name: {{ $namespace }}-quota        # → okta-one-quota
  spec:
    hard:
      requests.cpu: {{ . | quote }}     # → "50" in dev
  ```

- [limit-range.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/product-namespace/templates/limit-range.yaml): `okta-one-defaults`. Default 500m CPU / 512Mi, default request 100m / 128Mi, max 8 CPU / 16Gi.
- [network-policy.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/product-namespace/templates/network-policy.yaml): rule #1 blocks everything, and about 15 more rules open exact paths (DNS, Istio, monitoring, LiteLLM, databases on 5432/6379, Pod Identity, HTTPS out).

  ```yaml
  kind: NetworkPolicy
  metadata:
    name: default-deny-all
  spec:
    podSelector: {}               # {} = every pod in the namespace
    policyTypes: [Ingress, Egress]
  ```

- [peer-authentication.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/product-namespace/templates/peer-authentication.yaml): `mode: STRICT`.

**Why default-deny exists.** SRE runs **Kyverno**, an admission controller that checks every object before the cluster
accepts it. Its policies run in *Enforce* mode:
- `require-network-policy`: no pods without a NetworkPolicy.
- `restrict-image-registries`: images must come from ECR, `public.ecr.aws` or `ghcr.io`.
- `disallow-privileged-containers` and `disallow-host-namespaces`.

QA analogy: Kyverno is a strict schema validator that runs on every request to the cluster API.

**Exercise.**
- *No access:* open `network-policy.yaml` and list five things okta-one pods **are** allowed to talk to.
- *With access:*

  ```bash
  kubectl --context $DEV_CTX get namespace okta-one --show-labels
  kubectl --context $DEV_CTX -n okta-one get limitrange,resourcequota,networkpolicy,peerauthentication
  kubectl --context $DEV_CTX -n okta-one describe resourcequota okta-one-quota   # Used vs Hard
  ```

**Self-check 1.1**
1. A new pod declares no CPU request. What request does it get, and which object decides that?
2. Where would you change okta-one's UAT pod limit, and in which repo?
3. Why does okta-one's namespace need NetworkPolicies before any pod can start?

### 1.2 Pod → ReplicaSet → Rollout

**Concept.**
- **Pod:** the smallest unit that runs. One or more containers share a network address. Pods are disposable.
- **ReplicaSet:** "keep N identical pods running". If one dies, it creates another.
- **Deployment** (the standard Kubernetes object) manages ReplicaSets for you and replaces old pods with new ones gradually.
- okta-one uses **Argo Rollout** instead. It's a drop-in replacement for Deployment that adds canary releases and
  traffic shifting.

Java analogy: the pod template is a *class definition*, a ReplicaSet is a *pool of N instances*, and the Rollout is the
*manager* that swaps the pool when the class changes.

**Where it lives.** [ai-agent/templates/deployment.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/ai-agent/templates/deployment.yaml).
Despite the filename, it's `kind: Rollout`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Rollout
metadata:
  name: {{ include "ai-agent.name" . }}          # → okta-one-api
  annotations:
    argocd.argoproj.io/sync-wave: '3'
spec:
  replicas: {{ .Values.replicas }}
  selector:
    matchLabels:
      {{- include "ai-agent.selectorLabels" . | nindent 6 }}
  strategy:
    canary:
      stableService: {{ include "ai-agent.name" . }}
      canaryService: {{ include "ai-agent.name" . }}-canary
      steps:
        {{- toYaml .Values.rollout.steps | nindent 8 }}
```

- **Contrast:** a plain `apps/v1 Deployment` lives in [worker/templates/deployment.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/worker/templates/deployment.yaml). The pod template part (`spec.template`) is identical.
- **Labels and selectors:** these connect everything. They come from [_helpers.tpl](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/ai-agent/templates/_helpers.tpl):

  ```yaml
  {{- define "ai-agent.selectorLabels" -}}
  app.kubernetes.io/name: {{ include "ai-agent.name" . }}
  app.kubernetes.io/component: agent
  {{- end }}
  ```

  The Rollout, Service, PDB and `kubectl -l` all use this same selector. **Gotcha:** every pod from this chart has
  `component: agent`, *even api pods*. Always select by `app.kubernetes.io/name`.

**Exercise.**

```bash
kubectl --context $DEV_CTX -n okta-one get rollout,replicaset,pod
kubectl --context $DEV_CTX -n okta-one get pods -l app.kubernetes.io/name=okta-one-api -o wide
kubectl --context $DEV_CTX -n okta-one get pod <one-api-pod> -o jsonpath='{.spec.containers[*].name}'
```

The last command shows several containers in one pod: the app, `istio-proxy`, and for api and agent the database proxy
sidecars. That's why `kubectl get pods` shows something like `4/4` rather than `1/1`. The frontend shows `2/2`.

**Self-check 1.2**
1. You delete one okta-one-api pod by hand. What recreates it, and why should you still never do this?
2. Name two objects that select pods with `app.kubernetes.io/name: okta-one-api`.

### 1.3 Service and in-cluster DNS

**Concept.** Pods come and go, and their IPs change. A **Service** gives a group of pods a stable name and virtual IP,
and spreads traffic across whichever pods match its selector right now. QA analogy: it's like using a load balancer URL
in your tests instead of individual server IPs.

**Where it lives.** [ai-agent/templates/service.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/ai-agent/templates/service.yaml):

```yaml
apiVersion: v1
kind: Service
metadata:
  name: {{ include "ai-agent.name" . }}        # okta-one-api
spec:
  type: ClusterIP                              # reachable only inside the cluster
  ports:
    - port: {{ .Values.service.port }}         # 8000
      targetPort: http                         # the container port *named* "http"
      name: http
  selector:
    {{- include "ai-agent.selectorLabels" . | nindent 4 }}
```

**The DNS name pattern:** `<service>.<namespace>.svc.cluster.local:<port>`. For example, `okta-one-api.okta-one.svc.cluster.local:8000`.
You can see services calling each other this way in `ci.yaml`:
- The frontend sets `API_INTERNAL_URL: "http://okta-one-api.okta-one.svc.cluster.local:8000"`.
- The api sets `LANGGRAPH_API_URL: "http://okta-one-agent.okta-one.svc.cluster.local:8000"`.

There's also a second Service, `okta-one-api-canary` ([canary-service.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/ai-agent/templates/canary-service.yaml)).
Argo Rollouts points it at the *new* pods during a release.

**Exercise.** `kubectl --context $DEV_CTX -n okta-one get svc,endpointslices`. Match each Service to the pod IPs behind it.

### 1.4 Configuration, secrets and pod identity

**Concept.**
- **Environment variables** are plain config, stored in git.
- A Kubernetes **Secret** holds sensitive values. okta-one never stores secrets in git.
- Instead, the **External Secrets Operator (ESO)** copies them from **AWS Secrets Manager** into Kubernetes Secrets.
- A **ServiceAccount** is the pod's identity. AWS maps that identity to an IAM role (Pod Identity, covered in Module 3).

QA analogy: like a CI job reading credentials from a vault at runtime instead of a committed `.properties` file.

**Where it lives.**
1. **Plain env vars:** from `ci.yaml` `env` plus `envOverrides.<env>`, merged by the plugin into the chart's `.Values.env`. okta-one has no ConfigMap.
2. **SecretStore:** "how to reach AWS". [secretstore.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/product-namespace/templates/secretstore.yaml).

   ```yaml
   apiVersion: external-secrets.io/v1
   kind: SecretStore
   metadata:
     name: aws-secrets-manager
     namespace: {{ $namespace }}
   spec:
     provider:
       aws:
         service: SecretsManager
         region: us-west-2
         role: {{ $roleArn }}    # from products.yaml: platform-pipeline-eso-okta-one-dev
   ```

3. **ExternalSecret:** "which secret to fetch, and what to name the Kubernetes copy". [external-secret.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/ai-agent/templates/external-secret.yaml).

   ```yaml
   apiVersion: external-secrets.io/v1
   kind: ExternalSecret
   metadata:
     name: {{ include "ai-agent.name" . }}-secrets    # okta-one-api-secrets
   spec:
     refreshInterval: 1h          # re-reads AWS every hour
     secretStoreRef:
       name: aws-secrets-manager
   ```

4. **App-side secrets:** api and agent *also* read their main secret themselves at startup, using
   `AWS_SECRET_NAME=ai-platform-internal/dev/okta-one/api`. That works because of the pod's AWS identity.
5. **ServiceAccount:** [serviceaccount.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/ai-agent/templates/serviceaccount.yaml) creates `okta-one-api-sa`, `okta-one-agent-sa` and `okta-one-frontend-sa`.
   SRE's Terraform binds `okta-one-agent-sa` to the IAM role `okta-one-AgentApp-dev` (Module 3, section 3.5). That's how the pod gets AWS permissions with no keys at all.

**Exercise** (metadata only, never values):

```bash
kubectl --context $DEV_CTX -n okta-one get secretstore,externalsecret -o wide   # STATUS should be SecretSynced
kubectl --context $DEV_CTX -n okta-one get serviceaccount
kubectl --context $DEV_CTX -n okta-one get rollout okta-one-api -o jsonpath='{.spec.template.spec.serviceAccountName}'
```

Read the runbook [externalsecret-not-syncing.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/externalsecret-not-syncing.md).

**Self-check 1.4**
1. Someone rotates the api secret in AWS. How long until the Kubernetes Secret changes, and does the running pod see it?
2. Why doesn't the pod need an AWS access key?

### 1.5 Resources and scaling

**Concept.**
- **requests:** the CPU/memory reserved for a container. The scheduler uses this to decide where a pod fits.
- **limits:** the ceiling. Going over the memory limit gets the container killed (`OOMKilled`).
- **HorizontalPodAutoscaler (HPA):** adds or removes pods based on CPU/memory use.
- **PodDisruptionBudget (PDB):** during maintenance, such as a node being drained, never take down more than N pods at once.
- **PriorityClass:** who gets evicted first when the cluster is full.

**Where it lives.**
- **HPA:** [hpa.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/ai-agent/templates/hpa.yaml). It targets the **Rollout**, not a Deployment.

  ```yaml
  kind: HorizontalPodAutoscaler
  spec:
    scaleTargetRef:
      apiVersion: argoproj.io/v1alpha1
      kind: Rollout
      name: {{ include "ai-agent.name" . }}
    minReplicas: {{ .Values.hpa.minReplicas }}     # 2 in dev (from ci.yaml compute)
    maxReplicas: {{ .Values.hpa.maxReplicas }}     # 5 in dev
    metrics:
      - type: Resource
        resource: { name: cpu, target: { type: Utilization, averageUtilization: {{ .Values.hpa.targetCPU }} } }
  ```

- **Resource profiles** are chosen by the plugin and set in [services-appset.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/manages-dev/services-appset.yaml).
  - *heavy* is 500m/4Gi requests and 2000m/6Gi limits. It's used for services with a LangGraph connection, or with maxReplicas of 50 or more. So the agent is always heavy, and api is heavy in UAT/prod.
  - *standard* is 100m/2Gi requests and 2000m/2560Mi limits.
- **PDB:** [pdb.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/ai-agent/templates/pdb.yaml) (`maxUnavailable: 1`).
- **PriorityClass:** [priority-classes.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/base/scheduling/priority-classes.yaml). `agents-platform-critical` = 1000 (services), `standard` = 500 (migrations), `best-effort` = 100.
- **KEDA** (event-driven autoscaling) exists in the chart but is **off** for okta-one.

**Exercise.**

```bash
kubectl --context $DEV_CTX -n okta-one get hpa              # TARGETS shows cpu%/70% memory%/80%
kubectl --context $DEV_CTX -n okta-one get pdb
kubectl --context $DEV_CTX -n okta-one get pods -l app.kubernetes.io/name=okta-one-agent \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[0].lastState.terminated.reason}{"\n"}{end}'
```

The last command shows whether any agent container was recently `OOMKilled`. Read [okta-one-scaling-go-live.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p1/okta-one-scaling-go-live.md).

**Self-check 1.5**
1. What's the difference between the LimitRange (1.1) and the ResourceQuota (1.1) and the `resources:` block here?
2. The HPA says 5/5 replicas and CPU is at 95%. What happens next, and how would you raise the ceiling?

### 1.6 Scheduling: which machine a pod lands on

**Concept.** The **scheduler** picks a node (an EC2 machine) for each pod. Three things steer that choice:
- A **nodeSelector** says "only nodes with this label".
- A **taint** on a node says "keep out unless tolerated", and a pod's **toleration** lets it in anyway.
- **Karpenter** (SRE-managed) watches for pods that can't be placed and *launches new EC2 nodes* for them.

**Where it lives.** In `deployment.yaml`, around lines 62–76:

```yaml
nodeSelector:
  karpenter.sh/nodepool: {{ .Values.nodePool | default "ai-agents" | quote }}
tolerations:
  {{- toYaml .Values.tolerations | nindent 8 }}     # ai-agents=true:NoSchedule
```

SRE's matching NodePool is [nodepool-ai-agents.yaml](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/k8s/base/karpenter/workload/nodepool-ai-agents.yaml):
Graviton ARM machines (m7g/m8g), tainted `ai-agents=true:NoSchedule`, so only pods that tolerate the taint land there.
The template also sets `topologySpreadConstraints`, which spread pods across availability zones.

**Exercise.**

```bash
kubectl --context $DEV_CTX get nodes -L karpenter.sh/nodepool,kubernetes.io/arch,topology.kubernetes.io/zone
kubectl --context $DEV_CTX -n okta-one get pods -o wide        # NODE column
```

Read [karpenter-pods-pending-not-provisioning.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/karpenter-pods-pending-not-provisioning.md).

### 1.7 Health probes

**Concept.** The kubelet (the agent on each node) checks each container:
- **startupProbe:** "has it finished booting?" Other probes wait until this passes.
- **livenessProbe:** "is it stuck?" If it fails, the container is restarted.
- **readinessProbe:** "can it take traffic?" If it fails, the pod is removed from the Service, but not restarted.

QA analogy: liveness is a smoke test that restarts on failure; readiness is a gate that decides whether traffic goes to the pod.

**Where it lives.** `deployment.yaml`, around lines 292–310:

```yaml
startupProbe:
  httpGet:
    path: {{ .Values.probes.healthPath | default "/healthz" }}
    port: http
readinessProbe:
  httpGet:
    path: {{ .Values.probes.readinessPath | default .Values.probes.healthPath | default "/healthz" }}
    port: http
```

The paths per service are `/healthz` for api, `/ok` for the agent (the LangGraph convention) and `/` for the frontend.

**Exercise.** `kubectl --context $DEV_CTX -n okta-one describe pod <pod> | sed -n '/Liveness/,/Readiness/p;/Events:/,$p'`

### 1.8 Jobs: run-to-completion work (database migrations)

**Concept.** A **Job** runs pods until they *succeed* once, then stops. A Deployment or Rollout, by contrast, keeps pods
running forever. A **CronJob** creates Jobs on a schedule.

**Where it lives.** [migration-job/templates/job.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/migration-job/templates/job.yaml):

```yaml
kind: Job
metadata:
  name: {{ include "migration-job.name" $ }}-{{ $db.suffix }}      # okta-one-db-migrations-agent
  annotations:
    argocd.argoproj.io/hook: PreSync          # run BEFORE ArgoCD applies anything else
    argocd.argoproj.io/sync-wave: "-5"
spec:
  backoffLimit: {{ $.Values.backoffLimit }}   # retries
  activeDeadlineSeconds: {{ $.Values.activeDeadlineSeconds }}
  template:
    metadata:
      annotations:
        sidecar.istio.io/inject: "false"      # an Istio sidecar would stop the Job from finishing
    spec:
      restartPolicy: OnFailure
```

It runs `alembic upgrade head` for okta-one's two Aurora databases, `agent` and `middleware`. Python developers will
know Alembic: it's like Flyway or Liquibase in the Java world. The generic CronJob chart is in [k8s/charts/cronjob/](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/cronjob/templates/cronjob.yaml).

**Exercise.**

```bash
kubectl --context $DEV_CTX -n okta-one get jobs
kubectl --context $DEV_CTX -n okta-one logs job/okta-one-db-migrations-agent --tail=50
```

### 1.9 Service mesh, lightly (Istio)

**Concept.** Istio adds a proxy container (`istio-proxy`) to every pod. It encrypts traffic between pods (mTLS),
enforces who may call whom, and splits traffic between versions.
- A **VirtualService** holds the routing rules. For example: "send `one.dev.atko.ai` to okta-one-frontend, 100% to stable and 0% to canary".
- An **AuthorizationPolicy** decides which namespaces are allowed to call these pods.

**Where it lives.** [ai-agent/templates/virtualservice.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/ai-agent/templates/virtualservice.yaml).
A route named `primary` has two destinations, the stable service at `weight: 100` and the `-canary` service at `weight: 0`.
Argo Rollouts edits those two numbers during a canary release. See also `authorization-policy.yaml` in the same folder.

**Exercise.** `kubectl --context $DEV_CTX -n okta-one get virtualservice,authorizationpolicy,peerauthentication`. Then read
[istio-503-and-mtls-failures.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/istio-503-and-mtls-failures.md).

### 1.10 Helm 101: how one value becomes YAML

**Concept.** **Helm** is a templating engine for Kubernetes YAML. A *chart* is a folder of templates plus a
`values.yaml` of defaults. Callers override values, and `helm template` renders the final YAML.

Java analogy: a chart is a parameterised template, much like a Thymeleaf or FreeMarker template; `values.yaml` holds the
default parameters, and the caller's values override them.

**Trace one real value end to end:** okta-one's api `minReplicas: 2`.

```text
1. okta-one/cicd/ci.yaml               compute: { minReplicas: 2, maxReplicas: 5 }
2. appset-plugin/main.py                turns it into the parameter computeMinReplicas = "2" for env=dev
3. manages-dev/services-appset.yaml     (ArgoCD Go template — not Helm!)
                                          hpa:
                                            minReplicas: {{ .computeMinReplicas }}
4. k8s/charts/ai-agent/values.yaml      default  hpa.minReplicas: 2   (overridden by step 3)
5. k8s/charts/ai-agent/templates/hpa.yaml
                                          minReplicas: {{ .Values.hpa.minReplicas }}
6. Live object in the cluster           HorizontalPodAutoscaler okta-one-api  minReplicas: 2
```

**Template building blocks you'll see everywhere:**
- `{{ .Values.x }}`: reads a value.
- `{{ include "ai-agent.name" . }}`: calls a named helper from `_helpers.tpl`. It's like calling a utility method.
- `| nindent 4`: adds a newline and indents the block 4 spaces, because YAML is indentation-sensitive.
- `toYaml`: writes a map or list as YAML.
- `{{- if ... }} ... {{- end }}`: includes a block conditionally.
- `required "msg" .Values.image.tag`: **fails rendering** if the value is missing. It works like an assertion:

  ```yaml
  {{- define "ai-agent.image" -}}
  {{- $tag := required "image.tag must be set (Argo CD Image Updater helm parameter)" .Values.image.tag -}}
  {{- printf "%s:%s" .Values.image.repository $tag -}}
  {{- end }}
  ```

**Exercise: render the chart yourself.** This needs no cluster access, only GitHub access. The steps were written for
this guide but haven't been run on your machine yet; if something fails, the error message usually names the missing value.

```bash
mkdir -p ~/devops-learning && cd ~/devops-learning
gh repo clone atko-bt/bt-devprod-ai-platform-internal -- --branch feature/okta-one-bootstrap --depth 1
cd bt-devprod-ai-platform-internal/k8s/charts/ai-agent

helm dependency build .            # pulls the local sub-chart appconfig-agent
helm template okta-one-api . \
  --set name=okta-one-api --set namespace=okta-one \
  --set image.repository=814562774165.dkr.ecr.us-west-2.amazonaws.com/okta-one/api \
  --set image.tag=demo123 > /tmp/okta-one-api.yaml

grep -E '^kind:' /tmp/okta-one-api.yaml | sort | uniq -c    # which objects did one chart produce?
```

Then try these:
1. Remove `--set image.tag=...` and read the error. That's the `required` guard working.
2. Add `--set hpa.minReplicas=7` and find the change in the output.
3. Add `--set pdb.enabled=false` and confirm the PodDisruptionBudget disappears.

> ⚠️ The output won't exactly match what's live: in the real system the AppSet passes about 50 more values. The point
> is to see the mechanics, not to reproduce production.

### Module 1 kubectl drill (once access lands)

```bash
C="--context $DEV_CTX -n okta-one"
kubectl $C get rollout,rs,pod,svc,hpa,pdb,sa
kubectl $C get limitrange,resourcequota,networkpolicy
kubectl $C describe resourcequota okta-one-quota
kubectl $C get externalsecret -o wide
kubectl $C describe pod <pod> | sed -n '/Events:/,$p'
kubectl $C get events --sort-by=.lastTimestamp | tail -20
kubectl --context $DEV_CTX get nodes -L karpenter.sh/nodepool
kubectl $C argo rollouts get rollout okta-one-api
```

### Module 1 gotchas

- **Four template layers.** Python plugin → ArgoCD Go template (`{{ .argoApp }}`) → Helm (`{{ .Values.x }}`) → Argo
  Rollouts arguments. When a value looks wrong, work out which layer produced it.
- **Two clusters.** ArgoCD *Applications* live on the **tooling** cluster (namespace `argocd-dev`). *Pods* live on the
  **dev** cluster (namespace `okta-one`).
- Select pods by `app.kubernetes.io/name`, not by `component`.
- Namespace-level objects (quota, limits, network policies) come from the `product-namespace` chart, **not** the service charts.

### Module 1 answers

<details><summary>Show answers</summary>

- **1.1**
  1. 100m CPU / 128Mi, from LimitRange `okta-one-defaults`.
  2. `products.yaml` → `quotas.uat.pods`, in the platform repo.
  3. Kyverno's `require-network-policy` is in Enforce mode.
- **1.2**
  1. The ReplicaSet recreates it. Still don't do it: it's a manual change to a GitOps-managed system, and the dev role can't do it anyway.
  2. Any two of: the Service, the PodDisruptionBudget, the Rollout's own `selector`.
- **1.4**
  1. Within about 1 hour (`refreshInterval: 1h`). A running pod only sees the new value after a restart if it reads it as an env var; see the runbook [secret-rotation-not-picked-up.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p1/secret-rotation-not-picked-up.md).
  2. EKS Pod Identity gives the ServiceAccount short-lived AWS credentials for an IAM role.
- **1.5**
  1. The LimitRange sets per-container *defaults and maximums*. The ResourceQuota sets the *namespace total*. The `resources:` block is what *this* container asks for.
  2. The HPA can't add pods past 5. Raise `compute.maxReplicas` (or `overrides.<env>`) in okta-one's `ci.yaml`, via a PR.

</details>

---

## Module 2 — GitOps with ArgoCD and the Argo family (Weeks 2–3, ~12h)

**The thread through this module** is one journey: *"a commit on okta-one `main` becomes a new `okta-one-api` pod in dev"*,
told in 10 stops.

### 2.1 The GitOps mental model

**Concept.** In GitOps, **git holds the desired state** of the cluster. A controller (ArgoCD) continuously compares
*desired* (git) with *live* (cluster) and makes live match desired. Nobody runs `kubectl apply` by hand.

QA analogy: ArgoCD is a never-ending loop of `assertEquals(git, cluster)`. When the assertion fails, ArgoCD doesn't just
report it; with `selfHeal: true` it **fixes the cluster**. With `prune: true` it also deletes anything that was removed from git.

| ArgoCD word | Meaning |
|---|---|
| **Synced / OutOfSync** | Does live match git? |
| **Healthy / Progressing / Degraded** | Is what's running actually working? |
| **Sync** | Apply git to the cluster |
| **Refresh** | Re-read git and re-compare (changes nothing) |

### 2.2 Application: the basic unit

**Concept.** An ArgoCD **Application** says: *take this source (repo + path + revision, or a Helm chart) and keep it
applied to this destination (cluster + namespace)*.

**Where it lives.** [root-app.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/argocd/root-app.yaml):

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: root-app
  namespace: argocd
spec:
  project: default
  source:
    repoURL: https://github.com/atko-bt/bt-devprod-ai-platform-internal.git
    targetRevision: feature/okta-one-bootstrap        # ← the branch it follows
    path: k8s/overlays/tooling/argocd
  destination:
    server: https://kubernetes.default.svc            # = "this same cluster" (tooling)
    namespace: argocd
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
```

This is the only Application anyone applied by hand: once, at bootstrap. Everything else is created *by git, through it*.

### 2.3 App-of-apps: the tree that ends at okta-one-api

**Concept.** An Application's source can be a folder *of other Application manifests*. ArgoCD applies them, and they
manage their own children. That's called **app-of-apps**. It's like a test-suite class that includes other suites.

```text
root-app                                       (tooling cluster, ns argocd — the main ArgoCD)
├─ argocd-project, argo-workflows, argo-events, appset-plugin, image-updater, sensors…   (CI/CD tooling)
├─ argocd-dev-instance                         installs a SECOND ArgoCD into ns argocd-dev
└─ manages-dev-app                             source: k8s/overlays/tooling/manages-dev/
     ├─ appproject-dev                         guardrails (2.5)
     ├─ product-namespace-dev                  → dev cluster: namespace okta-one + quota + netpols (Module 1.1)
     ├─ argo-rollouts-dev                      → dev cluster: the Rollouts controller
     ├─ ApplicationSet products-services-dev   (2.6) generates ↓
     │     ├─ okta-one-api        chart ai-agent  → dev cluster / ns okta-one
     │     ├─ okta-one-agent      chart ai-agent
     │     ├─ okta-one-agent-queue
     │     └─ okta-one-frontend   chart next-app
     ├─ ApplicationSet products-migrations-dev → okta-one-db-migrations (no auto-sync — the pipeline syncs it)
     ├─ ImageUpdater products-dev              (2.9)
     └─ ApplicationSet okta-one-sandbox        per-PR preview environments
```

Files: [argocd-instance-dev.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/argocd/argocd-instance-dev.yaml),
[manages-dev-app.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/argocd/manages-dev-app.yaml),
[manages-dev/](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/k8s/overlays/tooling/manages-dev).

### 2.4 Sub-instances: one ArgoCD per environment, reaching a remote cluster

**Concept.** okta-one's Applications aren't run by the main ArgoCD. They're run by **`argocd-dev`**, a separate ArgoCD
install in the tooling cluster that manages *only* the dev cluster. UAT and prod each have their own. Keeping them
separate limits the damage one environment can do to another.

**How does argocd-dev reach another cluster?** Through a *cluster Secret*, built from
[argocd-instances/dev/values.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/argocd-instances/dev/values.yaml):

```yaml
clusterCredentials:
  platform-pipeline-eks-cluster-dev:            # must equal destination.name in every Application
    server: https://9F746730151DF1C8BFE0A74E3CD5CD25.gr7.us-west-2.eks.amazonaws.com
    labels:
      environment: dev
      platform: internal
    config:
      awsAuthConfig:
        clusterName: platform-pipeline-eks-cluster-dev
        roleARN: ""          # empty = use the controller pod's own AWS identity (EKS Pod Identity)
```

The ArgoCD controller pod runs with an IAM role (via Pod Identity, Module 3), which SRE granted access to the dev
cluster through an **EKS access entry**. Traffic goes tooling VPC → Transit Gateway → dev cluster's private API endpoint.
Runbook: [argocd-subinstance-cannot-reach-workload-cluster.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/argocd-subinstance-cannot-reach-workload-cluster.md).

### 2.5 AppProject: guardrails

**Concept.** An **AppProject** limits what its Applications may do: which repos they can pull from, and which clusters
and namespaces they can deploy to. It's like a permissions sandbox.

**Where it lives.** [agents-platform-appproject/templates/appproject.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/agents-platform-appproject/templates/appproject.yaml).
- `sourceRepos` is built by looping over every product repo in `products.yaml`.
- `destinations` allows the env's cluster (any namespace) plus its own `argocd-<env>` namespace.

### 2.6 ApplicationSet + appset-plugin: Applications generated from data

**Concept.** Writing one Application per service per environment by hand doesn't scale. An **ApplicationSet** is a
*template* plus a *generator*: the generator returns a list of parameter rows, and the template stamps out one
Application per row. pytest analogy: `@pytest.mark.parametrize` for ArgoCD Applications.

**Where it lives.** [services-appset.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/manages-dev/services-appset.yaml):

```yaml
kind: ApplicationSet
metadata:
  name: products-services-dev
  namespace: argocd-dev
spec:
  goTemplate: true
  generators:
    - plugin:                        # ask an HTTP service for the rows
        configMapRef:
          name: appset-plugin
        requeueAfterSeconds: 120     # re-ask every 2 minutes
        input:
          parameters:
            env: dev
  template:
    metadata:
      name: '{{ .argoApp }}'          # → okta-one-api
    spec:
      project: ai-platform-internal
      source:
        repoURL: '414348678967.dkr.ecr.us-west-2.amazonaws.com/helm'   # Helm charts stored in ECR
        chart: '{{ .helmChart }}'                                       # → ai-agent
      destination:
        name: platform-pipeline-eks-cluster-dev
        namespace: '{{ .namespace }}'                                   # → okta-one
```

**The generator** is [appset-plugin/main.py](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/appset-plugin/main.py),
a small Python web service. For `env=dev` it:
1. Reads `products.yaml`.
2. For each product, fetches `cicd/ci.yaml` from that product's repo at `main`.
3. Returns one row per service, with fields like `argoApp`, `helmChart`, `namespace`, `ecr`, `port`, `envBlock`,
   `computeMinReplicas`, `rolloutSteps`, `resourceProfile` and `bootstrapImageTag`.

> 💡 **This is the onboarding trick.** Add a service to okta-one's `ci.yaml` and, within about 2 minutes, a new Application
> appears, with no platform-side YAML. Since the plugin is Python, it's also the most readable code in the repo for you.

**Contrast:** [okta-one-sandbox-appset.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/manages-dev/okta-one-sandbox-appset.yaml)
uses a built-in `pullRequest` generator instead. Every okta-one PR labelled `needs-sandbox` gets its own preview environment.

### 2.7 Sync mechanics

| Feature | What it does | okta-one example |
|---|---|---|
| `automated: {prune, selfHeal}` | Auto-apply git changes, delete removed objects, revert manual edits | `services-appset.yaml`, `root-app.yaml` |
| `retry.backoff` | Retry failed syncs with growing waits | `root-app.yaml` (30s ×2, up to 5m) |
| **Sync waves** | Apply in order: lower numbers first | Namespace -3 → quota -2 → netpol -1 → Service 1 → Rollout 3 → HPA 4 |
| **Hooks** | Run a Job at a phase: PreSync, PostSync | Migration Job = `PreSync`, wave -5 |
| `ignoreDifferences` | "Don't count this field as drift" | The AppSet ignores `/spec/source/helm/parameters`, because Image Updater writes `image.tag` there (2.9) |
| Multi-source + `$values` | Chart from one place, values file from another | [argocd-instance-dev.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/argocd/argocd-instance-dev.yaml): the argo-cd chart from argo-helm, plus `$values/k8s/overlays/.../values.yaml` from our repo |
| Custom health check | Teach ArgoCD what "healthy" means for a custom kind | Lua script for `argoproj.io_Rollout` in the sub-instance values.yaml |
| `targetRevision` | Which branch or tag to follow | `feature/okta-one-bootstrap` everywhere (for now) |

Multi-source example:

```yaml
sources:
  - repoURL: https://argoproj.github.io/argo-helm
    chart: argo-cd
    targetRevision: "10.10.1"
    helm:
      valueFiles:
        - $values/k8s/overlays/tooling/argocd-instances/dev/values.yaml
  - repoURL: https://github.com/atko-bt/bt-devprod-ai-platform-internal.git
    targetRevision: feature/okta-one-bootstrap
    ref: values                     # ← this source is named "$values" above
```

### 2.8 CI: Argo Events and Argo Workflows

**Concept.** ArgoCD only *deploys*. *Building* happens in **Argo Workflows**, a CI engine where every pipeline step is a
container running in the cluster. It's comparable to a Jenkins pipeline. **Argo Events** connects GitHub to it:
- An **EventSource** receives webhooks.
- An **EventBus** queues the events.
- A **Sensor** filters them and starts a Workflow.

**The push path, step by step:**

1. GitHub sends a webhook to EventSource `github` ([eventsource-github.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/agents-platform-events/templates/eventsource-github.yaml)), which checks the HMAC signature.
2. The EventBus ([eventbus.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/base/argo-events/eventbus.yaml)) is NATS JetStream with 3 replicas.
3. Sensor **`okta-one-branch-push`** ([sensor-push.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/agents-platform-sensor/templates/sensor-push.yaml)) only fires when all three filters match:

   ```yaml
   filters:
     data:
       - path: headers.X-Github-Event
         value: [push]
       - path: body.ref
         value: ["^refs/heads/main$"]               # branch pushes → dev
       - path: body.repository.full_name
         value: ["^atko-bt/okta-one$"]
   ```

   Release *tags* go to a different sensor, `okta-one-push`, which handles UAT and prod.
4. **`agents-pipeline-push-router`** ([template](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-push-router.yaml)) works out which product changed. The okta-one repo also holds okta-one-studio under `Studio/`.
5. **`agents-pipeline-deploy`** ([template](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-deploy.yaml)) is a DAG of steps (real task names):

   ```text
   clone → validate-tag-on-main → setup (git diff → which services changed?)
     → build-and-push-migration-services → wait-for-migrations     (only if db/ changed)
     → build-and-push-app-services        (kaniko → ECR okta-one/api:<40-char git sha>)
     → wait-for-sync                      (waits ≤300s for Image Updater + ArgoCD — see 2.9)
     → wait-for-rollout-complete          (dev only: Rollout Healthy)
     → postsync-hook                      (SDET regression suite — tdi-regression-tests-ai-agents image)
     → onExit: GitHub commit status + Slack
   ```

   A *mutex* (a lock) makes sure only one okta-one dev deploy runs at a time. **Kaniko** builds Docker images inside a
   container without needing Docker itself.

**The PR path is different.** Sensor `okta-one-pr` fires on `opened`, `synchronize` or `reopened` and runs [agents-pipeline-pr](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-pr.yaml):

```text
set-pending → clone → setup → ci-plan → ci (lint/unit tests) → docker-build-validate (build, --no-push) → PR comment
```

It never pushes an image and never deploys anything.

**Exercise you can do today.** Open `workflows.agents.okta.com`, the external platform, which runs the same kind of templates:
1. Open **Workflow Templates** and **Cluster Workflow Templates**, and find a `*-pipeline-deploy`-style template.
2. Open a recent *Succeeded* workflow and read the DAG graph. Click a step, then **Logs**.
3. Find a *Failed* workflow and work out which step failed and why, using only the UI.
4. Look up the `labels` on a workflow (product, environment, trigger). The pipeline sets these for filtering.

**Once you have internal access:**

```bash
kubectl --context $TOOLING_CTX -n argo-events get eventsource,sensor,eventbus
kubectl --context $TOOLING_CTX -n argo-workflows get wf -l product=okta-one --sort-by=.metadata.creationTimestamp | tail -5
argo --context $TOOLING_CTX -n argo-workflows get <workflow-name>      # read-only
```

### 2.9 CD: Image Updater and Rollouts

**Concept.**
- **Argo CD Image Updater** watches ECR for new image tags and tells ArgoCD to use them.
- **Argo Rollouts** then replaces the running pods with the new version.

**How it works for okta-one:**
1. The [ImageUpdater CR](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/manages-dev/image-updater-cr.yaml) `products-dev` selects every Application labelled `image-updater: annotations`.
2. Each Application's annotations (set in the AppSet) say which ECR repo to watch and which tags count. In dev that's
   `regexp:^[0-9a-f]{40}(-dev)?$`, meaning a git SHA.
3. Every **20s** Image Updater checks ECR. When it finds a newer tag, it **patches `image.tag` on the live Application**.
   There's no git commit. That's why the AppSet ignores that field (2.7).
4. ArgoCD sees the Application has changed, renders the chart with the new tag, and syncs.
5. Argo Rollouts creates a new ReplicaSet. Today the steps are `[setWeight: 100]` with analysis off, so it swaps
   everything at once and goes Healthy.

> ⚠️ There's no automatic rollback today. If a bad image goes out, recovery is manual. See the runbook
> [rollout-no-autorollback-analysis-disabled.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/rollout-no-autorollback-analysis-disabled.md).

**Exercise** (read-only):

```bash
A="--context $TOOLING_CTX -n argocd-dev"
kubectl $A get applicationsets,applications
kubectl $A get application okta-one-api -o jsonpath='{.spec.source.helm.parameters[?(@.name=="image.tag")].value}{"\n"}'
kubectl $A get application okta-one-api -o jsonpath='{.status.sync.status} {.status.health.status}{"\n"}'
kubectl --context $DEV_CTX -n okta-one argo rollouts get rollout okta-one-api
```

**ArgoCD UI tour** (`argo.dev.atko.ai`): open `okta-one-api` and look at four things. Don't press Sync.
- the **resource tree** (Rollout → ReplicaSet → Pods)
- **App Diff**
- **Events**
- **History and Rollback**

### 2.10 Environment promotion

| Git event on okta-one | Goes to | Image tag pattern |
|---|---|---|
| Merge to `main` | dev (automatic) | 40-char git SHA (frontend: `<sha>-dev`) |
| Tag `vX.Y.Z-rcN` | UAT | the rc tag |
| Tag `vX.Y.Z` | prod (auto-sync once tagged; **cutting the tag is the human gate**) | the release tag |
| Tag `ui-vX.Y.Z` / `api-vX.Y.Z` / `agent-vX.Y.Z` | Ships *only* frontend, api or agent (`componentTags` in products.yaml) | prefixed tag |

### Module 2 runbook reading list (one lesson each)

| Runbook | Lesson |
|---|---|
| [pipeline-wait-for-sync-image-updater-race.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/pipeline-wait-for-sync-image-updater-race.md) | CI never deploys anything itself; it pushes an image and *waits* for another controller. GitOps is eventually consistent. |
| [applicationset-generates-no-applications.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/applicationset-generates-no-applications.md) | Applications are generated from data. When one quietly vanishes, debug the *generator*, not the app. |
| [gitops-feature-branch-pinning.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p1/gitops-feature-branch-pinning.md) | The cluster follows `targetRevision`. A fix merged to `main` does nothing while apps pin a feature branch. |
| [push-pr-triggers-no-pipeline.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p1/push-pr-triggers-no-pipeline.md) | Event-driven CI has silent filter points (HMAC, repo list, ref regex). Start from GitHub's delivery log and work inward. |
| [rollout-no-autorollback-analysis-disabled.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/rollout-no-autorollback-analysis-disabled.md) | No canary analysis means no automatic rollback. Know the manual recovery path. |

> ⚠️ Some runbook commands write `k-int-dev` / `k-int-tooling` (someone's personal aliases), or `k-ext-*` for the external
> platform. Substitute `$DEV_CTX` / `$TOOLING_CTX`. Skip any command that patches, annotates, restarts or undoes.

### Module 2 self-check

1. Who changes `image.tag` on `okta-one-api`: the pipeline, Image Updater, or a git commit?
2. You merge a ci.yaml change that adds `maxReplicas: 8`. List every component that acts on it, in order.
3. Why do okta-one's Applications live in `argocd-dev` on the tooling cluster, not on the dev cluster?
4. A teammate runs `kubectl scale rollout okta-one-api --replicas=1` on dev. What happens within minutes?

<details><summary>Show answers</summary>

1. Image Updater. The pipeline only pushes the image to ECR and then waits.
2. The appset-plugin re-reads ci.yaml (within 120s) → the AppSet updates the Application's Helm values → argocd-dev
   auto-syncs → the HPA object changes. No pipeline run is needed for a config-only change.
3. ArgoCD sub-instances run centrally in tooling and reach each workload cluster remotely, which isolates environments
   and gives one control point. Workload clusters have no ArgoCD controller of their own.
4. The HPA (which owns replicas) scales back to its minimum. ArgoCD ignores `/spec/replicas` drift for that reason. Either
   way, the manual change is undone, and the dev read-only role can't do it anyway.

</details>

---

## Module 3 — AWS and Terraform behind okta-one (Weeks 3–4, ~12h)

**Part A** teaches you to *read and understand* what SRE built. **Part B** is hands-on practice, so you can eventually
contribute.

### Part A — Understanding SRE's Terraform

### 3.1 Terraform in five minutes

**Concept.** **Terraform** turns code (HCL files, `.tf`) into real cloud resources. You describe *what should exist*;
Terraform works out the API calls.
- `terraform init` downloads providers (plugins that talk to AWS) and connects to the **state**.
- `terraform plan` shows the diff between code, state and reality. It changes nothing.
- `terraform apply` makes the changes.
- `terraform destroy` deletes everything in this configuration.

Java/QA analogy: it's declarative like a Maven POM, not imperative like a script. `plan` is a dry run, and the **state
file** is Terraform's cache of "what I created last time", like a test run's baseline snapshot.

| Language piece | Meaning | Java-ish analogy |
|---|---|---|
| `resource "aws_s3_bucket" "x" {}` | A thing Terraform creates and owns | `new Bucket()` |
| `data "aws_vpc" "x" {}` | A read-only lookup of something that already exists | a GET call |
| `variable "env" {}` | An input parameter | a method parameter |
| `locals { name = ... }` | A computed internal value | a local variable |
| `output "id" {}` | A return value | a return statement |
| `module "eks" { source = ... }` | Calls a reusable folder of .tf files | calling a library method |
| `for_each` / `count` | Create N copies from a map/set, or 0/1 as an on/off switch | a loop / an if |

### 3.2 How SRE lays out the code

**Concept.** [infra/README.md](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/README.md) puts it
in one line: *"Environments orchestrate stacks. Stacks assemble modules. Modules contain resource definitions."*

```text
bt-sre-platform-pipeline/infra/
├─ bootstrap/                  run once per account: creates the S3 state bucket + DynamoDB lock table
├─ environments/dev|uat|prod|tooling/   ← "root modules": you run terraform HERE; one state file each
│     main.tf  terraform.tf  providers.tf  variables.tf  locals.tf  data.tf  ssm-exports.tf  outputs.tf
├─ stacks/core/                KMS, CI IAM role, ECR registry policy, subnet tags, platform secrets
├─ stacks/eks/                 wraps modules/eks
└─ modules/eks/                the real resources: cluster, node group, IAM, Karpenter, Pod Identity, access entries
```

**Follow one call chain** (open each file):
1. [environments/dev/main.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/environments/dev/main.tf):

   ```hcl
   module "core" {
     source         = "../../stacks/core"
     project_name   = var.project_name        # "platform-pipeline"
     environment    = local.environment       # "dev"
     vpc_id         = local.vpc_id
     enable_vpc_endpoints = false
   }

   module "eks" {
     source      = "../../stacks/eks"
     kms_key_arn = module.core.kms_key_arn    # output of one module → input of another
     cluster_version = var.eks_cluster_version
   }
   ```

   `module.core.kms_key_arn` passes one module's output into another. That also tells Terraform to build `core`
   **before** `eks`; this is an implicit dependency.
2. [stacks/eks/main.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/stacks/eks/main.tf) calls `module "eks" { source = "../../modules/eks" }`.
3. [modules/eks/main.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/modules/eks/main.tf) finally creates the cluster:

   ```hcl
   resource "aws_eks_cluster" "main" {
     name     = "${var.project_name}-eks-cluster-${var.environment}"   # → platform-pipeline-eks-cluster-dev
     role_arn = aws_iam_role.eks_cluster_role.arn
     version  = var.cluster_version                                    # "1.35"

     lifecycle {
       ignore_changes = [access_config, encryption_config]  # don't fight changes that would force a rebuild
     }
   }
   ```

### 3.3 State and locking

**Concept.** The **state** file maps your code to real resource IDs. It's stored remotely so the whole team and CI share
one copy. A **lock** stops two people from applying at the same time.

[environments/dev/terraform.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/environments/dev/terraform.tf):

```hcl
terraform {
  backend "s3" {
    bucket         = "bt-sre-platform-pipeline-tfstate-nonprod"
    key            = "platform-pipeline-dev/terraform.tfstate"
    region         = "us-east-1"            # state lives in us-east-1; resources are in us-west-2
    encrypt        = true
    dynamodb_table = "bt-sre-platform-pipeline-tfstate-lock-dev"
  }
}
```

- **Who creates the bucket?** [infra/bootstrap/](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/bootstrap/main.tf),
  using *local* state. It's a chicken-and-egg problem: the bucket can't store its own creation.
- **Why state is sensitive:** it holds computed secrets in plaintext, such as generated database passwords. Never download it.

### 3.4 AWS concept map: each concept and the file that creates it

| AWS concept | Plain English | Where it's created |
|---|---|---|
| **VPC / subnets / Transit Gateway** | The private network; TGW connects networks (VPN, tooling ↔ dev) | **Not here.** Vended by another SRE repo; passed in as variables (`environments/dev/variables.tf`) |
| **Security groups** | Firewall rules for EC2 network interfaces | [modules/eks/security-groups.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/modules/eks/security-groups.tf) |
| **EKS cluster** | AWS-managed Kubernetes control plane; private endpoint only, K8s 1.35 | [modules/eks/main.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/modules/eks/main.tf) `aws_eks_cluster.main` |
| **Managed node group** | A small fixed set of Bottlerocket ARM nodes for system pods and Karpenter itself | same file, `aws_eks_node_group.bootstrap` |
| **Karpenter** | Launches EC2 nodes on demand | AWS side (IAM, SQS): [karpenter.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/modules/eks/karpenter.tf); NodePools are YAML: [k8s/base/karpenter/workload/](https://github.com/atko-bt/bt-sre-platform-pipeline/tree/main/k8s/base/karpenter/workload) |
| **IAM roles and policies** | Who can do what in AWS | `modules/eks/iam.tf`, `karpenter.tf`, `eso-namespace-roles.tf` |
| **EKS access entries** | Which IAM roles may use the Kubernetes API, and at what level | [access-entries.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/modules/eks/access-entries.tf): DeveloperReadOnly → `AmazonEKSViewPolicy` |
| **KMS** | Encryption keys | [stacks/core/kms.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/stacks/core/kms.tf) |
| **SSM Parameter Store** | Key/value config store; used here to hand values between repos | [environments/dev/ssm-exports.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/environments/dev/ssm-exports.tf) |

Here's how your future read-only access is granted, as an example of `count` used as an on/off switch:

```hcl
resource "aws_eks_access_entry" "readonly" {
  count         = var.readonly_role_arn != "" ? 1 : 0     # create only if a role ARN was given
  cluster_name  = aws_eks_cluster.main.name
  principal_arn = var.readonly_role_arn                   # …AWSReservedSSO_DeveloperReadOnly_…
}

resource "aws_eks_access_policy_association" "readonly_view" {
  count        = var.readonly_role_arn != "" ? 1 : 0
  cluster_name = aws_eks_cluster.main.name
  principal_arn = var.readonly_role_arn
  policy_arn   = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSViewPolicy"
  access_scope { type = "cluster" }
  depends_on   = [aws_eks_access_entry.readonly]          # explicit ordering
}
```

### 3.5 okta-one's own AWS resources (the service catalog)

Since July 2026, product-specific infrastructure lives in a second SRE repo,
[bt-sre-platform-service-catalog](https://github.com/atko-bt/bt-sre-platform-service-catalog). Each
`service_definitions/<service>/<env>/` folder is its own root module with its own state, for example `service-catalog/okta-one-dev/terraform.tfstate`.

**ECR repositories.** [service_definitions/okta-one/dev/main.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/service_definitions/okta-one/dev/main.tf)
calls the [ecr module](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/modules/ecr/main.tf), which loops over a list:

```hcl
# caller
module "ecr" {
  source = "../../../modules/ecr"
  repositories = [
    "${var.app_name}/api",          # → okta-one/api
    "${var.app_name}/frontend",
    "${var.app_name}/agent",
    "${var.app_name}/migrations",
    # …20 in total
  ]
}

# module
resource "aws_ecr_repository" "this" {
  for_each             = toset(var.repositories)   # one repo per list item
  name                 = each.key
  image_tag_mutability = "IMMUTABLE"               # a tag can never be overwritten
  image_scanning_configuration { scan_on_push = true }
}
```

**Pod Identity: how a Kubernetes pod gets AWS permissions.** This closes the loop with Module 1.4.

```text
Kubernetes side (DevProd chart)          AWS side (SRE Terraform)
ServiceAccount okta-one-agent-sa   ──►   aws_eks_pod_identity_association  ──►  IAM role okta-one-AgentApp-dev
(in namespace okta-one)                  (cluster + namespace + SA → role)        (Bedrock, rds-db:connect, S3, secrets…)
```

From [service_definitions/agents/dev/agents-iam.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/service_definitions/agents/dev/agents-iam.tf)
(the folder is named `agents`, but it holds okta-one's application stack):

```hcl
resource "aws_eks_pod_identity_association" "agent_app" {
  cluster_name    = module.lookups.eks_cluster_name     # read from SSM (3.6)
  namespace       = local.agent_namespace               # "okta-one"
  service_account = var.agent_service_account           # "okta-one-agent-sa"
  role_arn        = aws_iam_role.agent_app.arn          # okta-one-AgentApp-dev
}
```

The role's *trust policy* says "the EKS Pod Identity service may assume me":

```hcl
Principal = { Service = "pods.eks.amazonaws.com" }
Action    = ["sts:AssumeRole", "sts:TagSession"]
```

| Kubernetes ServiceAccount (ns okta-one) | IAM role | Used by |
|---|---|---|
| `okta-one-agent-sa` | `okta-one-AgentApp-<env>` | agent (and migrations) |
| `okta-one-api-sa` | `okta-one-MiddlewareApp-<env>` | api |

**The secrets chain.** This connects to the `SecretStore` you met in 1.4.
1. The ESO controller has its own Pod Identity.
2. Through it, the controller assumes the role `platform-pipeline-eso-okta-one-<env>`, defined in [eso-namespace-roles.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/modules/eks/eso-namespace-roles.tf) in the *pipeline* repo.
3. That role can read only `ai-platform-internal/<env>/okta-one/*`, plus the shared Redis URL.
4. `products.yaml` points at it: `secretStore.roleArn.dev: arn:aws:iam::814562774165:role/platform-pipeline-eso-okta-one-dev`.

**Everything else okta-one needs:**

| Resource | File | Notes |
|---|---|---|
| Secrets Manager entries | [agents-secrets.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/service_definitions/agents/dev/agents-secrets.tf) | e.g. `ai-platform-internal/dev/okta-one/api`. Terraform creates the *empty* secret; values are set separately. |
| Aurora PostgreSQL cluster `okta-one-<env>` | [agents-aurora.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/service_definitions/agents/dev/agents-aurora.tf) | Serverless v2, IAM database auth, `deletion_protection = true`, `prevent_destroy = true` |
| Databases `agent` and `middleware` | [agents-databases.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/service_definitions/agents/dev/agents-databases.tf) | Created through a `null_resource` that runs `psql`, because Terraform can't run SQL itself |
| DNS and TLS certificate | [agents-route53.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/service_definitions/agents/dev/agents-route53.tf), [agents-acm.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/service_definitions/agents/dev/agents-acm.tf) | `one.dev.atko.ai` |
| Shared Valkey (Redis) | [elasticache-redis.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/service_definitions/elasticache/dev/elasticache-redis.tf) | Shared by all products; okta-one uses one DB index |

### 3.6 Handing values between repos: SSM exports

**Problem.** The service catalog needs the cluster name, the node security group ID and the KMS key ARN, all of which
the pipeline repo creates. Hard-coding them breaks when a cluster is rebuilt.

**Solution.** The pipeline repo **writes** them to SSM Parameter Store, and the catalog **reads** them:

```hcl
# WRITER — bt-sre-platform-pipeline/infra/environments/dev/ssm-exports.tf
resource "aws_ssm_parameter" "eks_cluster_name" {
  name  = "/platform/platform-pipeline/dev/eks/cluster_name"
  type  = "SecureString"
  value = module.eks.cluster_name
}

# READER — bt-sre-platform-service-catalog/modules/okta-platform-lookups/ssm.tf
data "aws_ssm_parameter" "eks_cluster_name" {
  name = "${local.ssm_prefix}/eks/cluster_name"     # same path
}
```

Java analogy: the pipeline repo *publishes* a value to a shared registry, and other repos *look it up*. Neither needs
to read the other's state file. Reader file: [ssm.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/modules/okta-platform-lookups/ssm.tf).

### 3.7 Language cheat-sheet with real examples

| Concept | Real example in these repos |
|---|---|
| `variable` with `validation` | [infra/bootstrap/variables.tf](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/bootstrap/variables.tf): `contains(["dev","uat","prod","tooling"], var.environment)` |
| `for_each` over a set | ECR module, `toset(var.repositories)` (3.5) |
| `for_each` over a map | `aws_eks_addon.addons` in `modules/eks/main.tf` (one EKS add-on per map entry) |
| `count` as an on/off switch | `aws_eks_access_entry.readonly` (3.4); `count = var.environment == "dev" ? 1 : 0` for dev-only roles |
| `depends_on` | `aws_eks_access_policy_association.readonly_view` (3.4) |
| `lifecycle { prevent_destroy }` | Aurora cluster (3.5): Terraform refuses to delete it |
| `lifecycle { ignore_changes }` | EKS cluster (3.2): tolerate drift that would force a rebuild |
| `lifecycle { create_before_destroy }` | EKS node group: create the replacement before removing the old one |
| `moved {}` | [udp-rag-iam.tf](https://github.com/atko-bt/bt-sre-platform-service-catalog/blob/main/service_definitions/udp-rag/dev/udp-rag-iam.tf): rename a resource in code without destroying the real one |
| `data` source | `data "aws_ssm_parameter"` (3.6); `data "aws_vpc"` |
| module output → input | `module.core.kms_key_arn` (3.2) |

### 3.8 How SRE ships changes

| Repo | Plan | Apply | Who approves |
|---|---|---|---|
| bt-sre-platform-pipeline | GitHub Actions `dev-plan.yml` on push to any non-main branch; `prod-plan.yml` on PRs to main | `dev-apply.yml` (and uat/prod/tooling) when a PR is **merged to main**: `terraform apply -auto-approve` | `CODEOWNERS`: `@atko-bt/project-btsre-codeowner` |
| bt-sre-platform-service-catalog | `plan.yml` on PRs (only changed stacks) | `apply.yml`: **manual dispatch only** | SRE |

CI authenticates with **OIDC**. The GitHub runner exchanges its identity for short-lived AWS credentials through a chain
of IAM roles, so no stored keys are involved.

### AWS CLI tour (once your dev profile works)

All read-only. They show you, live, what the Terraform above created.

```bash
P="--profile okta-bt-bt-sre-platform-dev --region us-west-2"; C=platform-pipeline-eks-cluster-dev

aws eks describe-cluster --name $C $P \
  --query 'cluster.{version:version,publicEndpoint:resourcesVpcConfig.endpointPublicAccess,auth:accessConfig.authenticationMode}'
aws eks list-nodegroups --cluster-name $C $P
aws eks list-addons --cluster-name $C $P
aws eks list-pod-identity-associations --cluster-name $C --namespace okta-one $P     # ← 3.5 in real life
aws eks list-access-entries --cluster-name $C $P                                    # ← 3.4 in real life
aws ecr describe-repositories $P --query "repositories[?starts_with(repositoryName,'okta-one')].repositoryName"
aws ecr describe-images --repository-name okta-one/api $P --query 'sort_by(imageDetails,&imagePushedAt)[-5:].imageTags'
aws secretsmanager list-secrets $P --filters Key=name,Values=ai-platform-internal/dev/okta-one --query 'SecretList[].Name'
aws rds describe-db-clusters --db-cluster-identifier okta-one-dev $P \
  --query 'DBClusters[0].{engine:EngineVersion,iamAuth:IAMDatabaseAuthenticationEnabled,scaling:ServerlessV2ScalingConfiguration}'
aws ssm get-parameters-by-path --path /platform/platform-pipeline/dev --recursive $P --query 'Parameters[].Name'
aws iam get-role --role-name okta-one-AgentApp-dev --profile okta-bt-bt-sre-platform-dev --query 'Role.AssumeRolePolicyDocument'
```

> ⚠️ Never add `--with-decryption` to SSM calls, never run `secretsmanager get-secret-value`, and never download state files.
> **Uncertainty:** I'm not sure DeveloperReadOnly allows every call above (IAM and SSM reads in particular). An
> `AccessDenied` here is a permissions boundary, not a mistake on your part.

### Module 3 self-check

1. okta-one wants a new ECR repo `okta-one/notifier`. Which repo and file change, and who applies it?
2. What breaks if someone hard-codes the dev cluster's security group ID in the service catalog instead of reading SSM?
3. Explain, in three hops, how the `okta-one-agent` pod is allowed to call Bedrock without any AWS keys.

<details><summary>Show answers</summary>

1. `bt-sre-platform-service-catalog/service_definitions/okta-one/dev/main.tf` (add it to the `repositories` list), plus
   the prod equivalent. It's applied by SRE via the manual `apply.yml` dispatch after PR review.
2. If the cluster is rebuilt and gets a new SG, the catalog's database and Redis security groups would allow the *old*
   SG ID, and okta-one would lose database access.
3. The pod runs as ServiceAccount `okta-one-agent-sa` → a Pod Identity association maps it to IAM role
   `okta-one-AgentApp-dev` → that role's policy allows Bedrock invoke. The EKS Pod Identity agent hands the pod
   short-lived credentials for the role.

</details>

### Part B — Hands-on Terraform practice

> ⚠️ **Before Step 2, confirm with your manager** that `okta-bt-ia-devprod-cicd` (020125249763) is OK to use for
> learning. You have PowerUser there, and it's your team's CI/CD account, so a typo could affect shared things. The lab
> only creates uniquely named, low-cost resources and destroys them at the end.

#### Step 1: zero risk (no AWS calls at all)

Use your team's own Terraform in `tdi-test-automation-portal/terraform/`. These commands only read files. They don't
touch the S3 state or AWS:

```bash
cd ~/OKTA-WORKSPACE/tdi-test-automation-portal/terraform
terraform fmt -check          # style check
terraform init -backend=false # downloads providers, skips the remote state
terraform validate            # syntax + type check  (verified: "Success! The configuration is valid.")
```

Then **read** it for patterns. It's a single flat folder, much easier to follow than SRE's layers:
- `main.tf`: an S3 backend with `use_lockfile = true`, Terraform 1.10's S3-native lock, so no DynamoDB table is needed (compare with 3.3).
- `state-bucket/`: the "chicken and egg" bootstrap, the same idea as SRE's `infra/bootstrap/`.
- `count` feature flags in `alb.tf` / `ecs.tf`, and a `lifecycle { precondition }` on `aws_ecs_service.portal`. A precondition is like an assertion checked during *plan*.
- The workflow `.github/workflows/deploy.yml` shows how it's applied: manual dispatch, then `plan -out=tfplan`, then `apply tfplan`.

#### Step 2: your own throwaway lab (local state)

Create a new folder that is **not** inside any git repo, for example `~/devops-learning/tf-lab/`, and add these four
files. The code was validated with `terraform validate` while writing this guide.

**`main.tf`**

```hcl
terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
  # No backend block = state is saved locally in ./terraform.tfstate
}

provider "aws" {
  region  = "us-west-2"
  profile = var.aws_profile

  default_tags {
    tags = {
      owner   = var.owner
      purpose = "devops-learning-lab"
    }
  }
}
```

**`variables.tf`**

```hcl
variable "aws_profile" {
  description = "AWS CLI profile to run the lab with"
  type        = string
  default     = "okta-bt-ia-devprod-cicd"
}

variable "owner" {
  description = "Your name, used in resource names and tags (lowercase, dashes only)"
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9-]+$", var.owner))
    error_message = "owner must be lowercase letters, numbers or dashes (e.g. nikhil-singh)."
  }
}

variable "environments" {
  description = "One SSM parameter is created per environment in this list"
  type        = list(string)
  default     = ["dev", "uat"]
}
```

**`lab.tf`**

```hcl
# Data source = read-only lookup (like a GET call). Gives us the account ID.
data "aws_caller_identity" "current" {}

locals {
  name_prefix = "devops-lab-${var.owner}"
}

# Resource #1: an S3 bucket (an empty bucket costs nothing).
resource "aws_s3_bucket" "lab" {
  bucket        = "${local.name_prefix}-${data.aws_caller_identity.current.account_id}"
  force_destroy = true # lets `terraform destroy` delete it even if you put files in it
}

resource "aws_s3_bucket_public_access_block" "lab" {
  bucket                  = aws_s3_bucket.lab.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Resource #2: one SSM parameter PER environment, using for_each
# (same pattern as SRE's ssm-exports.tf and the ECR module).
resource "aws_ssm_parameter" "log_level" {
  for_each = toset(var.environments)

  name  = "/${local.name_prefix}/${each.key}/log-level"
  type  = "String"
  value = each.key == "dev" ? "DEBUG" : "INFO"
}

# Not a resource: this only RENDERS a JSON policy locally, nothing is created in AWS.
# It is the exact trust-policy shape SRE uses for okta-one's Pod Identity roles (3.5).
data "aws_iam_policy_document" "pod_identity_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole", "sts:TagSession"]

    principals {
      type        = "Service"
      identifiers = ["pods.eks.amazonaws.com"]
    }
  }
}
```

**`outputs.tf`**

```hcl
output "bucket_name" {
  value = aws_s3_bucket.lab.bucket
}

output "ssm_parameter_names" {
  value = [for p in aws_ssm_parameter.log_level : p.name]
}

output "pod_identity_trust_policy" {
  value = data.aws_iam_policy_document.pod_identity_trust.json
}
```

**The exercise loop.** Do it in order, and read every plan before you type `yes`:

```bash
cd ~/devops-learning/tf-lab
aws sso login --profile okta-bt-ia-devprod-cicd

terraform init
terraform validate
terraform console -var owner=nikhil-singh      # try: local.name_prefix   toset(var.environments)   (Ctrl-D to exit)

terraform plan  -var owner=nikhil-singh        # 1. read: how many "to add"? (expect 4)
terraform apply -var owner=nikhil-singh        # 2. type yes; read the outputs
terraform state list                           # 3. what Terraform now tracks
terraform plan  -var owner=nikhil-singh        # 4. expect "No changes" — code == reality

# 5. Edit variables.tf: environments default = ["dev", "uat", "prod"]
terraform plan  -var owner=nikhil-singh        #    expect: 1 to add (only prod) — that's for_each
# 6. Edit lab.tf: change the uat value logic, or remove "uat" from the list
terraform plan  -var owner=nikhil-singh        #    read the ~ (update) vs - (destroy) symbols
terraform apply -var owner=nikhil-singh

terraform plan  -var owner=BAD_NAME            # 7. watch the validation block reject it
terraform graph | head -20                     # 8. the dependency graph Terraform built

terraform destroy -var owner=nikhil-singh      # 9. ALWAYS finish here — removes everything
```

**What each step teaches:**
- Step 4: idempotency. Re-running changes nothing.
- Step 5: `for_each` only touches what changed.
- Step 6: the plan symbols `+` create, `~` update in place, `-` destroy, `-/+` replace.
- Step 7: input validation.
- Step 9: clean-up. Check with `aws s3 ls --profile okta-bt-ia-devprod-cicd | grep devops-lab` that nothing is left.

**Stretch goals:** add a `moved {}` block after renaming `aws_s3_bucket.lab` to `aws_s3_bucket.learning`, and confirm the
plan shows a *move*, not destroy + create. Then add `lifecycle { prevent_destroy = true }` and watch `destroy` refuse.
Remove it again afterwards.

#### Step 3: the path to contributing to SRE's repos

1. Branch off `main` in `bt-sre-platform-service-catalog` (or the pipeline repo).
2. Make a small change. A good first one is adding a repo name to an ECR `repositories` list.
3. Locally, run `terraform fmt` and `terraform init -backend=false && terraform validate` in the changed `service_definitions/<svc>/<env>/` folder.
4. Open a PR. CI posts the **plan** as a comment. Read it like a test report: exactly what will be created, changed or destroyed.
5. Tag `@atko-bt/project-btsre-codeowner`. SRE reviews and applies.

> ℹ️ Discuss with SRE before your first PR. They own these repos, and they may prefer a ticket for some changes.

---

## Module 4 — Capstone: trace and triage (Week 4, ~5h)

### Capstone 1: onboard an imaginary service, on paper

okta-one wants a new background service called `notifier` (Python, port 8000, needs one secret and to read the `agent` database).
List **every file in every repo** that would change, and in which order. Then check your answer.

<details><summary>Show answer</summary>

1. **SRE, service catalog:** add `okta-one/notifier` (and `-cache`) to `service_definitions/okta-one/{dev,prod}/main.tf` ECR lists.
2. **SRE, service catalog:** add a secret `ai-platform-internal/<env>/okta-one/notifier` in `agents-secrets.tf`. If it needs its own IAM role, add a role plus a Pod Identity association for `okta-one-notifier-sa` in `agents-iam.tf`.
3. **okta-one repo:** add a `notifier` entry under `services:` in `cicd/ci.yaml` (type, helmChart, port, env, `envOverrides`, compute, `connections: [db]`).
4. **Platform repo:** usually **nothing**. The appset-plugin picks it up within about 2 minutes and generates `okta-one-notifier`. Check whether the NetworkPolicies already allow what it needs.
5. **First push to main:** the pipeline builds `okta-one/notifier:<sha>`, Image Updater sets the tag, and ArgoCD syncs it.

</details>

### Capstone 2: symptom → layer → runbook

For each symptom, name the layer (Kubernetes, ArgoCD/Argo, or AWS) and the runbook to open. Then walk through its
read-only diagnosis commands.

| Symptom | Layer | Runbook |
|---|---|---|
| okta-one pods stuck `Pending` for 10 minutes | | |
| `okta-one-api` Application is `OutOfSync` with a `ComparisonError` about `image.tag` | | |
| A PR was opened on okta-one but no pipeline started | | |
| The ExternalSecret shows `SecretSyncedError` | | |
| `argocd-dev` shows the dev cluster as `Unknown` / connection failed | | |

<details><summary>Show answers</summary>

| Symptom | Layer | Runbook |
|---|---|---|
| Pods stuck `Pending` | K8s scheduling + Karpenter (AWS) | [karpenter-pods-pending-not-provisioning.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/karpenter-pods-pending-not-provisioning.md) |
| OutOfSync, `image.tag` error | ArgoCD + Image Updater | [image-updater-images-not-deploying.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/image-updater-images-not-deploying.md) |
| PR opened, no pipeline | Argo Events | [push-pr-triggers-no-pipeline.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p1/push-pr-triggers-no-pipeline.md) |
| `SecretSyncedError` | K8s ESO + AWS IAM | [externalsecret-not-syncing.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/externalsecret-not-syncing.md) |
| Dev cluster connection failed | ArgoCD + AWS (Pod Identity, access entry, TGW) | [argocd-subinstance-cannot-reach-workload-cluster.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/runbooks/p0/argocd-subinstance-cannot-reach-workload-cluster.md) |

</details>

### Shadowing and first contributions

- [ ] Pair with the DevProd owner for one real okta-one deploy. Follow it in the Workflows UI, the ArgoCD UI and kubectl at the same time.
- [ ] Shadow one incident or runbook use.
- [ ] Optional first PR: fix one item from [Docs that are out of date](#docs-that-are-out-of-date-read-before-you-start), for example the canary description in the README. Agree it with the repo owner first.
- [ ] Optional: connect your SDET work to the pipeline. Read the `postsync-regression-test` template in `agents-pipeline-deploy.yaml`, which runs your team's `tdi-regression-tests-ai-agents` image after every dev deploy.

---

## Appendix A — Glossary

| Term | Plain English |
|---|---|
| **AppProject** | ArgoCD guardrail: which repos and destinations a group of Applications may use |
| **Application (ArgoCD)** | "Keep this source applied to this cluster/namespace" |
| **ApplicationSet** | A template plus a generator that stamps out many Applications |
| **appset-plugin** | Our Python service that turns `products.yaml` + `ci.yaml` into ApplicationSet rows |
| **Argo Events** | Turns webhooks into Workflow runs (EventSource → EventBus → Sensor) |
| **Argo Rollouts** | Deployment replacement with canary/blue-green and traffic shifting |
| **Argo Workflows** | Kubernetes-native CI engine; each step is a container |
| **Aurora** | AWS-managed PostgreSQL/MySQL; okta-one uses Aurora PostgreSQL Serverless v2 |
| **AuthorizationPolicy** | Istio rule for which callers may reach which pods |
| **Bottlerocket** | AWS's minimal, container-only OS for EKS nodes |
| **ClusterIP** | A Service type reachable only inside the cluster |
| **CronJob** | Creates Jobs on a schedule |
| **DAG** | Directed acyclic graph: steps with dependencies, run in parallel where possible |
| **EKS** | AWS-managed Kubernetes |
| **EKS access entry** | Maps an IAM role to Kubernetes API permissions |
| **ECR** | AWS's container image registry (also stores our Helm charts as OCI artifacts) |
| **ESO / ExternalSecret** | External Secrets Operator; copies AWS Secrets Manager values into Kubernetes Secrets |
| **GitOps** | Git is the desired state; a controller makes the cluster match it |
| **Helm / chart / values** | YAML templating engine / a template package / its parameters |
| **HPA** | HorizontalPodAutoscaler: adds or removes pods on CPU/memory |
| **Image Updater** | Watches ECR and updates the image tag on ArgoCD Applications |
| **Istio / sidecar** | Service mesh / the `istio-proxy` container added to every pod |
| **Job** | Runs pods to completion once |
| **Kaniko** | Builds container images inside a container, without Docker |
| **Karpenter / NodePool** | Launches EC2 nodes on demand / a class of nodes it can launch |
| **KMS** | AWS encryption key service |
| **Kustomize / base / overlay** | Patch-based YAML customisation / shared YAML / per-env patches |
| **Kyverno** | Admission controller that enforces policies on every object |
| **LimitRange** | Per-container default and maximum resources in a namespace |
| **mTLS** | Mutual TLS: both sides prove identity with certificates |
| **Namespace** | A folder inside a cluster |
| **NetworkPolicy** | A pod-level firewall |
| **OIDC (in CI)** | Exchanging a CI job's identity for short-lived cloud credentials, with no stored keys |
| **PDB** | PodDisruptionBudget: limits voluntary pod disruptions |
| **Pod** | The smallest runnable unit: one or more containers sharing a network |
| **Pod Identity** | EKS feature: ServiceAccount → IAM role → short-lived AWS credentials |
| **PreSync / PostSync hook** | A Job ArgoCD runs before/after applying an Application |
| **PriorityClass** | Who gets evicted first when the cluster is full |
| **Probe (startup/liveness/readiness)** | Kubelet health checks: booted? / stuck? / ready for traffic? |
| **ReplicaSet** | Keeps N identical pods running |
| **ResourceQuota** | Total resource budget for a namespace |
| **Root module (Terraform)** | The folder you run `terraform` in; owns one state file |
| **SecretStore** | ESO config: how to authenticate to AWS Secrets Manager |
| **Sensor** | Argo Events filter + trigger |
| **Service** | Stable name and IP in front of a changing set of pods |
| **ServiceAccount** | A pod's identity inside Kubernetes |
| **SSM Parameter Store** | AWS key/value store, used here to share values between Terraform repos |
| **State (Terraform)** | Terraform's record of what it created; stored in S3 and locked during runs |
| **Sync wave** | ArgoCD ordering number; lower numbers apply first |
| **Taint / toleration** | "Keep out" on a node / "I'm allowed in" on a pod |
| **targetRevision** | The git branch/tag (or chart version) an ArgoCD Application follows |
| **VirtualService** | Istio routing rules (hosts, paths, traffic weights) |

---

## Appendix B — Read-only command cheat-sheet

### Kubernetes (dev cluster)

```bash
export DEV_CTX=arn:aws:eks:us-west-2:814562774165:cluster/platform-pipeline-eks-cluster-dev
kubectl --context $DEV_CTX -n okta-one get all
kubectl --context $DEV_CTX -n okta-one get rollout,rs,pod,svc,hpa,pdb,sa,externalsecret
kubectl --context $DEV_CTX -n okta-one describe pod <pod>
kubectl --context $DEV_CTX -n okta-one logs <pod> -c <container> --tail=100
kubectl --context $DEV_CTX -n okta-one get events --sort-by=.lastTimestamp | tail -20
kubectl --context $DEV_CTX -n okta-one top pods                       # if metrics-server allows
kubectl --context $DEV_CTX -n okta-one argo rollouts get rollout okta-one-api
kubectl --context $DEV_CTX explain rollout.spec.strategy.canary       # built-in docs for any field
```

### ArgoCD and Argo (tooling cluster)

```bash
export TOOLING_CTX=arn:aws:eks:us-west-2:414348678967:cluster/platform-pipeline-eks-cluster-tooling
kubectl --context $TOOLING_CTX -n argocd-dev get applicationsets,applications
kubectl --context $TOOLING_CTX -n argocd-dev get application okta-one-api -o yaml | less
kubectl --context $TOOLING_CTX -n argo-events get eventsource,sensor,eventbus
kubectl --context $TOOLING_CTX -n argo-workflows get wf -l product=okta-one --sort-by=.metadata.creationTimestamp
kubectl --context $TOOLING_CTX -n appset-plugin logs deploy/appset-plugin --tail=50
```

### AWS

```bash
aws sts get-caller-identity --profile okta-bt-bt-sre-platform-dev
aws eks list-pod-identity-associations --cluster-name platform-pipeline-eks-cluster-dev --namespace okta-one --profile okta-bt-bt-sre-platform-dev --region us-west-2
aws ecr describe-images --repository-name okta-one/api --profile okta-bt-bt-sre-platform-dev --region us-west-2 --query 'sort_by(imageDetails,&imagePushedAt)[-5:].imageTags'
```

### Terraform (safe anywhere)

```bash
terraform fmt -check
terraform init -backend=false && terraform validate
```

### ⛔ Don't run (repeated on purpose)

`kubectl apply|edit|patch|delete|annotate|scale|rollout restart` · `argo rollouts promote|abort|undo` · ArgoCD
Sync/Delete/Rollback buttons · `argo submit|resubmit|retry|stop` · `terraform plan|apply|destroy` in SRE repos ·
`get-secret-value` · `kubectl get secret -o yaml` · SSM `--with-decryption`

---

## Appendix C — Link index

**Platform repo (`feature/okta-one-bootstrap`)**
- [README.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/README.md) · [CLAUDE.md](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/CLAUDE.md) · [products.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/products.yaml)
- Charts: [ai-agent](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/k8s/charts/ai-agent) · [next-app](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/k8s/charts/next-app) · [product-namespace](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/k8s/charts/product-namespace) · [migration-job](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/k8s/charts/migration-job)
- ArgoCD: [root-app.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/argocd/root-app.yaml) · [manages-dev/](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/k8s/overlays/tooling/manages-dev) · [argocd-instances/dev/values.yaml](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/k8s/overlays/tooling/argocd-instances/dev/values.yaml) · [appset-plugin/main.py](https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/appset-plugin/main.py)
- Pipelines: [workflow templates](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/k8s/charts/agents-platform-workflow-templates/templates) · [sensors](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/k8s/charts/agents-platform-sensor/templates)
- [All runbooks](https://github.com/atko-bt/bt-devprod-ai-platform-internal/tree/feature/okta-one-bootstrap/docs/runbooks)

**okta-one (`main`)**
- [cicd/ci.yaml](https://github.com/atko-bt/okta-one/blob/main/cicd/ci.yaml) · [cicd/README.md](https://github.com/atko-bt/okta-one/blob/main/cicd/README.md)

**SRE pipeline (`main`)**
- [infra/README.md](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/infra/README.md) · [environments/dev/](https://github.com/atko-bt/bt-sre-platform-pipeline/tree/main/infra/environments/dev) · [modules/eks/](https://github.com/atko-bt/bt-sre-platform-pipeline/tree/main/infra/modules/eks) · [docs/runbook.md](https://github.com/atko-bt/bt-sre-platform-pipeline/blob/main/docs/runbook.md) · [.github/workflows/](https://github.com/atko-bt/bt-sre-platform-pipeline/tree/main/.github/workflows)

**SRE service catalog (`main`)**
- [service_definitions/okta-one/](https://github.com/atko-bt/bt-sre-platform-service-catalog/tree/main/service_definitions/okta-one) · [service_definitions/agents/dev/](https://github.com/atko-bt/bt-sre-platform-service-catalog/tree/main/service_definitions/agents/dev) · [modules/](https://github.com/atko-bt/bt-sre-platform-service-catalog/tree/main/modules)

**Upstream docs (for going deeper)**
- [Kubernetes concepts](https://kubernetes.io/docs/concepts/) · [Helm docs](https://helm.sh/docs/) · [Argo CD](https://argo-cd.readthedocs.io/) · [Argo Workflows](https://argo-workflows.readthedocs.io/) · [Argo Rollouts](https://argo-rollouts.readthedocs.io/) · [Terraform tutorials](https://developer.hashicorp.com/terraform/tutorials) · [EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
