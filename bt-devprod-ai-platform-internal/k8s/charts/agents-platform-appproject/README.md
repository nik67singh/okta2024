# agents-platform-appproject

Per-env ArgoCD `AppProject` chart for the `ai-platform-internal` sub-instances on the tooling cluster. One chart instance per env (dev | uat | prod) renders ONE `AppProject` scoped to the corresponding `argocd-<env>` namespace.

Products-driven: `sourceRepos` is built by looping `.Values.products` (loaded from `products.yaml` via multi-source `$values`). Onboarding a new product = ONE entry in `products.yaml` — chart picks up the repo URL on next sync, no AppProject edits required.

## How it's wired

Each env has a small ArgoCD `Application` in `k8s/overlays/tooling/manages-<env>/appproject-app.yaml` that uses multi-source Helm:

- Source 1 (`ref: values`) — repo root, exposes `products.yaml` to source 2
- Source 2 — this chart's path (`k8s/charts/agents-platform-appproject`), with `helm.valueFiles: [$values/products.yaml]` and `helm.valuesObject` setting `env` + `clusterName`

The parent `manages-<env>-app` reconciles the dir; the child `appproject-app` carries sync-wave `-10` so the AppProject exists before any other Application or ApplicationSet in the same bundle (which all reference `project: ai-platform-internal`) starts syncing.

## Values

| Key | Required | Default | Notes |
|-----|----------|---------|-------|
| `env` | yes | _(unset)_ | `dev` \| `uat` \| `prod`. Drives `metadata.namespace` (`argocd-<env>`) and the `argocd-<env>` in-cluster destination entry. |
| `clusterName` | yes | _(unset)_ | Stable name the workload EKS cluster is registered under in the sub-instance (e.g. `platform-pipeline-eks-cluster-dev`). |
| `products` | yes | `[]` | Loaded from `products.yaml`. Only the `repo:` field is consumed by this chart. |
| `sourceRepos` | no | platform repo + Argo Helm + ECR OCI globs | Static base list — per-product repos are appended automatically. |
| `clusterResourceWhitelist` | no | platform-essential set | Cluster-scoped Kinds Apps in the project may create. |
| `namespaceResourceWhitelist` | no | `[{group: '*', kind: '*'}]` | Open by default. |
| `namespaceResourceBlacklist` | no | core `Secret` blocked | Forces ExternalSecret usage; SRE-managed Secrets Manager remains authoritative. |
| `commonLabels` | no | platform set | Merged with `environment: <env>` onto the AppProject metadata. |
| `projectName` | no | `ai-platform-internal` | The AppProject `metadata.name`. |

## Onboarding a new product

1. Add a `- slug:` entry to `products.yaml` at the repo root.
2. Wait for the next sync of each `manages-<env>-app` (`argocd-dev`, `argocd-uat`, `argocd-prod`). The chart re-renders with the new `products` list; ArgoCD updates each AppProject in place — `sourceRepos` gains the new product's GitHub repo URL.

No edits to this chart, no per-env AppProject YAML to touch.

## Anti-pattern this replaces

The pre-refactor `manages-<env>/appproject.yaml` files baked in:

- `https://github.com/atko-bt/okta-one.git` (per-product repo)
- `namespace: 'okta-one'` (per-product namespace destination)

Both are now products-driven (the repo URL via this chart's loop; the namespace via wildcard `namespace: '*'` against the workload cluster). New products land without an AppProject edit.
