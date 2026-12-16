# Runbook: Kyverno blocks ArgoCD wildcard RBAC

**Status:** Active
**Applies to:** Internal (documented blocker); external sub-instances may survive via existing-violation allowance
**Owner / Triage:** shared
**Severity:** P1
**Related code:** `docs/sre-asks/kyverno-rbac-wildcards-argocd.md`, `k8s/base/argocd/policy-exceptions.yaml`

---

## Ownership & triage banner

> **Who fixes this:** Kyverno's `restrict-rbac-wildcards` policy (SRE-managed) rejects ArgoCD's
> wildcard ClusterRoles, so the ArgoCD install fails admission and the whole GitOps chain stalls.
> **Triage rule:** the policy itself is **SRE** (base policy / name exclusion). The
> **PolicyException** that carves out ArgoCD is **DevProd** (applied to the SRE-managed namespace).

---

## Symptom

Main ArgoCD (or a sub-instance) install/sync fails admission:

```
admission webhook "validate.kyverno.svc" denied the request:
  restrict-rbac-wildcards: ClusterRole argocd-application-controller uses wildcard verbs/resources
```
ClusterRoles `argocd-application-controller` / `argocd-server` are never created; dependent
Applications never reconcile.

---

## Quick triage

1. **Confirm the deny:** `kubectl --context k-int-tooling -n argocd get events | grep -i kyverno` or the failed sync message.
2. **Policy present:** `kubectl --context k-int-tooling get clusterpolicy restrict-rbac-wildcards`.
3. **Exception present:** `kubectl --context k-int-tooling -n argocd get policyexception`.

---

## Root-cause classes

1. **`restrict-rbac-wildcards` lacks an `argocd-*` exclusion** — SRE base policy; documented in `bt-devprod-ai-platform-internal/docs/sre-asks/kyverno-rbac-wildcards-argocd.md`.
2. **Missing/incorrect PolicyException** — DevProd applies a Kyverno `PolicyException` for the ArgoCD ClusterRoles (`k8s/base/argocd/policy-exceptions.yaml`). If absent or mis-scoped, admission denies.
3. **ApplicationSet/Rollouts wildcard ClusterRoles also blocked** — same class for `argo-rollouts` (`docs/sre-asks/kyverno-rbac-wildcards-argo-rollouts.md`).

---

## Diagnosis

### 1. Read the admission denial
The denial names the policy and the offending ClusterRole — confirms this runbook.

### 2. Check exception scope
```bash
kubectl --context k-int-tooling -n argocd get policyexception -o yaml
```
Confirm it covers the exact ClusterRole names and the install namespace.

---

## Fix options

### Option 1 — Apply / correct the PolicyException (Owner: DevProd)
Ensure `k8s/base/argocd/policy-exceptions.yaml` exempts the ArgoCD (and Rollouts) wildcard ClusterRoles in the right namespace; sync.

### Option 2 — Add the name exclusion to the base policy (Owner: SRE)
SRE excludes `argocd-*` / `argo-rollouts-*` from `restrict-rbac-wildcards`, or allows existing violations during bootstrap.

---

## Verification

- The ArgoCD ClusterRoles are created; the ArgoCD install/sub-instance reaches `Synced`/`Healthy`.
- No further Kyverno denials in `argocd` events.

---

## Escalation / handoff

- Page: DevProd (apply exception) and SRE (base policy) together — this is a coordination point.
- Attach: the admission denial text, the current PolicyException, the ClusterPolicy.

---

## References

- Internal: `bt-devprod-ai-platform-internal/k8s/base/argocd/policy-exceptions.yaml`, `docs/sre-asks/kyverno-rbac-wildcards-argocd.md`, `docs/sre-asks/kyverno-rbac-wildcards-argo-rollouts.md`
- Related runbooks: RB‑01 (sub-instance connectivity), RB‑02 (ApplicationSet)
