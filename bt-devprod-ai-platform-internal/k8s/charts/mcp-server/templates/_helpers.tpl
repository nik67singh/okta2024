{{/*
Expand name: fullnameOverride, else name (app identifier), else default.
*/}}
{{- define "mcp-server.name" -}}
{{- .Values.fullnameOverride | default .Values.name | default "mcp-server" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Namespace: from values.namespace, else values.name, else default.
*/}}
{{- define "mcp-server.namespace" -}}
{{- .Values.namespace | default .Values.name | default "mcp-server" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Labels used by all resources.
*/}}
{{- define "mcp-server.labels" -}}
app.kubernetes.io/name: {{ include "mcp-server.name" . }}
app.kubernetes.io/component: mcp-server
app.kubernetes.io/version: {{ .Values.appVersion | default "1.0.0" | quote }}
product: {{ .Values.product | default (include "mcp-server.namespace" .) }}
owner: {{ .Values.labels.owner | default "tdi-architecture" }}
environment: {{ .Values.labels.environment | default "prod" }}
{{- end }}

{{/*
Selector labels for deployment/pods.
*/}}
{{- define "mcp-server.selectorLabels" -}}
app.kubernetes.io/name: {{ include "mcp-server.name" . }}
app.kubernetes.io/component: mcp-server
{{- end }}

{{/*
Full image string.
*/}}
{{- define "mcp-server.image" -}}
{{- if .Values.image.tag }}
{{- printf "%s:%s" .Values.image.repository .Values.image.tag }}
{{- else }}
{{- printf "%s:latest" .Values.image.repository }}
{{- end }}
{{- end }}
