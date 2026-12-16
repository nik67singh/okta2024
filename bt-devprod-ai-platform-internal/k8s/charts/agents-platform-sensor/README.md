# agents-platform-sensor

Generic, products-driven Helm chart that emits one Argo Events `Sensor` per
product registered in `products.yaml`. Adding a new product = ONE entry in
`products.yaml` — chart picks it up on the next sync.

## What's rendered

Per product (where `sensor.enabled` is not explicitly false):

| Resource | Purpose |
|---|---|
| `Sensor <slug>-push` (in `argo-events` ns) | Filters GitHub push events for the product's repo + branch convention. Triggers `agents-pipeline-deploy` Workflow with product slug + repo URL injected. |

PR Sensors (`sensor-pr.yaml`) — repo cardinality:

| Repo shape | Sensor | Dispatches |
|---|---|---|
| One enabled product per GitHub repo | `<slug>-pr` | `agents-pipeline-pr` directly |
| Two+ enabled products share a repo | `<rootSlug>-pr` (e.g. `okta-one-pr`) | `agents-pipeline-pr-router` → `<rootSlug>-pr-dispatch-*` → submits `<slug>-ci-pr-*` only for touched products |

Push path filtering uses commit file lists in the webhook. PR path filtering uses the router's paginated GitHub Pulls Files API call (`/pulls/{n}/files`).

## Branch/tag detection

Matches `agents-pipeline-deploy`'s `detect-environment` step:

| Git ref | Environment |
|---|---|
| `refs/heads/<primaryBranch>` (default `main`; per-product override) | dev |
| `refs/tags/vMAJOR.MINOR.PATCH-rcN` | uat |
| `refs/tags/vMAJOR.MINOR.PATCH` (no `-rc`) | prod |

Repo filter (`body.repository.full_name`) prevents cross-product tag
collisions when two products both push `v1.0.0` on the same day.

## products.yaml fields consumed

```yaml
products:
  - slug: okta-one
    repo: atko-bt/okta-one        # required — GitHub repo owner/name
    primaryBranch: main           # optional — defaults to chart-level `main`
    sensor:                       # optional — fine-grained per-product control
      enabled: true               # default true; set false to disable Sensor
      workflowTemplate: agents-pipeline-deploy   # rare override
```

Other `products.yaml` fields (namespace, quotas, accountIds, etc.) are
ignored by this chart — those are consumed by `product-namespace` and
the AppSet plugin instead.

## How ArgoCD consumes this

Multi-source Application — same shape as the `product-namespace` chart:

```yaml
spec:
  sources:
    - repoURL: https://github.com/atko-bt/bt-devprod-ai-platform-internal.git
      targetRevision: feature/okta-one-bootstrap
      ref: values
    - repoURL: https://github.com/atko-bt/bt-devprod-ai-platform-internal.git
      targetRevision: feature/okta-one-bootstrap
      path: k8s/charts/agents-platform-sensor
      helm:
        valueFiles:
          - $values/products.yaml
```

Renders all products' Sensors in one pass. The Application is at
`k8s/base/argocd/applications/agents-platform-sensor.yaml` and gets
synced by the main argocd's root-app on the tooling cluster.

## Local rendering (smoke test)

```bash
helm template test k8s/charts/agents-platform-sensor \
  -f products.yaml
```

Renders push Sensors for every enabled product plus PR Sensors (standalone
or shared-repo router — see table above). For `okta-one` + `okta-one-studio`
on the same repo, expect **one** PR Sensor (`okta-one-pr`) and **two**
push Sensors.

## Tickets

- BTDSO-164056 — initial authoring (this PR)
- BTDSO-164048 — parent epic
