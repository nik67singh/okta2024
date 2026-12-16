# SRE ask: LangSmith platform infrastructure (internal AI agent platform)

**Tracking:** BTDSO-164048 (DevProd parent epic) / BTI-1545 (SRE umbrella) — new sub-ticket TBD
**Status:** Draft — for SRE review
**Severity:** Blocker for okta-one `backend/agent` cutover from hosted `smith.langchain.com` → self-hosted
**Reference impl:** `litellm-infra-external/infra/stacks/langchain/` (port across, swap account IDs + domain)

## What we need

DevProd is hosting LangSmith + LangSmith Observability on the internal platform — same shape `litellm-infra-external` runs today, with one deliberate divergence: we are NOT installing the `langgraph-dataplane` Helm chart that external uses. Per the chart's own README on github.com/langchain-ai/helm, `langgraph-dataplane` is the legacy hybrid-deployment option not supported for new customers. The `langsmith` chart with `config.deployment.enabled: true` provides the listener + LangGraph Operator and the operator manages agent pods directly via `LangGraphPlatform` CRDs — the dataplane chart is redundant. DevProd owns the K8s/Helm side ([scaffolding tracked here](../tickets/langsmith-buildout-workstream.md)). SRE owns the underlying AWS resources below.

Per-env scope: **dev + uat in `814562774165`, prod in `334360387253`** (matches the existing internal account split). All in `us-west-2`.

## Resources requested (per env)

### 1. Aurora PostgreSQL — `langsmith` database

| Field | Value |
|---|---|
| Engine | Aurora PostgreSQL Serverless v2 |
| Database name | `langsmith` |
| Auth | IAM database authentication ON; pod-identity SA `langsmith-app` connects as DB user `langsmith` |
| Sizing | dev: `0.5–1 ACU` (serverless v2 min/max). uat: `0.5–4 ACU`. prod: `1–8 ACU`. Mirror external's tfvars in `infra/environments/{env}/`. |
| Encryption | KMS-encrypted at rest; reuse existing platform KMS key |
| Backup | 7d retention (dev/uat), 30d (prod) — match external |
| Network | Private subnets; SG inbound from EKS pod security group only |

### 2. ElastiCache Valkey

| Field | Value |
|---|---|
| Engine | Valkey 8 (matches external's `infra/stacks/elasticache/`) |
| Auth token | In Secrets Manager — DevProd's ExternalSecret will read `auth_token` to compose Redis URLs |
| TLS | Enabled (`rediss://` URLs) |
| **DB-index allocation** (single cluster, multiple DBs) | **`3` = LangSmith**, **`4` = ai-agents runtime cache (okta-one)**. (External's `5` = LangGraph Dataplane dropped — see header.) Allocation matches `litellm-infra-external/infra/stacks/langchain/langchain-secrets.tf` lines 87/150. |
| Sizing | dev `cache.t4g.medium`, uat `cache.t4g.large`, prod `cache.r7g.large` (mirror external) |

### 3. S3 bucket — LangChain artifacts

| Field | Value |
|---|---|
| Name | `ai-platform-internal-langchain-artifacts-{env}-{account-id}` |
| Versioning | Enabled |
| Encryption | KMS (`bucket_key_enabled: true`) |
| Public access | Blocked (all four `*_public_*` flags true) |
| Lifecycle | Mirror external's `langchain-s3.tf` (multipart cleanup, expired delete markers, noncurrent version expiration) |
| Logging | To existing platform ALB-logs bucket if present |
| Used by | `langsmith_app` (artifacts root), `langsmith_observability` (`/observability/*` prefix for Loki + Tempo backups) |

### 4. ACM certificates

| Domain | Issued in account |
|---|---|
| `langsmith.dev.atko.ai` | dev/uat workload (`814562774165`) |
| `langsmith.uat.atko.ai` | dev/uat workload (`814562774165`) |
| `langsmith.atko.ai` (apex of dedicated zone) | prod workload (`334360387253`) |
DNS-01 validation via Route53 (matches external's `langchain-acm.tf` shape). External's `langgraph-dataplane.{env}.atko.ai` certs are dropped — see header.

### 5. Route53 records

A-record aliases per env pointing at the ingress LB (Edge ALB or service-account NLB — whichever the [load-balancers ask](load-balancers-and-ingress.md) settles on). Same pattern as external's `langchain-route53.tf`. Three records total: `langsmith.{dev,uat}.atko.ai`, `langsmith.atko.ai`.

### 6. IAM roles + Pod Identity Associations (2 per env)

Mirror `litellm-infra-external/infra/stacks/langchain/langchain-iam.tf` (skip `langgraph_dataplane_app` — see header):

| Role (per env) | Trust | K8s SA (Pod Identity binding) | Policy actions |
|---|---|---|---|
| `ai-platform-internal-LangSmithApp-{env}` | EKS Pod Identity | `langchain/langsmith-app` | S3 (artifacts bucket get/put/delete/list), Secrets Manager (`ai-platform-internal/{env}/langchain/langsmith/*`), KMS (decrypt/describe/encrypt/genDataKey), RDS IAM (`rds-db:connect` to `langsmith` DB user), Bedrock (`bedrock:InvokeModel` on `arn:aws:bedrock:*::foundation-model/*` + `inference-profile/*` in home region — cross-region profiles for Playground/evaluators) |
| `ai-platform-internal-LangSmithObservability-{env}` | EKS Pod Identity | `langchain/langsmith-observability-{loki,tempo}` | S3 prefix `/observability/*` only (get/put/list), Secrets Manager (`/langsmith-observability/*`), KMS decrypt/describe |

Exact action lists in external's `langchain-iam.tf` — port verbatim, swap project name + account ID.

### 7. Secrets Manager — paths reserved by DevProd ExternalSecrets

DevProd writes the `ExternalSecret` resources referencing the five paths below. SRE creates the SM secrets and populates them. Path scheme matches the platform-wide `ai-platform-internal/{env}/...` convention.

| Path | Value (JSON keys) | Source |
|---|---|---|
| `ai-platform-internal/{env}/langchain/langsmith-config` | `langsmith_license_key`, `api_key_salt`, `jwt_secret`, `encryption_key`, `oauth_client_id`, `oauth_client_secret` | LangChain license team + platform-generated secrets (random_password) + Okta OIDC creds |
| `ai-platform-internal/{env}/langchain/langsmith-database-url` | DB connection string with IAM auth (`postgresql://langsmith@<endpoint>:5432/langsmith?sslmode=require`) | Aurora endpoint + IAM user |
| `ai-platform-internal/{env}/langchain/langsmith-redis-url` | `rediss://:<auth>@<elasticache-primary>:6379/3?ssl_cert_reqs=none` | ElastiCache primary endpoint + auth token |
| `ai-platform-internal/{env}/langchain/langsmith-observability-config` | Grafana / Loki / Tempo S3-backend config — match external's `langchain-secrets.tf:157` | Aggregated |
| `ai-platform-internal/{env}/langchain/ai-agents-redis-url` | `rediss://default:<auth>@<elasticache-primary>:6379/4?ssl_cert_reqs=none` | ElastiCache + auth (DB index 4 for okta-one runtime cache) |

External's `langgraph-dataplane-config` and `langgraph-dataplane-redis-url` paths are dropped — see header.

Random-generated values (`api_key_salt`, `jwt_secret`, `encryption_key`) — same pattern as external's `random_password` resources in `langchain-secrets.tf:5–15`.

OIDC client creds for `oauth_client_id` / `oauth_client_secret` — needs Okta team coordination per env (matches external's bootstrap process). Can populate as empty strings initially; DevProd's ExternalSecret refresh picks up the real values when ready.

## What DevProd owns (NOT in this ask)

For SRE awareness — these are deliverables on the DevProd side and don't need SRE work:

- 2 ArgoCD `Application` manifests (`langsmith`, `langsmith-observability`) under `k8s/base/helm-addons/`
- Helm values files (base + per-env overlays)
- `langchain` namespace + 5 `ExternalSecret` manifests pulling the SM paths above
- `agents-platform-appproject` chart's `sourceRepos` allowlist updated to include `https://langchain-ai.github.io/helm/`

When the SM paths exist (even with placeholder values), DevProd-side scaffolding can be merged behind the bootstrap branch. SM data needs to be real before the LangSmith pods will start cleanly.

## Out of scope (explicit non-asks)

- **Karpenter NodePool changes** — LangSmith + observability pods can run on the existing `platform` NodePool; LangGraph agent pods (created per LGP CRD by the operator) run on the existing `ai-agents` NodePool. No new NodePool needed unless sizing emerges as a problem.
- **Dedicated LangSmith VPC / subnets** — re-use existing internal-platform VPCs (`172.27.140.0/22` dev, `172.27.148.0/22` uat, `172.27.152.0/22` prod).
- **Public ingress** — handled by the [load-balancers + ingress ask](load-balancers-and-ingress.md). LangSmith hostnames terminate at the same Edge ALB → inspection → service-account NLB → istio-ingressgateway path that okta-one uses.

## Order of operations

1. SRE acknowledges + sizes the ask
2. SRE provisions Aurora + ElastiCache + S3 + IAM + Pod Identity in dev first (so DevProd can smoke-test)
3. SRE creates SM paths with placeholder values; LangChain license team supplies the license key
4. DevProd merges scaffolding, dev cluster pulls the Helm releases, smoke test
5. SRE provisions uat + prod once dev is green

## Cross-references

- DevProd workstream tracker: [`docs/tickets/langsmith-buildout-workstream.md`](../tickets/langsmith-buildout-workstream.md)
- Reference Terraform: `litellm-infra-external/infra/stacks/langchain/{langchain-iam.tf, langchain-s3.tf, langchain-secrets.tf, langchain-acm.tf, langchain-route53.tf}`
- LangSmith deploy model rationale (why we need this for okta-one's agent): `litellm-infra-external/docs/tickets/TICKET-okta-one-langsmith-deployment-model.md`
- BTI-1545 — SRE umbrella for internal-platform infra
- Load balancers + ingress ask (related, separate): [`load-balancers-and-ingress.md`](load-balancers-and-ingress.md)
