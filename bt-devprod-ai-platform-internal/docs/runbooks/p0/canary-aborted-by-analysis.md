# Runbook: Canary aborted by analysis

**Status:** Active
**Applies to:** **External only** — UAT/prod legacy `ai-agents` apps (analysis enabled there)
**Owner / Triage:** shared
**Severity:** P0
**Related code:** `litellm-infra-external/k8s/charts/ai-agent/templates/analysis-template.yaml`

---

## Ownership & triage banner

> **Who fixes this:** the canary AnalysisTemplate queries Grafana Cloud Prometheus and aborts the
> rollout if success rate < 0.95 or p99 > 30s. An abort is *correct* if the canary is genuinely bad;
> it's a *false abort* if metrics/auth/labels are wrong.
> **Triage rule:** if the canary really is failing (bad image) → **DevProd** (fix/rollback the app).
> If the analysis can't read metrics (Grafana auth, wrong `cluster` label, missing secret) → **shared**
> (DevProd thresholds/labels, SRE Grafana/Prometheus).
>
> **Internal:** N/A — internal disables canary analysis on all envs. See RB‑07 instead.

---

## Symptom

```
kubectl argo rollouts get rollout <name>   →   Status: Degraded, Message: RolloutAborted
```
ArgoCD shows the app **Degraded**; the canary ReplicaSet is scaled to 0 and stable is unchanged.
An AnalysisRun shows `Failed`/`Error`.

---

## Quick triage

1. **Why aborted:** `kubectl --context k-ext-<env> -n <ns> get analysisrun --sort-by=.metadata.creationTimestamp | tail -1` then `describe` it — `Failed` (metric breach) vs `Error` (query/auth).
2. **Real vs false:** check the canary's actual 5xx/latency in Grafana for the abort window.
3. **Secret present:** `kubectl --context k-ext-<env> -n <ns> get secret grafana-cloud-prometheus-auth`.

---

## Root-cause classes

1. **Success rate < 0.95** — `analysis-template.yaml` success-rate metric (`response_code!~"5.*"`, threshold `0.95`).
2. **p99 latency > 30000ms** — p99 query on `istio_request_duration_milliseconds_bucket` (common on Bedrock/LangGraph cold start or load spikes).
3. **Missing `grafana-cloud-prometheus-auth` secret** — `litellm-infra-external/k8s/base/apps/agents-platform-secrets/templates/grafana-cloud-prometheus-auth.yaml`; AnalysisRun errors immediately.
4. **Grafana Cloud query failures** — `consecutiveErrorLimit: 10`, `prometheusTimeoutSeconds: 60`; trailing-dot hostname TLS issue noted in chart.
5. **Wrong `cluster` label** — AppSet sets `cluster: litellm-external-eks-cluster-<env>`; mis-scoped label ⇒ empty series; success-rate `... or vector(1)` can mask it (false green) or wrong metrics drive a false abort.

---

## Diagnosis

### 1. Distinguish breach vs error
```bash
kubectl --context k-ext-<env> -n <ns> describe analysisrun <name> | sed -n '/Metric Results/,$p'
```
- `Failed` with measured values below threshold ⇒ likely a real bad canary (DevProd).
- `Error` (no datapoints / auth) ⇒ analysis plumbing (root cause 3/4/5).

### 2. Validate metrics independently
In Grafana, run the same success-rate / p99 queries scoped to `destination_service_name="<name>-canary"` and `cluster="litellm-external-eks-cluster-<env>"` for the abort window.

### 3. Check the auth secret + label
```bash
kubectl --context k-ext-<env> -n <ns> get secret grafana-cloud-prometheus-auth -o jsonpath='{.data}' | head -c 40
```

---

## Fix options

### Option 1 — Roll back / fix the canary (Owner: DevProd) — if the breach is real
`kubectl --context k-ext-<env> argo rollouts undo <name> -n <ns>`, then fix the app and redeploy.

### Option 2 — Restore the Grafana auth secret (Owner: shared)
Re-sync `grafana-cloud-prometheus-auth` (RB‑05); SRE confirms the Grafana Cloud key.

### Option 3 — Fix the `cluster` label / query scope (Owner: DevProd)
Correct the AppSet `cluster` value so the analysis reads the right series; retry the rollout.

### Option 4 — Retry after Grafana instability (Owner: on-call)
If the abort came from `consecutiveErrorLimit` during a Grafana blip, re-run the rollout once Grafana is healthy.

---

## Verification

- A re-run AnalysisRun reaches `Successful`; the rollout promotes past the canary step.
- App returns to `Healthy` in ArgoCD.

---

## Escalation / handoff

- Page: DevProd (triage). Loop SRE for Grafana Cloud / Prometheus availability.
- Attach: AnalysisRun `describe`, the Grafana query results for the window, the `cluster` label value.

---

## References

- External: `litellm-infra-external/k8s/charts/ai-agent/templates/analysis-template.yaml`, `k8s/charts/ai-agent/values.yaml`, `k8s/base/apps/agents-platform-secrets/templates/grafana-cloud-prometheus-auth.yaml`, `k8s/overlays/{uat,prod}/argocd/ai-agents-appset.yaml`
- Related runbooks: RB‑07 (analysis disabled / no auto-rollback), RB‑10 (Istio 503 driving 5xx), RB‑19 (stuck rollout)
