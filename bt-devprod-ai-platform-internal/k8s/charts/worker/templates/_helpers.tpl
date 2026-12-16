{{/*
Expand name: fullnameOverride, else name (app identifier), else default.
*/}}
{{- define "worker.name" -}}
{{- .Values.fullnameOverride | default .Values.name | default "worker" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Namespace: from values.namespace, else values.name, else default.
*/}}
{{- define "worker.namespace" -}}
{{- .Values.namespace | default .Values.name | default "worker" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Labels used by all resources.
*/}}
{{- define "worker.labels" -}}
app.kubernetes.io/name: {{ include "worker.name" . }}
app.kubernetes.io/component: worker
app.kubernetes.io/version: {{ .Values.appVersion | default "1.0.0" | quote }}
product: {{ .Values.product | default (include "worker.namespace" .) }}
owner: {{ .Values.labels.owner | default "tdi-devprod" }}
environment: {{ .Values.labels.environment | default "prod" }}
{{- end }}

{{/*
Selector labels for deployment/pods.
*/}}
{{- define "worker.selectorLabels" -}}
app.kubernetes.io/name: {{ include "worker.name" . }}
app.kubernetes.io/component: worker
{{- end }}

{{/*
Full image string.
*/}}
{{- define "worker.image" -}}
{{- $tag := required "image.tag must be set (Argo CD Image Updater helm parameter)" .Values.image.tag -}}
{{- printf "%s:%s" .Values.image.repository $tag -}}
{{- end }}
