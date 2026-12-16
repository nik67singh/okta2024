# AI platform AppConfig feature flags — implementation plan

**Date:** 2026-07-02  
**Owner (DevProd):** @andrew.hummel  
**Owner (SRE):** TBD  
**Audience:** okta-one AI dev team, UDP RAG team, DevProd, SRE  
**Priority:** TBD  
**Related:** BTI-1545, BTDSO-164048, BTDSO-164128 (UDP RAG)  
**Jira tickets:** [okta-one-appconfig-jira-index.md](./okta-one-appconfig-jira-index.md) (SRE + DevProd story breakdown)  
**Reference:** [AWS AppConfig User Guide](https://docs.aws.amazon.com/appconfig/latest/userguide/what-is-appconfig.html)

> **Filename note:** `okta-one-appconfig-*.md` paths are legacy naming from the first consumer; scope below covers **all platform products** that need runtime flags, starting with **okta-one** and **udp-rag**.

---

## Summary

AI product teams on the internal platform need **runtime feature flags** without redeploying images. This plan adopts **AWS AppConfig** as the DevProd/SRE-managed substrate.

**Initial products in scope:**

| Product | Namespace | Chart pattern | Runtime pods (examples) |
|---------|-----------|---------------|-------------------------|
| **okta-one** | `okta-one` | Generic `ai-agent` + `next-app` (AppSet-generated) | `api`, `agent`, `frontend` |
| **okta-one-studio** | `okta-one-studio` | Generic `ai-agent` + `next-app` (AppSet-generated; `path: Studio` in okta-one repo) | `api`, `web` — own AppConfig app `okta-one-studio` |
| **udp-rag** | `udp-rag` | BYO `rag-platform` in `rag-infra` + `oktaone-mcp-server` MCP chart (manual ArgoCD Apps per [BTDSO-164128](./BTDSO-164128-udp-rag-onboarding.md)) | Pipeline Deployments (embedding, connector, kg-builder, webhook, workers) + **six MCP Deployments** from `oktaone-mcp-server` |

Architecture is **products.yaml-driven** — one AppConfig Application per product slug (`okta-one`, `udp-rag`, …), not a single shared app for the whole platform.

AppConfig provides hosted feature flags and free-form configuration with optional gradual deployment, validators, and CloudWatch-triggered auto-rollback. Workloads retrieve flags at runtime without redeploying code.

**Positioning:** AppConfig is the platform's **feature-level enable/disable** mechanism after deployment — turn a misbehaving feature off without an image redeploy. It supports **controlled disablement**, not an instant hard kill switch: the AppConfig Agent sidecar and SDK both **poll and cache** configuration, so flag changes propagate over seconds (pod count, poll interval, cache TTL), not sub-second. For true immediate shutdown, product teams need a **separate hard-stop pattern** (see [Architecture decision §7](#7-appconfig-vs-emergency-hard-stop)).

**Current state:** No AppConfig (or other feature-flag platform) is wired in this repo today. The only prior platform mention is a pre-deploy question about LaunchDarkly-style `NEXT_PUBLIC_*` build-time keys — runtime feature flags are a separate concern.

---

## Scope: runtime surfaces (by product)

### okta-one

Three EKS-deployed services from `okta-one/cicd/ci.yaml` (generic platform charts):

| Surface | Helm chart | K8s Service / SA |
|---------|------------|------------------|
| `api` | `ai-agent` | `okta-one-api` / `okta-one-api-sa` |
| `backend/agent` | `ai-agent` | `okta-one-agent` / `okta-one-agent-sa` |
| `frontend` | `next-app` | `okta-one-frontend` / `okta-one-frontend-sa` |

LangSmith is observability/tracing for the agent — not a separate flag runtime.

### udp-rag

Multiple EKS Deployments from the BYO **`rag-platform`** chart in `atko-bt/rag-infra` plus **all MCP server Deployments** from [`atko-bt/oktaone-mcp-server`](https://github.com/atko-bt/oktaone-mcp-server) (`charts/mcp-service/`) — see [BTDSO-164128](./BTDSO-164128-udp-rag-onboarding.md). Namespace `udp-rag` per `products.yaml`.

**`oktaone-mcp-server`** is the single repo for every MCP service image and Helm chart. It replaces the deprecated `rag-retrieval` repo. Six services ship as separate `mcp-service` releases:

| MCP service | Chart release (typical) | ServiceAccount | Consumes flags? (TBD with UDP team) |
|-------------|-------------------------|----------------|-------------------------------------|
| `retrieval` | `retrieval` | `rag-retrieval` | Likely yes (UDP RAG retrieval path) |
| `kendra` | `kendra` | `kendra` | TBD |
| `kendra-v2` | `kendra-v2` | `kendra-v2` | TBD |
| `servicenow` | `servicenow` | `servicenow` | TBD |
| `websearch` | `websearch` | `websearch` | TBD |
| `workday` | `workday` | `workday` | TBD |

Pipeline workloads (non-MCP) from the other four image repos:

| Workload | Role (typical) |
|----------|----------------|
| `rag-embedding` (`rag-embedding` repo) | Embedding / Bedrock path — SA `rag-embedding` |
| `rag-connector` workloads (`rag-connectors`, `rag-connector-processor` repos) | Webhook, permission worker, markdown processor, connector CronJobs — SA `rag-connector` |
| `kg-builder` CronJob (`rag-kg-builder` repo) | KG batch job — SA **`rag-embedding`** (shares embedding Pod Identity role) |

UDP RAG uses **different Pod Identity role naming** than okta-one. SRE extends AppConfig read on pipeline roles (`<env>-rag-eks-{embedding,connector,retrieval,migrations}-podid` per onboarding doc §12.6) **and** provisions Pod Identity for the five additional MCP ServiceAccounts in `oktaone-mcp-server` (see [workload IAM ask](../sre-asks/okta-one-appconfig-workload-iam.md)).

### Shared AppConfig pattern

Each product gets its own AppConfig **Application** (name = product slug), **Environments** `dev` / `uat` / `prod`, and feature-flag profile (e.g. `<slug>-flags`). Pods read via AppConfig Agent sidecar (recommended) or SDK.

---

## Architecture Decisions (Align Before Work Starts)

These decisions drive both SRE and DevProd work. Resolve in a short design review before opening tickets.

### 1. AppConfig resource layout

**Recommended:** One AppConfig **Application** per **product slug** (`okta-one`, `udp-rag`, …), with Environments `dev` / `uat` / `prod`, and at least one **Feature flags** Configuration Profile per product (e.g. `okta-one-flags`, `udp-rag-flags`).

Alternative: a shared platform Application with per-product Configuration Profiles. The products-driven model favors **per-product Applications** in the correct AWS account.

### 2. AWS account mapping

AppConfig resources are per-account. Match the existing platform account layout:

| Environment | AWS account | AWS profile |
|-------------|-------------|-------------|
| dev, uat | `814562774165` (nonprod) | `okta-bt-bt-sre-platform-dev` |
| prod | `334360387253` | `okta-bt-bt-sre-platform-prod` |

- AppConfig for **dev + uat** lives in the nonprod account (separate Environments within one Application, or separate Applications — SRE choice).
- AppConfig for **prod** lives in the prod account.

### 3. Configuration retrieval pattern

AWS supports two primary patterns:

| Pattern | Pros | Cons |
|---------|------|------|
| **[AppConfig Agent sidecar](https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-integration-containers-agent.html)** (recommended) | Local cache on `localhost:2772`; reduces metered `GetLatestConfiguration` API cost | Extra container per pod; chart changes required |
| **Direct SDK** (`StartConfigurationSession` + `GetLatestConfiguration`) | Simpler pod spec | Higher API cost if polled frequently; each pod calls AWS directly |

**Recommendation:** AppConfig Agent sidecar in `ai-agent` and `next-app` Helm charts, enabled per service via `cicd/ci.yaml`.

### 4. Who owns flag *deployments*

AppConfig separates **flag definition** (hosted configuration version) from **configuration deployment** (promotion to an Environment, with optional gradual rollout + CloudWatch rollback).

Decide who holds IAM permissions to create hosted config versions and start deployments:

| Model | Typical owner | Tradeoff |
|-------|---------------|----------|
| **Self-service** | okta-one AI dev team | Fast iteration; needs scoped IAM + runbook |
| **Platform-gated** | DevProd | Slower; tighter change control |
| **GitOps CI** | Pipeline on merge to config repo | Reviewable; DevProd authors workflow, SRE provisions CI IAM role |

Flag toggles should **not** require image rebuilds or code deploys.

### 5. Frontend exposure model

Runtime toggles **cannot** live in `NEXT_PUBLIC_*` variables (those are build-time only).

Options for Next.js:

- Evaluate flags server-side in Route Handlers / Server Components via the local AppConfig Agent endpoint.
- Expose a small BFF endpoint (e.g. `/api/flags`) that returns only client-safe flag values.

AppConfig credentials and raw config must **never** reach the browser.

### 6. AppConfig vs Secrets Manager

The platform already uses AWS Secrets Manager for secrets (synced via ExternalSecrets Operator). AppConfig is for **non-secret, frequently changing** toggles and tuning values (feature flags, allow/block lists, logging levels, rate limits).

Do not store secrets in AppConfig hosted configuration.

### 7. AppConfig vs emergency hard stop

**AppConfig is for:** feature-level enable/disable **after** a deployment is live. Example: a new tool or code path is enabled, starts causing errors or bad outcomes, and operators flip a flag off — **no image rebuild or Rollout required**. Propagation is **controlled disablement** (config deploy + agent/SDK refresh), suitable for degrading or turning off a feature gracefully.

**AppConfig is not for:** sub-second, guaranteed **immediate** traffic or process shutdown. Retrieval is **poll- and cache-based** (AppConfig Agent on `localhost:2772` caches hosted configuration; apps typically read on a interval or per-request with cache latency). Even after `StartDeployment` completes, pods do not all flip atomically at once.

**Separate hard-stop patterns** (product/SRE-owned; **out of scope** for this AppConfig epic — document in runbooks as pointers, implement per failure mode):

| Failure mode | Hard-stop options (examples) |
|--------------|------------------------------|
| Bad release / regression | Argo Rollout **abort** or **rollback**; revert image tag |
| Overload / runaway cost | **Scale Deployment to 0**; HPA max; rate limits |
| Edge / public API abuse | **API Gateway** throttle or route block; **WAF** rule |
| Ingress / routing | Remove or repoint **Istio VirtualService** / ALB rule; disable Ingress path |
| Entire service unhealthy | Pause Rollout; circuit breaker at caller (okta-one agent stops invoking MCP) |

Product teams should design flags assuming **seconds-scale** disablement. Runbooks must distinguish **"disable feature flag"** (AppConfig) from **"emergency stop service"** (infra/rollback patterns above). Platform does not mandate one hard-stop stack — document the menu per product.

---

## Platform conventions (ongoing model)

Tickets **DevProd-2a / 2b / 2c** build a **shared AppConfig sidecar primitive** (`appconfig-agent` Helm library chart) up front and wire each chart path to consume it. Because the sidecar lives in one reusable chart from day one, **adding a new RAG worker or MCP service never requires a new platform epic** — it imports the same primitive. Follow these conventions.

### Principle: three layers, one registry

```text
products.yaml (per product — rare)
    appconfig: { application, profiles }
            │
            ├── AppSet products (okta-one, …)
            │       appset-plugin threads names + env
            │       └── service opts in via product cicd/ci.yaml
            │
            └── udp-rag (manual ArgoCD Apps)
                    platform repo merges same appconfig fragment from products.yaml
                    ├── rag-platform (pipeline workloads)
                    └── oktaone-mcp-server mcp-service (all MCPs)
```

| Layer | Owner | Changes when… |
|-------|-------|---------------|
| **AWS AppConfig Application** | SRE | New **product** slug in `products.yaml` with `appconfig:` block |
| **Helm sidecar + values threading** | DevProd | **Bootstrap only** (2a/2b/2c); then shared chart primitive |
| **Per-service opt-in** | Product / UDP team | New service needs runtime flags |
| **Flag JSON + deploy** | Product team (operator IAM) | New flag keys — no infra change |
| **Application code** | Product team | Always — read `localhost:2772` or shared SDK |

### Bootstrap vs ongoing (what repeats)

| Event | Bootstrap (Phase 1 tickets) | Ongoing (after conventions) |
|-------|----------------------------|----------------------------|
| New **okta-one** service on `ai-agent` / `next-app` | Sidecar in generic charts (2a) | `appconfig.enabled: true` in `okta-one/cicd/ci.yaml` |
| New **MCP** in `oktaone-mcp-server` | Sidecar in `mcp-service` template (2c) | `charts/values/<svc>/<env>.yaml` + build workflow; add SA to SRE association list if new |
| New **rag-platform** Deployment | Consume shared `appconfig-agent` library in each template (2b) | New Deployment **must** `include` platform sidecar helper — no new DevProd ticket |
| New **product** | `products.yaml` + SRE Application | Same — **once per product**, not per service |
| New **flag key** | — | Operator deploy only |

### DevProd conventions

1. **Shared Helm primitive (built up front — DPE-447)**  
   Author `k8s/charts/appconfig-agent/` as a Helm **library chart** (named-template partial), published to the platform chart registry. All consumers import it from day one:
   - `ai-agent`, `next-app` (AppSet path)
   - `rag-infra/k8s/charts/rag-platform` (every Deployment/CronJob template that may need flags)
   - `oktaone-mcp-server/charts/mcp-service` (already one Deployment template — new MCPs inherit)

2. **`products.yaml` is the name source**  
   Application and profile **names** never hardcode in chart templates. AppSet plugin and udp-rag ArgoCD Applications both read the product's `appconfig:` block.

3. **Services opt in; default off**  
   `appconfig.enabled: false` unless explicitly set in `cicd/ci.yaml` (okta-one) or per-service Helm values (udp-rag / MCP). Not every CronJob needs a sidecar.

4. **udp-rag ArgoCD parity**  
   Manual Applications in `k8s/overlays/tooling/manages-{dev,uat,prod}/` merge the same `appconfig` values fragment as appset-plugin would emit — no per-service copy-paste of application/profile names.

5. **Chart review rule (BYO charts)**  
   New `rag-platform` workload templates without the sidecar helper are rejected in review. Prevents regression to per-Deployment bootstrap work.

### SRE conventions

1. **AppConfig read attaches to Pod Identity role tier, not per flag**  
   Within a product namespace, attach `StartConfigurationSession` + `GetLatestConfiguration` (scoped to that product's AppConfig ARNs) to each **workload Pod Identity role** that backs flag-reading pods. Data-plane permissions (S3, OpenSearch, SM) stay as they are today.

2. **Tiered roles for udp-rag (recommended)**  
   | Tier | ServiceAccounts (examples) | AppConfig policy |
   |------|---------------------------|------------------|
   | Pipeline | `rag-embedding`, `rag-connector`, `rag-migrations` | Attach once per pipeline role |
   | MCP | `rag-retrieval`, `kendra`, `kendra-v2`, `servicenow`, `websearch`, `workday` | Prefer **one shared MCP Pod Identity role** with multiple `aws_eks_pod_identity_association` entries, or attach AppConfig read to each MCP role — SRE's call; avoid a new IAM design per MCP |

3. **`for_each` ServiceAccount associations**  
   New MCP ServiceAccount = add one entry to SRE's association list / Terraform `for_each` — not a new role + policy review unless data-plane scope differs.

4. **New product only**  
   New `products.yaml` entry with `appconfig:` → provision Application + Environments + bootstrap deployment + operator IAM. Existing products do not get duplicate Applications per service.

### Product-team conventions

- **Shared flag client** (recommended): one small library per language (Python for api/agent/RAG/MCP; TS for frontend) wrapping `http://127.0.0.1:2772/...` with safe defaults when the agent is not ready.
- **Fail-open vs fail-closed** per flag is application logic (open question #5) — platform only delivers config. When AppConfig is unreachable, apps should default safely; that default is **not** a substitute for a hard stop (see [§7](#7-appconfig-vs-emergency-hard-stop)).
- **Do not rely on flags alone for incident response** — document parallel hard-stop paths in product runbooks.
- **No secrets in AppConfig** — SM + ExternalSecrets unchanged.

### Explicit non-goals (do not adopt)

| Approach | Why not |
|----------|---------|
| Mutating admission webhook injecting sidecar on every pod | Hard to opt out; surprises for CronJobs and init-only Jobs |
| One shared ServiceAccount for all workloads in a namespace | Breaks least-privilege for S3 / OpenSearch / SM |
| AppConfig Application per service | Wrong granularity — **product slug** is the boundary |
| Direct SDK polling on every replica without agent | Metered API cost scales with pod count |

### Runbook: adding a new service (steady state)

**okta-one (generic charts):**

1. Add service to `okta-one/cicd/ci.yaml` with `appconfig.enabled: true` if flags needed.
2. Integrate shared flag client in application code.
3. No new SRE/DevProd tickets unless the service uses a **new** ServiceAccount not yet on a role with AppConfig read.

**oktaone-mcp-server (new MCP):**

1. `make scaffold SERVICE=<name>` (or equivalent) + `charts/values/<name>/<env>.yaml`.
2. Set `appconfig.enabled: true` in env values when ready.
3. Notify SRE to add ServiceAccount to Pod Identity association list (if new SA).

**rag-platform (new pipeline Deployment):**

1. Author Deployment using shared sidecar helper from day one.
2. Enable via env values; coordinate with UDP team on flag need.

**New platform product:**

1. PR to `products.yaml` with `appconfig:` block.
2. SRE provisions AppConfig Application (terraform ask pattern).
3. DevProd wires chart path (generic AppSet or BYO) using same conventions as okta-one / udp-rag.

---

## SRE Work (`bt-sre-platform-pipeline`)

SRE owns AWS primitives and EKS Pod Identity. **Jira-ready asks:** [okta-one-appconfig-jira-index.md](./okta-one-appconfig-jira-index.md) → `docs/sre-asks/okta-one-appconfig-*.md`.

Implementation approach is SRE's; below summarizes **what DevProd needs**, not how to build it.

### SRE-1. AppConfig infrastructure

Provision AppConfig for **each product that needs flags**, starting with `okta-one` and `udp-rag`. See [okta-one-appconfig-terraform.md](../sre-asks/okta-one-appconfig-terraform.md) (filename legacy; scope is multi-product).

**Outcomes (per product slug):**

- Application named after slug (`okta-one`, `udp-rag`, …) in nonprod and prod accounts, region `us-west-2`
- AppConfig Environments: `dev` + `uat` (nonprod), `prod` (prod)
- Feature-flag profile `<slug>-flags`
- Bootstrap hosted configuration deployed to each Environment
- Handoff confirming resource **names** to DevProd (Slack/Jira is fine)

**Terraform resources** (for reference — SRE chooses module structure): [`aws_appconfig_application`](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/appconfig_application), [`aws_appconfig_environment`](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/appconfig_environment), [`aws_appconfig_configuration_profile`](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/appconfig_configuration_profile), [`aws_appconfig_deployment_strategy`](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/appconfig_deployment_strategy), [`aws_appconfig_hosted_configuration_version`](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/appconfig_hosted_configuration_version), [`aws_appconfig_deployment`](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/appconfig_deployment).

### SRE-2. IAM — workload read access

See [okta-one-appconfig-workload-iam.md](../sre-asks/okta-one-appconfig-workload-iam.md).

Pod Identity roles for **every product pod that reads flags** need AppConfig read (`StartConfigurationSession`, `GetLatestConfiguration`). Initial products:

- **okta-one:** `okta-one-api-sa`, `okta-one-agent-sa`, `okta-one-frontend-sa` → existing `okta-one-*App-{env}` roles
- **udp-rag:** ServiceAccounts behind runtime Deployments in `udp-rag` namespace → existing `<env>-rag-eks-*-podid` roles (confirm exact SA↔role map with SRE UDP RAG onboarding)

### SRE-3. Operator IAM (flag deploys)

See [okta-one-appconfig-operator-iam.md](../sre-asks/okta-one-appconfig-operator-iam.md).

IAM for creating hosted configuration versions and starting/stopping AppConfig deployments — **per product Application** (`okta-one`, `udp-rag`, …). Principal assignment is a product/SRE decision.

### SRE-4. Safety and observability (uat/prod)

See [okta-one-appconfig-network-and-safety.md](../sre-asks/okta-one-appconfig-network-and-safety.md).

Gradual deployment strategies, CloudWatch rollback alarms, optional KMS — as SRE recommends for this platform.

### SRE-5. Network

Covered in the network-and-safety ask above. Confirm AppConfig API egress from **`okta-one`** and **`udp-rag`** workload pods.

### SRE verification checklist

After SRE work is complete:

```bash
# List AppConfig applications (nonprod)
AWS_PROFILE=okta-bt-bt-sre-platform-dev aws appconfig list-applications --region us-west-2

# Verify PIA still resolves for api SA (dev example)
AWS_PROFILE=okta-bt-bt-sre-platform-dev aws eks list-pod-identity-associations \
  --cluster-name platform-pipeline-eks-cluster-dev --namespace okta-one --region us-west-2

# Repeat for uat (same profile) and prod (profile okta-bt-bt-sre-platform-prod)
```

Expected: AppConfig Applications **`okta-one`** and **`udp-rag`** with Environments and feature-flag profiles; workload roles extended with AppConfig read where needed.

---

## DevProd Work (`bt-devprod-ai-platform-internal`)

DevProd owns how EKS workloads **consume** AppConfig. All changes must be **products.yaml-driven** — do not hardcode `okta-one` in chart templates, AppSets, or NetworkPolicy selectors.

### DevProd-1. Platform registry (`products.yaml`)

Add optional AppConfig metadata per product entry:

```yaml
# Per product — examples
appconfig:
  application: okta-one   # or udp-rag; matches slug
  profiles:
    flags: okta-one-flags # or udp-rag-flags
```

Consumed by appset-plugin (AppSet products) and manual ArgoCD values overlays (udp-rag).

### DevProd-2a. Shared primitive + generic charts (`ai-agent`, `next-app`)

Author the shared `appconfig-agent` Helm **library chart** here and wire `ai-agent`/`next-app` (AppSet products, okta-one) to consume it. See [okta-one-appconfig-devprod-helm-sidecar.md](./okta-one-appconfig-devprod-helm-sidecar.md). `rag-platform` (2b) and `mcp-service` (2c) import the same primitive — see [Platform conventions](#platform-conventions-ongoing-model).

### DevProd-2b. BYO chart (`rag-platform`, udp-rag pipeline)

Consume the shared `appconfig-agent` library chart (from 2a) in each `rag-infra/k8s/charts/rag-platform/` Deployment template + thread platform ArgoCD values. See [okta-one-appconfig-devprod-udp-rag-chart.md](./okta-one-appconfig-devprod-udp-rag-chart.md). No per-template copy — new pipeline Deployments `include` the shared partial.

### DevProd-2c. MCP chart (`oktaone-mcp-server`, all MCP services)

Consume the shared `appconfig-agent` library chart (from 2a) in `oktaone-mcp-server/charts/mcp-service/` — one release per MCP (`retrieval`, `kendra`, `kendra-v2`, `servicenow`, `websearch`, `workday`). See [okta-one-appconfig-devprod-udp-rag-mcp-chart.md](./okta-one-appconfig-devprod-udp-rag-mcp-chart.md). **Steady state:** new MCP = values file only; the chart template already includes the optional shared sidecar.

### DevProd-3. AppSet / appset-plugin threading

- [ ] Resolve AppConfig application and profile names from `products.yaml` + target env
- [ ] Pass through to chart `valuesObject` on generated ArgoCD Applications
- [ ] Do **not** hand-author per-product manifests under `k8s/base/apps/<product>/`

### DevProd-4. `cicd/ci.yaml` schema (okta-one product repo)

Document and support a per-service opt-in, e.g.:

```yaml
services:
  - name: api
    appconfig:
      enabled: true
      profiles:
        - flags    # maps to products.yaml appconfig.profiles.flags
  - name: agent
    appconfig:
      enabled: true
      profiles:
        - flags
  - name: frontend
    appconfig:
      enabled: true
      profiles:
        - flags
```

Canonical field names to be finalized in the DevProd implementation PR; mirror the external repo's `cicd/ci.yaml` documentation style.

### DevProd-5. NetworkPolicy verification

- [ ] Confirm chart-rendered NetworkPolicy in okta-one namespace allows egress to AWS APIs (TCP 443)
- [ ] Extend generic chart NetworkPolicy template if AppConfig egress is blocked today
- [ ] Use products-driven label selectors (`agents-platform: "true"`), not hardcoded namespace names

### DevProd-6. Documentation and runbooks

Authored + published (DPE-450) — repo `docs/runbooks/p1/` and Confluence *Platform Runbooks → P1*:

- [x] **RB-34** [`appconfig-flag-deploy-rollback.md`](../runbooks/p1/appconfig-flag-deploy-rollback.md) — add a new flag (hosted-config JSON schema + naming), deploy per env, promote, rollback (`StopDeployment` / redeploy prior version), **feature disable vs emergency hard stop** ([§7](#7-appconfig-vs-emergency-hard-stop)), operator IAM (who can deploy), frontend server-side-only pattern (no `NEXT_PUBLIC_*`)
- [x] **RB-32** [`appconfig-flag-break-glass-emergency-flip.md`](../runbooks/p1/appconfig-flag-break-glass-emergency-flip.md) — emergency flip outside the GitOps path + drift reconciliation

### DevProd-7. Optional — config promotion automation

If flags are git-reviewed:

- [ ] Flag JSON/YAML definitions in `okta-one` repo (e.g. `config/feature-flags/`)
- [ ] Argo Workflow or GitHub Action template that calls `StartDeployment` on merge
- [ ] DevProd authors workflow; SRE provisions CI IAM role (see SRE-4)

Separate from code deploy pipelines (`agents-pipeline-deploy.yaml`).

### DevProd-8. Observability hooks

- [ ] Structured log guidance when flag fetch fails (fallback to default)
- [ ] Optional Prometheus metrics on agent health or flag-evaluation errors (Alloy scrape if agent exposes metrics)

### DevProd verification checklist

After DevProd work is complete:

1. ArgoCD Applications for `okta-one-api` and `okta-one-agent` (dev) show AppConfig sidecar in rendered Rollouts.
2. Pod logs show AppConfig Agent started; app reads from `http://localhost:2772/...`.
3. Toggle a test flag in AppConfig dev Environment; `api` and/or `agent` behavior changes without redeploy.
4. Frontend test flag evaluated server-side only (verify no AppConfig credentials in client bundle).

---

## okta-one AI dev team (`atko-bt/okta-one`)

Platform work is not "done" without application integration.

### AI-1. SDK / AppConfig Agent endpoint integration

- [ ] Choose integration: HTTP to local AppConfig Agent (`localhost:2772`) or AWS SDK
- [ ] Python integration in `api` (FastAPI)
- [ ] Python integration in `backend/agent` (self-hosted LangGraph runtime — same pattern as `api`)
- [ ] Node integration in `frontend` server runtime (Route Handlers / Server Components)

### AI-2. Flag schema and conventions

- [ ] Define flag naming conventions (e.g. `okta_one.feature_xyz_enabled`)
- [ ] Agree flag JSON schema and naming conventions (boolean flags, multivariate, targeting rules if using AppConfig flag attributes)
- [ ] Document flag ownership and lifecycle (create, enable, remove stale flags)

### AI-3. Safe defaults

- [ ] Hardcoded safe defaults in application code when AppConfig is unreachable
- [ ] Fail-open vs fail-closed policy per flag (product decision)

### AI-4. Refactor call sites

- [ ] Identify features to gate; replace static config / env vars with runtime flag checks where appropriate
- [ ] Do not migrate secrets to AppConfig
- [ ] Use flags for **feature enable/disable** after deploy; document **hard-stop** path separately for incidents requiring immediate shutdown (parent plan [§7](#7-appconfig-vs-emergency-hard-stop))

### AI-5. Frontend-specific

- [ ] Implement server-side flag evaluation (not `NEXT_PUBLIC_*`)
- [ ] If client UI needs flag state: expose sanitized values via BFF endpoint only

### AI-6. LangGraph agent-specific

- [ ] Identify graph-level vs tool-level flags (orchestrator nodes, router behavior, guardrails)
- [ ] Ensure flag reads happen at appropriate lifecycle points (request handling vs graph compile time)
- [ ] Consider sharing a small Python flag client module between `api` and `backend/agent` to avoid duplication

---

## UDP RAG team (`atko-bt/rag-infra` + image repos)

- [ ] SDK / AppConfig Agent integration in selected `rag-platform` Deployments and `oktaone-mcp-server` MCP releases
- [ ] Agree which workloads get sidecars first (open question #8)
- [ ] Flag schema and safe defaults for udp-rag-specific toggles (separate AppConfig Application from okta-one)

---

## Phased Rollout

| Phase | SRE | DevProd | Product teams |
|-------|-----|---------|---------------|
| **0 — Design** | Per-product AppConfig + IAM model | `products.yaml` for okta-one-studio + okta-one + udp-rag; chart patterns (generic + BYO) | Flag inventory per product |
| **1 — Dev MVP (pilot)** | AppConfig + workload IAM in nonprod (all products up front) | **okta-one-studio pilot**: shared `appconfig-agent` library + generic-chart sidecar on studio-web/api (dev) | One test flag on Studio (pilot) |
| **2 — Extend** | uat/prod + egress all namespaces | okta-one (`ai-agent`/`next-app`); udp-rag (`rag-platform` + `mcp-service`); uat/prod values; quotas | App integration |
| **3 — Ops** | Rollback alarms, operator IAM | Runbooks; optional CI | Stale flag cleanup |

---

## Risks and Gotchas

1. **Agent pod sidecar stack** — `okta-one-agent` already runs Istio + pgbouncer (+ AppConfig Agent when enabled); verify total CPU/memory limits and startup ordering.
2. **Next.js client-side flags** — require a BFF; never expose AppConfig credentials or raw config to the browser.
3. **Metered retrievals** — use the AppConfig Agent sidecar; direct per-pod polling of AppConfig APIs is expensive at scale (especially with api + agent replicas).
4. **Multi-product future** — scaffold via `products.yaml` from day one; never hardcode `okta-one` in platform templates (see `CLAUDE.md` architectural rule).
5. **AppConfig vs Secrets Manager** — SM + ExternalSecrets for secrets; AppConfig for non-secret runtime toggles only. The agent's existing `AWS_SECRET_NAME` boot pattern stays for secrets; AppConfig is additive for flags.
6. **ResourceQuota headroom** — sidecar adds per-pod overhead on all three services; okta-one quotas in `products.yaml` may need adjustment after enablement.
7. **Kyverno policies** — new sidecar container must comply with existing cluster policies (`restrict-image-registries`, `disallow-privileged-containers`, etc.); use an approved AppConfig Agent image from ECR or `public.ecr.aws`.
8. **Not an instant kill switch** — AppConfig enables controlled feature disablement with polling/caching latency (agent + app read path). Do not position it as the only emergency shutdown mechanism; pair with Rollout rollback, scale-down, routing, or WAF/API Gateway as appropriate ([§7](#7-appconfig-vs-emergency-hard-stop)).
9. **udp-rag BYO chart** — 2b/2c consume the shared `appconfig-agent` library chart (built in 2a) + per-service `appconfig.enabled` (see [Platform conventions](#platform-conventions-ongoing-model)). ArgoCD Apps are manual, not AppSet-generated.
10. **Separate flag namespaces** — `okta-one` and `udp-rag` have different AppConfig Applications; flags do not cross products unless apps call each other by design.

---

## Master Deliverables Checklist

### SRE

- [ ] AppConfig Application / Environments / feature-flag profile **per product** (`okta-one`, `udp-rag`, …)
- [ ] Deployment strategies
- [ ] IAM read policy on **all** workload roles that back flag-reading pods (okta-one + udp-rag)
- [ ] Pod Identity verified for those ServiceAccounts (all clusters)
- [ ] IAM write/deploy policy for flag operators (per product or scoped — product/SRE decision)
- [ ] Network egress verified; optional VPC endpoint
- [ ] CloudWatch rollback alarms (uat/prod)

### DevProd

- [ ] `products.yaml` AppConfig fields for **okta-one** and **udp-rag**
- [ ] Shared `appconfig-agent` Helm library chart (built up front); `ai-agent` + `next-app` consume it (okta-one path)
- [ ] `rag-platform` BYO chart consumes shared library + manual ArgoCD values (udp-rag pipeline)
- [ ] `oktaone-mcp-server` `mcp-service` chart consumes shared library (all six MCP services); new MCPs values-only opt-in
- [ ] AppSet / appset-plugin threading (okta-one); ArgoCD Application values (udp-rag)
- [ ] `cicd/ci.yaml` schema (okta-one); rag-platform values pattern (udp-rag)
- [ ] NetworkPolicy egress verification / fix
- [ ] Runbook: flag lifecycle and rollback
- [ ] ResourceQuota review after sidecars (both namespaces)
- [ ] Optional: config promotion workflow

### Product teams (application code)

**okta-one:** SDK integration in `api`, `agent`, `frontend`  
**udp-rag:** SDK integration in whichever Deployments need runtime flags (UDP team + DevProd coordinate list)

---

## Out of Scope

- Replacing Secrets Manager / ExternalSecrets for application secrets
- Build-time feature flags via `NEXT_PUBLIC_*` or Kaniko `buildArgs:` (already supported for static per-env values; see `docs/product-asks/okta-one-frontend-pre-deploy-questions.md`)
- Third-party SaaS feature flag vendors (LaunchDarkly, etc.) — this doc assumes AWS AppConfig
- AppConfig **Experimentation** (A/B testing) — can be a follow-on after basic toggles work; adds hypothesis/traffic-split tooling on top of the same substrate
- **Implementing** product-specific emergency hard-stop infrastructure (API Gateway blocks, WAF rules, global scale-to-zero automation) — documented as complementary patterns in [§7](#7-appconfig-vs-emergency-hard-stop) and runbooks; owned per product/SRE as needed

---

## Open Questions

Track answers here before Phase 1 starts:

| # | Question | Owner | Answer |
|---|----------|-------|--------|
| 1 | Who deploys flag config changes (AI dev self-service vs DevProd-gated vs CI)? | Product + DevProd + SRE | TBD |
| 2 | Per-product Application vs shared platform Application? | SRE + DevProd | **Per-product** (`okta-one`, `udp-rag`, …) |
| 3 | AppConfig Agent sidecar vs direct SDK? | DevProd + product teams | TBD (recommend sidecar) |
| 4 | Gradual deployment strategies required for uat/prod, or `AllAtOnce` acceptable initially? | Product teams + SRE | TBD |
| 5 | Fail-open vs fail-closed default when AppConfig unreachable? | Product teams | TBD — applies to flag **defaults**, not sub-second kill (see [§7](#7-appconfig-vs-emergency-hard-stop)) |
| 6 | Client-visible flags: dedicated `/api/flags` BFF vs inline server-side checks only? | okta-one team (frontend) | TBD |
| 7 | Shared flag client library between `api` and `backend/agent`? | okta-one team | TBD |
| 8 | Which udp-rag Deployments/CronJobs get AppConfig sidecars first? | UDP RAG + DevProd | TBD |
| 9 | Shared `appconfig-agent` Helm primitive — build up front vs post-bootstrap? | DevProd | **Build up front as a library chart (DPE-447)**; 2b/2c consume it. No throwaway per-chart bootstrap. |
| 10 | Document emergency hard-stop runbook section (vs AppConfig feature disable)? | DevProd + product teams | **Yes** — include in DPE-450 runbook; hard-stop implementation per product |

---

## Related Platform Context

- **Product registry:** `products.yaml` — entries for `okta-one` and `udp-rag` (and future products)
- **okta-one services:** `okta-one/cicd/ci.yaml` — AppSet-generated Applications
- **udp-rag pipeline:** BYO `rag-infra/k8s/charts/rag-platform/` — manual ArgoCD Apps in `k8s/overlays/tooling/manages-{dev,uat,prod}/` per [BTDSO-164128](./BTDSO-164128-udp-rag-onboarding.md)
- **udp-rag MCPs:** `atko-bt/oktaone-mcp-server` `charts/mcp-service/` — one Helm release per MCP service
- **UDP RAG IAM:** onboarding doc §12.6 (`<env>-rag-eks-*-podid` roles)

---

## References

- [What is AWS AppConfig?](https://docs.aws.amazon.com/appconfig/latest/userguide/what-is-appconfig.html)
- [Deploying feature flags and configuration data](https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-creating-configuration-and-profile-feature-flags.html)
- [Using the AppConfig Agent](https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-integration-containers-agent.html)
- [Retrieving configuration data](https://docs.aws.amazon.com/appconfig/latest/userguide/appconfig-retrieving-the-configuration.html)
- [AWS AppConfig pricing](https://aws.amazon.com/systems-manager/pricing/) (metered configuration retrievals)
