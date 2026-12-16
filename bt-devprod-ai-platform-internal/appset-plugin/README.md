# appset-plugin (internal)

ArgoCD ApplicationSet plugin generator for the internal AI agent platform.
A FastAPI service that responds to plugin generator requests with one row
per service, derived from the product registry (`products.yaml` in this
repo) and each product's `cicd/ci.yaml` (in the product repo).

## Source provenance — fork of `litellm-infra-external`

`main.py`, `Dockerfile`, and `requirements.txt` are copied verbatim from
`litellm-infra-external/appset-plugin/`. The plugin's logic is identical
across the external and internal platforms — what differs is the runtime
configuration (`PLATFORM_REPO`, GitHub App credentials, products list).

**Why fork instead of share the image?** The preferred approach was a
single source of truth in the external repo with cross-account ECR pull
into the internal tooling cluster (Option A on BTDSO-164070). That
required (a) external team to add an ECR repo policy granting our
internal tooling account read access AND (b) DevProd to set up
cross-account image-pull credentials on the internal cluster. Both
require external-team coordination. To unblock the okta-one launch,
this repo took **Option B**: copy the source, build + push the image to
internal-tooling ECR ourselves (`414348678967.dkr.ecr.us-west-2.amazonaws.com/appset-plugin`).

**Future consolidation:** when the external team has bandwidth, switch
this repo to consume the external-published image via cross-account
pull, delete the source files here, and keep this README as the
provenance pointer. Tracked as a follow-up; not blocking the okta-one
launch.

## Building locally

```bash
cd appset-plugin
docker build -t appset-plugin:dev .
docker run --rm -p 8080:8080 \
  -e GITHUB_APP_ID=<app id> \
  -e GITHUB_APP_INSTALLATION_ID=<install id> \
  -e GITHUB_APP_PRIVATE_KEY="$(cat /path/to/key.pem)" \
  -e PLUGIN_TOKEN=$(openssl rand -hex 32) \
  -e PLATFORM_REPO=atko-bt/bt-devprod-ai-platform-internal \
  -e PLATFORM_BRANCH=feature/okta-one-bootstrap \
  appset-plugin:dev
```

## Building + publishing to internal-tooling ECR (manual bootstrap)

Until the Argo Workflows pipeline (BTDSO-164056) can build images
itself, the first publish is manual:

```bash
AWS_PROFILE=okta-bt-bt-sre-platform-tooling \
  aws ecr get-login-password --region us-west-2 \
  | docker login --username AWS --password-stdin \
    414348678967.dkr.ecr.us-west-2.amazonaws.com

docker build \
  -t 414348678967.dkr.ecr.us-west-2.amazonaws.com/appset-plugin:0.1.0 \
  appset-plugin/

docker push \
  414348678967.dkr.ecr.us-west-2.amazonaws.com/appset-plugin:0.1.0
```

ECR repo `appset-plugin` must exist in the tooling account first —
SRE creates it under BTDSO-164057 (Ask: tooling-account ECR repos).

## Configuration (env vars)

Required (sourced from the `appset-plugin` Secret):

| Env var | Source | Purpose |
|---|---|---|
| `GITHUB_APP_ID` | secret key `appID` | GitHub App authentication |
| `GITHUB_APP_INSTALLATION_ID` | secret key `installationID` | GitHub App installation scope |
| `GITHUB_APP_PRIVATE_KEY` | secret key `privateKey` | GitHub App signing key |
| `PLUGIN_TOKEN` | secret key `plugin_token` | HMAC token for AppSet controller auth |

Optional (with defaults):

| Env var | Internal value | Default |
|---|---|---|
| `PLATFORM_REPO` | `atko-bt/bt-devprod-ai-platform-internal` | external repo |
| `PLATFORM_BRANCH` | `main` | `main` |
| `PLATFORM_FALLBACK_BRANCH` | `feature/okta-one-bootstrap` | external fallback |
| `PRODUCTS_YAML_PATH` | `products.yaml` | `products.yaml` |
| `VERSIONS_YAML_PATH` | `versions.yaml` | `versions.yaml` |
| `PRIMARY_BRANCH` | `main` | `main` (per-product override via `primaryBranch:` in products.yaml — no current overrides; every product ships from `main`) |
| `CACHE_TTL_SECONDS` | `60` | `60` |
| `PRODUCTS_CACHE_TTL_SECONDS` | `300` | `300` |

The `REPO` and `FILE_PATH` env vars are LEGACY single-product mode
fallbacks — kept for compatibility with the external repo's older
`ai-agents-services` AppSet. Internal AppSets always pass
`product: <slug>` so the legacy code path is never exercised.

## `bootstrapImageTag` (ApplicationSet safeguard)

Products-mode rows include `bootstrapImageTag` — the initial `image.tag`
helm parameter for brand-new Argo CD Applications. Resolution order:

1. **`versions.yaml` override** (optional) — key `<argoApp>-<env>` or legacy `<argoApp>`
2. **Newest ECR tag** — `DescribeImages` on the workload-account repo, filtered
   to the same SHA regex Image Updater uses (`newest-build` semantics)
3. **Empty** — Application fails helm template until Image Updater or a manual patch

The products-services ApplicationSet templates wire this into
`spec.source.helm.parameters`. `ignoreApplicationDifferences` on
`/spec/source/helm/parameters` lets Image Updater override the live tag
after the first sync without ApplicationSet fighting it.

**Onboard a new service:** no pin required if ECR already has tagged images.
Add a `versions.yaml` pin only when bootstrapping before the first push.

| Env var | Default | Purpose |
|---------|---------|---------|
| `ECR_BOOTSTRAP_ENABLED` | `true` | Set `false` to disable ECR lookups (pin-only mode) |
| `AWS_REGION` | `us-west-2` | ECR API region |
| `WORKLOAD_NONPROD_ACCOUNT_ID` | `814562774165` | dev/uat ECR account |
| `WORKLOAD_PROD_ACCOUNT_ID` | `334360387253` | prod ECR account |
| `ECR_BOOTSTRAP_CACHE_TTL_SECONDS` | `300` | Per-repo ECR tag cache TTL |

Requires Pod Identity: `ai-platform-internal-appset-plugin-tooling` → SA
`appset-plugin` (see `docs/sre-asks/appset-plugin-ecr-bootstrap-pia.md`).

## API surface

- `POST /api/v1/getparams.execute` — ApplicationSet plugin endpoint.
  Reads `input.parameters.product`, fetches the product's `ci.yaml`
  from its repo, returns one row per service.
- `GET /health` — liveness/readiness probe target.

## How ArgoCD AppSets call it

See `k8s/overlays/tooling/manages-{dev,uat}/services-appset.yaml`.

## Tickets

- BTDSO-164070 — initial port + deploy (this PR)
- BTDSO-164068 — register plugin generator with sub-instances
- BTDSO-164048 — parent epic
