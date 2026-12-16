# infra

OpenTofu infrastructure for the AI Agents external platform. This directory provisions application-level AWS resources (database, secrets, ECR, CloudFront/API GW).

Platform-level infrastructure (EKS cluster, VPC, LiteLLM, LangSmith, Argo) lives in [`litellm-infra-external`](https://github.com/atko-bt/litellm-infra-external). Shared platform resources (VPC, subnets, KMS) are looked up here by well-known AWS tags — no remote state coupling.

K8s workloads: the `api` image is deployed via ArgoCD (Image Updater); the `backend` is deployed to LangGraph Cloud via the `langgraph deploy` CLI against LangSmith.

---

## What this provisions

| Stack | Resources | Status |
|---|---|---|
| `langgraph-database` | Aurora PostgreSQL for LangGraph config + agent state | Active |
| `langgraph-secrets` | Secrets Manager entry for LangGraph API credentials | Active |
| `ai-agents-ecr` | ECR repositories for `ai-agents/api`, `ai-agents/backend`, `ai-agents/migrations`, `ai-agents/cache` | Active |
| `bedrock-knowledge-base` | Amazon Bedrock Knowledge Base + OpenSearch vector index | Active |
| `api` | CloudFront + WAF + API Gateway REST API + VPC Link → internal NLB | Active |
| `langgraph-cache` | ElastiCache Redis for LangGraph session/checkpoint caching | Deferred |
| `mcp-secrets` | Secrets Manager entries for Auth0 config, Google Search API | Deferred |
| `mcp-ecr` | ECR repository for `mcp/websearch-mcp-server` image | Deferred |

> Deferred stacks have Terraform code but are commented out in the environment `main.tf` files.

---

## Directory layout

```
infra/
├── shared/                        # Provider version constraints, shared outputs/variables
├── modules/                       # Low-level reusable modules
│   ├── ai-agents-ecr/             # ECR repos for ai-agents images
│   ├── bedrock-knowledge-base/    # Bedrock KB + OpenSearch
│   ├── distribution/              # CloudFront distribution + ACM cert
│   ├── langgraph-cache/           # ElastiCache Redis with auth, encryption, KMS
│   ├── langgraph-database/        # Aurora PostgreSQL with IAM auth, KMS, security groups
│   ├── mcp-ecr/                   # ECR repo for MCP server image
│   └── s3-deployment/             # S3 bucket for static assets
├── stacks/                        # Composable stacks that wire modules to platform state
│   ├── ai-agents-ecr/             # Wraps ai-agents-ecr module
│   ├── api/                       # CloudFront + WAF + API GW REST API + VPC Link
│   ├── bedrock-knowledge-base/    # Wraps bedrock-knowledge-base module
│   ├── langgraph-cache/           # Looks up platform VPC/subnet/KMS by AWS tags → passes to module
│   ├── langgraph-database/        # Looks up platform VPC/subnet/KMS by AWS tags → passes to module
│   ├── langgraph-secrets/         # Creates LangGraph API credentials secret
│   ├── mcp-ecr/                   # Wraps mcp-ecr module
│   ├── mcp-secrets/               # Auth0 config, Google Search credentials (deferred)
│   └── s3_frontend/               # S3 + CloudFront for standalone frontend (not instantiated in envs)
└── environments/                  # Per-environment root modules (run tofu from here)
    ├── dev/
    ├── uat/
    └── prod/
```

Each environment directory is a self-contained OpenTofu root module. Run all `tofu` commands from the relevant environment directory.

---

## Environments

| Environment | AWS Account | State bucket | Branch trigger |
|---|---|---|---|
| `dev` | nonprod (`334602727034`) | `litellm-external-tfstate-nonprod` | `main` |
| `uat` | nonprod (`334602727034`) | `litellm-external-tfstate-nonprod` | `vX.Y.Z-rcN` tags |
| `prod` | prod (`322533970781`) | `litellm-external-tfstate-prod` | `vX.Y.Z` tags |

Dev and UAT share the nonprod AWS account and use the same VPC/EKS cluster provisioned by `litellm-infra-external`. ECR repositories in the nonprod account are shared between dev and uat — both environment states import and manage them.

---

## Kubernetes workloads

Application workloads are **not** deployed via Terraform:

- **`ai-agents/api`** — deployed to EKS via **ArgoCD Image Updater**. Image Updater polls ECR every ~20s, detects new tags, and patches the Helm release automatically.
- **`ai-agents/backend`** — deployed to **LangGraph Cloud** via the `langgraph deploy` CLI against LangSmith (`langsmith.<env>.agents.okta.com`). The deployment ID is stored in SSM at `/platform/ai-agents-external/${ENV}/langgraph-deployment-id`.
- **MCP servers** — deferred; not currently deployed.

Chart definitions for the api (and future MCP servers) live in `litellm-infra-external`:

```
k8s/charts/
├── ai-agent/       # Generic LangGraph agent: Deployment, Service, HPA, ExternalSecret, Istio
└── mcp-server/     # Generic MCP server:      Deployment, Service, HPA, ExternalSecret, Istio
```

To bump a chart version or change HPA settings, edit the chart in `litellm-infra-external/k8s/charts/` and publish it:

```bash
cd litellm-infra-external

# Nonprod
ECR_REGISTRY=334602727034.dkr.ecr.us-west-2.amazonaws.com \
AWS_PROFILE=okta-bt-genai-external-dev \
  ./scripts/publish-helm-charts.sh

# Prod
ECR_REGISTRY=322533970781.dkr.ecr.us-west-2.amazonaws.com \
AWS_PROFILE=okta-bt-genai-external-prod \
  ./scripts/publish-helm-charts.sh
```

---

## ECR repositories for application images

| Image | Tag mutability | Purpose |
|---|---|---|
| `ai-agents/api` | IMMUTABLE | API server — deployed to EKS via ArgoCD Image Updater |
| `ai-agents/backend` | IMMUTABLE | LangGraph backend — deployed to LangGraph Cloud via `langgraph deploy` |
| `ai-agents/migrations` | IMMUTABLE | DB migration job — run once per deploy by CI pipeline |
| `ai-agents/cache` | MUTABLE | Kaniko layer cache for `docker-push-*` builds (not a deployed image) |
| `mcp/websearch-mcp-server` | MUTABLE | Websearch MCP server (deferred — mcp-ecr stack not yet active) |

All images are built by the `ai-agents-external-pipeline` CI workflow using kaniko and pushed from the `ai-agents-external` GitHub repository. Image tags are not managed by Terraform.

---

## Key design decisions

### Platform data sources

Stacks look up shared platform resources (VPC, subnets, EKS node security group, KMS key) by well-known AWS tags and names rather than coupling to the `litellm-infra-external` remote state file. This avoids cross-state-file dependencies and S3 bucket access requirements.

```hcl
# Example: stacks/langgraph-database/data.tf
data "aws_vpc" "platform" {
  filter {
    name   = "tag:Name"
    values = ["genai-external-${var.environment}"]
  }
}

data "aws_subnets" "database" {
  filter { name = "vpc-id";   values = [data.aws_vpc.platform.id] }
  filter { name = "tag:Name"; values = ["genai-external-${var.environment}-internal-*"] }
}

data "aws_security_group" "eks_nodes" {
  filter { name = "tag:Name"; values = ["litellm-external-eks-nodes-sg-${var.environment}"] }
  vpc_id = data.aws_vpc.platform.id
}

data "aws_kms_alias" "platform" {
  name = "alias/litellm-external-${var.environment}"
}
```

### Cross-repo IAM contract

After `tofu apply`, the `cross_repo_iam_contract` output is published to AWS SSM Parameter Store by the CI pipeline:

```
/platform/ai-agents-external/${ENV}/extra-rds-iam-resources
```

`litellm-infra-external` reads this parameter during its own apply to grant the `ai-agents` Kubernetes service account `rds-db:connect` access to the LangGraph database.

### IAM database authentication

The LangGraph Aurora cluster uses IAM auth. Applications connect using short-lived IAM tokens rather than a static password.

### Sizing by environment

| Variable | dev default | prod default |
|---|---|---|
| `langgraph_db_instance_class` | `db.t4g.micro` | `db.r5.large` |
| `langgraph_cache_node_type` | `cache.t4g.micro` | `cache.r7g.large` |
| `langgraph_cache_num_nodes` | `1` | `3` |

> `langgraph-database` uses Aurora PostgreSQL — storage scales automatically, no `allocated_storage` variable.

---

## CI/CD

Infrastructure is applied automatically by the `ai-agents-external-pipeline` ClusterWorkflowTemplate in `litellm-infra-external`. There is no separate infra pipeline — it runs as part of the same workflow that builds and deploys everything.

**PR workflow:**
1. npm build (frontend validation)
2. Docker build `api`/`backend`/`mcp` images (no push, `--no-push` kaniko)
3. `tofu plan` → reports status to GitHub

**Push workflow:**
1. npm build + S3 deploy (frontend static assets)
2. Docker push `api`/`backend`/`mcp` images to ECR
3. `tofu apply` — `terraform.tfvars` fetched from Secrets Manager (`ai-agents-external-${ENV}/terraform-tfvars`)
4. DB migrations (if `db/` changed)
5. `langgraph deploy` (if backend changed)
6. Wait for ArgoCD to roll out new `api` image (if api changed)

The Terraform role used is:
- nonprod: `arn:aws:iam::334602727034:role/terraform-automation-nonprod`
- prod: `arn:aws:iam::322533970781:role/terraform-automation`

---

## Local development

Run from an environment directory. You must have AWS credentials for the appropriate account.

```bash
# Validate without a backend (no AWS credentials needed)
cd infra/environments/dev
tofu init -backend=false
tofu validate

# Plan against real state
AWS_PROFILE=okta-bt-genai-external-dev tofu init
AWS_PROFILE=okta-bt-genai-external-dev tofu plan

# Prod
cd infra/environments/prod
AWS_PROFILE=okta-bt-genai-external-prod tofu init
AWS_PROFILE=okta-bt-genai-external-prod tofu plan
```

### terraform.tfvars

Each environment directory contains a committed `terraform.tfvars` with non-sensitive overrides (e.g. Secrets Manager path names that differ from module defaults). A `terraform.tfvars.example` documents all overridable values. Secrets are never committed.

### Sensitive variables

Variables marked `sensitive = true` are never committed. The currently active one is:

```bash
tofu plan -var="langgraph_api_credentials_json={...}"
```

`auth0_secret_json` and `google_search_secret_json` exist in variables.tf but are only used by the deferred `mcp-secrets` stack — they have no effect until that stack is enabled.

In CI all sensitive values come from the `ai-agents-external-${ENV}/terraform-tfvars` Secrets Manager secret (seeded with `scripts/push-tfvars-secret.sh`).

---

## Notes

- Use **OpenTofu** (`tofu`), not Terraform. The provider constraint is `aws >= 6.31`.
- All resources are tagged with `ManagedBy = "OpenTofu"`, `Project`, `Environment`, and `Owner` via provider `default_tags`.
- `ai-agents/api`, `ai-agents/backend`, and `ai-agents/migrations` ECR repos are `IMMUTABLE`. Image tags must be unique per push.
- `ai-agents/cache` is a kaniko layer cache repo (`MUTABLE`) — it stores Docker layer blobs, not a deployed application image.
- MCP ECR repo (`mcp/websearch-mcp-server`) is `MUTABLE`.
- Dev and UAT both import and manage the nonprod ECR repos in their respective state files — since both states have identical config, this is safe: `tofu apply` against either environment is a no-op for ECR.
