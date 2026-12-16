# Adding a New Service

This guide covers everything needed to onboard a new service from zero to deployed across dev, UAT, and prod.

## Overview

The platform is designed so that almost everything lives in this repo (`ai-agents-external`). Adding a service here automatically creates the ArgoCD Application, deploys to all three environments, and wires up network/auth policies. The only external step is registering the service with Image Updater in `litellm-infra-external`.

---

## Step 1 — Create the ECR repositories (this repo, Terraform)

ECR repos must exist before any image can be pushed. Add your service to `infra/modules/ai-agents-ecr/main.tf` — one `aws_ecr_repository` resource and one `aws_ecr_lifecycle_policy` resource, following the existing pattern:

```hcl
resource "aws_ecr_repository" "myservice" {
  count                = var.create_ecr_repositories ? 1 : 0
  name                 = "ai-agents/myservice"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.common_tags

  lifecycle {
    ignore_changes = [encryption_configuration]
  }
}

resource "aws_ecr_lifecycle_policy" "myservice" {
  count      = var.create_ecr_repositories ? 1 : 0
  repository = aws_ecr_repository.myservice[0].name
  policy     = local.lifecycle_policy
}
```

Apply in both `infra/environments/dev` and `infra/environments/prod` before pushing any images.

---

## Step 2 — Create the Dockerfile

Add `myservice/Dockerfile` (or `<path>/Dockerfile` if `path` differs from `name`).

Build context is the repo root — same as `api` and `backend`. Target a specific stage with the `target` field in cicd/ci.yaml if using multi-stage builds.

---

## Step 3 — Add the service to `cicd/ci.yaml`

This is the only config file the platform reads. Add an entry under `services:`:

```yaml
- name: myservice          # Required. Drives ECR path (ai-agents/myservice),
                           # ArgoCD app name (ai-agents-myservice), and K8s labels.
  type: service            # Required. Use "service" for deployed workloads.
  port: 8005               # Container port.
  ingress: true            # Expose publicly at myservice.<envDomain>. Omit for internal only.
  subdomain: my-svc        # Optional. Custom hostname prefix — use when the public URL should
                           # differ from the service name (e.g. "my-svc.agents.okta.com").
                           # Omit to default to the service name.
  env:                     # Static env vars identical across all environments.
    MY_VAR: "some-value"
  connections:             # Managed platform resources. Supported values:
    - langgraph            #   langgraph: RDS + Redis + PgBouncer
    # - db                 #   db: Aurora Serverless
  compute:                 # Optional HPA and instance-family overrides.
    minReplicas: 1
    maxReplicas: 10
    overrides:
      prod:
        minReplicas: 3
```

**What happens automatically once cicd/ci.yaml is merged to `main`:**
- AppSet plugin picks up the new service within 2 minutes (plugin `requeueAfterSeconds: 120`)
- ArgoCD Applications created in dev, UAT, and prod
- Helm chart deployed (`ai-agent` by default; use `helmChart: mcp-server` for MCP services)
- NetworkPolicy, AuthorizationPolicy, HPA, PodDisruptionBudget all provisioned by the chart
- Karpenter schedules pods onto the shared `ai-agents` NodePool

**Custom subdomain note:** The `subdomain` field controls the public ingress hostname. If omitted, the hostname prefix defaults to the service `name`. Only set it when the two differ (e.g. `name: api` uses `subdomain: ai-agents` to serve `ai-agents.agents.okta.com` instead of `api.agents.okta.com`).

---

## Step 4 — Wire up Image Updater (`litellm-infra-external`)

This is the **only required change** in `litellm-infra-external`. Image Updater needs explicit configuration to watch your ECR repo and update the ArgoCD Application when new images are pushed.

Edit **three locations** in `k8s/overlays/tooling/argocd/`:

### 4a. `ecr.env` — add the image paths

```bash
NONPROD_MYSERVICE_IMAGE=334602727034.dkr.ecr.us-west-2.amazonaws.com/ai-agents/myservice
PROD_MYSERVICE_IMAGE=322533970781.dkr.ecr.us-west-2.amazonaws.com/ai-agents/myservice
```

### 4b. `image-updater-cr.yaml` — add a namePattern block in all three CRs

Copy the pattern from an existing service (e.g. `ai-agents-api`). The strategy differs per environment:

```yaml
# In ai-platform-external-dev (newest-build + SHA tags):
- namePattern: ai-agents-myservice
  images:
    - alias: ai-agents-myservice
      imageName: REPLACE_NONPROD_MYSERVICE_IMAGE
      commonUpdateSettings:
        updateStrategy: newest-build
        allowTags: 'regexp:^[0-9a-f]{40}$'
        forceUpdate: true
      manifestTargets:
        helm:
          name: image.repository
          tag: image.tag

# In ai-platform-external-uat (semver + rc tags):
#   updateStrategy: semver
#   allowTags: 'regexp:^v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$'

# In ai-platform-external-prod (semver + release tags):
#   updateStrategy: semver
#   allowTags: 'regexp:^v[0-9]+\.[0-9]+\.[0-9]+$'
#   imageName: REPLACE_PROD_MYSERVICE_IMAGE
```

### 4c. `kustomization.yaml` — add replacements to inject the image paths

```yaml
- source:
    kind: ConfigMap
    name: ecr-image-config
    fieldPath: data.NONPROD_MYSERVICE_IMAGE
  targets:
    - select:
        kind: ImageUpdater
        name: ai-platform-external-dev
      fieldPaths:
        - spec.applicationRefs.[namePattern=ai-agents-myservice].images.[alias=ai-agents-myservice].imageName
    - select:
        kind: ImageUpdater
        name: ai-platform-external-uat
      fieldPaths:
        - spec.applicationRefs.[namePattern=ai-agents-myservice].images.[alias=ai-agents-myservice].imageName
- source:
    kind: ConfigMap
    name: ecr-image-config
    fieldPath: data.PROD_MYSERVICE_IMAGE
  targets:
    - select:
        kind: ImageUpdater
        name: ai-platform-external-prod
      fieldPaths:
        - spec.applicationRefs.[namePattern=ai-agents-myservice].images.[alias=ai-agents-myservice].imageName
```

---

## Step 5 — Wire up the PR pipeline (`litellm-infra-external`)

The **deploy** pipeline reads `cicd/ci.yaml` dynamically — no changes needed there. The **PR** pipeline (`k8s/base/argo-workflows-templates/ai-agents-external-pipeline-pr.yaml`) is hardcoded per service and requires four edits:

### 5a. Add directory detection to the `setup` case block

```bash
# In the setup template's changed-file case statement:
myservice/*)  BUILD_MYSERVICE="true" ;;
```

Also add the output file write and `outputs.parameters` entry:
```bash
echo -n "$BUILD_MYSERVICE" > /workspace/build-myservice.txt
```
```yaml
- name: build-myservice
  valueFrom:
    path: /workspace/build-myservice.txt
```

### 5b. Add a DAG task in `main`

```yaml
- name: build-myservice
  depends: "setup.Succeeded"
  template: docker-build-myservice
  when: "'{{tasks.setup.outputs.parameters.build-myservice}}' == 'true'"
  arguments:
    parameters:
      - name: cache-ecr-registry
        value: "{{tasks.setup.outputs.parameters.cache-ecr-registry}}"
```

### 5c. Add the build template

Copy `docker-build-mcp` and update `--dockerfile` and `--destination`:
```yaml
- name: docker-build-myservice
  inputs:
    parameters:
      - name: cache-ecr-registry
  # ... (same structure as docker-build-mcp, pointing to myservice/Dockerfile)
```

### 5d. Add a row to the PR comment table

In the `post-pr-comment` template, add to the `for row in ...` loop:
```bash
"build-myservice:Build MyService"
```

---

## Summary

| Step | Repo | File(s) | Required? |
|------|------|---------|-----------|
| Create ECR repos | `ai-agents-external` | `infra/` Terraform | Yes |
| Create Dockerfile | `ai-agents-external` | `<name>/Dockerfile` | Yes |
| Add service to cicd/ci.yaml | `ai-agents-external` | `cicd/ci.yaml` | Yes |
| Add Image Updater wiring | `litellm-infra-external` | `ecr.env`, `image-updater-cr.yaml`, `kustomization.yaml` | Yes |
| Update PR pipeline | `litellm-infra-external` | `ai-agents-external-pipeline-pr.yaml` | Yes |

Everything else — ArgoCD Applications, network policies, auth policies, HPA, rollout strategy, Karpenter scheduling — is fully automatic. The deploy pipeline (`ai-agents-external-pipeline-deploy.yaml`) reads cicd/ci.yaml dynamically and requires no changes.

---

## Promotion flow after deployment

| Event | What happens |
|-------|-------------|
| Merge to `main` | CI builds image, pushes SHA tag to nonprod ECR → Image Updater deploys to **dev** automatically |
| Push `v1.2.3-rc1` tag | Image tagged + pushed to nonprod ECR → Image Updater deploys to **UAT** automatically |
| Push `v1.2.3` tag | Image tagged + pushed to prod ECR → Image Updater deploys to **prod** automatically (canary rollout) |
