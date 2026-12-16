# Runbook: Feature-branch pinning stale / deleted

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** DevProd
**Severity:** P1
**Related code:** `k8s/overlays/tooling/argocd/*` (`targetRevision`), `appset-plugin/main.py` (`PLATFORM_FALLBACK_BRANCH`)

---

## Ownership & triage banner

> **Who fixes this:** DevProd. During the buildout, git-sourced ArgoCD `Application`/`ApplicationSet`
> and Image Updater write-back are **pinned to a feature branch** (`<BRANCH>`), not `main`.
> **Triage rule:** entirely DevProd (GitOps targetRevision / plugin fallback branch).

---

## Symptom

Two failure shapes:

1. **Stale:** a fix merged to `main` never reaches the cluster — ArgoCD shows old manifests despite a merged PR.
2. **Broken:** the feature branch was deleted or force-pushed, and Applications go Degraded with:
```
rpc error: ... Unable to resolve '<branch>' to a commit SHA
```

---

## Quick triage

1. **What ref is pinned?** `kubectl --context k-<x>-tooling -n argocd-<env> get application <app> -o jsonpath='{.spec.source.targetRevision}'`.
2. **Does the branch exist?** Confirm `<BRANCH>` exists on the remote and has the expected commit.
3. **Plugin fallback:** check the appset-plugin `PLATFORM_FALLBACK_BRANCH` value (serves `products.yaml`/`ci.yaml` if the primary ref is missing).

---

## Root-cause classes

1. **GitOps still pinned to the feature branch after merge** — `targetRevision: <BRANCH>` across `k8s/overlays/tooling/argocd/{root-app,manages-<env>-app,argocd-instance-<env>}.yaml` and `helm-addons/kustomization.yaml`. Fixes on `main` are invisible until retargeted.
2. **Feature branch deleted / force-pushed while referenced** — widespread `Unable to resolve revision`; also pins on child apps (e.g. `manages-<env>/product-namespace-app.yaml`).
3. **`PLATFORM_FALLBACK_BRANCH` serves stale registry** — `appset-plugin/main.py` default `<BRANCH>`; after `main` catches up, the plugin may still read the fallback until the pin is moved.

---

## Diagnosis

### 1. Compare pinned ref vs where the fix landed
If the fix is on `main` but apps pin `<BRANCH>`, that's the stale case (root cause 1).

### 2. Confirm branch existence
A deleted/force-pushed `<BRANCH>` produces `Unable to resolve revision` on sync (root cause 2).

### 3. Check the plugin fallback
The plugin's `PLATFORM_FALLBACK_BRANCH` decides which ref serves the registry when the primary is absent.

---

## Fix options

### Option 1 — Restore the branch (Owner: DevProd) — fastest for the "broken" case
Re-create/repush `<BRANCH>` at the intended commit so resolution succeeds; sync.

### Option 2 — Merge the fix into the pinned branch (Owner: DevProd) — for the "stale" case
Until GO-LIVE retargets to `main`, land fixes on `<BRANCH>` (or cherry-pick) so GitOps sees them.

### Option 3 — Retarget to `main` (Owner: DevProd) — the eventual fix
Once the feature branch merges, switch `targetRevision` (and `PLATFORM_FALLBACK_BRANCH`) to `main` across the overlay. Deliberate, reviewed change — update `platform-parameters.md` afterward.

---

## Verification

- `kubectl get application <app>` resolves the ref; Applications return to `Synced`.
- A change on the pinned ref appears in the cluster.

---

## Escalation / handoff

- Page: DevProd.
- Attach: the pinned `targetRevision`, branch state, plugin fallback value.

---

## References

- External: `litellm-infra-external/k8s/overlays/tooling/argocd/kustomization.yaml`, `manages-dev/root-app.yaml`, `argocd-instance-dev.yaml`, `appset-plugin/main.py`
- Internal: `bt-devprod-ai-platform-internal/k8s/overlays/tooling/argocd/{root-app,manages-dev-app,argocd-instance-dev}.yaml`, `k8s/overlays/tooling/helm-addons/kustomization.yaml`, `appset-plugin/main.py`
- Parameters: `platform-parameters.md` (bootstrap branch row)
- Related runbooks: RB‑02 (ApplicationSet), RB‑24 (ciRef — backlog)
