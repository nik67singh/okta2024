# AI platform AppConfig — Jira tickets index

**Epic:** [DPE-437](https://oktainc.atlassian.net/browse/DPE-437) — Build reusable AWS AppConfig integration pattern for AI services (under program [TDI-109](https://oktainc.atlassian.net/browse/TDI-109); relates to [DPE-326](https://oktainc.atlassian.net/browse/DPE-326))  
**Parent planning doc:** [okta-one-appconfig-feature-flags.md](./okta-one-appconfig-feature-flags.md) — includes [Platform conventions (ongoing model)](./okta-one-appconfig-feature-flags.md#platform-conventions-ongoing-model): DevProd-2a builds a shared `appconfig-agent` Helm library chart up front; 2b/2c **consume** it. Per-service opt-in is the default; no throwaway bootstrap.  
**Date:** 2026-07-06  
**Owner (DevProd):** @andrew.hummel  

All 9 DevProd tickets live under epic [DPE-437](https://oktainc.atlassian.net/browse/DPE-437). SRE asks are separate (`docs/sre-asks/`). DevProd tickets are in **DPE**.

**Rollout order — start with okta-one-studio (pilot):** okta-one-studio (DPE-461, first consumer) → okta-one (DPE-449) → udp-rag (DPE-457). SRE provisions AppConfig + IAM for all products up front (BTI-1731 / BTI-1733).

---

## Dependency order

```text
SRE-1 AppConfig per product ──┬──► SRE-2 Workload IAM (okta-one + udp-rag)
                              │         │
                              │         ├──► DevProd-2a ai-agent/next-app sidecar (okta-one)
                              │         ├──► DevProd-2b rag-platform sidecar (udp-rag pipeline)
                              │         └──► DevProd-2c oktaone-mcp-server mcp-service sidecar (all MCPs)
                              │
                              └──► SRE-3 Operator IAM ──► DevProd enablement (per product)

DevProd-1 products.yaml (okta-one + udp-rag entries)
SRE-4 Network (both namespaces)
DevProd-4 Runbooks
DevProd-5 Flag promotion CI (optional)
```

---

## SRE tickets (`docs/sre-asks/`)

| # | Summary | File |
|---|---------|------|
| 1 | AppConfig per product (`okta-one`, `udp-rag`) | [okta-one-appconfig-terraform.md](../sre-asks/okta-one-appconfig-terraform.md) |
| 2 | **Pods read flags** — AppConfig read on Pod Identity workload roles | [okta-one-appconfig-workload-iam.md](../sre-asks/okta-one-appconfig-workload-iam.md) |
| 3 | **Humans/CI publish flags** — AppConfig deploy/rollback operator IAM | [okta-one-appconfig-operator-iam.md](../sre-asks/okta-one-appconfig-operator-iam.md) |
| 4 | Egress + uat/prod safety (`okta-one`, `udp-rag` ns) | [okta-one-appconfig-network-and-safety.md](../sre-asks/okta-one-appconfig-network-and-safety.md) |

---

## DevProd tickets (`docs/tickets/`)

| # | Jira | Summary | File |
|---|------|---------|------|
| 1 | [DPE-446](https://oktainc.atlassian.net/browse/DPE-446) | `products.yaml` + appset-plugin threading | [okta-one-appconfig-devprod-registry-appset.md](./okta-one-appconfig-devprod-registry-appset.md) |
| 2a | [DPE-447](https://oktainc.atlassian.net/browse/DPE-447) | Shared `appconfig-agent` library chart + `ai-agent`/`next-app` consume it | [okta-one-appconfig-devprod-helm-sidecar.md](./okta-one-appconfig-devprod-helm-sidecar.md) |
| 2b | [DPE-456](https://oktainc.atlassian.net/browse/DPE-456) | `rag-platform` BYO chart consumes shared library (pipeline) | [okta-one-appconfig-devprod-udp-rag-chart.md](./okta-one-appconfig-devprod-udp-rag-chart.md) |
| 2c | [DPE-458](https://oktainc.atlassian.net/browse/DPE-458) | `oktaone-mcp-server` `mcp-service` consumes shared library (all MCPs) | [okta-one-appconfig-devprod-udp-rag-mcp-chart.md](./okta-one-appconfig-devprod-udp-rag-mcp-chart.md) |
| 3a | [DPE-449](https://oktainc.atlassian.net/browse/DPE-449) | Enable on okta-one (`cicd/ci.yaml`) | [okta-one-appconfig-devprod-okta-one-enablement.md](./okta-one-appconfig-devprod-okta-one-enablement.md) |
| 3b | [DPE-457](https://oktainc.atlassian.net/browse/DPE-457) | Enable on udp-rag (ArgoCD values + chart) | [okta-one-appconfig-devprod-udp-rag-enablement.md](./okta-one-appconfig-devprod-udp-rag-enablement.md) |
| 3c | [DPE-461](https://oktainc.atlassian.net/browse/DPE-461) | Enable on okta-one-studio (`Studio/cicd/ci.yaml`) | [okta-one-appconfig-devprod-studio-enablement.md](./okta-one-appconfig-devprod-studio-enablement.md) |
| 4 | [DPE-450](https://oktainc.atlassian.net/browse/DPE-450) | Runbooks | [okta-one-appconfig-devprod-runbooks.md](./okta-one-appconfig-devprod-runbooks.md) — published: [RB-34 deploy & rollback](../runbooks/p1/appconfig-flag-deploy-rollback.md) · [RB-32 break-glass](../runbooks/p1/appconfig-flag-break-glass-emergency-flip.md) (Confluence: *Platform Runbooks → P1*) |
| 5 | [DPE-448](https://oktainc.atlassian.net/browse/DPE-448) | (Optional) Git flag promotion | [okta-one-appconfig-devprod-flag-promotion-ci.md](./okta-one-appconfig-devprod-flag-promotion-ci.md) |

---

## Out of scope (product repos)

- okta-one SDK / flag call sites — **okta-one team**
- udp-rag SDK / flag call sites — **UDP RAG team**

---

## Epic description (paste into Jira)

> Stand up AWS AppConfig as the runtime **feature toggle and controlled disablement** substrate for internal AI platform products (not a sub-second emergency kill switch — see plan §7). One AppConfig Application per product slug. SRE provisions AppConfig + workload IAM; DevProd wires `products.yaml`, generic charts (okta-one), BYO `rag-platform` chart (udp-rag pipeline), and `oktaone-mcp-server` MCP chart (all six MCP services). Product teams integrate SDK reads in application code.
