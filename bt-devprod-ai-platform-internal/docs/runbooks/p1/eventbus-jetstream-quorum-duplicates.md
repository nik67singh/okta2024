# Runbook: EventBus / JetStream quorum loss & duplicate events

**Status:** Active
**Applies to:** External + Internal (tooling cluster)
**Owner / Triage:** DevProd
**Severity:** P1
**Related code:** `k8s/base/argo-events/eventbus.yaml`, `eventbus-pdb.yaml`

---

## Ownership & triage banner

> **Who fixes this:** DevProd. Argo Events uses a 3-node JetStream EventBus. Quorum loss stops all
> sensors from receiving; recovery (or a sensor restart) can replay recent events and double-fire
> workflows.
> **Triage rule:** DevProd (EventBus/sensors). The known fix for split-brain is to restart sensors
> **after all 3 EventBus pods are Running**.

---

## Symptom

- Sensors are subscribed but receive nothing (no workflows on push/PR), or
- After an EventBus recovery, the **same** push triggers multiple CD workflows minutes apart, or
- A manually-redelivered GitHub webhook produces nothing (deduped within the 60s window).

---

## Quick triage

1. **EventBus pods:** `kubectl --context k-<x>-tooling -n argo-events get pods -l eventbus-name` — all 3 `Running`?
2. **Sensor receipt:** `kubectl --context k-<x>-tooling -n argo-events logs <sensor-pod> --tail=50` — receiving events?
3. **Duplicates:** `kubectl --context k-<x>-tooling -n argo-workflows get wf --sort-by=.metadata.creationTimestamp | tail` — two runs for one push?

---

## Root-cause classes

1. **JetStream quorum loss / split-brain** — fewer than 2 of 3 pods healthy; sensors stop receiving. Config + recovery note in `eventbus.yaml` (both repos); `eventbus-pdb.yaml` `maxUnavailable: 1`.
2. **Sensor restart replays stale events** — `streamConfig.maxage: 2m`, `duplicates: 60s`; a sensor restart within the retention window can re-deliver, double-firing CD.
3. **GitHub redelivery deduped within 60s** — `X-GitHub-Delivery` → `Nats-Msg-Id`; a manual redelivery inside the dedup window is intentionally dropped.

---

## Diagnosis

### 1. Assess EventBus health
```bash
kubectl --context k-<x>-tooling -n argo-events get pods -l eventbus-name -o wide
kubectl --context k-<x>-tooling -n argo-events logs <eventbus-pod> --tail=80 | grep -iE "raft|quorum|leader"
```

### 2. Check for duplicate workflows
Correlate the duplicate `<product>-cd-<env>-*` workflows with a single push SHA. The env mutex limits concurrency but won't prevent sequential replays.

---

## Fix options

### Option 1 — Restore quorum, then restart sensors (Owner: DevProd) — the documented fix
Wait until all 3 EventBus pods are `Running`, then restart the sensors so subscriptions re-bind cleanly:
```bash
kubectl --context k-<x>-tooling -n argo-events rollout restart deploy -l app=sensor   # or per-sensor
```

### Option 2 — Tolerate benign duplicates (Owner: on-call)
The deploy template's env mutex serializes same-product/env runs and supersedes older ones (RB‑04). A duplicate that gets superseded is harmless — confirm the latest run is authoritative.

### Option 3 — Expect dedup on manual redelivery (Owner: on-call)
If a redelivery within 60s produced nothing, wait past the window or push a new commit.

---

## Verification

- All 3 EventBus pods `Running`; sensors receive a fresh test push and submit exactly one workflow.

---

## Escalation / handoff

- Page: DevProd.
- Attach: EventBus pod states + raft logs, sensor logs, the duplicate/missing workflow list.

---

## References

- Both: `k8s/base/argo-events/eventbus.yaml`, `eventbus-pdb.yaml`
- Related runbooks: RB‑11 (no pipeline), RB‑04 (superseded runs / mutex)
