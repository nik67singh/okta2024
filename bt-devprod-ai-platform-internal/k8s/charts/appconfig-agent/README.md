# appconfig-agent (Helm library chart)

Defines the **AWS AppConfig Agent sidecar once**, as a Helm *library* chart, so
every consumer imports the same primitive instead of hand-rolling it. Part of
epic [DPE-437](https://oktainc.atlassian.net/browse/DPE-437) (DPE-447).

The agent polls AWS AppConfig and serves the currently-deployed feature flags
over HTTP at `localhost:2772`. Application code reads the local sidecar — no AWS
SDK and no credentials in the app:

```
GET http://localhost:2772/applications/<application>/environments/<environment>/configurations/<configuration>
```

## Consumers

- `ai-agent`, `next-app` (this repo, DPE-447) — via a `file://` dependency.
- `rag-platform` (DPE-456), `mcp-service` (DPE-458) — cross-repo, via the
  OCI-published `helm/appconfig-agent`.

## Named templates

| Template | Emits | Include under | Notes |
|----------|-------|---------------|-------|
| `appconfig-agent.container` | sidecar container list item | pod spec `containers:` (`nindent 8`) | port 2772, emptyDir cache mount, hardened securityContext |
| `appconfig-agent.volume` | `emptyDir` cache volume list item | pod spec `volumes:` (`nindent 8`) | `appconfig-agent-cache` |
| `appconfig-agent.egress` | NetworkPolicy egress rule (443) | an `egress:` list | **only** for charts that own their NetworkPolicy; on this platform `product-namespace` already allows 443 egress namespace-wide, so `ai-agent`/`next-app` don't need it |

All are rendered by the consumer only when `.Values.appconfig.enabled` is true.

## Values contract (define in the CONSUMING chart's `values.yaml`)

A library chart's own `values.yaml` is not merged into the parent — the consumer
supplies these:

| Value | Source | Description |
|-------|--------|-------------|
| `appconfig.enabled` | AppSet-plugin (per-service opt-in) | Gate. Default `false` = no sidecar, no change. |
| `appconfig.application` | `products.yaml` `appconfig.application` | AppConfig Application name. |
| `appconfig.environment` | AppSet env | `dev` / `uat` / `prod`. |
| `appconfig.configuration` | `products.yaml` `appconfig.profiles.flags` | Configuration Profile name. |
| `appconfig.region` | default `us-west-2` | AWS region. |
| `appconfigAgent.image.repository` | default `public.ecr.aws/aws-appconfig/aws-appconfig-agent` | Kyverno `restrict-image-registries` allows `public.ecr.aws`. |
| `appconfigAgent.image.tag` | default `"2.0"` | Agent image tag. |
| `appconfigAgent.resources` | optional | Overrides the default `25m/64Mi` → `100m/128Mi`. |

## Usage (consuming chart)

`Chart.yaml`:

```yaml
dependencies:
  - name: appconfig-agent
    version: "1.0.0"
    repository: "file://../appconfig-agent"   # cross-repo: oci://<tooling-ecr>/helm
    condition: appconfig.enabled
```

Pod spec (`deployment.yaml`):

```yaml
containers:
  - name: {{ include "<chart>.name" . }}
    # ...
  {{- if .Values.appconfig.enabled }}
  {{- include "appconfig-agent.container" . | nindent 8 }}
  {{- end }}
volumes:
  {{- if .Values.appconfig.enabled }}
  {{- include "appconfig-agent.volume" . | nindent 8 }}
  {{- end }}
```

## App-code responsibility

Application code must read `localhost:2772` with **safe defaults** if the agent
isn't ready yet (treat a failed/slow fetch as "flag off" or last-known value).
Flag *evaluation* lives in the product's own code — out of scope for this chart.
