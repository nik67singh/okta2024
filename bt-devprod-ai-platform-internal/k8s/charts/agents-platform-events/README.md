# agents-platform-events

Argo Events `EventSource` + GitHub-webhook `ExternalSecret` for the internal AI agent platform. Products-driven — the EventSource's `repositories` list is built by looping `.Values.products` (loaded from `products.yaml` via multi-source `$values`).

## Architecture

- **One** GitHub App for the platform → **one** webhook signing key → **one** EventSource with all products' repos under a single `github-app-events` event.
- Sensors (rendered separately by the `agents-platform-sensor` chart) filter on `body.repository.full_name` to route events to per-product workflows.
- The EventSource and the ExternalSecret both target the `argo-events` namespace on the **tooling** cluster.

## How it's wired

A single ArgoCD `Application` at `k8s/base/argocd/applications/agents-platform-events.yaml` consumes this chart via multi-source Helm:

- Source 1 (`ref: values`) — repo root, exposes `products.yaml` to source 2
- Source 2 — this chart's path (`k8s/charts/agents-platform-events`), with `helm.valueFiles: [$values/products.yaml]`

The chart loops `.Values.products` and emits the EventSource + ExternalSecret. Adding a new product = ONE entry in `products.yaml` — chart picks up the repo on next sync, no EventSource edits required.

## Values

| Key | Default | Notes |
|-----|---------|-------|
| `products` | `[]` | Loaded from `products.yaml`. Each entry's `repo:` (`<owner>/<name>`) feeds the EventSource's `repositories[]`. Per-entry `events.enabled: false` opts out (e.g. during onboarding). |
| `eventSource.url` | `https://argo-events.tooling.atko.ai` | Public URL the GitHub App webhook config points at. Gated on SRE's ingress. |
| `eventSource.endpoint` | `/github` | Path appended to URL. |
| `eventSource.port` | `"12000"` | Webhook receiver port. |
| `eventSource.events` | `[push, pull_request]` | GitHub event types subscribed. |
| `eventSource.replicas` | `1` | Receiver pod replicas. |
| `eventSource.resources` | small | CPU/memory requests/limits. |
| `webhookSecret.k8sSecretName` | `github-webhook-secret` | K8s Secret name materialized in argo-events ns. |
| `webhookSecret.k8sSecretKey` | `secret` | Key the EventSource binds against. |
| `webhookSecret.smKey` | `ai-platform-internal-tooling/argo-events/github-webhook` | AWS Secrets Manager path. Override during SRE rename transition. |
| `webhookSecret.smProperty` | `webhookSecret` | JSON property within the SM secret. |
| `webhookSecret.refreshInterval` | `1h` | ExternalSecret refresh cadence. |
| `webhookSecret.clusterSecretStoreName` | `aws-secrets-manager` | SRE-provisioned ClusterSecretStore. |
| `commonLabels` | platform set | Merged onto every emitted resource. |

## Onboarding a new product

1. Add a `- slug:` entry to `products.yaml` at the repo root.
2. Install the platform's GitHub App on the new repo.
3. Wait for the next sync of the `agents-platform-events` Application — the `repositories[]` list grows with the new repo. Sensors (per-product, rendered by `agents-platform-sensor`) start triggering workflows on push/tag events.

No edits to this chart, no per-env YAML to touch.

## Anti-pattern this replaces

The pre-refactor static files baked in:

- `k8s/base/argo-events/eventsource-github.yaml` — `repositories.names: [okta-one]` hardcoded
- `k8s/base/argo-events/external-secret-github-webhook.yaml` — `key: ai-platform-internal-tooling/github-webhook/okta-one` (per-product SM path used as the platform-shared secret)

Both are now products-driven (the repo list via `.Values.products`; the SM path via configurable `webhookSecret.smKey` defaulting to a platform-scoped path).

## SRE coordination follow-up

The chart defaults `webhookSecret.smKey` to `ai-platform-internal-tooling/argo-events/github-webhook` (matching external's `litellm-external/argo-events/github-webhook` shape). SRE currently has the value at the per-product path `ai-platform-internal-tooling/github-webhook/okta-one`. Either:

- Override `webhookSecret.smKey` in the consuming Application's `valuesObject` to the existing per-product path during transition, OR
- Coordinate with SRE to copy the value to the platform-scoped path and remove the per-product entry.
