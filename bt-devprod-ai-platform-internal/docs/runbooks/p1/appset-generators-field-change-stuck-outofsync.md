# Runbook: AppSet `spec.generators` field change deploys to dev but stays OutOfSync on UAT/prod

**Status:** Active
**Applies to:** External (UAT/prod) — Internal is **not** affected (already remediated; see Platform variants)
**Owner / Triage:** DevProd
**Severity:** P1
**Updated:** 2026-06-24
**Related code:** `litellm-infra-external/k8s/overlays/tooling/manages-{uat,prod}/root-app.yaml` (the `ciRef` `ignoreDifferences`) · `litellm-infra-external/k8s/overlays/{uat,prod}/argocd/{ai-agents,agents-services}-appset.yaml`
**Related PRs:** Internal remediation: `bt-devprod-ai-platform-internal` `products-ci-refs` ConfigMap + `_resolve_product_ci_ref` (the reference fix)

---

## Ownership & triage banner

> **Who fixes this:** DevProd. It is a GitOps/AppSet wiring issue, not an app, image, or cluster problem.
> **Triage rule:** if a value under an AppSet's `spec.generators` was bumped in git and rolled out on dev but not UAT/prod → **DevProd** (this runbook). If the image tag itself isn't moving → that's Image Updater (RB‑03), not this.

---

## Symptom

You bump a value that lives in an ApplicationSet's `spec.generators` (e.g. `pgbouncerTag`, a `quota*`, `langgraphRdsHost`, `activeCallsThreshold`) in git and push it. **Dev picks it up; UAT and prod do not.** The workload keeps running the old value.

In Argo, the env's root app is OutOfSync but claims it synced:

```
$ argocd app get ai-platform-apps   # (argocd-uat / argocd-prod)
Sync Status:   OutOfSync
Health Status: Healthy
# ...the only OutOfSync child resources are the AppSets:
argoproj.io  ApplicationSet  ai-agents-services  OutOfSync
argoproj.io  ApplicationSet  agents-services     OutOfSync
# ...yet the last operation "Succeeded":
Operation:     Sync
Phase:         Succeeded
Message:       successfully synced (all tasks run)
```

The generated child app (e.g. `ai-agents-backend`) reports **Synced / Healthy** — because it's synced to its own *stale* generated values. Worked example: a `pgbouncer` bump `v1.25.1-p0 → v1.25.2-p0` deployed on dev, but UAT/prod `ai-agents-backend` pods stayed on `pgbouncer:v1.25.1-p0`.

---

## Platform variants

This is a genuine behavioral divergence — **not** just a parameter difference.

| Aspect | External | Internal |
|---|---|---|
| Where the CI-pinned `ciRef` lives | Inside the AppSet (`spec.generators[...].plugin.input.parameters.ciRef`), CI-patched per env | In a `products-ci-refs` ConfigMap mounted into the plugin (`/etc/ci-refs/<env>:<slug>`); plugin resolves via `_resolve_product_ci_ref` |
| `ignoreDifferences` on the AppSet | Yes — `ciRef` ignored via **`jqPathExpressions` array wildcard** | None needed (no CI-mutated field inside the AppSet) |
| Affected by this freeze | **Yes** | **No** — `spec.generators` has no ignored sub-path, so all generators fields sync from git normally |

Internal is the reference for the durable fix below — it already moved `ciRef` out of the AppSet.

---

## Quick triage

Run against the **tooling** cluster (the sub-instances `argocd-uat` / `argocd-prod` live there), context `k-ext-tooling`.

1. Confirm only the AppSets are OutOfSync (not a child app):
   `kubectl --context k-ext-tooling get applications -n argocd-uat` → `ai-platform-apps` OutOfSync, AppSets OutOfSync, child apps Synced.
2. Confirm the sync "succeeded" but the field didn't land — compare live vs git:
   `kubectl --context k-ext-tooling get applicationset ai-agents-services -n argocd-uat -o yaml` → the `list.elements[].<field>` is still the OLD value while git has the new one.
3. Confirm dev is fine (`kubectl --context k-ext-tooling get applications -n argocd-dev`) — dev has no AppSet `ignoreDifferences`, which is the tell.

---

## Root-cause classes

1. **Array-wildcard ignore freezes sibling fields** — `litellm-infra-external/k8s/overlays/tooling/manages-{uat,prod}/root-app.yaml` — the root app sets `RespectIgnoreDifferences=true` + `ServerSideApply=true` and ignores `ciRef` via `jqPathExpressions: .spec.generators[].matrix.generators[].plugin.input.parameters.ciRef`. ArgoCD mishandles `[]`-wildcard ignores on arrays during SSA sync: it preserves the whole live `spec.generators` subtree, so any *other* git change in that subtree (your `pgbouncerTag`, quotas, etc.) is never applied. The sync still reports success. This is the cause for the symptom above.
2. (Rule out) **Image not in ECR** — only relevant if the field is an image tag and pods then `ImagePullBackOff`. Not the cause of OutOfSync; that would show Synced + Degraded. Verify with `aws ecr describe-images`.
3. (Rule out) **dev-only success because it's a different mechanism** — dev's `manages-dev/root-app.yaml` has no AppSet `ignoreDifferences`, so dev always applies generators changes. This is why dev works and is a confirming signal, not a separate bug.

---

## Diagnosis

Context: tooling cluster, `k-ext-tooling`, profile `okta-bt-genai-external-tooling`.

### 1. Which child resources are OutOfSync under the root app
```bash
kubectl --context k-ext-tooling get application ai-platform-apps -n argocd-uat \
  -o json | jq -r '.status.resources[] | select(.status!="Synced") | "\(.kind) \(.name)"'
```
Bad result: only `ApplicationSet ai-agents-services` / `agents-services` listed.

### 2. Prove the AppSet sync "succeeded" yet the field is stale
```bash
kubectl --context k-ext-tooling get application ai-platform-apps -n argocd-uat \
  -o jsonpath='{.status.operationState.phase} {.status.operationState.message}{"\n"}'
# → "Succeeded successfully synced (all tasks run)"

# Live value (note generator INDEX differs per AppSet — see Fix):
kubectl --context k-ext-tooling get applicationset ai-agents-services -n argocd-uat \
  -o jsonpath='{.spec.generators[0].matrix.generators[1].list.elements[0].pgbouncerTag}{"\n"}'
# → v1.25.1-p0  (OLD, while git says v1.25.2-p0)
```

### 3. Confirm the running workload is on the old value
```bash
kubectl --context k-ext-uat -n ai-agents get pods -l app.kubernetes.io/name=ai-agents-backend \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.spec.containers[?(@.name=="postgres-proxy")].image}{"\n"}{end}'
```

---

## Fix options

### Option 1 — Immediate unblock: patch the live AppSet field (Owner: DevProd)

Patch the live AppSet's `list.elements[]` value to match git. The AppSet controller regenerates the child app, it rolls, and `ai-platform-apps` returns to Synced. This preserves the CI-pinned `ciRef` (which is the whole reason the ignore exists) and, because live now equals git, self-heal won't fight it.

**The generator index differs per AppSet** — get it wrong and you patch the wrong array element:

```bash
CTX=k-ext-tooling          # tooling cluster hosts the sub-instances
ENV=uat                    # repeat for prod

# ai-agents-services → plugin at matrix.generators[0], LIST at [1]
kubectl --context $CTX -n argocd-$ENV patch applicationset ai-agents-services --type=json \
  -p '[{"op":"replace","path":"/spec/generators/0/matrix/generators/1/list/elements/0/pgbouncerTag","value":"v1.25.2-p0"}]'

# agents-services (cs-external) → LIST at matrix.generators[0]
kubectl --context $CTX -n argocd-$ENV patch applicationset agents-services --type=json \
  -p '[{"op":"replace","path":"/spec/generators/0/matrix/generators/0/list/elements/0/pgbouncerTag","value":"v1.25.2-p0"}]'
```

Replace `pgbouncerTag` / the value with whatever generators field you bumped (`quotaPods`, `langgraphRdsHost`, `activeCallsThreshold`, …). Run for both `uat` and `prod`.

> This is the standing workaround on external — repeat it on each generators-field bump until Option 2 lands.

### Option 2 — Durable fix: relocate `ciRef` out of the AppSet (Owner: DevProd)

Adopt the pattern internal already ships: move per-product `ciRef` into a `products-ci-refs` ConfigMap mounted into the `appset-plugin` pod, resolved by the plugin (`_resolve_product_ci_ref`), keyed by `<env>:<slug>`. Then the AppSet's `spec.generators` carries no CI-mutated field, the AppSet `ignoreDifferences` blocks are deleted, and every generators field syncs from git normally — no more freeze.

Reference implementation (copy from internal):
- `bt-devprod-ai-platform-internal/appset-plugin/main.py` → `_resolve_product_ci_ref`
- `bt-devprod-ai-platform-internal/k8s/base/appset-plugin/products-ci-refs.yaml`
- `bt-devprod-ai-platform-internal/k8s/overlays/tooling/manages-{uat,prod}/services-appset.yaml` (note: plugin input carries `env`, not `ciRef`; no AppSet `ciRef` ignore)

External migration outline: (1) add `products-ci-refs` ConfigMap + plugin mount + `_resolve_product_ci_ref`; (2) drop `ciRef` from `ai-agents`/`agents-services` AppSet `plugin.input.parameters`; (3) delete the two AppSet `ignoreDifferences` entries in `manages-{uat,prod}/root-app.yaml`; (4) change `update-ci-ref` in `ai-agents-external-pipeline-deploy.yaml` and `agents-pipeline-deploy.yaml` to patch the ConfigMap instead of the AppSet.

### Interim alternative — make the ignore precise (Owner: DevProd)

If Option 2 isn't scheduled, replacing the array-wildcard `jqPathExpressions` with an explicit-index `jsonPointers` leaf (`/spec/generators/0/matrix/generators/<plugin-idx>/plugin/input/parameters/ciRef`) is the ArgoCD-documented remedy for the array mishandling. Lower effort, keeps current architecture, but brittle to matrix-generator reordering — verify with the drift test in Verification before trusting it for prod.

---

## Verification

After Option 1 (or 2):

```bash
# AppSet field now matches git, and ai-platform-apps is Synced
kubectl --context k-ext-tooling get application ai-platform-apps -n argocd-uat \
  -o jsonpath='{.status.sync.status}{"\n"}'          # → Synced

# Child app regenerated and pods rolled
kubectl --context k-ext-uat -n ai-agents get pods -l app.kubernetes.io/name=ai-agents-backend \
  -o jsonpath='{range .items[*]}{.spec.containers[?(@.name=="postgres-proxy")].image}{"\n"}{end}' \
  | sort -u            # → all on the new tag
```

Drift test to prove a fix (Option 2 / interim) truly works: patch the live field to a wrong value and confirm self-heal restores git's value **while `ciRef` stays pinned**. If it stays wrong, the fix didn't take.

---

## Escalation / handoff

- Page: DevProd on-call.
- Attach: `ai-platform-apps` `-o yaml` (status block), the `kubectl get applicationset ... -o yaml` showing live vs git field, and which generators field/value was bumped + the git SHA.

---

## References

- External: `litellm-infra-external/k8s/overlays/tooling/manages-{uat,prod}/root-app.yaml` · `litellm-infra-external/k8s/overlays/{uat,prod}/argocd/{ai-agents,agents-services}-appset.yaml` · `litellm-infra-external/appset-plugin/main.py`
- Internal (reference fix): `bt-devprod-ai-platform-internal/appset-plugin/main.py` (`_resolve_product_ci_ref`) · `bt-devprod-ai-platform-internal/k8s/base/appset-plugin/products-ci-refs.yaml`
- Related runbooks: RB‑02 (ApplicationSet generates no Applications), RB‑15 (feature-branch pinning), RB‑24 (ciRef pin lag / wrong manifest vs promoted tag), RB‑22 (expected OutOfSync from Image Updater write-back)
