# Platform Runbooks (SRE ↔ DevProd)

Shared troubleshooting runbooks for the **external** and **internal** AI-agent platforms,
covering the platform / CI-CD plane (GitOps, CI/CD pipeline, progressive delivery,
secrets, nodes). Audience: SRE and DevProd on-call.

## Blend / distinction policy

The two platforms are ~80% architectural mirrors, so we maintain **one blended runbook per
issue**, not two parallel sets:

- **Parameter differences** (accounts, kubectl aliases, SM prefixes, branches) live once in
  [`platform-parameters.md`](./platform-parameters.md) and are referenced by placeholder.
- **Ownership differences** are stated in each runbook's *Ownership & triage banner*
  (SRE vs DevProd vs shared).
- **Behavioral differences** (WAF, canary analysis, postsync tag deletion) get an explicit
  *Platform variants* section. The one genuinely external-only runbook is RB‑09 (WAF);
  internal carries a short stub there.

Author new runbooks from [`_TEMPLATE.md`](./_TEMPLATE.md). Filenames are kebab-case and
**symptom-first** (what the operator sees), not cause-first. Runbooks are filed by severity:
P0 in [`p0/`](./p0), P1 in [`p1/`](./p1); shared docs (`_TEMPLATE.md`, `platform-parameters.md`,
this index) stay at the root.

> **Before you run any `kubectl --context k-*-*` command:** those `k-<platform>-<env>` aliases are a
> local kubeconfig convention you create yourself — they may not exist on your machine. See
> [`platform-parameters.md` → Setting up the `k-<platform>-<env>` aliases](./platform-parameters.md#setting-up-the-k-platform-env-aliases).

## Catalog

Severity = likelihood of paging in prod × blast radius × cross-team ambiguity.
Owner = who fixes it (most are shared triage → handoff).

### P0 — production-critical

| ID | Runbook | Plane | Platforms | Owner | Status |
|---|---|---|---|---|---|
| RB‑01 | [ArgoCD sub-instance can't reach workload cluster](./p0/argocd-subinstance-cannot-reach-workload-cluster.md) | GitOps | both | shared | Authored |
| RB‑02 | [ApplicationSet generates no Applications](./p0/applicationset-generates-no-applications.md) | GitOps | both | DevProd | Authored |
| RB‑03 | [Images build but never deploy (Image Updater)](./p0/image-updater-images-not-deploying.md) | GitOps | both | shared | Authored |
| RB‑04 | [Pipeline hangs on wait-for-sync / Image Updater race](./p0/pipeline-wait-for-sync-image-updater-race.md) | CI/CD | both | DevProd | Authored |
| RB‑05 | [ExternalSecret not syncing](./p0/externalsecret-not-syncing.md) | Secrets | both | shared | Authored |
| RB‑06 | [Karpenter not provisioning — pods Pending](./p0/karpenter-pods-pending-not-provisioning.md) | Nodes | both | shared | Authored |
| RB‑07 | [Bad deploy at 100% with no auto-rollback (analysis disabled)](./p0/rollout-no-autorollback-analysis-disabled.md) | Delivery | both | DevProd | Authored |
| RB‑08 | [Canary aborted by analysis](./p0/canary-aborted-by-analysis.md) | Delivery | external (UAT/prod legacy) | shared | Authored |
| RB‑09 | [WAF default-block lockout](./p0/waf-default-block-lockout.md) | Ingress | external only | shared | Authored |
| RB‑10 | [Istio 503 (NR/UF/UC) & mTLS failures](./p0/istio-503-and-mtls-failures.md) | Delivery | both | shared | Authored |

### P1 — common, high-impact

| ID | Runbook | Plane | Platforms | Owner | Status |
|---|---|---|---|---|---|
| RB‑11 | [Push/PR triggers no pipeline](./p1/push-pr-triggers-no-pipeline.md) | CI/CD | both | shared | Authored |
| RB‑12 | [Pipeline deploys to wrong / "unknown" environment](./p1/pipeline-wrong-or-unknown-environment.md) | CI/CD | both | DevProd | Authored |
| RB‑13 | [DB migration step failure blocks backend](./p1/db-migration-step-failure.md) | CI/CD | both | shared | Authored |
| RB‑14 | [Cross-account IAM failure in Workflows](./p1/workflow-cross-account-iam-failure.md) | CI/CD | both | shared | Authored |
| RB‑15 | [Feature-branch pinning stale / deleted](./p1/gitops-feature-branch-pinning.md) | GitOps | both | DevProd | Authored |
| RB‑16 | [Kyverno blocks ArgoCD wildcard RBAC](./p1/kyverno-blocks-argocd-rbac.md) | GitOps | internal | shared | Authored |
| RB‑17 | [Karpenter node not joining (CNI startup taint)](./p1/karpenter-node-not-joining-cni-taint.md) | Nodes | both | SRE | Authored |
| RB‑18 | [Secret rotation not picked up (1h refresh)](./p1/secret-rotation-not-picked-up.md) | Secrets | both | shared | Authored |
| RB‑19 | [Rollout stuck / paused / InvalidSpec](./p1/rollout-stuck-paused-invalidspec.md) | Delivery | both | DevProd | Authored |
| RB‑20 | [AuthorizationPolicy cross-namespace deny](./p1/istio-authorizationpolicy-deny.md) | Delivery | both | DevProd | Authored |
| RB‑21 | [EventBus / JetStream quorum loss & duplicate events](./p1/eventbus-jetstream-quorum-duplicates.md) | CI/CD | both | DevProd | Authored |
| RB‑28 | [AppSet `spec.generators` field change stuck OutOfSync on UAT/prod](./p1/appset-generators-field-change-stuck-outofsync.md) | GitOps | external (UAT/prod) | DevProd | Authored |
| RB‑29 | [LangSmith prompt pull 404 (self-hosted)](./langsmith-prompt-pull-404-self-hosted.md) | App (okta-one) | internal | DevProd | Authored |
| RB‑30 | [LangSmith model/token usage queries (ClickHouse)](./p1/langsmith-clickhouse-token-usage-queries.md) — exports by user, project_id, thread_id, trace_id, node/model, MCP tools | Platform (LangSmith) | internal | DevProd | Authored |
| RB‑31 | [LangSmith Bedrock evaluator model config (DPE-427)](./p1/langsmith-bedrock-evaluator-model-config.md) — Pod Identity + inference profile ID double-prefix | Platform (LangSmith) | internal | DevProd | Authored |
| RB‑32 | [Emergency feature-flag change (AppConfig break-glass)](./p1/appconfig-flag-break-glass-emergency-flip.md) — flip/kill a flag outside the GitOps path + reconcile drift | App (feature flags) | internal | shared | Authored |
| RB‑33 | [Ingress gateway zero ALB backends (503, apps healthy)](./p1/ingress-gateway-zero-backends.md) — `istio-ingressgateway` not ready; Argo product apps still Healthy | Ingress | internal | SRE (fix) · DevProd (triage) | Authored |
| RB‑34 | [AppConfig flag deploy & rollback (normal lifecycle)](./p1/appconfig-flag-deploy-rollback.md) — define/deploy/promote/roll back a flag the routine way; feature-disable vs hard-stop; frontend server-side pattern | App (feature flags) | internal | shared | Authored |
| RB‑35 | [Aurora CloudWatch alarm firing (CPU / capacity / latency / connections)](./p1/aurora-cloudwatch-alarm-firing.md) | Data (RDS) | external only | shared | Authored |

### P2 — lower frequency / "looks broken but isn't" (backlog)

| ID | Runbook | Plane | Platforms | Owner | Status |
|---|---|---|---|---|---|
| RB‑22 | Expected OutOfSync from in-cluster Image Updater write-back | GitOps | both | DevProd | Backlog |
| RB‑23 | App-of-apps / sync-wave ordering failures | GitOps | both | DevProd | Backlog |
| RB‑24 | ciRef pin lag / wrong manifest vs promoted tag | GitOps | both | DevProd | Backlog |
| RB‑25 | argo-ci image stale / pull failure | CI/CD | both | DevProd | Backlog |
| RB‑26 | VirtualService/Gateway host mismatch & canary gets no traffic | Delivery | both | DevProd | Backlog |
| RB‑27 | ALB target unhealthy / idle-timeout cuts SSE-LLM streams | Ingress | both | shared | Backlog |

## External repo

External-side responders: see the pointer at
[`litellm-infra-external/docs/RUNBOOKS.md`](https://github.com/atko-bt/litellm-infra-external/blob/main/docs/RUNBOOKS.md),
which links back here. These runbooks are maintained canonically in this repo.
