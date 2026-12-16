# agents-platform-workflow-templates

Argo `ClusterWorkflowTemplate`s for the internal AI agent platform's CI/CD pipelines. Five templates rendered from one chart:

- `github-clone` — reusable git clone step using GitHub App auth
- `workflow-shared-utilities` — token gen, commit-status writes, env detect, tag-on-main validation
- `agents-pipeline-deploy` — main deploy pipeline (build-and-push → bump `versions.yaml`)
- `agents-pipeline-pr` — per-product PR validation (clone → setup → ci → docker-build-validate)
- `agents-pipeline-pr-router` — shared-repo PR dispatch (Compare API → submit touched product workflows)

## Why a chart (not static manifests)

The pre-refactor static files inlined image refs (`414348678967.dkr.ecr.us-west-2.amazonaws.com/argo-ci:v1-2`), per-env ECR registry endpoints, the platform repo URL, and the bootstrap branch name. Every registry rotation, image bump, or branch cutover (`feature/okta-one-bootstrap` → `main`) was a search-and-replace across three files. Now each is a single values edit.

## Values

| Key | Default | Notes |
|-----|---------|-------|
| `argoCi.image` | `414348678967.dkr.ecr.us-west-2.amazonaws.com/argo-ci:v1-2` | Tooling-account ECR; pinned tag bumps via Image Updater on the platform pipeline. |
| `kaniko.image` | `gcr.io/kaniko-project/executor:v1.23.2-debug` | Build executor for `build-and-push-service`. |
| `ecrRegistry.nonprod` | `814562774165.dkr.ecr.us-west-2.amazonaws.com` | dev + uat workload-account ECR endpoint. |
| `ecrRegistry.prod` | `334360387253.dkr.ecr.us-west-2.amazonaws.com` | Prod workload-account ECR endpoint. |
| `platformRepo.ownerRepo` | `atko-bt/bt-devprod-ai-platform-internal` | Used by `bump-platform-versions` to construct the clone URL. |
| `platformRepo.branch` | `feature/okta-one-bootstrap` | Write-back branch for `versions.yaml` bumps. Switch to `main` on bootstrap merge. |
| `commonLabels` | platform set | Merged onto every emitted resource. |
| `workflowsUiBase` | `https://workflows.atko.ai` | UI base for GitHub commit-status `target_url`s. |

We do not stamp `workflows.argoproj.io/controller-instanceid` on these templates. The tooling Argo server has no `instanceID` configured, so the UI lists only templates without that label.

## How it's wired

A single ArgoCD `Application` at `k8s/base/argocd/applications/argo-workflows-templates.yaml` consumes this chart. The chart targets `argo-workflows` namespace on the **tooling** cluster (Argo Workflows lives in tooling, not workload clusters).

## Helm-vs-Argo `{{ }}` escape pattern

Argo `ClusterWorkflowTemplate`s use `{{workflow.parameters.x}}` / `{{inputs.parameters.x}}` / `{{steps.x.outputs.parameters.y}}` interpolation — same `{{ }}` syntax as Helm. To stop Helm from trying to render Argo's variables, every Argo expression in this chart's templates is wrapped with the Helm-literal pattern:

```text
{{ `{{workflow.parameters.product}}` }}
```

Helm processes the outer `{{ }}` and emits the backtick-quoted literal, so the on-cluster YAML carries `{{workflow.parameters.product}}` exactly as Argo expects. Edits to these templates should preserve this wrapping for every Argo-side `{{ }}`.

## Onboarding a new product

No chart edits required for new products — the `agents-pipeline-deploy` template already discovers services from each product's `cicd/ci.yaml`, accepts the product slug as a workflow parameter, and constructs all per-product paths (ECR namespace `<product>/<service>`, status-check repo `atko-bt/<product>`) from convention. Adding a new product is a `products.yaml` edit + repo bootstrap; this chart picks it up via the per-product Sensor (rendered by `agents-platform-sensor`).
