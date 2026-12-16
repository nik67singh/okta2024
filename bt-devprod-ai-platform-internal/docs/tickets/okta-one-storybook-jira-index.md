# okta-one Storybook PR previews — Jira tickets index

**Date:** 2026-07-17  
**Updated:** 2026-08-25 — Shared ALB + DNS; GHA gone; DPE-485 = full DevProd incl. okta-one ci.yaml + Dockerfile  
**Owner (DevProd):** @andrew.hummel  
**Parent planning doc:** [okta-one-storybook-argo-port.md](./okta-one-storybook-argo-port.md)  
**Suggested epic / story:** [DPE-485](https://oktainc.atlassian.net/browse/DPE-485) — paste body: [okta-one-storybook-dpe-485-jira.md](./okta-one-storybook-dpe-485-jira.md)  

**Ownership:** **DPE-485 = all DevProd work** (chart, ns, Sensors, CWT, okta-one `cicd/ci.yaml` + Dockerfile land PR, smoke, handoff). SRE work is **only** [okta-one-storybook-preview.md](../sre-asks/okta-one-storybook-preview.md). After cutover, product owns stories + future Dockerfile/`watchPaths`/enable toggles.

Fill in additional Jira keys if you split DPE-485 later; by default keep work on DPE-485.

---

## Ingress decision (read first)

| Decision | Detail |
|---|---|
| **Do** | Shared platform ALB → Istio → VirtualService; PR comment `https://storybook-pr-<N>.dev.atko.ai` |
| **Do not** | One internal ALB per Storybook PR / raw `*.elb.amazonaws.com` URLs (legacy only) |

---

## Suggested ticket set

### Epic / primary DevProd story

| Field | Suggested value |
|---|---|
| **Summary** | Restore okta-one Storybook PR previews via Argo (GHA already removed) |
| **Description** | Full DevProd scope in [okta-one-storybook-dpe-485-jira.md](./okta-one-storybook-dpe-485-jira.md). Config in product `cicd/ci.yaml` `storybook:`; shared ALB hostname `storybook-pr-<N>.dev.atko.ai`. |
| **Jira** | [DPE-485](https://oktainc.atlassian.net/browse/DPE-485) |

---

### SRE (BTI / platform-pipeline)

| # | Suggested summary | File | Jira |
|---|-------------------|------|------|
| SRE-1 | ECR + dedicated StorybookAutomation IAM/RBAC + DNS/ACM/Gateway confirm (`storybook-pr-*.dev.atko.ai`, shared ALB) | [okta-one-storybook-preview.md](../sre-asks/okta-one-storybook-preview.md) | _TBD_ |

**SRE-1 acceptance (short):**

- [ ] ECR `okta-one/storybook-preview` exists in `814562774165`  
- [ ] Dedicated role `okta-one-StorybookAutomation-dev` (or equivalent) can helm in `okta-one-storybook` only  
- [ ] Tooling Argo Workflows can assume that StorybookAutomation role  
- [ ] Confirmed: `storybook-pr-<N>.dev.atko.ai` covered by existing `*.dev.atko.ai` DNS/ACM/Gateway (or gaps closed)  
- [ ] **No** per-PR ALB requirement for Storybook  

---

### DevProd (optional split under DPE-485 — default is one ticket)

| # | Suggested summary | Depends on | Detail in | Jira |
|---|-------------------|------------|-----------|------|
| DPE-1 | Storybook Helm chart (VirtualService) + `okta-one-storybook` ns Application | — | [argo-port § DPE-A](./okta-one-storybook-argo-port.md#dpe-a--chart--namespace-substrate) | _fold into DPE-485_ |
| DPE-2 | CWT + Sensors reading **`cicd/ci.yaml` `storybook:`** (skip-if-disabled) | SRE-1 for e2e, DPE-1 for ns | [argo-port § DPE-B](./okta-one-storybook-argo-port.md#dpe-b--workflow--sensors) | _fold into DPE-485_ |
| DPE-3 | okta-one `cicd/ci.yaml` + Dockerfile land + smoke + product reply | DPE-2, SRE-1 | [argo-port § DPE-C](./okta-one-storybook-argo-port.md#dpe-c--product-contract--cutover--validation); [DPE-485 body](./okta-one-storybook-dpe-485-jira.md) | _fold into DPE-485_ |

**Suggested dependency order:**

```text
SRE-1 (ECR + StorybookAutomation IAM/RBAC + DNS/ACM/Gateway confirm)
   │
   ├──► DPE-1 (chart + namespace; VirtualService not ALB Ingress)
   │       │
   └──► DPE-2 (workflow + sensors) ──► DPE-3 (cutover + smoke-test)
```

DPE-1 can start in parallel with SRE-1 (manifests only); e2e smoke needs SRE-1.

---

### Product / okta-one (coordination)

| # | Suggested summary | File | Jira |
|---|-------------------|------|------|
| PROD-1 | Product awareness: new URL; DevProd lands initial ci.yaml + Dockerfile under DPE-485; product owns afterward | [okta-one-storybook-gha-retirement.md](../product-asks/okta-one-storybook-gha-retirement.md) | _comment on existing ticket_ |

---

## Copy-paste Jira descriptions

### SRE-1

```text
DevProd is restoring okta-one Storybook PR previews on platform-dev via Argo Workflows. Legacy GHA is already deleted (DPE-485).

Ask details + verification:
https://github.com/atko-bt/bt-devprod-ai-platform-internal/blob/feature/okta-one-bootstrap/docs/sre-asks/okta-one-storybook-preview.md

Needs:
1) ECR okta-one/storybook-preview in 814562774165
2) NEW dedicated IAM role okta-one-StorybookAutomation-dev + EKS RBAC for ns okta-one-storybook only; tooling Argo can AssumeRole it
3) Confirm DNS/ACM/Gateway cover https://storybook-pr-<N>.dev.atko.ai via existing shared ALB / *.dev.atko.ai

Non-asks:
- Do not update github-runner-oidc-role (GHA already gone)
- Do not provision per-PR ALBs for Storybook
- Do not reuse other product automation roles for Storybook Helm
```

### DPE-1

```text
(Optional split) Storybook Helm chart + okta-one-storybook ns. Prefer keeping on DPE-485.
Plan: docs/tickets/okta-one-storybook-argo-port.md (DPE-A)
```

### DPE-2

```text
(Optional split) agents-pipeline-storybook CWT + Sensors; read okta-one cicd/ci.yaml storybook: (skip if disabled). Prefer keeping on DPE-485.
Plan: docs/tickets/okta-one-storybook-argo-port.md (DPE-B)
```

### DPE-3

```text
(Optional split) Land cicd/ci.yaml storybook: + Dockerfile verify/fix on okta-one; smoke-test; product reply. Prefer keeping on DPE-485.
Body: docs/tickets/okta-one-storybook-dpe-485-jira.md
```

---

## Doc map

| Audience | Path |
|---|---|
| DevProd epic / checklist | [okta-one-storybook-argo-port.md](./okta-one-storybook-argo-port.md) |
| DPE-485 Jira body (paste-ready) | [okta-one-storybook-dpe-485-jira.md](./okta-one-storybook-dpe-485-jira.md) |
| SRE ask | [okta-one-storybook-preview.md](../sre-asks/okta-one-storybook-preview.md) |
| Product reply / cutover | [okta-one-storybook-gha-retirement.md](../product-asks/okta-one-storybook-gha-retirement.md) |
| This index | [okta-one-storybook-jira-index.md](./okta-one-storybook-jira-index.md) |
