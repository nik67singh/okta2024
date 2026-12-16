# product-namespace

Generic, products-driven Helm chart that renders **every** onboarded product's
platform-level resources (Namespace, LimitRange, ResourceQuota) for a given
environment. One chart instance per env covers all products simultaneously —
adding a new product to `products.yaml` is the only YAML edit required.

## Why a chart, not per-product directories?

Earlier iteration of this repo had `k8s/base/apps/<product>/` directories with
hardcoded namespace + quota values copied from `products.yaml`. That pattern:

- Duplicated quota values across `products.yaml` and the per-product YAML
- Required a new directory + 4 files per product onboarding
- Could drift if `products.yaml` was updated but per-product YAML wasn't

This chart replaces that pattern with: read `products.yaml` directly via
ArgoCD's multi-source Helm setup, loop over every entry in the chart's
templates, and emit one set of resources per (product, env) pair.

## What's rendered

| Template | Resource | Notes |
|---|---|---|
| `namespace.yaml` | `Namespace` (per product) | Labels: `agents-platform: "true"`, `istio-injection: enabled`, `product: <slug>`. Sync wave -3. |
| `limit-range.yaml` | `LimitRange` (per product) | Container-level safety net defaults from chart `values.yaml`. Env-agnostic. Sync wave -2. |
| `resource-quota.yaml` | `ResourceQuota` (per product) | Pulled from `products.yaml`'s `quotas.<env>` block. Skipped if no quotas for that env. Sync wave -2. |

## Inputs

```yaml
# Set per-Application via valuesObject:
env: dev | uat | prod    # required

# Loaded from products.yaml at render time via $values reference:
products:
  - slug: okta-one
    namespace: okta-one         # optional — defaults to slug
    quotas:
      dev:  { requests: {...}, limits: {...}, pods: ... }
      uat:  { ... }
      prod: { ... }
    # other products.yaml fields are ignored by this chart but allowed
```

The chart **validates** `env` is set and is one of `dev`, `uat`, `prod`.
Missing or invalid `env` triggers a Helm template `fail`, surfacing the
problem at sync time rather than silently deploying wrong values.

## Local rendering (smoke test)

```bash
# Render with the actual products.yaml
helm template test k8s/charts/product-namespace \
  -f products.yaml \
  --set env=dev

# Or pass an inline product
helm template test k8s/charts/product-namespace \
  --set env=dev \
  --set 'products[0].slug=test' \
  --set 'products[0].quotas.dev.requests.cpu=10' \
  --set 'products[0].quotas.dev.requests.memory=20Gi' \
  --set 'products[0].quotas.dev.limits.cpu=20' \
  --set 'products[0].quotas.dev.limits.memory=40Gi' \
  --set 'products[0].quotas.dev.pods=50'
```

## How ArgoCD consumes this

The Application uses a multi-source spec so the chart can read
`products.yaml` from the repo root while pointing at the chart subdirectory:

```yaml
spec:
  sources:
    - repoURL: https://github.com/atko-bt/bt-devprod-ai-platform-internal.git
      targetRevision: feature/okta-one-bootstrap
      ref: values
    - repoURL: https://github.com/atko-bt/bt-devprod-ai-platform-internal.git
      targetRevision: feature/okta-one-bootstrap
      path: k8s/charts/product-namespace
      helm:
        valueFiles:
          - $values/products.yaml
        valuesObject:
          env: dev
```

See `k8s/overlays/tooling/manages-{dev,uat}/product-namespace-app.yaml` for
the full per-env Application manifests.

## Tickets

- BTDSO-164055 — initial authoring (this PR)
- BTDSO-164048 — parent epic
