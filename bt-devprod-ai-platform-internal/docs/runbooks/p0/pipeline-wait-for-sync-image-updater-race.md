# Runbook: Pipeline hangs on wait-for-sync / Image Updater race

**Status:** Active
**Applies to:** External + Internal (all envs)
**Owner / Triage:** DevProd
**Severity:** P0
**Related code:** `k8s/.../ai-agents-external-pipeline-deploy.yaml`, `k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-deploy.yaml`

---

## Ownership & triage banner

> **Who fixes this:** DevProd. After CI pushes an image, the deploy workflow waits for ArgoCD to
> reflect the new tag. Because Image Updater polls ECR asynchronously (~20s) and writes in-cluster,
> the workflow can time out even though everything is healthy.
> **Triage rule:** first confirm Image Updater itself is healthy (RB‑03). If it is, this is a
> timing/mutex issue in the pipeline, owned by DevProd.

---

## Symptom

A deploy workflow step fails with:

```
Image Updater did not update <app> within 120s
```
or the workflow exits cleanly mid-run with:

```
newer deployment superseded this run
```

---

## Quick triage

1. **Is Image Updater broken or just slow?** Check RB‑03 quick triage first. If tags are updating for other apps, this is timing.
2. **Concurrent runs:** `kubectl --context k-<x>-tooling -n argo-workflows get wf -l workflows.argoproj.io/phase=Running` — look for two CD workflows for the same product/env (mutex serializes them).
3. **Did the tag land?** Confirm the Application's running image already matches the pushed tag (the wait may have just been too short).

---

## Root-cause classes

1. **Poll race** — Image Updater's ~20s ECR poll plus reconcile can exceed the workflow's wait budget under load. Logic: `litellm-infra-external/k8s/base/argo-workflows-templates/ai-agents-external-pipeline-deploy.yaml` (`wait-for-sync`); internal `agents-pipeline-deploy.yaml`.
2. **Superseded run** — a newer push for the same product/env grabbed the env mutex; the older workflow is intentionally short-circuited (external: `exit 0`; internal: `continue`).
3. **Image Updater genuinely down** — see RB‑03 (then this wait will always time out).

---

## Diagnosis

### 1. Confirm the tag eventually synced
```bash
kubectl --context k-<x>-tooling -n argocd-<env> get application <app> -o jsonpath='{.status.summary.images}'
```
If it now matches the pushed tag, the deploy actually succeeded and only the wait expired.

### 2. Check for a superseding workflow
```bash
kubectl --context k-<x>-tooling -n argo-workflows get wf --sort-by=.metadata.creationTimestamp | tail
```
A newer `<product>-cd-<env>-*` confirms the supersede path (benign).

### 3. Inspect the wait step logs
Look for repeated poll lines approaching the timeout vs an immediate auth/permission error (the latter ⇒ RB‑03).

---

## Fix options

### Option 1 — Re-run the pipeline (Owner: on-call)
If the tag actually synced (step 1), the deploy is done; re-running confirms green. If superseded, the newer run is authoritative — no action.

### Option 2 — Force an Image Updater poll (Owner: on-call)
`kubectl --context k-<x>-tooling -n argocd rollout restart deploy/argocd-image-updater`, then let the workflow's retry/wait pass.

### Option 3 — Tune the wait budget (Owner: DevProd)
If timeouts recur under normal load, raise the wait/retry in the deploy template (`wait-for-sync`). Keep the env mutex intact so concurrent deploys still serialize.

### Option 4 — Image Updater is down (Owner: SRE/DevProd)
Follow RB‑03.

---

## Verification

- Workflow `wait-for-sync` completes; subsequent steps (migrations wait, rollout wait, postsync) proceed.
- Application running image == pushed tag.

---

## Escalation / handoff

- Page: DevProd.
- Attach: workflow name + step logs, Image Updater logs, the Application image summary.

---

## References

- External: `litellm-infra-external/k8s/base/argo-workflows-templates/ai-agents-external-pipeline-deploy.yaml`
- Internal: `bt-devprod-ai-platform-internal/k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-deploy.yaml`
- Related runbooks: RB‑03 (Image Updater), RB‑12 (wrong env), RB‑13 (migrations)
