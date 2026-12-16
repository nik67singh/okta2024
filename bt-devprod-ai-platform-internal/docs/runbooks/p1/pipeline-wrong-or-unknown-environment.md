# Runbook: Pipeline deploys to wrong / "unknown" environment

**Status:** Active
**Applies to:** External + Internal
**Owner / Triage:** DevProd
**Severity:** P1
**Related code:** sensor push manifests, `agents-pipeline-deploy.yaml`, `products.yaml` (`tagPrefix`)

---

## Ownership & triage banner

> **Who fixes this:** DevProd. The environment is derived from the git ref by the push Sensor:
> `main` → dev, `v*.*.*-rc*` → uat, `v*.*.*` → prod. A regex/`tagPrefix` issue routes the deploy to
> the wrong env or yields `unknown`.
> **Triage rule:** entirely DevProd (sensor filter / dataTemplate / `products.yaml`).

---

## Symptom

- A workflow is named `<product>-cd-unknown-*`, or
- A UAT/prod tag push deploys to the wrong env (or nothing), or
- On a shared repo, a tag fires the wrong product's pipeline.

---

## Quick triage

1. **What env did it resolve to?** `kubectl --context k-<x>-tooling -n argo-workflows get wf --sort-by=.metadata.creationTimestamp | tail` — look at the `-cd-<env>-` name.
2. **What ref triggered it?** Inspect the workflow parameters (`git-ref`, `env`).
3. **tagPrefix (internal shared repo):** confirm the tag carries the product's `tagPrefix`.

---

## Root-cause classes

1. **Unanchored / wrong `body.ref` regex** — sensor push filters must be anchored (`^...$`); external `sensor-ai-agents-external-push.yaml`, internal `agents-platform-sensor/templates/sensor-push.yaml`.
2. **Tag format mismatch (semver vs legacy product-prefixed)** — modern sensors use `v*.*.*-rc*` / `v*.*.*`; external legacy per-product chart uses `{product}-uat-rc[0-9]+` / `{product}-prod-v[0-9]+`. A tag in the wrong style is ignored.
3. **Shared-repo tag collision without `tagPrefix`** — internal okta-one vs okta-one-studio share a repo; `products.yaml` `tagPrefix: studio-` disambiguates (`sensor-push.yaml` regex + env dataTemplates).
4. **Env detection falls through to `unknown`** — internal `sensor-push.yaml` dataTemplate else-branch; the deploy template's env mutex/setup must stay in sync.
5. **Shared-repo path filter suppresses CD** — `_helpers.tpl` `pathFilterExpr`; a force-push with empty `commits[]` can bypass path logic.

---

## Diagnosis

### 1. Reproduce the env decision
Compare the pushed ref against the sensor's anchored regex and the env dataTemplate (`contains "-rc"`, `hasPrefix "refs/tags/v"`, tagPrefix variants).

### 2. Check tagPrefix routing (internal shared repo)
Confirm the tag begins with the product's `tagPrefix` and that the sensor's regex includes it.

### 3. Confirm the workflow params
```bash
kubectl --context k-<x>-tooling -n argo-workflows get wf <name> -o jsonpath='{.spec.arguments.parameters}'
```

---

## Fix options

### Option 1 — Fix the sensor regex / anchoring (Owner: DevProd)
Anchor the `body.ref` filter and align env dataTemplates; commit to `<BRANCH>`.

### Option 2 — Use the correct tag format / tagPrefix (Owner: release operator / DevProd)
Re-tag using the supported semver (and `tagPrefix` for shared repos). Delete the mis-routed tag if it caused a wrong-env deploy, and follow RB‑07 to roll back any bad deploy.

### Option 3 — Fix env fall-through (Owner: DevProd)
Ensure every supported ref maps to a real env; keep the deploy template's mutex/setup in sync so `unknown` can't deploy.

---

## Verification

- A correctly-formatted ref produces a workflow named `<product>-cd-<expected-env>-*` and deploys to that env only.

---

## Escalation / handoff

- Page: DevProd.
- Attach: the pushed ref, workflow name + params, the sensor filter snippet.

---

## References

- External: `litellm-infra-external/k8s/base/argo-events/sensor-ai-agents-external-push.yaml`, `k8s/base/apps/agents-platform-sensor/templates/sensor-push.yaml`
- Internal: `bt-devprod-ai-platform-internal/k8s/charts/agents-platform-sensor/templates/{sensor-push,sensor-pr,_helpers.tpl}`, `k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-deploy.yaml`, `products.yaml`
- Related runbooks: RB‑11 (no pipeline), RB‑07 (roll back a wrong-env deploy)
