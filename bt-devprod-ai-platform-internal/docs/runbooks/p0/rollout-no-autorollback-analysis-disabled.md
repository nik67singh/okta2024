# Runbook: Bad deploy at 100% with no auto-rollback (analysis disabled)

**Status:** Active
**Applies to:** External + Internal — **all internal envs** and external dev + new-product AppSets
**Owner / Triage:** DevProd
**Severity:** P0
**Related code:** `appset-plugin/main.py` (`_DEFAULT_ROLLOUT_STEPS`), `k8s/overlays/.../services-appset.yaml`

---

## Ownership & triage banner

> **Who fixes this:** DevProd. On most of the fleet, canary AnalysisTemplates are **disabled** and
> the default rollout step is **instant `setWeight: 100`**. A broken revision therefore takes 100%
> of traffic with **no automatic rollback** — recovery is a manual operator action.
> **Triage rule:** entirely DevProd (Rollouts/AppSet). There is no SRE component here.

---

## Symptom

A newly deployed revision is serving all traffic and is unhealthy (5xx, crash-loops, bad
behavior), and there are **no AnalysisRun resources** and no automatic rollback:

```
kubectl argo rollouts get rollout <name>   →   Status: Healthy (but wrong image), Steps: setWeight 100
kubectl get analysisrun -n <ns>            →   No resources found
```

---

## Platform variants

| Where | Canary analysis | Default steps |
|---|---|---|
| External UAT/prod **legacy** `ai-agents` apps | **Enabled** (95% / 30s) — see RB‑08 | from plugin/ci.yaml |
| External dev + new-product `agents-services` AppSet | Disabled | instant `setWeight: 100` |
| Internal — **all envs** | Disabled | instant `setWeight: 100` |

> If you *expected* an automatic abort and didn't get one, you are almost certainly on a
> disabled-analysis path. Only external UAT/prod legacy apps auto-rollback (RB‑08).

---

## Quick triage

1. **Confirm the bad revision is live:** `kubectl --context k-<x>-<env> argo rollouts get rollout <name> -n <ns>`.
2. **Confirm no analysis exists:** `kubectl --context k-<x>-<env> -n <ns> get analysisrun` (empty ⇒ this runbook).
3. **Identify the last-good revision:** `kubectl --context k-<x>-<env> argo rollouts get rollout <name> -n <ns>` (revision history).

---

## Root-cause classes

1. **Analysis disabled by design** — `analysis.enabled: false` in `bt-devprod-ai-platform-internal/k8s/overlays/tooling/manages-<env>/services-appset.yaml`, external `k8s/overlays/dev/argocd/ai-agents-appset.yaml` and `agents-services-appset.yaml`.
2. **Instant promotion** — `appset-plugin/main.py` `_DEFAULT_ROLLOUT_STEPS = [{setWeight: 100}]` unless overridden via `ci.yaml` `rollout.overrides.<env>.steps`.

---

## Diagnosis

This is not a "why did it break" runbook — it's "the platform won't self-heal, do it manually."
Confirm (1) the bad revision is at 100% and (2) no analysis gate exists, then act immediately.

---

## Fix options

### Option 1 — Manual rollback to last-good (Owner: on-call / DevProd) — do this first in prod
```bash
kubectl --context k-<x>-<env> argo rollouts undo <name> -n <ns>            # previous revision
# or pin an explicit revision:
kubectl --context k-<x>-<env> argo rollouts undo <name> -n <ns> --to-revision=<n>
```
Then verify traffic shifts back to the healthy revision.

### Option 2 — Block the bad image from re-deploying (Owner: DevProd)
If Image Updater would just re-apply the bad tag, address the source (revert the app commit / delete the bad ECR tag per your platform's promotion model) — see RB‑03 / RB‑24.

### Option 3 — Add a progressive canary + analysis for this service (Owner: DevProd) — preventative
In the product's `cicd/ci.yaml`, set `rollout.overrides.<env>.steps` to a graduated weight ladder and enable analysis. Requires the Prometheus auth secret to exist (RB‑08); on internal that secret is currently `enabled: false`, so coordinate with SRE first.

---

## Verification

- `kubectl argo rollouts get rollout <name>` shows the healthy revision at 100%.
- Error rate / behavior returns to baseline.

---

## Escalation / handoff

- Page: DevProd. This is a manual-action incident; there is no auto-recovery.
- Attach: rollout status, the bad vs last-good revision/image.

---

## References

- Both: `appset-plugin/main.py`
- Internal: `bt-devprod-ai-platform-internal/k8s/overlays/tooling/manages-<env>/services-appset.yaml`
- External: `litellm-infra-external/k8s/overlays/dev/argocd/{ai-agents-appset,agents-services-appset}.yaml`
- Related runbooks: RB‑08 (analysis enabled → auto-abort), RB‑19 (stuck/paused rollout), RB‑03/RB‑24 (stop re-deploy)
