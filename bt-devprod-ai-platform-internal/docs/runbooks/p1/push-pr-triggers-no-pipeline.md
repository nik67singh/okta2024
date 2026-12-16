# Runbook: Push/PR triggers no pipeline

**Status:** Active
**Applies to:** External + Internal (all repos)
**Owner / Triage:** shared
**Severity:** P1
**Related code:** `k8s/.../argo-events/eventsource-github.yaml`, sensor manifests, webhook ExternalSecret

---

## Ownership & triage banner

> **Who fixes this:** GitHub App webhooks hit an Argo Events EventSource (tooling cluster) →
> per-repo Sensor → Argo Workflow. A break is in the webhook delivery, the HMAC secret, the
> EventSource ingress, or the Sensor filter.
> **Triage rule:** if GitHub deliveries fail at the edge (TLS/DNS/ingress) → **SRE** (ingress/DNS/cert).
> If deliveries arrive but no workflow starts (HMAC, sensor filter, RBAC) → **DevProd**.

---

## Symptom

A push or PR produces no CI/CD: GitHub App → Settings → Advanced shows failed/redelivered
webhook deliveries, or deliveries are `200` but no workflow appears in `argo-workflows`.

---

## Quick triage

1. **GitHub delivery status:** in the GitHub App's Advanced/Deliveries tab — non-200 ⇒ edge/secret; 200 ⇒ sensor side.
2. **EventSource health:** `kubectl --context k-<x>-tooling -n argo-events get eventsource,pods` and logs for signature errors.
3. **Sensor health:** `kubectl --context k-<x>-tooling -n argo-events get sensor` and logs.

---

## Root-cause classes

1. **HMAC signature mismatch** — webhook secret in SM (`<SM_PREFIX>/argo-events/github-webhook`) doesn't match the GitHub App config. EventSource: external `litellm-infra-external/k8s/base/argo-events/eventsource-github.yaml`; internal `k8s/charts/agents-platform-events/templates/eventsource-github.yaml`.
2. **Webhook ExternalSecret not synced before EventSource** — sync-wave `-2` secret, wave `1` EventSource; if the secret is missing the EventSource crash-loops. See RB‑05.
3. **GitHub App not installed on the repo** — repo missing from the EventSource repos list / `products.yaml` (`events.enabled` opt-out on internal).
4. **Webhook URL / ingress / cert mismatch** — external `https://argo-events.agents.okta.com`; internal origin hostname (see [github-webhook-origin-domain-migration.md](./github-webhook-origin-domain-migration.md)).
5. **Missing `image.tag` on brand-new Applications** — ApplicationSet creates apps without a tag; Image Updater skips apps that fail helm template (`Unknown` sync). Fix: appset-plugin ECR bootstrap should seed newest ECR tag automatically (requires `appset-plugin` Pod Identity — see `docs/sre-asks/appset-plugin-ecr-bootstrap-pia.md`). Optional override: `versions.yaml` pin for `<argoApp>-<env>`. Manual bootstrap: patch `spec.source.helm.parameters` with `image.tag`.
6. **Sensor filter excludes the event** — wrong `body.repository.full_name`, base-branch filter (internal PR sensor anchors to `primaryBranch`), or platform-repo push sensor disabled (external push sensor commented out in `k8s/base/argo-events/kustomization.yaml`).
7. **Sensor RBAC can't submit workflows** — `k8s/base/argo-events/rbac.yaml`.

---

## Diagnosis

### 1. Edge vs internal
Check GitHub delivery response codes. `401`/signature ⇒ root cause 1/2. Timeout/TLS ⇒ root cause 4. `200` with nothing downstream ⇒ root cause 3/5/6.

### 2. EventSource logs
```bash
kubectl --context k-<x>-tooling -n argo-events logs <eventsource-pod> | grep -iE "signature|secret|error"
```

### 3. Sensor logs + filter
```bash
kubectl --context k-<x>-tooling -n argo-events logs <sensor-pod> | tail -50
```
Compare the incoming `repository.full_name` / `ref` against the sensor's filter.

---

## Fix options

### Option 1 — Re-sync / correct the webhook secret (Owner: DevProd; SRE if SM value)
Ensure SM `github-webhook` matches the GitHub App secret; re-sync the ExternalSecret (RB‑18). Redeliver the webhook.

### Option 2 — Install the GitHub App / enable events (Owner: DevProd)
Install the App on the repo and add it to the EventSource repos list / `products.yaml` (`events.enabled: true`).

### Option 3 — Fix ingress/DNS/cert (Owner: SRE)
Restore the `argo-events` ingress endpoint reachability.

### Option 4 — Fix the sensor filter or RBAC (Owner: DevProd)
Correct `full_name`/base-branch/ref filter, or enable the disabled push sensor; ensure `argo-events-sa` can create Workflows.

---

## Verification

- A fresh push/PR produces a webhook delivery `200` and a corresponding workflow in `argo-workflows`.

---

## Escalation / handoff

- Page: DevProd (triage). Hand to SRE on ingress/DNS/cert.
- Attach: GitHub delivery payload + response, EventSource/Sensor logs.

---

## References

- External: `litellm-infra-external/k8s/base/argo-events/{eventsource-github,external-secret,sensor-*,rbac,kustomization}.yaml`
- Internal: `bt-devprod-ai-platform-internal/k8s/charts/agents-platform-events/`, `k8s/charts/agents-platform-sensor/templates/`, `k8s/base/argo-events/rbac.yaml`, `products.yaml`
- Related runbooks: RB‑12 (wrong env), RB‑21 (EventBus), RB‑05 (webhook secret)
