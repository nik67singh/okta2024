# DevProd — AppConfig runbooks and operator documentation

**Jira:** [DPE-450](https://oktainc.atlassian.net/browse/DPE-450) — Story, under epic [DPE-437](https://oktainc.atlassian.net/browse/DPE-437)
**Jira summary:** `AppConfig runbooks — flag lifecycle, deploy, rollback, frontend pattern`
**Priority:** Medium
**Labels:** `IA-DevProd-Scrum`, `TDI-DevProd`, `cicd`
**Depends on:** okta-one enablement ([DPE-449](https://oktainc.atlassian.net/browse/DPE-449)) — for accurate smoke steps
**Status:** ✅ Done (2026-07-21) — authored + published to Confluence:
- **RB-34** [`../runbooks/p1/appconfig-flag-deploy-rollback.md`](../runbooks/p1/appconfig-flag-deploy-rollback.md) — normal flag lifecycle (deploy / promote / rollback), JSON schema + naming, operator IAM, frontend server-side pattern, feature-disable vs hard-stop.
- **RB-32** [`../runbooks/p1/appconfig-flag-break-glass-emergency-flip.md`](../runbooks/p1/appconfig-flag-break-glass-emergency-flip.md) — emergency break-glass slice.

Both live under Confluence *Platform Runbooks → P1* (`tdieng`) and in the repo README catalog.

---

## Background

Operators (AI dev + DevProd) need documented procedures for managing flags without reading the full implementation plan.

---

## Scope

Author runbook(s) under `docs/runbooks/`:

| Doc | Contents |
|-----|----------|
| `p1/appconfig-flag-deploy-rollback.md` (suggested path) | Create hosted config version; start deployment per env; rollback / `StopDeployment` |
| **Feature disable vs emergency hard stop** | AppConfig = controlled feature off (seconds-scale, no redeploy); hard stop = Rollout abort/rollback, scale-to-zero, routing/WAF/API Gateway — see parent plan [§7](okta-one-appconfig-feature-flags.md#7-appconfig-vs-emergency-hard-stop) |
| Section in parent plan or README | Flag JSON schema; naming conventions; who has operator IAM |
| Frontend pattern | Server-side / BFF only — **no** `NEXT_PUBLIC_*` for runtime flags |

Cross-link:

- [okta-one-appconfig-feature-flags.md](./okta-one-appconfig-feature-flags.md)
- SRE operator IAM ticket
- AWS AppConfig docs

Optional: structured logging guidance when flag fetch fails (for AI dev to implement).

---

## Acceptance criteria

- [ ] Runbook published in repo
- [ ] Linked from [okta-one-appconfig-jira-index.md](./okta-one-appconfig-jira-index.md) and parent plan
- [ ] Includes dev/uat/prod AWS profile names and AppConfig console paths for `okta-one`
- [ ] Distinguishes **AppConfig feature disable** from **emergency hard-stop** options (rollback, scale-down, routing)

---

## Out of scope

- AI dev application integration docs (okta-one repo)
- Optional git promotion workflow (separate ticket)
