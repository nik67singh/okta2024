{{/*
Validate that .Values.env is a non-empty, recognized environment. Helm chart
templating is silent on missing values; surface failure loudly so a
mis-rendered Application fails fast at sync time rather than silently
deploying an AppProject into the wrong sub-instance namespace.
*/}}
{{- define "agents-platform-appproject.validateEnv" -}}
{{- $env := .Values.env -}}
{{- if not $env -}}
{{- fail "ERROR: .Values.env is required (dev | uat | prod). Set it via the Application's valuesObject." -}}
{{- end -}}
{{- if not (has $env (list "dev" "uat" "prod")) -}}
{{- fail (printf "ERROR: .Values.env=%q is not a recognized environment. Must be one of: dev, uat, prod." $env) -}}
{{- end -}}
{{- end -}}

{{/*
Validate that .Values.clusterName is set. Required for the workload-cluster
destination — without it, the AppProject would allow Apps to target any
cluster registered with the sub-instance, undermining the
project-as-blast-radius-boundary pattern.
*/}}
{{- define "agents-platform-appproject.validateClusterName" -}}
{{- if not .Values.clusterName -}}
{{- fail "ERROR: .Values.clusterName is required. Set it via the Application's valuesObject (e.g., platform-pipeline-eks-cluster-dev)." -}}
{{- end -}}
{{- end -}}

{{/*
Common labels applied to every AppProject. Pass `.Values` as the context.
Includes `environment: <env>` derived from .Values.env.
*/}}
{{- define "agents-platform-appproject.labels" -}}
environment: {{ .Values.env | quote }}
{{- range $k, $v := .Values.commonLabels }}
{{ $k }}: {{ $v | quote }}
{{- end -}}
{{- end -}}
