{{- /*
=============================================================================
appconfig-agent — shared library chart (named templates)
=============================================================================
The AWS AppConfig Agent runs as a sidecar that polls AppConfig and serves the
currently-deployed flags over HTTP at localhost:2772. App code reads the local
sidecar (no AWS SDK, no credentials in the app):

    GET http://localhost:2772/applications/<application>/environments/<environment>/configurations/<configuration>

Consuming charts (ai-agent, next-app, rag-platform, mcp-service) render these
templates ONLY when `.Values.appconfig.enabled` is true, so products that don't
use flags get zero change.

Values contract (defined in the CONSUMING chart's values.yaml — a library
chart's own values.yaml is not merged into the parent):

    appconfig:
      enabled: false            # gate; AppSet-plugin sets true per service opt-in
      application: ""           # AppConfig Application name  (products.yaml)
      environment: ""           # dev | uat | prod            (AppSet env)
      configuration: ""         # Configuration Profile name  (products.yaml)
      region: us-west-2
    appconfigAgent:
      image:
        repository: public.ecr.aws/aws-appconfig/aws-appconfig-agent
        tag: "2.x"   # AWS ECR Public floating minor; tag "2.0" does not exist
      resources: {...}          # optional override

Runtime env note: the agent's own recognized configuration vars are
SERVICE_REGION, PREFETCH_LIST (App:Env:Profile), and BACKUP_DIRECTORY.
APPLICATION / ENVIRONMENT / CONFIGURATION / AWS_REGION are ALSO exposed as
discrete vars for app-code/debug convenience (harmless if unread). Exact agent
tuning is validated on the okta-one-studio pilot (DPE-461) once SRE AppConfig
infra + workload IAM land.
*/ -}}

{{- /*
appconfig-agent.container — the sidecar container list item.
Include under a pod spec `containers:` with `nindent 8`, guarded by the caller
on `.Values.appconfig.enabled`.
*/ -}}
{{- define "appconfig-agent.container" -}}
- name: appconfig-agent
  image: "{{ .Values.appconfigAgent.image.repository | default "public.ecr.aws/aws-appconfig/aws-appconfig-agent" }}:{{ .Values.appconfigAgent.image.tag | default "2.x" }}"
  imagePullPolicy: {{ .Values.appconfigAgent.image.pullPolicy | default "IfNotPresent" }}
  env:
    # Region the agent uses for AppConfig API calls.
    - name: SERVICE_REGION
      value: {{ .Values.appconfig.region | default "us-west-2" | quote }}
    - name: AWS_REGION
      value: {{ .Values.appconfig.region | default "us-west-2" | quote }}
    # Warm + scope the local cache to this product's flag profile at startup.
    # AWS EKS/ECS agent env var is PREFETCH_LIST (not PRELOAD_CONFIGURATIONS).
    # Without this, the agent only calls AppConfig on first localhost:2772 request.
    - name: PREFETCH_LIST
      value: {{ printf "%s:%s:%s" .Values.appconfig.application .Values.appconfig.environment .Values.appconfig.configuration | quote }}
    # Filesystem cache backup (emptyDir below) so the agent can serve last-known
    # flags across brief AppConfig unavailability.
    - name: BACKUP_DIRECTORY
      value: /tmp/appconfig-cache
    # Discrete names for app-code convenience when building the localhost:2772 path.
    - name: APPLICATION
      value: {{ .Values.appconfig.application | quote }}
    - name: ENVIRONMENT
      value: {{ .Values.appconfig.environment | quote }}
    - name: CONFIGURATION
      value: {{ .Values.appconfig.configuration | quote }}
  ports:
    - name: appconfig
      containerPort: 2772
      protocol: TCP
  volumeMounts:
    - name: appconfig-agent-cache
      mountPath: /tmp/appconfig-cache
  resources:
    {{- if .Values.appconfigAgent.resources }}
    {{- toYaml .Values.appconfigAgent.resources | nindent 4 }}
    {{- else }}
    requests:
      cpu: 25m
      memory: 64Mi
    limits:
      cpu: 100m
      memory: 128Mi
    {{- end }}
  securityContext:
    allowPrivilegeEscalation: false
    capabilities:
      drop: [ALL]
    readOnlyRootFilesystem: false
    runAsNonRoot: true
    runAsUser: 1000
    runAsGroup: 1000
{{- end -}}

{{- /*
appconfig-agent.appEnv — env vars for the APPLICATION container (not the
sidecar) so the in-app flag client (DPE-440) can build the agent URL path
without per-service config. Include under the main container's `env:` list
with `nindent 12`, guarded by the caller on `.Values.appconfig.enabled`.
*/ -}}
{{- define "appconfig-agent.appEnv" -}}
- name: APPCONFIG_APPLICATION
  value: {{ .Values.appconfig.application | quote }}
- name: APPCONFIG_ENVIRONMENT
  value: {{ .Values.appconfig.environment | quote }}
- name: APPCONFIG_CONFIGURATION
  value: {{ .Values.appconfig.configuration | quote }}
- name: APPCONFIG_AGENT_URL
  value: "http://localhost:2772"
{{- end -}}

{{- /*
appconfig-agent.volume — the emptyDir cache volume list item.
Include under a pod spec `volumes:` with `nindent 8`, guarded by the caller.
*/ -}}
{{- define "appconfig-agent.volume" -}}
- name: appconfig-agent-cache
  emptyDir: {}
{{- end -}}

{{- /*
appconfig-agent.egress — a NetworkPolicy egress rule allowing HTTPS (443) to the
AWS AppConfig API. Only for charts that render their OWN NetworkPolicy (e.g. the
cross-repo rag-platform / mcp-service consumers). On this platform the
product-namespace chart already renders a namespace-wide allow-egress-https
(443/TCP) rule, so ai-agent / next-app do NOT need this. Include under an
`egress:` list with the appropriate nindent, guarded by the caller.
*/ -}}
{{- define "appconfig-agent.egress" -}}
# AppConfig Agent → AWS AppConfig API (HTTPS).
- ports:
    - port: 443
      protocol: TCP
{{- end -}}
