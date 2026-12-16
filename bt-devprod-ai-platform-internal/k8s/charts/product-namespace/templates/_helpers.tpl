{{/*
Per-product label set. Pass `dict "Values" .Values "product" $product` as
the context. Emits product-specific labels first (so include + nindent yields
clean output without a leading blank line) followed by the common labels from
.Values.commonLabels.
*/}}
{{- define "product-namespace.productLabels" -}}
product: {{ .product.slug | quote }}
app.kubernetes.io/name: {{ .product.slug | quote }}
{{- range $k, $v := .Values.commonLabels }}
{{ $k }}: {{ $v | quote }}
{{- end -}}
{{- end -}}

{{/*
Resolve a product's namespace name. Defaults to the slug when `namespace` is
unset on the product entry.
Usage: {{ include "product-namespace.namespace" $product }}
*/}}
{{- define "product-namespace.namespace" -}}
{{- .namespace | default .slug -}}
{{- end -}}

{{/*
Validate that .Values.env is a non-empty, recognized environment. Helm chart
templating is silent on missing values; surface the failure loudly so a
mis-rendered Application fails fast at sync time rather than silently
deploying wrong-env quotas.
*/}}
{{- define "product-namespace.validateEnv" -}}
{{- $env := .Values.env -}}
{{- if not $env -}}
{{- fail "ERROR: .Values.env is required (dev | uat | prod). Set it via the Application's valuesObject." -}}
{{- end -}}
{{- if not (has $env (list "dev" "uat" "prod")) -}}
{{- fail (printf "ERROR: .Values.env=%q is not a recognized environment. Must be one of: dev, uat, prod." $env) -}}
{{- end -}}
{{- end -}}
