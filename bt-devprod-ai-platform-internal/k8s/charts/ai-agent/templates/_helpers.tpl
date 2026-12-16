{{/*
Expand name: fullnameOverride, else name (app identifier), else default.
*/}}
{{- define "ai-agent.name" -}}
{{- .Values.fullnameOverride | default .Values.name | default "ai-agents" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Namespace: from values.namespace, else values.name, else default.
*/}}
{{- define "ai-agent.namespace" -}}
{{- .Values.namespace | default .Values.name | default "ai-agents" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Labels used by all resources.

The `product` label is set on every chart resource so Loki / Grafana / DORA
dashboards can filter by product across multiple agent products on the
platform without name-collision in metric series. Falls back to the
namespace as a sensible default; the AppSet should always set
`.Values.product` explicitly per product.
*/}}
{{- define "ai-agent.labels" -}}
app.kubernetes.io/name: {{ include "ai-agent.name" . }}
app.kubernetes.io/component: agent
app.kubernetes.io/version: {{ .Values.appVersion | default "1.0.0" | quote }}
product: {{ .Values.product | default (include "ai-agent.namespace" .) }}
owner: {{ .Values.labels.owner | default "tdi-architecture" }}
environment: {{ .Values.labels.environment | default "prod" }}
{{- end }}

{{/*
Labels for namespace-scoped shared resources (NetworkPolicies, PeerAuthentications).
These resources are rendered by every service chart in the namespace, so they
must NOT carry service-specific identifiers (name, component) — otherwise each
service's ArgoCD Application fights SSA ownership over the same resource.
Only product/owner/environment are stable across all services in the namespace.
*/}}
{{- define "ai-agent.nsLabels" -}}
app.kubernetes.io/part-of: ai-platform-internal
product: {{ .Values.product | default (include "ai-agent.namespace" .) }}
owner: {{ .Values.labels.owner | default "tdi-architecture" }}
environment: {{ .Values.labels.environment | default "prod" }}
{{- end }}

{{/*
ServiceAccount name: explicit .Values.serviceAccountName when set, else this
release's own `<name>-sa`. An explicit value means the pod runs under a
ServiceAccount owned by a DIFFERENT release, so serviceaccount.yaml renders
nothing and the SA must already exist.
*/}}
{{- define "ai-agent.serviceAccountName" -}}
{{- .Values.serviceAccountName | default (printf "%s-sa" (include "ai-agent.name" .)) }}
{{- end }}

{{/*
Selector labels for deployment/pods.
*/}}
{{- define "ai-agent.selectorLabels" -}}
app.kubernetes.io/name: {{ include "ai-agent.name" . }}
app.kubernetes.io/component: agent
{{- end }}

{{/*
Full image string.
*/}}
{{- define "ai-agent.image" -}}
{{- $tag := required "image.tag must be set (Argo CD Image Updater helm parameter)" .Values.image.tag -}}
{{- printf "%s:%s" .Values.image.repository $tag -}}
{{- end }}
