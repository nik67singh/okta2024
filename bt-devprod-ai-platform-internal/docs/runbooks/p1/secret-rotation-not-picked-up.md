# Runbook: Secret rotation not picked up (1h refresh)

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** shared (on-call action; DevProd if interval is wrong)
**Severity:** P1
**Related code:** `k8s/charts/*/templates/external-secret.yaml` (`refreshInterval: 1h`)

---

## Ownership & triage banner

> **Who fixes this:** secrets sync from AWS Secrets Manager on a `1h` `refreshInterval`, and pods
> read the value at start time. After a rotation, the app keeps using the **old** value until ESO
> re-syncs *and* the pod restarts.
> **Triage rule:** on-call performs the force-sync + bounce. DevProd owns lowering the interval for
> a specific secret if 1h is too slow for it.

---

## Symptom

A secret was rotated in Secrets Manager, but the app keeps failing auth (or using stale creds) for
up to an hour:

```
401/403 from downstream after a known key rotation
```
The K8s Secret still contains the old value, or contains the new value but the pod hasn't restarted.

---

## Quick triage

1. **Did ESO re-sync yet?** `kubectl --context k-<x>-<env> -n <ns> get externalsecret <name> -o jsonpath='{.status.refreshTime}'`.
2. **K8s Secret value:** compare the synced Secret against the new SM value.
3. **Pod start vs sync time:** a pod older than the resync still holds the old value in memory/env.

---

## Root-cause classes

1. **Refresh interval not yet elapsed** — universal `refreshInterval: 1h` in chart templates and platform secrets.
2. **Pod hasn't restarted** — env-mounted secrets are read at start; even after the K8s Secret updates, running pods keep the old value.

> If the ExternalSecret is in `SecretSyncedError` (not just lagging), this is RB‑05, not rotation.

---

## Diagnosis

### 1. Force an immediate re-sync
```bash
kubectl --context k-<x>-<env> -n <ns> annotate externalsecret <name> \
  force-sync="$(date +%s)" --overwrite
```
Watch `status.refreshTime` advance and the K8s Secret value update.

### 2. Confirm the new value landed
```bash
kubectl --context k-<x>-<env> -n <ns> get secret <name> -o jsonpath='{.data.<KEY>}' | base64 -d
```

### 3. Bounce the consuming workload
```bash
kubectl --context k-<x>-<env> -n <ns> rollout restart deploy/<app>   # or the Rollout
```

---

## Fix options

### Option 1 — Force-sync + bounce (Owner: on-call) — standard path
Annotate the ExternalSecret to force a sync, then restart the consuming workload so it picks up the new value.

### Option 2 — Lower the refresh interval for that secret (Owner: DevProd)
If a secret rotates frequently and 1h is too slow, set a shorter `refreshInterval` on that specific ExternalSecret (don't globally shorten — it increases SM API calls).

### Option 3 — Use a reloader pattern (Owner: DevProd) — preventative
For secrets that must roll without manual bounce, wire a checksum/reloader annotation so pods restart on Secret change.

---

## Verification

- The K8s Secret holds the new value and `refreshTime` is recent.
- The restarted workload authenticates successfully with the rotated credential.

---

## Escalation / handoff

- Page: on-call; DevProd if the interval needs changing.
- Attach: ExternalSecret `refreshTime`, old vs new value confirmation, pod age.

---

## References

- Both: `k8s/charts/{ai-agent,next-app,mcp-server}/templates/external-secret.yaml`
- External: `litellm-infra-external/docs/NEW-ENVIRONMENT-SETUP.md` (force-sync note)
- Related runbooks: RB‑05 (ExternalSecret not syncing)
