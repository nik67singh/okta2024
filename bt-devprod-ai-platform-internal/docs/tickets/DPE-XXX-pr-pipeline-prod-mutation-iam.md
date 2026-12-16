# DPE-XXX — PR pipeline must not run with production mutation privileges

> **DRAFT — not yet filed in Jira.** Local planning doc.
> **Type:** Story · **Status:** Draft · **Priority:** High · **Labels:** IA-DevProd-Scrum, TDI-DevProd, cicd, platform, security
> **Finding:** I-000278 — Pull-request checks can modify production services
> **Snapshot:** 2026-10-09
> **Repos:** this platform repo (fix); `atko-bt/okta-one` (no Argo change required)

## Summary

Unreviewed pull-request code on product repos runs in Argo Workflows as `argo-workflows-sa`. That ServiceAccount’s Pod Identity (`ai-platform-internal-argo-workflows-tooling`) can write and delete **production** ECR images, and the same SA is RoleBound to **patch Argo CD Applications in `argocd-prod`**. Close I-000278 by giving the PR DAG a dedicated identity that cannot mutate production.

This is an **identity split**, not a change to what the PR DAG does. “Kaniko uses `--no-push`” is not sufficient while PR pods still run as the CD ServiceAccount.

## Finding (as stated)

**I-000278 — Pull-request checks can modify production services**

- **Synopsis:** Unreviewed pull-request code runs with credentials that can write or delete production images and deploy production configuration.
- **Risk:** A compromised contributor or malicious branch could alter production artifacts, feature flags, routing, or availability before review.
- **Blocking rationale:** Blocks releases through this pipeline because pre-merge code has direct production mutation privileges.

Treat the finding as **Argo Workflows PR checks**, not GitHub Actions. okta-one GHA deploy jobs are `if: github.event_name == 'push'` and target legacy `langsmith-new` / `okta-one-dev-*`, not platform prod (`334360387253` / `one.atko.ai`). They are **out of scope** for this ticket.

## What is actually true

| Claim | Verdict |
| --- | --- |
| PR kaniko **intentionally** publishes prod service images | **False.** `agents-pipeline-pr` uses `--no-push`. Cache goes to tooling ECR `kaniko-cache`. |
| Prod GitOps / AppConfig promotion **runs as a PR job** | **False.** Push/tag → `agents-pipeline-deploy`; flags → `sensor-flag-promotion` (push only). |
| PR pods **have credentials that can** write/delete prod images | **True.** Same SA/IAM as CD. |
| PR pods **have credentials that can** patch prod Argo CD Applications | **True.** `rbac-ci.yaml` RoleBindings in `argocd-prod`. |
| A PR can **execute** untrusted commands with those creds | **True.** `ci` runs `make ci` and/or `cicd/ci.yaml` `tests[].command` from the **PR head SHA**. |
| Feature-flag / routing mutation via PR | **Credential reach**, not a designed PR step. If the tooling role can `sts:AssumeRole` to `platform-pipeline-appconfig-operator-prod`, a malicious `tests` command could call AppConfig. |

### How the two repos split

| Piece | Where |
| --- | --- |
| Unreviewed code (Makefile, `cicd/ci.yaml`, Dockerfiles) | `okta-one` (and other product repos) |
| Argo PR sensor + `agents-pipeline-pr` / `agents-pipeline-pr-router` | **this repo** |
| Prod ECR write/delete + `argocd-prod` Application patch on the identity PR pods use | **this repo** (SA/RBAC) + **SRE** (IAM/PIA) |

okta-one needs **no product-repo change** to close I-000278.

## Root cause

1. `k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-pr.yaml` sets `spec.serviceAccountName: argo-workflows-sa`.
2. `k8s/charts/agents-platform-sensor/templates/sensor-pr.yaml` submits Workflows with `serviceAccountName: {{ .Values.workflowServiceAccount }}` (default `argo-workflows-sa`). Sensor override **wins** over the ClusterWorkflowTemplate default.
3. That SA’s PIA is `ai-platform-internal-argo-workflows-tooling`, which has `ecr:PutImage` and `ecr:BatchDeleteImage` on nonprod **and prod** product repos (`okta-one/*` and siblings), plus cross-account push on `334360387253`.
4. The same SA is bound to `argo-workflows-ci-argocd` in `argocd-dev` / `argocd-uat` / `argocd-prod` (get/list/watch/**patch** Applications).
5. `argo-workflows-build-sa` / `ai-platform-internal-argo-workflows-build-tooling` already exists for **kaniko push**. It is **not** used by the PR template, and **must not** be reused for PR `make ci` if that role can still write workload (including prod) ECR.

## Target state

PR workflows (`agents-pipeline-pr` and `agents-pipeline-pr-router`) run as a **new** ServiceAccount, e.g. `argo-workflows-pr-sa`, whose AWS and Kubernetes grants cannot mutate production.

### Allowed for `argo-workflows-pr-sa`

- Read the GitHub App secret and mint `statuses` / `pull_requests` tokens (commit status + PR comments).
- `kubectl get/list` Workflows in `argo-workflows` (PR comment table).
- Router: `create` child Workflows in `argo-workflows` only.
- Pull images needed to build.
- **Write only** tooling `kaniko-cache` (`414348678967`, repository `kaniko-cache`) if PR kaniko keeps `--cache=true`.

### Forbidden for `argo-workflows-pr-sa`

- `ecr:PutImage`, layer upload APIs, or `ecr:BatchDeleteImage` on product/helm repos in `814562774165` or `334360387253`.
- `sts:AssumeRole` to AppConfig operator, Storybook, workload deploy, or similar.
- Secrets Manager / SSM write, including helm-oci token rotation paths.
- RoleBindings on `argocd-dev` / `argocd-uat` / `argocd-prod` Application or ApplicationSet patch.
- Patch `products-ci-refs` ConfigMap in the appset-plugin namespace.

Push/tag CD, sandbox, Storybook, and flag promotion **stay** on `argo-workflows-sa`.

### Optional hardening (same implementation PR)

On templates that execute head-SHA code (`ci`, `docker-build-validate`), set `automountServiceAccountToken: false` so a malicious Makefile cannot use the Kubernetes API even if extra RBAC is bound later. Leave automount **true** on comment, status, clone, and router-submit steps.

## Out of scope

- okta-one GitHub Actions (legacy `langsmith-new` path).
- Moving **deploy** kaniko onto `argo-workflows-build-sa` (worthwhile later; does not close I-000278).
- Disabling kaniko cache globally (only if SRE will not grant cache-only write).
- Sandbox / Storybook PR deploys (dev, not production). Do not expand this ticket unless the reviewer re-scopes.

## Ownership

| Owner | Work |
| --- | --- |
| **SRE** | IAM role + PIA + ECR resource policies. Paste **SRE ask (copy-paste into Jira)** below as the ticket body. |
| **DevProd** | SA, RBAC subjects, chart values, CWT + sensor `serviceAccountName`, automount, verification, security-ticket reply. |
| **okta-one / product** | None for this finding. |

---

## SRE ask (copy-paste into Jira)

**Title:** New IAM role + PIA for Argo Workflows PR checks (no product ECR write)

PR checks run as `argo-workflows-sa` → `ai-platform-internal-argo-workflows-tooling`, which can `PutImage`/`BatchDeleteImage` on prod ECR. Need a **new** role. Do **not** reuse the CD or build roles, and do **not** strip prod push from the CD role.

DevProd will create SA `argo-workflows-pr-sa` in ns `argo-workflows`. PIA can land before or after that object exists.

| | |
| --- | --- |
| Account / region | `414348678967` / `us-west-2` |
| Role | `ai-platform-internal-argo-workflows-pr-tooling` |
| PIA | cluster `platform-pipeline-eks-cluster-tooling`, ns `argo-workflows`, SA `argo-workflows-pr-sa` |
| Trust | Pod Identity for that SA only |

**Identity policy — only these:**

```yaml
- Sid: ECRAuth
  Effect: Allow
  Action: [ecr:GetAuthorizationToken]
  Resource: "*"

- Sid: ECRKanikoCacheWrite
  Effect: Allow
  Action:
    - ecr:BatchCheckLayerAvailability
    - ecr:GetDownloadUrlForLayer
    - ecr:BatchGetImage
    - ecr:PutImage
    - ecr:InitiateLayerUpload
    - ecr:UploadLayerPart
    - ecr:CompleteLayerUpload
  Resource:
    - arn:aws:ecr:us-west-2:414348678967:repository/kaniko-cache

- Sid: ECRWorkloadImagePull
  Effect: Allow
  Action:
    - ecr:BatchCheckLayerAvailability
    - ecr:GetDownloadUrlForLayer
    - ecr:BatchGetImage
  Resource:
    - arn:aws:ecr:us-west-2:814562774165:repository/*
    - arn:aws:ecr:us-west-2:334360387253:repository/*
```

**Cache (checked 2026-10-09):** `kaniko-cache` exists in tooling; **no** repo policy, **no** registry policy. Same-account write is identity-only (CD/build already list that ARN). ECR default CMK — **no KMS change**.

**Cross-account pull:** one registry policy on **dev** and **prod** (not uat — same account as dev). Same shape as appset-plugin `repository/*`. Do **not** add this role to `CrossAccountPush`. Do **not** list product prefixes.

```json
{
  "Sid": "ArgoWorkflowsPrCrossAccountPull",
  "Effect": "Allow",
  "Principal": {"AWS": "arn:aws:iam::414348678967:role/ai-platform-internal-argo-workflows-pr-tooling"},
  "Action": ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"],
  "Resource": "arn:aws:ecr:us-west-2:<this-account>:repository/*"
}
```

**Do not grant:** `PutImage`/layer upload except `kaniko-cache`; `BatchDeleteImage`/`UntagImage` anywhere; SM/SSM write; `sts:AssumeRole` (incl. AppConfig operator / Storybook); AppConfig deploy APIs; workload-cluster AccessEntries; S3 write. Do not clone the CD role and subtract. No second PIA on `argo-workflows-sa` / `argo-workflows-build-sa`. No GHA/OIDC. No Argo CD RBAC (DevProd).

**Done when:** role + PIA exist; comment the ARN. From a `argo-workflows-pr-sa` pod: `get-caller-identity` is the new role; `put-image` / `batch-delete-image` on `okta-one/api` in `334360387253` and `814562774165` AccessDenied; `assume-role` to `platform-pipeline-appconfig-operator-prod` AccessDenied.

---

## DevProd implementation notes

**Status (2026-10-12):** SA + RBAC + `prServiceAccount` values landed. PR sensors/CWTs still use `argo-workflows-sa` until the SRE PIA exists. No okta-one change.

**Do not** change global `workflowServiceAccount` (push, sandbox, storybook, flags). Sensor-submitted Workflow `spec.serviceAccountName` **overrides** the CWT default — changing only the CWT reintroduces the finding.

### Sequencing

| When | DevProd work |
| --- | --- |
| Now / parallel with SRE | Items 2–4: SA + kustomization; RBAC self/submit only; GitHub App secret `get`. SA can exist with no PIA. |
| After SRE comments the PIA / role ARN | Items 5–8: `prServiceAccount` on **both** charts; retarget CWT + nested child submit + **both** `sensor-pr.yaml` triggers; `automountServiceAccountToken: false` on `ci` and `docker-build-validate` only. Flipping sensors before the PIA leaves PR kaniko/ECR pull with no AWS identity. |
| After the flip is live | Items 9–10: AccessDenied evidence + one green okta-one PR + reply on I-000278. |

Do **not** bind `pr-sa` to `argo-workflows-ci-argocd` in `argocd-*` or to appset-plugin `products-ci-refs` patch.

Separate finding (sandbox Dex SM copy, not this identity split): [DPE-XXX-sandbox-shared-dex-secrets.md](./DPE-XXX-sandbox-shared-dex-secrets.md) (I-000276).

### Primary files

| File | Change |
| --- | --- |
| `k8s/base/argo-workflows/sa-pr.yaml` | **New** `ServiceAccount/argo-workflows-pr-sa` (mirror external `sa-build.yaml` shape). |
| `k8s/base/argo-workflows/kustomization.yaml` | List `sa-pr.yaml`. |
| `k8s/base/argo-workflows/rbac-ci.yaml` | Bind `pr-sa` to self + submit only. |
| GitHub App secret Role/RoleBinding (existing) | Add `pr-sa` subject if required for token/clone. |
| `k8s/charts/agents-platform-workflow-templates/values.yaml` | `prServiceAccount`. |
| `k8s/charts/agents-platform-sensor/values.yaml` | `prServiceAccount` (do not retarget `workflowServiceAccount`). |
| `k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-pr.yaml` | Workflow SA; automount false on `ci` + `docker-build-validate`. |
| `k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-pr-router.yaml` | Workflow SA + nested child Workflow submit SA. |
| `k8s/charts/agents-platform-sensor/templates/sensor-pr.yaml` | Standalone and shared-repo Workflow `serviceAccountName`. |

---

## Acceptance (show the reviewer)

From a debug step **as `argo-workflows-pr-sa`** (or a throwaway PR `tests` command):

1. `aws ecr batch-delete-image` / `put-image` on `334360387253` `okta-one/api` (and a nonprod counterpart) → `AccessDenied`.
2. `aws sts assume-role` to `platform-pipeline-appconfig-operator-prod` → denied / no grant.
3. `kubectl patch application … -n argocd-prod` → forbidden.
4. A real okta-one PR still: kaniko `--no-push` validate, `make ci`, GitHub pending/success, PR comment.

Until 1–3 are true, the finding stays open even if the DAG never calls those APIs.

---

## Implementation checklist

Every item below is required to close the work. Do not skip sensor SA, RBAC non-binding, or AccessDenied evidence.

1. [ ] File the SRE Jira ticket by pasting **SRE ask (copy-paste into Jira)** (title + body as written).
2. [x] Add `k8s/base/argo-workflows/sa-pr.yaml` (`ServiceAccount/argo-workflows-pr-sa`) and list it in `k8s/base/argo-workflows/kustomization.yaml`.
3. [x] Bind that SA only to `argo-workflows-ci-self` and `argo-workflows-ci-submit` in `rbac-ci.yaml`; do **not** bind it to `argocd-{dev,uat,prod}` Application patch Roles or appset-plugin `products-ci-refs` patch.
4. [x] GitHub App secret is a same-namespace volume mount (`argocd-github-app-secret`); no extra Secret Role. Clone/token work for any SA in `argo-workflows`.
5. [x] Add chart value `prServiceAccount: argo-workflows-pr-sa` on `agents-platform-workflow-templates` **and** `agents-platform-sensor` (do **not** change global `workflowServiceAccount`).
6. [ ] Set `spec.serviceAccountName` to that value on `agents-pipeline-pr.yaml` and `agents-pipeline-pr-router.yaml` (workflow spec **and** any nested child Workflow submit).
7. [ ] Set the same SA on the Workflow resources in `sensor-pr.yaml` (standalone **and** shared-repo triggers) so the sensor does not force `argo-workflows-sa`.
8. [ ] On `ci` and `docker-build-validate` templates, set `automountServiceAccountToken: false` (leave it true on comment/status/clone/router submit).
9. [ ] After SRE attaches the PIA, run the four AccessDenied / still-green checks in **Acceptance** from a pr-sa pod, then run one okta-one PR through validate + GitHub comment/status.
10. [ ] Reply on the security ticket with: PR SA name, IAM role ARN, explicit deny evidence for prod ECR write/delete + AppConfig assume-role + `argocd-prod` patch, and a passing PR workflow URL.

---

## Related

- `k8s/charts/agents-platform-workflow-templates/templates/agents-pipeline-pr.yaml`
- `k8s/charts/agents-platform-sensor/templates/sensor-pr.yaml`
- `k8s/base/argo-workflows/rbac-ci.yaml`
- `k8s/base/appset-plugin/rbac.yaml` (do **not** add `pr-sa`)
- `docs/audits/sre-delivery-2026-05-27.md` (tooling role ECR write + `argo-workflows-build-sa` split)
- `docs/sre-asks/ecr-cross-account-describe-images.md` (prod CrossAccountPush on the **CD** role — PR role must not join that statement)
- External precedent for a **build** SA (not PR): `litellm-infra-external/k8s/base/argo-workflows/sa-build.yaml` + deploy `podSpecPatch`. External PR templates still use `argo-workflows-sa`; do not copy that for this finding.
