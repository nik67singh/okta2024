# LangSmith self-hosted 0.15.13 → 0.16.13 upgrade (internal + external)

**Status:** DPE-636 in progress. **Internal dev** landed 0.16.13 via DPE-564 ([PR #92](https://github.com/atko-bt/bt-devprod-ai-platform-internal/pull/92), merged 2026-08-27) — that ticket closed for partial delivery, dev only. **Internal uat** PR #103. **Internal prod** PR #105 — merge only after the Aurora + ClickHouse PVC snapshots exist, since 0.16's migrations are one-way. `helm-versions.yaml` moves to `0.16.13` here, now that all three internal envs are pinned. External still pending (`backend.agentBootstrap` must be **deleted** there, plus the base `environment: prod` label leak).
**Date:** 2026-09-03 (prod) · 2026-09-02 (uat) · 2026-08-27 (dev, DPE-564) · originally 2026-08-14, retargeted from 0.16.5 / app 0.16.37
**Type:** Story (platform upgrade) · **Priority:** High (security patches + vendor-recommended release) · **Jira:** DPE-636 (internal uat/prod + external), following DPE-564 (internal dev) · parent DPE-611
**Applies to:**
- External AI-agents platform — `litellm-infra-external` (`atko-bt/litellm-infra-external`)
- Internal AI-agents platform — `bt-devprod-ai-platform-internal` (`atko-bt/bt-devprod-ai-platform-internal`)

**Related:**
- [`langsmith-license-renewal.md`](langsmith-license-renewal.md) (Enterprise key expires **2026-08-25T17:00:00Z**; independent of this chart bump)
- [`langsmith-smithdb-migration.md`](langsmith-smithdb-migration.md) (ClickHouse → SmithDB; SRE + DevProd staged cutover — **not** part of the core 0.16 pin)

**Vendor sources:**
- Changelog: https://docs.langchain.com/langsmith/self-hosted-changelog#langsmith-0-16-0
- Upgrade guide: https://docs.langchain.com/langsmith/self-host-upgrades
- Helm repo: `https://langchain-ai.github.io/helm/` chart `langsmith`
- SDK migration (follow-up, not a helm blocker): https://docs.langchain.com/langsmith/sdk-migration

---

## Summary

Upgrade both self-hosted LangSmith instances from Helm chart **0.15.13** (app **0.15.18**) to the vendor-recommended **0.16.x** line. Latest stable as of 2026-08-27: chart **0.16.13** / app **0.16.47**. Do **not** jump to `0.17.0-rc.*`. 0.16.6–0.16.13 are incremental product/Fleet fixes; ClickHouse-only `validate.yaml` rules are unchanged from 0.16.5.

This is a **single major-version step** (0.15 → 0.16). The upgrade guide forbids skipping majors; this jump is allowed. Do **not** jump to `0.17.0-rc.*` (release candidate; SmithDB becomes optional in v17 and required in v18).

**Recommended scope for this ticket:** helm/chart upgrade of the existing observability stack (ClickHouse stays). Do **not** enable SmithDB, Engine, or Sandboxes in the same change.

**Complexity:** Medium for the core upgrade. High only if we also turn on SmithDB / Engine / Sandboxes (separate follow-up tickets; see below).

---

## Current vs target

| Side | Repo | Chart pin today | App version today | Target chart | Target app |
|---|---|---|---|---|---|
| External | `litellm-infra-external` | `0.15.13` | `0.15.18` | later PR | later PR |
| Internal **dev** | `bt-devprod-ai-platform-internal` `manages-dev/langsmith-app.yaml` | **0.16.13** (DPE-564) | **0.16.47** | **0.16.13** | **0.16.47** |
| Internal **uat** | same repo `manages-uat/langsmith-app.yaml` | **0.16.13** (DPE-636, PR 103) | **0.16.47** | **0.16.13** | **0.16.47** |
| Internal **prod** | same repo `manages-prod/langsmith-app.yaml` | **0.16.13** (DPE-636,PR - 105) | **0.16.47** | **0.16.13** | **0.16.47** |
| Internal registry | same repo `helm-versions.yaml` | **0.16.13** (DPE-636, PR - 105) | n/a — documentation only | **0.16.13** | n/a |

`helm-versions.yaml` is **not** a render input — no ArgoCD Application reads it; each `manages-<env>/langsmith-app.yaml` hardcodes its own `spec.sources[0].targetRevision`. The registry is consumed only by `scripts/check-versions.sh` for upstream drift reporting, so it moves to `0.16.13` once all three internal envs are actually there.

Pins live in:

| File | What to bump |
|---|---|
| `litellm-infra-external/helm-versions.yaml` | `charts.langsmith.version` |
| `litellm-infra-external/k8s/base/helm-addons/langsmith.yaml` | `spec.sources[0].targetRevision` |
| `bt-devprod-ai-platform-internal/helm-versions.yaml` | `charts.langsmith.version` |
| `bt-devprod-ai-platform-internal/k8s/overlays/tooling/manages-{dev,uat,prod}/langsmith-app.yaml` | `spec.sources[0].targetRevision` (three files) |

Both sides already disable Fleet / Insights / Polly. ClickHouse is the in-cluster StatefulSet on the `platform` NodePool. Postgres = Aurora IAM; Redis = ElastiCache Valkey. Images pull `docker.io/langchain/*` (external via ECR pull-through cache; `langchain` ns is excluded from Kyverno `restrict-image-registries`).

`helm template` was run against chart `0.16.5` with each side’s base+dev values (2026-08-14).

---

## What 0.16 actually gives us (if we only bump the chart)

These land automatically with the image/chart bump; no extra helm keys required:

- CVE remediations: **CVE-2026-45736**, **CVE-2026-44664**, **CVE-2025-71176**
- Cosign-signed images + signed SPDX SBOM attestations
- SSO/OIDC: more reliable group sync at login; user display names from IdP `name` / `given_name`+`family_name` claims (Okta already issues these)
- Large-trace query timeout fix; redesigned run details panel; threads “Last Error” column
- Run-rule webhook payloads include `trace_url`; queue workers emit Prometheus metrics
- Alert rules support `<`, `<=`, `>`, `>=`
- Reusable LLM-as-judge evaluators; `all_experiments` bulk export
- Built-in Gemini 3.5 Flash / Claude Opus 4.8 pricing (playground)
- Bulk exports default to **zstandard** when `compression` is omitted at creation time (explicit per-export `compression` still works)

These do **not** turn on unless we opt in (and several need license + infra):

| Feature | Chart default | Our values today | Enable in this ticket? |
|---|---|---|---|
| SmithDB | `smithdb.enabled: false` | unset (inherits false) | **No** — vendor says public beta; they do not support customers standing it up alone. Waitlist: https://www.langchain.com/smithdb-early-access-waitlist |
| Engine | `engine.enabled: false` | unset | **No** — requires Sandboxes + egress to `beacon.aws.langchain.com` + Fernet key + license. Our values already disable beacon telemetry because the VPC has no egress there. |
| Sandboxes | `sandboxes.enabled: false` | unset | **No** — Firecracker/KVM node pool, JuiceFS CSI (cluster-scoped), privileged sandbox-host, extra images, license. |
| Insights | `insights.enabled: true` | **explicitly false** | Keep false (needs encryption key + bundled PG/Redis we refused in 0.15). |
| Polly / Fleet | polly default true / fleet default false | both **false** | Keep false. |
| LLM Gateway / spend limits | in-product, no helm key | n/a | Optional product config after upgrade; not a chart change. |

---

## Helm chart diff (0.15.13 → 0.16.5)

Charts pulled from `langchain/langsmith`. Template file delta:

**Removed**
- `templates/agent-bootstrap/bootstrap-job.yaml`
- `templates/agent-bootstrap/rbac.yaml`

**Added**
- `templates/backend/backfill-check.yaml` — new pre-upgrade Job
- `templates/pre-install-manifests.yaml` — unused unless we set `preInstallManifests`
- `templates/sandboxes/**` — inert while `sandboxes.enabled: false`
- `templates/smithdb/**` — inert while `smithdb.enabled: false`

### Breaking validation (chart will refuse to render)

`templates/validate.yaml` now **fails helm/Argo render** if any of these keys exist:

1. **`backend.agentBootstrap`** — key must be **deleted**, not set `enabled: false`.
   - **External: BLOCKER.** `k8s/base/addons/langsmith-values.yaml` currently has `backend.agentBootstrap.enabled: false`. `helm template` against 0.16.5 fails with exactly this error.
   - Internal: already absent. No change.
2. `images.hostBackendImage` / `images.platformBackendImage` / `images.playgroundImage` / `images.fleetToolServerImage` / `images.fleetTriggerServerImage` — those workloads now run on `images.backendImage`.
   - Neither side overrides `images.*`. Safe.
3. `images.insightsAgentImage` / `langsmith-clio` — replaced by `images.engineInsightsAgentImage` (`langsmith-insights-engine`). Only matters if we re-enable Insights/Engine.
4. `config.sandboxes` — moved to top-level `sandboxes:`. We never set it.

### Image consolidation (highest operational change)

0.16 merges several previously-separate images into `docker.io/langchain/langsmith-backend:0.16.37`. Deployments/Services/ports stay; only the image + default command change (we do not override `command`, so chart defaults apply).

| Workload | 0.15.13 image | 0.16.5 image | Default command now |
|---|---|---|---|
| backend, queue, ingest-queue, migrations, backfill-check | `langsmith-backend` | `langsmith-backend:0.16.37` | (unchanged entrypoints) |
| host-backend (Prompts hub) | `hosted-langserve-backend` | **`langsmith-backend:0.16.37`** | `host_backend_entrypoint.sh` (was `./entrypoint.sh`) |
| platform-backend (Go / OAuth) | `langsmith-go-backend` | **`langsmith-backend:0.16.37`** | `smith_go_entrypoint.sh` |
| playground | `langsmith-playground` | **`langsmith-backend:0.16.37`** | `smith_playground_entrypoint.sh` |
| frontend | `langsmith-frontend` | `langsmith-frontend:0.16.37` | — |
| ace-backend | `langsmith-ace-backend` | `langsmith-ace-backend:0.16.37` | — |
| clickhouse | `clickhouse/clickhouse-server:25.12` | **same tag `25.12`** | — |

Rendered images for our values (Insights/Fleet/Polly/SmithDB/Sandboxes off):

```
docker.io/langchain/langsmith-backend:0.16.37
docker.io/langchain/langsmith-frontend:0.16.37
docker.io/langchain/langsmith-ace-backend:0.16.37
docker.io/clickhouse/clickhouse-server:25.12
public.ecr.aws/docker/library/busybox:1.37          # our wait-for-clickhouse init
```

Istio VirtualServices keep routing `/api-host/` → `langsmith-host-backend:1985`, `/oauth` → `langsmith-platform-backend:1986`, `/api` → `langsmith-frontend:80`. **No VS change expected** — service names and ports are unchanged.

### New Job: `langsmith-backend-backfill-check`

- Helm hook: `pre-upgrade`, weight `-2` (before PG migrations at `-1`)
- ArgoCD: `argocd.argoproj.io/hook: Sync`, `sync-wave: "-2"`, `BeforeHookCreation`
- `backoffLimit: 0` — a failed check **blocks the upgrade**; operator must clear backfills and re-sync
- Uses the backend ServiceAccount (`langsmith-sa` external / `langsmith-app` internal) → Pod Identity / IAM auth should work
- Default `ttlSecondsAfterFinished: 600` — we already shortened migrations/authBootstrap/ch-migrations to **30s** to avoid PDB `disruptionsAllowed=0`. Do the same for `backfillCheck`.
- Chart note: “If you rely on IAM-based auth in other services, you may need to add matching annotations and labels.” Copy `owner` / `environment` onto `backend.backfillCheck.labels` (Kyverno `require-owner-label` is currently audit, but labels should still be present).

### Insights default is still `true`

Chart default `insights.enabled: true` would deploy `langsmith-insights-engine` plus bundled Postgres/Redis StatefulSets. **Both sides already set `insights.enabled: false`.** Do not drop that key.

### ClickHouse

Still required (`validate.yaml`: at least one of ClickHouse or SmithDB ingestion/query must be on). Image tag unchanged (`25.12`). Existing ArgoCD `ignoreDifferences` on `langsmith-clickhouse` volumeClaimTemplates stays. PG + CH migration Jobs still run as ArgoCD Sync hooks (waves `-1`).

### Other chart defaults worth knowing

- `backend.e2eTest.enabled: true` by default (helm `post-install,post-upgrade` + `fail-hook-policy: fail`). ArgoCD maps that to PostSync (`langsmith-e2e-test` succeeded on the 2026-08-24 internal-dev sync, then TTL 10s deleted the Job). External disables it; **internal keeps the chart default** so the vendor post-upgrade smoke test still runs.
- `frontend.service.type` default is still `LoadBalancer`. Internal base and all external env overlays already pin `ClusterIP`. Keep that.
- `config.deployment.enabled` remains `false` (LangSmith Deployments / operator). Unchanged. External still runs `langgraph-dataplane` separately; internal never installed it.
- New optional keys we can ignore: `config.signingJwks` (remote MCP OAuth), `config.frontendHostname`, `config.deployment.uncappedResourcesEnabled`, `preInstallManifests`.

---

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| External helm render fails on `backend.agentBootstrap` | **Certain** if we bump chart first | ArgoCD sync cannot start | Delete the key in the same PR as the version pin |
| `backfill-check` Job fails (in-flight asynq backfills) | Low–med | Upgrade blocked until resolved | Watch Job logs; re-sync after backfills finish; do not set `backfillCheck.enabled: false` unless LangChain support says to |
| Consolidated `langsmith-backend` image fails as playground / host-backend / platform-backend | Low (vendor default) | Prompts tab, SSO, or Playground down | Rollout order: confirm those three Deployments Ready; SSO login; `/api-host/` prompt pull; Playground Bedrock call |
| PG/CH migrations take longer than usual | Med | Temporary ingest/UI degradation | Migrations already run as Sync hooks before workload roll; wait for `Completed`; ClickHouse PVC ignoreDifferences unchanged |
| Job TTL 600s → PDB drain stalls (known 0.15 issue) | Med if we forget | Karpenter drains blocked ~10 min | Set `backend.backfillCheck.ttlSecondsAfterFinished: 30` |
| Internal `langsmith-e2e-test` PostSync fails on 0.16 | Low–med | ArgoCD sync marked failed (`fail-hook-policy: fail`) even if pods are Ready | Watch the Job; do not disable unless the test is a false fail — external already sets `e2eTest.enabled: false` |
| Dropping `insights: { enabled: false }` | Low (reviewer accident) | Unwanted PG/Redis StatefulSets | Keep the 0.15 “new services disabled” block |
| Enabling Engine without beacon egress | N/A if we leave it off | Chart fails validation / runtime timeouts | Out of scope; VPC still has no `beacon.aws.langchain.com` egress |
| SmithDB self-setup | N/A | Unsupported; large new stateful footprint | Out of scope; waitlist if product wants it |
| Bulk-export compression default `zstandard` | Low | Consumers of uncompressed/gzip exports | Only if someone creates exports without `compression`; existing jobs that set it are fine |
| Downgrade | — | **Not supported** (DB migrations) | Take Aurora snapshot + ClickHouse PVC snapshot before prod; contact LangChain support for rollback |
| SDK `/v2` trace APIs | Not a helm risk | Future v18 hard cutover | Separate follow-up (see below). 0.16 keeps ClickHouse + legacy APIs |

---

## Values changes required (core upgrade)

### External — `litellm-infra-external/k8s/base/addons/langsmith-values.yaml`

1. **Delete** the `backend.agentBootstrap` block (do not leave `enabled: false`).
2. Add under `backend:`:

```yaml
backfillCheck:
  ttlSecondsAfterFinished: 30
  labels:
    owner: tdi-architecture
    # environment overridden per overlay if we also set it there
```

3. Keep `e2eTest.enabled: false`, `fleet/insights/polly` disabled, IAM postgres, ClusterIP frontend (overlays).

### Internal — `bt-devprod-ai-platform-internal/k8s/base/addons/langsmith-values.yaml`

1. Do **not** set `backend.e2eTest.enabled: false` — keep chart default so PostSync `langsmith-e2e-test` still runs (same as 0.15.13 today).
2. Add `backend.backfillCheck.ttlSecondsAfterFinished: 30` + `owner`/`environment` labels (overlays already patch `environment` on other components; add per-env if Kyverno is later switched to Enforce for Jobs).
3. Keep `fleet/insights/polly` disabled. No `agentBootstrap` key today — do not add one.

### Both — version pins

Set chart version `0.16.5` in `helm-versions.yaml` and every ArgoCD Application `targetRevision` listed above. Update the 0.15.x comments in internal `helm-versions.yaml` (Fleet/Insights/Polly notes stay relevant; add image-consolidation + backfill-check + “do not enable SmithDB/Engine/Sandboxes without a dedicated ticket”).

No Istio, ExternalSecret, or network-policy changes for the core upgrade.

---

## Out of scope (follow-up tickets)

### 1. SmithDB (optional in v17, required in v18)

Vendor: public beta; they will onboard via waitlist rather than self-serve helm. Enabling it adds query/ingestion/compaction/cluster-manager Deployments, a metastore Postgres secret, S3 object store, and a taskdb Postgres StatefulSet, plus dual-ingest with ClickHouse during migration. Query replicas default to 4 CPU / 8Gi / 200Gi ephemeral. **Do not enable on 0.16.** Start SDK migration now so v18 is not an emergency.

### 2. Engine + Sandboxes

Requires: license flag from LangChain account team, `sandboxes.enabled` (KVM/nested-virt node pool, JuiceFS CSI cluster-scoped CRDs, privileged pods, amd64-only sandbox images), `engine.intelligenceBaseUrl: https://beacon.aws.langchain.com/intelligence`, SRE egress, Fernet `engine.encryptionKey` in `langsmith-config`. Conflicts with current “no beacon egress / telemetry off” posture. Product ask + SRE infra ticket first.

### 3. SDK migration (SmithDB query APIs)

Legacy trace query methods keep working on 0.16 while ClickHouse is on. They are removed when ClickHouse is disabled (optional v17, required v18). Current pins:

| App | Pin | Note |
|---|---|---|
| `ai-agents-external/backend` | `langsmith==0.7.31` | Explicit pin; will need a bump when we migrate |
| `okta-one/Studio/apps/api` | `langsmith>=0.8.0` | Floor only |
| `okta-one/backend/agent` | from `langgraph-api` base image | Do not pin in requirements.txt |

Track as a separate app-repo ticket: bump SDKs, run vendor method-by-method guide, keep tracing against frontend/ingress URL (not `langsmith-backend:1984` — see `docs/runbooks/langsmith-prompt-pull-404-self-hosted.md`).

### 4. Cosign / SBOM verification

0.16 images are signed. We pull `docker.io/langchain/*` through ECR PTC (external) / docker.io (internal, `langchain` ns excluded from registry policy). Provenance verification is a supply-chain follow-up, not required to deploy 0.16.

### 5. Re-enable Insights / Polly / Fleet

Still blocked on SM encryption keys (`insights_encryption_key`, `polly_encryption_key`) and a decision to operate bundled PG/Redis or point those components at Aurora/Valkey. Unchanged from 0.15.

---

## Rollout plan

Downgrades are not supported. Per env: Aurora snapshot + confirm ClickHouse PVC backup/snapshot story before prod.

Order: **dev → uat → prod**. External and internal can proceed independently (separate clusters, separate PRs). Do not skip an env.

1. Merge values + version-pin PR (dev first, or one PR with Argo targeting the feature branch as today).
2. ArgoCD sync: wave `-2` backfill-check Job must Complete, then wave `-1` PG + CH migrations, then Deployments roll.
3. Confirm all LangSmith pods Ready; Jobs `Completed` (not failed).
4. `curl https://<langsmith-host>/api/info` → `"version":"0.16.37"` (or whatever `/api/info` reports for app 0.16.37).
5. Okta SSO login (session length still via `OAUTH_OVERRIDE_TOKEN_EXPIRY=true`).
6. Ingest a trace; open a previously-large trace (timeout regression).
7. Prompts hub (`/api-host/`); Playground Bedrock call (internal + external both use Pod Identity on playground/ace).
8. Repeat uat, then prod.

If backfill-check fails: `kubectl logs job/langsmith-backend-backfill-check -n langchain`, resolve running backfills, delete the failed Job if needed, re-sync. Do not disable the check to “just get it through” without LangChain support.

---

## Test plan

- [ ] `helm template` against 0.16.5 with base+dev values succeeds on **both** repos (external currently fails until `agentBootstrap` is removed)
- [ ] ArgoCD Application Healthy/Synced on dev; no hook Job Failed
- [ ] `langsmith-backend-backfill-check`, `*-migrations`, `*-ch-migrations`, `*-auth-bootstrap` are `Completed`
- [ ] Deployments Ready: backend, frontend, queue, ingest-queue, host-backend, platform-backend, ace-backend, playground, clickhouse
- [ ] No new Insights/Polly/Fleet/SmithDB/Sandbox resources
- [ ] `/api/info` version matches 0.16.x
- [ ] SSO login + display name populated from Okta
- [ ] Trace ingest + open large trace
- [ ] Prompt pull via frontend/ingress (not backend ClusterIP)
- [ ] Playground + ACE evaluator (Bedrock)
- [ ] Repeat on uat and prod

---

## Implementation checklist (for the engineer who picks this up)

1. Pull chart `langchain/langsmith` `0.16.5` and re-run `helm template` against current values (sanity).
2. External: delete `backend.agentBootstrap` from `k8s/base/addons/langsmith-values.yaml`.
3. External: add `backend.backfillCheck.ttlSecondsAfterFinished: 30` + labels.
4. External: set `charts.langsmith.version` and `k8s/base/helm-addons/langsmith.yaml` `targetRevision` to `0.16.5`.
5. Internal: leave `e2eTest` at chart default (do not disable).
6. Internal: add `backend.backfillCheck.ttlSecondsAfterFinished: 30` + labels.
7. Internal: set `helm-versions.yaml` and three `manages-{dev,uat,prod}/langsmith-app.yaml` pins to `0.16.5`.
8. Refresh 0.15.x comments in both `helm-versions.yaml` files for 0.16 (image consolidation, backfill-check, keep Insights/Polly/Fleet off, do not enable SmithDB/Engine/Sandboxes).
9. `helm template` both sides again; confirm images listed above and Job `langsmith-backend-backfill-check` present.
10. PR per repo (or one PR each); do not combine with SmithDB/Engine/Sandbox enablement.
11. Roll dev → uat → prod per side using the test plan.
12. File follow-ups: SDK migration; Engine/Sandboxes (needs SRE egress + KVM); SmithDB waitlist if product wants it; Cosign verification if Security asks.

---

## Suggested Jira text

**Title:** Upgrade self-hosted LangSmith 0.15.13 → 0.16.5 (internal + external)

**Description:** Vendor-recommended self-hosted release. Chart 0.16.5 / app 0.16.37. Security CVEs, signed images, SSO display-name/group-sync hardening, trace-query performance. Core upgrade only: keep ClickHouse; do not enable SmithDB, Engine, or Sandboxes. External values must drop `backend.agentBootstrap` (chart now fails render if the key exists). New pre-upgrade `backfill-check` Job must Complete before migrations. Image consolidation: playground, host-backend, and platform-backend now run `langsmith-backend`. Roll dev → uat → prod independently per platform.

**Acceptance criteria:**
- Both platforms pin chart `0.16.5` and report app 0.16.x from `/api/info` in dev, uat, and prod
- SSO, tracing, prompts, and playground still work
- No SmithDB / Engine / Sandbox / Insights / Polly / Fleet resources created
- Follow-up tickets exist for SDK migration and any product ask for Engine/Sandboxes/SmithDB
