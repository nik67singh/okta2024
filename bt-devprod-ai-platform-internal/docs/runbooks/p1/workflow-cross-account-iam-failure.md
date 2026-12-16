# Runbook: Cross-account IAM failure in Workflows

**Status:** Active
**Applies to:** External + Internal (external is richer — it runs `tofu apply`)
**Owner / Triage:** shared
**Severity:** P1
**Related code:** `infra/stacks/argo-workflows/argo-workflows.tf`, `infra/stacks/core/iam-automation.tf`, deploy templates

---

## Ownership & triage banner

> **Who fixes this:** pipeline steps assume cross-account roles to push ECR, apply Terraform, run
> SDET tests, stage model caches, and patch ArgoCD Applications.
> **Triage rule:** if the IAM trust/policy is missing or wrong → **SRE** (Terraform on external is
> same-repo; internal infra is SRE). If the workflow references the wrong role ARN / SA / K8s RBAC →
> **DevProd**.

---

## Symptom

A workflow step fails assuming a role:

```
Failed to assume Terraform role / sts:AssumeRole ... AccessDenied
```
or ECR push `UNAUTHORIZED` / `AccessDenied`, or SDET/model-cache step denied, or `wait-for-*`
can't `kubectl patch application`.

---

## Quick triage

1. **Which step + which role:** read the failing step logs for the target role ARN and account.
2. **Is it AWS IAM or K8s RBAC?** `sts:AssumeRole`/ECR ⇒ AWS IAM. `cannot patch resource "applications"` ⇒ K8s RBAC.
3. **Caller identity:** confirm the workflow SA's Pod Identity resolves to the expected tooling role.

---

## Root-cause classes

1. **`sts:AssumeRole` to the Terraform automation role denied (external)** — trust in `litellm-infra-external/infra/stacks/core/iam-automation.tf`; `assume_terraform_role` in `ai-agents-external-pipeline-deploy.yaml`; role ARNs in `k8s/overlays/tooling/argo-workflows-templates/argo-ci-image.env`. (Internal omits `tofu` — N/A there.)
2. **ECR push/pull denied (wrong account registry)** — `argo-workflows.tf` ECR policy (tooling + cross-account nonprod/prod); internal `values.yaml` `ecrRegistry.*`.
3. **SDET postsync cross-account assume denied (external)** — `sdet_test_runner` role in `argo-workflows.tf`; assumed in `postsync-regression-test`.
4. **Model cache S3 read denied (internal)** — `agents-platform-workflow-templates/values.yaml` `modelCaches.bucket`; `docs/sre-asks/argo-workflows-model-cache-s3-read.md`.
5. **Workflow SA lacks ArgoCD Application patch (K8s RBAC)** — internal `k8s/base/argo-workflows/rbac-ci.yaml` (Roles in `argocd-{dev,uat,prod}`); external equivalent.

---

## Diagnosis

### 1. Identify the role + account
Read the failing step logs; extract the target ARN and decide AWS-IAM vs K8s-RBAC.

### 2. Confirm caller identity
```bash
# from a debug step / re-run with sts:get-caller-identity, or inspect the workflow SA's PIA
```
Wrong caller ⇒ PIA on the workflow SA (SRE).

### 3. Confirm the trust/policy or RBAC
- AWS: the target role's trust policy must allow the tooling workflow role; its permissions must cover the action (ECR/S3/etc.).
- K8s: the `wait-for-*` Role/RoleBinding must exist in `argocd-<env>`.

---

## Fix options

### Option 1 — Repair AWS IAM trust/policy (Owner: SRE; external same-repo)
Add the tooling workflow principal to the target role trust, or widen the policy (ECR repo, S3 bucket); re-apply.

### Option 2 — Fix the referenced role ARN (Owner: DevProd)
Correct the ARN in `argo-ci-image.env` / template params.

### Option 3 — Restore K8s RBAC for `wait-for-*` (Owner: DevProd)
Ensure the CI Role/RoleBinding exists in each `argocd-<env>` namespace.

---

## Verification

- The failing step succeeds on re-run; `sts:get-caller-identity` (if added) shows the expected role.

---

## Escalation / handoff

- Page: DevProd (triage). Hand to SRE for IAM trust/policy on internal.
- Attach: step logs with the ARN, caller identity, the relevant trust/policy or RBAC manifest.

---

## References

- External: `litellm-infra-external/infra/stacks/argo-workflows/argo-workflows.tf`, `infra/stacks/core/iam-automation.tf`, `k8s/base/argo-workflows-templates/ai-agents-external-pipeline-deploy.yaml`, `k8s/overlays/tooling/argo-workflows-templates/argo-ci-image.env`
- Internal: `bt-devprod-ai-platform-internal/k8s/base/argo-workflows/rbac-ci.yaml`, `k8s/charts/agents-platform-workflow-templates/values.yaml`, `docs/sre-asks/argo-workflows-model-cache-s3-read.md`
- Related runbooks: RB‑04 (wait-for-sync), RB‑13 (migrations)
