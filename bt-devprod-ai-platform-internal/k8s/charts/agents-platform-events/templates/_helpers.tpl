{{/*
Common labels applied to every emitted resource. Pass `.Values` as context.
*/}}
{{- define "agents-platform-events.labels" -}}
{{- range $k, $v := .Values.commonLabels }}
{{ $k }}: {{ $v | quote }}
{{- end -}}
{{- end -}}

{{/*
Whether the product opts in to EventSource subscription. Default true;
override to false in products.yaml during onboarding when the repo's GitHub
App install isn't ready yet.
Usage: {{ include "agents-platform-events.enabled" $product }}
*/}}
{{- define "agents-platform-events.enabled" -}}
{{- $events := default dict .events -}}
{{- $enabled := $events.enabled -}}
{{- if eq (typeOf $enabled) "bool" -}}
{{- ternary "true" "" $enabled -}}
{{- else -}}
true
{{- end -}}
{{- end -}}

{{/*
Parse a products.yaml `repo:` field of shape `<owner>/<name>` and return
the name component (post-slash). Fails if format is unexpected.
Usage: {{ include "agents-platform-events.repoName" $product }}
*/}}
{{- define "agents-platform-events.repoName" -}}
{{- $repo := required (printf "products.yaml entry %q is missing required `repo:` field" .slug) .repo -}}
{{- include "agents-platform-events.repoNameFromCoord" $repo -}}
{{- end -}}

{{/*
Parse a products.yaml `repo:` field and return the owner component
(pre-slash).
Usage: {{ include "agents-platform-events.repoOwner" $product }}
*/}}
{{- define "agents-platform-events.repoOwner" -}}
{{- $repo := required (printf "products.yaml entry %q is missing required `repo:` field" .slug) .repo -}}
{{- include "agents-platform-events.repoOwnerFromCoord" $repo -}}
{{- end -}}

{{/*
Parse a GitHub repo coordinate `<owner>/<name>` and return the owner.
Usage: {{ include "agents-platform-events.repoOwnerFromCoord" "atko-bt/okta-one" }}
*/}}
{{- define "agents-platform-events.repoOwnerFromCoord" -}}
{{- $repo := required "repo coordinate is required" . -}}
{{- $parts := splitList "/" $repo -}}
{{- if ne (len $parts) 2 -}}
{{- fail (printf "malformed repo coordinate %q — expected <owner>/<name>" $repo) -}}
{{- end -}}
{{- index $parts 0 -}}
{{- end -}}

{{/*
Parse a GitHub repo coordinate `<owner>/<name>` and return the name.
Usage: {{ include "agents-platform-events.repoNameFromCoord" "atko-bt/okta-one" }}
*/}}
{{- define "agents-platform-events.repoNameFromCoord" -}}
{{- $repo := required "repo coordinate is required" . -}}
{{- $parts := splitList "/" $repo -}}
{{- if ne (len $parts) 2 -}}
{{- fail (printf "malformed repo coordinate %q — expected <owner>/<name>" $repo) -}}
{{- end -}}
{{- index $parts 1 -}}
{{- end -}}
