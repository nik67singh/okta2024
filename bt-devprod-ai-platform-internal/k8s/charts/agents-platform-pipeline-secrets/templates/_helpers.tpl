{{/*
Common labels applied to every emitted resource. Pass `.Values` as context.
*/}}
{{- define "agents-platform-pipeline-secrets.labels" -}}
{{- range $k, $v := .Values.commonLabels }}
{{ $k }}: {{ $v | quote }}
{{- end -}}
{{- end -}}

{{/*
Whether the product opts in to per-product Slack webhook materialization.
Default true; override to false in products.yaml during onboarding when the
product's Slack channel/webhook hasn't been created yet.
Usage: {{ include "agents-platform-pipeline-secrets.slackEnabled" $product }}
*/}}
{{- define "agents-platform-pipeline-secrets.slackEnabled" -}}
{{- $slack := default dict .slack -}}
{{- $enabled := $slack.enabled -}}
{{- if eq (typeOf $enabled) "bool" -}}
{{- ternary "true" "" $enabled -}}
{{- else -}}
true
{{- end -}}
{{- end -}}

{{/*
SM/K8s Secret slug for a product's Slack deploy webhook. Defaults to the
product slug. Override via products.yaml `slack.webhookSlug` when multiple
products share one channel / SM secret (e.g. okta-one-studio → okta-one).
Only the owner entry (slug == webhookSlug) materializes the ExternalSecret.
Usage: {{ include "agents-platform-pipeline-secrets.slackWebhookSlug" $product }}
*/}}
{{- define "agents-platform-pipeline-secrets.slackWebhookSlug" -}}
{{- $slack := default dict .slack -}}
{{- $slug := required (printf "products.yaml entry is missing required `slug:` field") .slug -}}
{{- $slack.webhookSlug | default $slug -}}
{{- end -}}
