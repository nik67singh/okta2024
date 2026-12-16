# Runbook: Istio 503 (NR/UF/UC) & mTLS failures

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** shared
**Severity:** P0
**Related code:** `k8s/charts/ai-agent/templates/{virtualservice,peer-authentication}.yaml`

---

## Ownership & triage banner

> **Who fixes this:** services run behind an Istio sidecar with STRICT mTLS; north/south traffic
> arrives via the ingress gateway → VirtualService → pod.
> **Triage rule:** if the sidecar isn't injected, mTLS PeerAuthentication is misconfigured, or the
> VirtualService route/timeout is wrong → **DevProd** (manifests/charts). If istiod, the ingress
> gateway, or the ALB itself is unhealthy → **SRE** (Istio install / ALB).

---

## Symptom

Client sees `503 Service Unavailable`; Istio access logs carry a response-flag:

```
"GET /... HTTP/1.1" 503 UF ...     # upstream connection failure (often mTLS/sidecar)
"... 503 UC ..."                   # upstream connection termination (long stream cut)
"... 503 NR ..."                   # no route (VirtualService/Gateway host mismatch)
```
A pod showing `1/1` instead of `2/2` is missing its sidecar.

---

## Platform variants

| Aspect | External | Internal |
|---|---|---|
| Ingress namespace allowed by NetworkPolicy | `istio-system` | `istio-ingress` |
| ALB idle timeout | ~1900s | ~300s (tighter — cuts long SSE/LLM streams sooner) |
| istiod / gateway owner | same repo | **SRE** |

---

## Quick triage

1. **Sidecar present?** `kubectl --context k-<x>-<env> -n <ns> get pod <pod>` — `2/2` expected; `1/1` ⇒ injection missing.
2. **Which flag?** Tail gateway/sidecar access logs for `UF`/`UC`/`NR`.
3. **mTLS mode:** `kubectl --context k-<x>-<env> -n <ns> get peerauthentication -o yaml | grep mode`.

---

## Root-cause classes

1. **Sidecar not injected** — pod template needs `sidecar.istio.io/inject: 'true'` (charts) and the namespace `istio-injection` label (external per-chart; internal `product-namespace/templates/namespace.yaml` `istio-injection: enabled`). `1/1` + `UF`.
2. **STRICT mTLS without a sidecar on caller or callee** — `peer-authentication.yaml` `mode: STRICT`. Plaintext to a STRICT mesh ⇒ `UF`/TLS errors.
3. **Metrics scrape blocked by STRICT mTLS** — needs a port-level PERMISSIVE override for metrics ports (external ai-agent PA has it; confirm on internal when enabling metrics).
4. **VirtualService timeout vs long LLM request / `UC`** — VS `timeout: 300s`, `perTryTimeout: 295s`; combined with ALB idle timeout cuts long streams (`UC`).
5. **Gateway/VirtualService host mismatch / `NR`** — VS `ingress.host` must match the Gateway hosts; otherwise Istio returns 404/`NR`. See RB‑26 (backlog) for multi-product host collisions.
6. **NetworkPolicy blocks the ingress namespace** — external chart NP allows `istio-system`; internal allows `istio-ingress` (`product-namespace .../network-policy.yaml`). Wrong NS ⇒ L4 drop despite correct Istio config.
7. **AuthorizationPolicy deny** — 403 "RBAC: access denied" (distinct from 503) — see RB‑20.

---

## Diagnosis

### 1. Confirm sidecar + mTLS
```bash
kubectl --context k-<x>-<env> -n <ns> get pod <pod> -o jsonpath='{.spec.containers[*].name}'
istioctl --context k-<x>-<env> proxy-status            # SYNCED across xDS?
```

### 2. Read the response flag
Tail the ingress gateway logs (and the destination sidecar) and isolate `UF`/`UC`/`NR` for the failing route.

### 3. Check route + host
```bash
kubectl --context k-<x>-<env> -n <ns> get virtualservice <name> -o yaml | grep -A3 -E "hosts:|timeout:|route:"
```
Confirm the VS host matches the Gateway and the destination subset/service exists.

---

## Fix options

### Option 1 — Restore sidecar injection (Owner: DevProd)
Ensure namespace label + pod annotation; restart the workload so the sidecar injects (`2/2`).

### Option 2 — Fix PeerAuthentication / metrics ports (Owner: DevProd)
Align mTLS mode with reality; add port-level PERMISSIVE for metrics if scrapes fail.

### Option 3 — Raise timeouts for long LLM streams (Owner: shared)
Increase the VS timeout and the ALB idle timeout annotation (esp. internal's ~300s) so SSE/stream responses aren't cut (`UC`). SRE owns ALB attributes if not annotation-driven.

### Option 4 — Fix Gateway/VS host or NetworkPolicy (Owner: DevProd)
Correct the VS `host`/Gateway binding (`NR`) or allow the correct ingress namespace in the NP.

### Option 5 — istiod / gateway / ALB unhealthy (Owner: SRE)
If `proxy-status` shows widespread STALE or the gateway pods/ALB targets are unhealthy, escalate to SRE.

---

## Verification

- Failing route returns 200; access logs show `-` flag (no error flag).
- Pods report `2/2`; `istioctl proxy-status` is `SYNCED`.

---

## Escalation / handoff

- Page: DevProd (triage). Hand to SRE for istiod/gateway/ALB health.
- Attach: access-log lines with the response flag, `proxy-status`, the VS/PeerAuthentication YAML.

---

## References

- Both: `k8s/charts/ai-agent/templates/{virtualservice,peer-authentication,authorization-policy}.yaml`
- External: `litellm-infra-external/k8s/base/apps/istio/ingress-gateway.yaml`, `k8s/overlays/<env>/patches/gateway.yaml`
- Internal: `bt-devprod-ai-platform-internal/k8s/charts/product-namespace/templates/{namespace,peer-authentication,network-policy}.yaml`; istiod/gateway in `bt-sre-platform-pipeline`
- Related runbooks: RB‑08 (5xx driving canary abort), RB‑20 (AuthorizationPolicy deny), RB‑26/RB‑27 (host mismatch / ALB — backlog)
