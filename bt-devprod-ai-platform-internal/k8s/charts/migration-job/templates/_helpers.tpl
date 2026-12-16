{{- define "migration-job.name" -}}
{{- .Values.name | default .Release.Name | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "migration-job.labels" -}}
app.kubernetes.io/name: {{ include "migration-job.name" . }}
app.kubernetes.io/part-of: ai-platform-internal
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- with .Values.labels }}
{{ toYaml . }}
{{- end }}
{{- end }}
