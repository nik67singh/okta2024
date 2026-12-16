# Runbook: okta-one scaling (prod go-live + KEDA follow-up)

**Status:** Active  
**Applies to:** Internal — `okta-one` (api / frontend / agent) on dev, uat, prod  
**Owner / Triage:** DevProd  
**Severity:** P1 during launch window  
**Updated:** 2026-08-03  
**Related:** `okta-one/cicd/ci.yaml` `compute:` / `N_JOBS_PER_WORKER`, `k8s/charts/ai-agent` HPA/ScaledObject, `docs/sre-asks/keda-operator.md`, `docs/runbooks/p1/langgraph-run-queue-backlog.md`

---

## Ownership & triage banner

> **Go-live scaler:** CPU/memory **HPA** only. Do **not** enable KEDA mid-incident.  
> **KEDA** is a post-go-live track gated on operator install + capacity metrics + UAT soak.  
> **Agent is memory-bound**, not CPU-bound — watch memory% and `OOMKilled`, not CPU alone.  
> **Burst hold (UAT):** agent `minReplicas: 10` + heavy HPA `scaleDown.stabilizationWindowSeconds: 1800` so the fleet does not collapse between SDET session blocks.  
> **Quotas (`products.yaml` okta-one):** sized for PR #609 HPA ceilings (api `max>=50` → heavy 4Gi/6Gi) — dev 50cpu/288Gi req · 320/512Gi lim; uat 80cpu/480Gi req · 512/832Gi lim; prod 160cpu/960Gi req · 1100/1664Gi lim. Sync ResourceQuota **before** / with HPA raises.

---

## Current bounds (from `okta-one/cicd/ci.yaml` + AppSet heavy profile)

| Service | Chart | Scaler (go-live) | min | max (dev) | max (uat) | max (prod) |
|---|---|---|---|---|---|---|
| api | `ai-agent` | HPA CPU 70% / mem 80% | **10** (base) | **50** | **50** (when synced) | **100** |
| frontend | `next-app` | HPA CPU 70% / mem 80% | 2 | 5 | 5 | 10 |
| agent | `ai-agent` | HPA CPU 70% / mem 80% | 2 (dev) / **10 (uat/prod)** | 10 | **50** | **50** |

| Agent knob | dev | uat | prod |
|---|---|---|---|
| `N_JOBS_PER_WORKER` | 5 | **15** (default) | **15** (default) |
| Heavy resources (AppSet) | 500m CPU / 4Gi req / 6Gi lim | same | same (when mirrored) |
| Concurrent run slots (floor) | 2 × 5 = 10 | **10 × 15 = 150** | **10 × 15 = 150** |
| Concurrent run slots (max) | 10 × 5 = 50 | **50 × 15 = 750** | **50 × 15 = 750** |

**Slot math:** `replicas × N_JOBS_PER_WORKER` = fleet concurrent LangGraph run capacity. Prefer raising `maxReplicas` before `N_JOBS_PER_WORKER`. Raising `N_JOBS` without memory headroom recreates OOM + queue thrash.

Verified 2026-07-25 (UAT incident): agent HPA pegged at max on **memory ~73%** with CPU ~13%; all agent pods `OOMKilled` at prior 3Gi limit; Aurora `okta-one-uat` MaxCapacity 4 ACU was pegged for hours during backlog drain (separate from Bedrock / LangSmith trace queues).

Verified 2026-07-26 (UAT SDET soak): HPA scaled to **10/10**, **no OOM**, Aurora MaxCapacity 256 peaked ~**6.8% ACU**; queue wait still climbed to **200–350s** because burst admits exceeded ~100 concurrent slots and HPA briefly scaled **10→2** between waves. Phase 1 response: UAT floor 10 / max 20, longer scaleDown hold, heavy CPU request 500m.

---

## Launch-window watch list

During cutover / first traffic / load tests, watch:

1. **HPA desired vs current** — `kubectl --context k-int-<env> -n okta-one get hpa`
2. **HPA maxed** — `ScalingLimited` / `TooManyReplicas` or alert `KubeHpaMaxedOut`
3. **Agent OOM** — `kubectl … get pods -l app.kubernetes.io/name=okta-one-agent` → `lastState.terminated.reason=OOMKilled`
4. **Pending pods** — Insufficient CPU/memory, untolerated `ai-agents` taint
5. **Karpenter delay** — NodeClaim / node join latency on `ai-agents` pool (SRE-owned NodePool CRs; DevProd cannot always list them)
6. **Aurora ACU** — `okta-one-<env>` ServerlessV2 `ACUUtilization` / `ServerlessDatabaseCapacity` (SRE-owned; agent checkpoint DB, not LangSmith)
7. **Ingress 5xx** — `one.atko.ai`, `api.one.atko.ai` (Istio / upstream)
8. **Pending LangGraph runs** — see `langgraph-run-queue-backlog.md` (product-owned count/cancel)

---

## Load-test abort criteria (SDET + DevProd)

Abort or pause a soak when **any** of:

| Signal | Abort when |
|---|---|
| Agent OOM | New `OOMKilled` on `okta-one-agent` main container |
| Aurora ACU | `ACUUtilization` ≥ 95% for ≥ 15 minutes at MaxCapacity |
| HPA ceiling | Agent desired replicas stuck at `maxReplicas` **and** 5xx / chat failures climb |
| Queue depth | Pending/running LangGraph runs still growing after ramp ends (see backlog runbook) |
| User errors | Sustained agent 502/5xx from UI while frontend/api remain healthy |

Pre-flight before soak: confirm `N_JOBS_PER_WORKER`, agent HPA max, heavy memory limits, and Aurora MaxCapacity match the target user count (`users ≲ fleet slots` as a starting bound).

---

## Incident lever (HPA exhausted)

If replicas peg at `maxReplicas` and latency/5xx climb:

1. Raise `compute.overrides.<env>.maxReplicas` for the hot service in `okta-one/cicd/ci.yaml` (agent UAT cap 20; agent/api prod target 100; frontend prod 10).
2. Confirm namespace ResourceQuota in `products.yaml` (`okta-one.quotas.<env>`) and `ai-agents` NodePool limits still allow the new ceiling.
3. If agent OOMs: raise heavy-profile memory in `k8s/overlays/tooling/manages-<env>/services-appset.yaml` **or** lower `N_JOBS_PER_WORKER` — do not only add replicas.
4. If Aurora pegged: SRE raises `okta-one-<env>` ServerlessV2 MaxCapacity (or cancel backlog — `langgraph-run-queue-backlog.md`).
5. **Do not** flip `hpa.keda.enabled: true` during an outage.

---

## Metric contract (KEDA follow-up)

Chosen model: **external-style capacity metric** (fleet average used capacity vs threshold), not the legacy `lg_api_workers_*` defaults.

- Chart fields: `hpa.keda.serviceName`, `hpa.keda.capacityMetric`, `hpa.keda.threshold` / `capacityDivisor`, plus required `cluster:`.
- `capacityMetric` is parameterized (internal is multi-product — do **not** hardcode `cs_external_used_capacity_percentage`).
- okta-one must **emit** a Prometheus gauge scraped into Grafana Cloud before any env enables KEDA.
- `metricsService` / scrape wiring is enabled only once that metric exists on a known port.

---

## Disable KEDA / fall back to HPA

When KEDA is enabled for a service:

1. Set `hpa.keda.enabled: false` in the env’s `services-appset.yaml` for that service (or remove the keda block).
2. Sync the ArgoCD Application — chart suppresses ScaledObject and recreates the CPU/memory HPA.
3. Confirm: `kubectl -n okta-one get hpa,scaledobject` shows HPA present and no ScaledObject for that service.

---

## Phase gates (do not skip)

| Gate | Requirement |
|---|---|
| Go-live | HPA only; KEDA off everywhere |
| UAT KEDA (agent) | KEDA operator CRDs present; `grafana-cloud-prometheus-auth` Secret in `okta-one`; capacity metric series live; soak exit criteria green |
| Prod KEDA (agent) | UAT soak passed; enable agent only; frontend stays HPA |
| Prod KEDA (api) | Optional after agent; api-appropriate triggers |
| Raise `N_JOBS_PER_WORKER` toward 20 | Memory-stable soak at current value; working set stays under ~70% of limit |
