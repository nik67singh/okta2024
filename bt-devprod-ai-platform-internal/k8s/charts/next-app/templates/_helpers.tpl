{{/*
Expand name: fullnameOverride, else name (set by appset-plugin from
products.yaml + ci.yaml).
*/}}
{{- define "next-app.name" -}}
{{- .Values.fullnameOverride | default .Values.name | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Namespace: from values.namespace (= product slug from products.yaml), else
values.name. Should always be set explicitly by the appset-plugin.
*/}}
{{- define "next-app.namespace" -}}
{{- .Values.namespace | default .Values.name | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Labels used by all resources.
*/}}
{{- define "next-app.labels" -}}
app.kubernetes.io/name: {{ include "next-app.name" . }}
app.kubernetes.io/component: frontend
app.kubernetes.io/version: {{ .Values.appVersion | default "1.0.0" | quote }}
owner: {{ .Values.labels.owner | default "tdi-architecture" }}
environment: {{ .Values.labels.environment | default "prod" }}
{{- end }}

{{/*
Labels for namespace-scoped shared resources (NetworkPolicies, PeerAuthentications).
Must NOT carry service-specific identifiers — see ai-agent chart _helpers.tpl for
the full rationale.
*/}}
{{- define "next-app.nsLabels" -}}
app.kubernetes.io/part-of: ai-platform-internal
product: {{ .Values.product | default (include "next-app.namespace" .) }}
owner: {{ .Values.labels.owner | default "tdi-architecture" }}
environment: {{ .Values.labels.environment | default "prod" }}
{{- end }}

{{/*
Selector labels for deployment/pods.
*/}}
{{- define "next-app.selectorLabels" -}}
app.kubernetes.io/name: {{ include "next-app.name" . }}
app.kubernetes.io/component: frontend
{{- end }}

{{/*
Full image string.
*/}}
{{- define "next-app.image" -}}
{{- $tag := required "image.tag must be set (Argo CD Image Updater helm parameter)" .Values.image.tag -}}
{{- printf "%s:%s" .Values.image.repository $tag -}}
{{- end }}
