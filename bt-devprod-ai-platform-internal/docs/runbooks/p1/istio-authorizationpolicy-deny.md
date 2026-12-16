# Runbook: AuthorizationPolicy cross-namespace deny

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** DevProd
**Severity:** P1
**Related code:** `k8s/charts/ai-agent/templates/authorization-policy.yaml`

---

## Ownership & triage banner

> **Who fixes this:** DevProd. Istio AuthorizationPolicies allow only specific source namespaces to
> call a service. A caller from an un-allowed namespace gets a 403 "RBAC: access denied" — distinct
> from a 503 (which is RB‑10).
> **Triage rule:** entirely DevProd (AuthorizationPolicy allow-list in the chart).

---

## Symptom

```
RBAC: access denied
```
returned as HTTP 403 from the destination's Istio sidecar after a deploy or a new caller is added.
Mesh-internal calls fail; the ingress path may still work.

---

## Quick triage

1. **403 vs 503:** "RBAC: access denied" / 403 ⇒ this runbook. 503 with `UF/UC/NR` ⇒ RB‑10.
2. **Who's the caller:** identify the source namespace/service of the denied request (sidecar logs).
3. **Allow-list:** `kubectl --context k-<x>-<env> -n <ns> get authorizationpolicy -o yaml`.

---

## Root-cause classes

1. **Caller namespace not in the allow-list** — external ai-agent allows the `litellm` namespace; internal ai-agent allows `istio-ingress`, the product namespace, and `monitoring` — **not** `litellm`. A new cross-namespace caller must be added explicitly.
   - External: `litellm-infra-external/k8s/charts/ai-agent/templates/authorization-policy.yaml`
   - Internal: `bt-devprod-ai-platform-internal/k8s/charts/ai-agent/templates/authorization-policy.yaml`

---

## Platform variants

| Allowed source namespaces | External | Internal |
|---|---|---|
| Default allow-list | `istio-system`, `litellm`, same-namespace | `istio-ingress`, product namespace, `monitoring` |

> Porting a service from external to internal (or vice versa) commonly breaks here because the allowed source namespaces differ.

---

## Diagnosis

### 1. Confirm it's an AuthorizationPolicy deny
```bash
kubectl --context k-<x>-<env> -n <ns> logs <dest-pod> -c istio-proxy --tail=100 | grep -i "rbac"
```

### 2. Identify caller principal/namespace
The denied log line carries the source workload/namespace; compare against the AuthorizationPolicy `from.source.namespaces`.

---

## Fix options

### Option 1 — Add the caller namespace (Owner: DevProd)
Add the source namespace to the service's AuthorizationPolicy in the chart values/template; commit to `<BRANCH>`, sync.

### Option 2 — Correct a port-platform mismatch (Owner: DevProd)
When moving a service between platforms, align the allow-list to that platform's namespaces (see Platform variants).

---

## Verification

- The previously-denied call returns 200; no further "RBAC: access denied" in the destination sidecar logs.

---

## Escalation / handoff

- Page: DevProd.
- Attach: the istio-proxy RBAC deny log line (with source), the AuthorizationPolicy YAML.

---

## References

- Both: `k8s/charts/ai-agent/templates/authorization-policy.yaml`
- Related runbooks: RB‑10 (Istio 503/mTLS)
