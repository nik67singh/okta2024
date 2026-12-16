# Runbook: LangGraph run-queue backlog (agent 502 / expensive drain)

**Status:** Active  
**Applies to:** Internal — `okta-one` agent (LangGraph runtime) on dev / uat / prod  
**Owner / Triage:** shared (Product cancels runs; DevProd scales pods; SRE sizes Aurora)  
**Severity:** P1  
**Updated:** 2026-07-27  
**Related code:** `okta-one/cicd/ci.yaml` (`N_JOBS_PER_WORKER`, `compute`), `k8s/overlays/tooling/manages-*/services-appset.yaml` (heavy resources), Aurora `okta-one-<env>`, Redis SM `ai-platform-internal/<env>/langchain/ai-agents-redis-url`  
**Related:** `docs/runbooks/p1/okta-one-scaling-go-live.md`

---

## Ownership & triage banner

> **Who fixes this:** Product stops/cancels toxic pending runs; DevProd sizes agent memory/HPA/`N_JOBS_PER_WORKER`; SRE raises Aurora ServerlessV2 MaxCapacity when the **agent** DB is pegged.  
> **Triage rule:** if pending runs ≫ 0 and spend/errors continue → **Product** cancels first; if pods `OOMKilled` → **DevProd**; if `okta-one-<env>` ACU stuck at MaxCapacity → **SRE**.  
> **Wrong queues:** LangSmith Helm `queue` / `ingestQueue` (trace ingest) and Bedrock RPM/TPM are **not** this backlog.

---

## Symptom

- UI/site reachable; chat/agent returns **502** / errors while api + frontend pods look healthy.
- Agent HPA at `maxReplicas` with **high memory%**, low CPU%.
- Agent main container `lastState.terminated.reason=OOMKilled`.
- Aurora `okta-one-<env>` `ACUUtilization` ~100% / capacity at MaxCapacity for hours.
- Load-test runs still processing (or failing) many hours after the test ended; cost keeps climbing.

```
# Example signals (UAT 2026-07-25)
horizontalpodautoscaler … okta-one-agent … memory: 73%/80% … REPLICAS 5 (max)
container okta-one-agent Last State: Terminated Reason: OOMKilled
RDS okta-one-uat ServerlessV2 MaxCapacity=4.0 ; ACUUtilization max=100 for prolonged window
```

---

## What it is

okta-one **agent** is a LangGraph runtime Rollout (`connections: [db, langgraph]`). Run / thread / checkpoint state lives in:

| Store | Path |
|---|---|
| Postgres | Aurora cluster `okta-one-<env>`, database/user `agent` (via pgbouncer sidecar) |
| Redis | SM `ai-platform-internal/<env>/langchain/ai-agents-redis-url` (Valkey DB index **4**) |

Background workers on agent pods drain that queue. If too many runs are admitted per pod (`N_JOBS_PER_WORKER` / image default) for the memory limit, pods OOM; if Aurora is at MaxCapacity, drain rate collapses. Runs keep retrying → death spiral.

---

## Diagnose (order)

1. **Agent fleet**
   ```bash
   kubectl --context k-int-<env> -n okta-one get hpa okta-one-agent
   kubectl --context k-int-<env> -n okta-one get pods -l app.kubernetes.io/name=okta-one-agent
   # Confirm OOM on main container (not istio/pgbouncer):
   kubectl --context k-int-<env> -n okta-one get pod <agent-pod> -o jsonpath='{range .status.containerStatuses[*]}{.name}{" "}{.lastState.terminated.reason}{" restarts="}{.restartCount}{"\n"}{end}'
   ```
2. **Aurora (SRE / AWS)** — cluster id `okta-one-<env>` (not LangSmith’s DB): CloudWatch `ACUUtilization`, `ServerlessDatabaseCapacity`, `DatabaseConnections`.
3. **Pending run count (Product)** — LangGraph / product UI or API, or SQL against DB `agent` run/queue tables. DevProd SSO often lacks `pods/exec` and `pods/portforward` in `okta-one`.
4. **Rule out** — Bedrock quota (if RPM/TPM tiny, not Bedrock); LangSmith `queue` Deployment replica counts (wrong system).

---

## Mitigate

### A. Prefer cancel (stop bleed)

1. Product cancels pending / non-interactive load-test runs via the supported LangGraph cancel path (product-owned; document the exact CLI/UI here when available).
2. Re-check: pending count → 0; Aurora ACU falls; agent memory/HPA desired drops over several minutes.
3. Interactive chat smoke test.

### B. Residual drain (only if cancel incomplete)

1. **SRE:** temporarily raise `okta-one-<env>` ServerlessV2 `MaxCapacity` for the drain window.
2. **DevProd:** ensure heavy profile memory and HPA max can finish without OOM-loop (`manages-<env>/services-appset.yaml` heavy block; `okta-one/cicd/ci.yaml` `compute` / `N_JOBS_PER_WORKER`).
3. **Do not** enable KEDA mid-incident (`okta-one-scaling-go-live.md`).

### C. After recovery — scale correctly

1. Explicit `N_JOBS_PER_WORKER` in `okta-one/cicd/ci.yaml` (never rely on image default under soak).
2. Heavy memory sized so steady-state RSS at that concurrency stays under ~70% of limit.
3. `maxReplicas` sized so `replicas × N_JOBS` covers the intended soak — not interactive-only ceilings.
4. SRE: durable Aurora MaxCapacity policy for interactive vs load-test.
5. Next soak uses abort criteria in `okta-one-scaling-go-live.md`.

---

## What we ruled out

| Hypothesis | Why ruled out (UAT 2026-07-25) |
|---|---|
| Bedrock throttle | SDET: ~1.1% RPM / ~14.9% TPM at failure |
| LangSmith trace `queue` pods | Different queue; okta-one agent uses Aurora `agent` + Redis DB 4 |
| “Only need more ACU” | Agent pods OOMKilled at 3Gi while draining — DB headroom alone does not fix over-admission into RAM |
| “Only need more pod memory” | Without cancel or concurrency caps, backlog + high `N_JOBS` can still peg Aurora and spend |

### 2026-07-26 SDET soak (distinct failure mode)

| Hypothesis | Result |
|---|---|
| Pods never scaled | **Ruled out** — Grafana HPA current/desired hit **10/10** within minutes of load |
| Agent OOM / restarts | **Ruled out** — zero `OOMKilled`; restart increase **0** over the window |
| Aurora ACU pegged | **Ruled out** — MaxCapacity **256**, peak utilization ~**6.8%** |
| LangGraph queue / worker-slot ceiling | **Primary cause** — Splunk queue wait ramped to **200–350s** while `runs_dequeued` plateaued; processing latency stayed bounded. Fleet slots were ~**100** (`10 × N_JOBS=10`); ~1000-chat bursts oversubscribed that ceiling. Mid-soak HPA also scaled **10→2** between waves, shrinking slots at the next burst start. |

Phase 1 mitigation (config): UAT agent `minReplicas: 10` / `maxReplicas: 20` (floor 100 / max 200 slots), heavy HPA scaleDown stabilization **1800s**, heavy CPU request **500m**. Follow-ups: orphan cancel hygiene (okta-one app); capacity metric + KEDA (external parity).

---

## References

- `docs/runbooks/p1/okta-one-scaling-go-live.md` — HPA bounds, slot math, load-test abort criteria  
- External precedent: `litellm-infra-external/docs/LOAD-TEST-SCALING-FIXES.md` (`N_JOBS_PER_WORKER`)  
- `docs/sre-asks/langsmith-platform-infra.md` — LangSmith Aurora sizing (separate cluster)  
