{{/*
Release name — set to storybook-pr-{N} by the workflow at install time.
Defaults to .Release.Name so it stays aligned with the actual Helm release.
*/}}
{{- define "storybook-preview.name" -}}
{{- .Values.name | default .Release.Name | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Shared target namespace for all storybook PR releases.
*/}}
{{- define "storybook-preview.namespace" -}}
{{- .Values.namespace | default "okta-one-storybook" }}
{{- end }}

{{/*
Common labels applied to every resource.
*/}}
{{- define "storybook-preview.labels" -}}
app.kubernetes.io/name: {{ include "storybook-preview.name" . }}
app.kubernetes.io/component: storybook
owner: {{ .Values.labels.owner | default "tdi-devprod" }}
environment: {{ .Values.labels.environment | default "dev" }}
{{- end }}

{{/*
Selector labels — minimal set used in Deployment.spec.selector and pod template.
Must remain stable across upgrades for the selector to match existing ReplicaSets.
*/}}
{{- define "storybook-preview.selectorLabels" -}}
app.kubernetes.io/name: {{ include "storybook-preview.name" . }}
app.kubernetes.io/component: storybook
{{- end }}

{{/*
Full image string. image.tag is required — the workflow always passes it.
*/}}
{{- define "storybook-preview.image" -}}
{{- $tag := required "image.tag must be set (workflow passes storybook-pr-{N}-{sha_short})" .Values.image.tag -}}
{{- printf "%s:%s" .Values.image.repository $tag -}}
{{- end }}
