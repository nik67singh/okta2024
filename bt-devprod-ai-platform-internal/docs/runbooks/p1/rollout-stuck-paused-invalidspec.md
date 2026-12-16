# Runbook: Rollout stuck / paused / InvalidSpec

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** DevProd
**Severity:** P1
**Related code:** `k8s/charts/{ai-agent,mcp-server,next-app}/templates/deployment.yaml`, `appset-plugin/main.py`

---

## Ownership & triage banner

> **Who fixes this:** DevProd. An Argo Rollout can sit in `Paused` (manual promotion gate), `Degraded`
> (`InvalidSpec`), or `Progressing` forever while the pipeline waits for `Healthy`.
> **Triage rule:** entirely DevProd (Rollout/VirtualService config). If it's an analysis abort, use
> RB‑08; if a bad image is at 100% with no rollback, use RB‑07.

---

## Symptom

```
kubectl argo rollouts get rollout <name>   →   Status: Paused   (won't promote)
```
or `Degraded` with `InvalidSpec`, or the deploy workflow hangs on "wait for Healthy".

---

## Quick triage

1. **Rollout state:** `kubectl --context k-<x>-<env> argo rollouts get rollout <name> -n <ns>`.
2. **Paused vs InvalidSpec:** `Paused` ⇒ manual gate (root cause 1). `InvalidSpec` ⇒ config error (root cause 2/3).
3. **Pipeline view:** is a `wait-for-rollout-complete` step blocked on the pause?

---

## Root-cause classes

1. **Paused at a manual promotion gate** — when a service's `ci.yaml` overrides the default instant step with a weighted ladder + pause, the Rollout pauses for operator promotion. Chart default steps in `k8s/charts/ai-agent/values.yaml`; ArgoCD Rollout health Lua treats `Paused` as `Progressing`.
2. **`InvalidSpec` — VirtualService missing/misreferenced** — e.g. external `mcp-server` always requires a VirtualService (no `ingress.enabled` gate); a missing VS ⇒ Rollout won't reconcile.
3. **Pipeline "wait for Healthy" stuck on a deliberate pause** — the deploy template waits in dev; an unexpected pause there hangs CI.

---

## Diagnosis

### 1. Read the rollout
```bash
kubectl --context k-<x>-<env> argo rollouts get rollout <name> -n <ns>
```
Identify the current step and message (`Paused` reason / `InvalidSpec` detail).

### 2. For InvalidSpec, find the missing reference
```bash
kubectl --context k-<x>-<env> -n <ns> describe rollout <name> | grep -A3 -i invalidspec
kubectl --context k-<x>-<env> -n <ns> get virtualservice
```

---

## Fix options

### Option 1 — Promote the canary (Owner: operator/DevProd) — if the pause is intended and the canary is healthy
```bash
kubectl --context k-<x>-<env> argo rollouts promote <name> -n <ns>
# or promote --full to skip remaining steps
```

### Option 2 — Fix the InvalidSpec (Owner: DevProd)
Create/repair the referenced VirtualService (or gate it correctly in the chart values), commit to `<BRANCH>`, sync.

### Option 3 — Abort + roll back (Owner: DevProd) — if the canary is bad
```bash
kubectl --context k-<x>-<env> argo rollouts abort <name> -n <ns>
kubectl --context k-<x>-<env> argo rollouts undo <name> -n <ns>
```

### Option 4 — Reconcile pipeline wait vs intended pause (Owner: DevProd)
If a deliberate pause is hanging CI in dev, align the `ci.yaml` steps with the pipeline's wait semantics (dev usually instant).

---

## Verification

- `kubectl argo rollouts get rollout <name>` shows `Healthy` at the intended weight; ArgoCD app `Healthy`.

---

## Escalation / handoff

- Page: DevProd.
- Attach: rollout status output, the `ci.yaml` `rollout.overrides`, any `InvalidSpec` detail.

---

## References

- Both: `k8s/charts/{ai-agent,mcp-server,next-app}/templates/deployment.yaml`, `k8s/charts/ai-agent/values.yaml`
- External: `litellm-infra-external/k8s/charts/mcp-server/templates/deployment.yaml`, `docs/tickets/canary-deployment-argo-rollouts.md`
- Related runbooks: RB‑07 (no auto-rollback), RB‑08 (analysis abort), RB‑04 (pipeline wait)
