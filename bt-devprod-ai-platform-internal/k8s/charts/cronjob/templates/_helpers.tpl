{{/*
Expand name: fullnameOverride, else name (app identifier), else default.
*/}}
{{- define "cronjob.name" -}}
{{- .Values.fullnameOverride | default .Values.name | default "cronjob" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Namespace: from values.namespace, else values.name, else default.
*/}}
{{- define "cronjob.namespace" -}}
{{- .Values.namespace | default .Values.name | default "cronjob" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Labels used by all resources.
*/}}
{{- define "cronjob.labels" -}}
app.kubernetes.io/name: {{ include "cronjob.name" . }}
app.kubernetes.io/component: cronjob
app.kubernetes.io/version: {{ .Values.appVersion | default "1.0.0" | quote }}
product: {{ .Values.product | default (include "cronjob.namespace" .) }}
owner: {{ .Values.labels.owner | default "tdi-devprod" }}
environment: {{ .Values.labels.environment | default "prod" }}
{{- end }}

{{/*
Selector labels for a specific job (pass the job dict as context).
*/}}
{{- define "cronjob.selectorLabels" -}}
app.kubernetes.io/name: {{ include "cronjob.name" .root }}
app.kubernetes.io/component: cronjob
task: {{ .job.name }}
{{- end }}

{{/*
Full image string for a job. Pass a dict: {root: $, job: .}
Falls back to the chart-level image when the job sets no override. Uses
`dig` (not chained field access) because a job entry with no `image:` key
at all makes `.job.image` nil, and Go templates error on `.repository` off
a nil interface.
*/}}
{{- define "cronjob.image" -}}
{{- $repository := dig "image" "repository" .root.Values.image.repository .job -}}
{{- $tag := dig "image" "tag" .root.Values.image.tag .job -}}
{{- if $tag }}
{{- printf "%s:%s" $repository $tag }}
{{- else }}
{{- printf "%s:latest" $repository }}
{{- end }}
{{- end }}
