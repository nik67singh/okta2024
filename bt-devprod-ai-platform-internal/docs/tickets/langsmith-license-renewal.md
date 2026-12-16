# LangSmith self-hosted license key renewal

**Status:** LangChain is issuing a new key. Capture-only — no secret values in this file.
**Date:** 2026-08-14
**Type:** Ops / secret rotation · **Priority:** High (current key expires **2026-08-25T17:00:00Z**)
**Applies to:** all six self-hosted LangSmith installs (internal + external × dev/uat/prod)

**Related:** [`langsmith-0.16-upgrade.md`](langsmith-0.16-upgrade.md) (chart bump is independent; it does **not** extend this date)

---

## What is expiring

`GET /api/info` (also documented as `/api/v1/info`) returns `license_expiration_time`. That field is the **not-after** on Okta’s LangChain Enterprise **self-hosted LangSmith** license blob — not a Kubernetes, Helm, or AWS thing.

Observed on 2026-08-14 from every env we can reach:

| Field | Value |
|---|---|
| `customer_name` | `okta` |
| `customer_id` | `3f1b18a8-5476-4158-b920-54a1bc13d3fc` |
| `license_expiration_time` | **2026-08-25T17:00:00Z** |
| App version (at check) | `0.15.18` |

Same payload on:

```text
https://langsmith.dev.atko.ai/api/info
https://langsmith.uat.atko.ai/api/info
https://langsmith.atko.ai/api/info
https://langsmith.dev.agents.okta.com/api/info
https://langsmith.uat.agents.okta.com/api/info
https://langsmith.agents.okta.com/api/info
```

Check command:

```bash
curl -sS https://langsmith.dev.atko.ai/api/info | jq '{version, license_expiration_time, customer_info}'
```

One contract, one key (or copies of it), six installs. They all fail together when the timestamp passes.

---

## What happens after expiry

LangSmith **requires a valid license** to run. The key is validated at process start and again on a timer (`POST beacon.langchain.com/v1/beacon/verify`). That path is billing telemetry and **cannot** be turned off with `config.telemetry` (we already disable logs/metrics/traces; license checks continue).

LangChain does not document a grace period or a read-only mode. Historical behavior for an invalid key is `Exception: License key is not valid` and the product does not run. Already-running pods fail on the next periodic verify (or when the short-lived beacon JWT they cached expires).

UI, SSO, tracing ingest, playground, and prompts hub all sit on those backends, so they go with them.

**Data is not deleted.** Aurora, ClickHouse, and S3 keep traces. They become unreachable until a new key is in place.

The 0.16 Helm upgrade does not change this date.

---

## The “same value twice” confusion

There is **no** `LANGCHAIN_LICENSE_KEY` JSON property in our secrets.

What looks similar:

| Name | Where | What it is | Update for this renewal? |
|---|---|---|---|
| `LANGSMITH_LICENSE_KEY` | `…/langsmith/config` (SM) | Enterprise self-hosted LangSmith license | **Yes** |
| Chart env `LANGGRAPH_CLOUD_LICENSE_KEY` | LangSmith **pods only** | Helm injects the **same** K8s key `langsmith_license_key` as both `LANGSMITH_LICENSE_KEY` and `LANGGRAPH_CLOUD_LICENSE_KEY` | No extra SM edit — updating `LANGSMITH_LICENSE_KEY` feeds both |
| `LANGCHAIN_API_KEY` | Agent / studio secrets | LangSmith **API key** (`lsv2_pt_…`). Terraform sets it equal to `LANGSMITH_API_KEY` | **No** |
| `LANGSMITH_API_KEY` | Same agent blobs + `langsmith/config` | Tracing/service key; alias of `LANGCHAIN_API_KEY` on agents | **No** |
| `LANGGRAPH_CLOUD_LICENSE_KEY` | `{env}/ai-agents` and `okta-one/agent` | Separate **LangGraph** license (`lcl_…`) for agent runtime | **No**, unless LangChain also issued a new `lcl_` key |

Do **not** rotate `API_SALT`, `JWT_SECRET`, `ENCRYPTION_KEY`, or Okta OIDC keys. Rotating `API_SALT` invalidates every existing LangSmith API key.

---

## Secrets Manager updates (this renewal)

**JSON property to change:** `LANGSMITH_LICENSE_KEY` only.

### Runtime secrets (six)

| Side | Env | Secret ID | Typical account |
|---|---|---|---|
| External | dev | `litellm-external-dev/langsmith/config` | `334602727034` |
| External | uat | `litellm-external-uat/langsmith/config` | `334602727034` |
| External | prod | `litellm-external-prod/langsmith/config` | `322533970781` |
| Internal | dev | `ai-platform-internal/dev/langchain/langsmith-config` | `814562774165` |
| Internal | uat | `ai-platform-internal/uat/langchain/langsmith-config` | `814562774165` |
| Internal | prod | `ai-platform-internal/prod/langchain/langsmith-config` | `334360387253` |

ESO maps SM `LANGSMITH_LICENSE_KEY` → K8s Secret `langsmith-config` key `langsmith_license_key` (`refreshInterval: 1h`). Chart values: `config.existingSecretName: langsmith-config`, `config.licenseKeySecretKey: langsmith_license_key`.

### So tofu does not revert them

| Side | Secret / var | Why |
|---|---|---|
| External tooling | `litellm-external/langsmith/config` | Argo Workflows terraform job extracts this into `TF_VAR_langsmith_license_key`. A later apply **overwrites** the three external env secrets with whatever is here. |
| Internal SRE | `langsmith_license_key` in `bt-sre-platform-pipeline` env tfvars | Internal has no tooling SM copy in the platform repo; uat/prod tofu still has this variable. Next apply will revert SM if tfvars stay on the old key. |

External Terraform source of truth for the env secrets is `var.langsmith_license_key` → `aws_secretsmanager_secret_version.langsmith_config` in `litellm-infra-external/infra/stacks/langchain/langchain-secrets.tf`. Prefer: update the six runtime secrets **and** the tofu inputs, or the next apply undoes the rotation.

---

## Do not update (for this key)

| Secret | Property | Reason |
|---|---|---|
| `litellm-external-{dev,uat,prod}/ai-agents` (name may vary by `project_name-environment/ai-agents`) | `LANGGRAPH_CLOUD_LICENSE_KEY`, `LANGCHAIN_API_KEY`, `LANGSMITH_API_KEY` | LangGraph `lcl_` license and tracing API keys |
| `ai-platform-internal/{env}/okta-one/agent` | same three | same |
| `ai-platform-internal/{env}/okta-one-studio/api` (and web) | `LANGCHAIN_API_KEY` / `LANGSMITH_API_KEY` | Studio tracing keys (`lsv2_pt_…`) |
| `…/langgraph-dataplane/config` | `LANGSMITH_API_KEY`, `LANGSMITH_WORKSPACE_ID` | No license field |
| `ai-platform-internal/{env}/okta-one/langsmith` | — | Empty unused placeholder; do not populate |

---

## Rollout

1. Receive new key from LangChain (account / `support@langchain.dev`).
2. Patch `LANGSMITH_LICENSE_KEY` in all six runtime secrets (JSON merge; do not replace the whole blob).
3. Update tooling `litellm-external/langsmith/config` and internal SRE tfvars so tofu cannot revert.
4. Wait for ESO (≤ 1h) or annotate/force-sync the `langsmith-config` ExternalSecret.
5. Roll LangSmith pods if they still show the old expiry (`kubectl rollout restart` is GitOps-awkward on these namespaces; ArgoCD restart or delete pods via the usual path).
6. Re-run `/api/info` on all six URLs; confirm `license_expiration_time` moved.

Dev first is enough as a canary (`langsmith.dev.atko.ai` and `langsmith.dev.agents.okta.com`), then uat, then prod. All six must be done before **2026-08-25 17:00 UTC**.

---

## Verify

```bash
for u in \
  https://langsmith.dev.atko.ai/api/info \
  https://langsmith.uat.atko.ai/api/info \
  https://langsmith.atko.ai/api/info \
  https://langsmith.dev.agents.okta.com/api/info \
  https://langsmith.uat.agents.okta.com/api/info \
  https://langsmith.agents.okta.com/api/info
do
  echo "=== $u ==="
  curl -sS "$u" | jq '{version, license_expiration_time, customer_info}'
done
```

Sanity after rotation: SSO login, ingest a trace, Prompts hub, Playground. Expiry change is the license-specific signal.

---

## Suggested Jira text

**Title:** Renew self-hosted LangSmith license key (expires 2026-08-25)

**Description:** Enterprise self-hosted license (`customer_name=okta`) expires 2026-08-25T17:00:00Z on all six LangSmith installs. Update JSON property `LANGSMITH_LICENSE_KEY` in the six `langsmith/config` Secrets Manager secrets plus tofu/tooling copies so applies do not revert. Do not rotate `LANGCHAIN_API_KEY` / `LANGSMITH_API_KEY` (tracing keys) or agent `LANGGRAPH_CLOUD_LICENSE_KEY` (`lcl_`). Helm maps the one SM field to both `LANGSMITH_LICENSE_KEY` and `LANGGRAPH_CLOUD_LICENSE_KEY` inside LangSmith pods. Confirm via `/api/info` `license_expiration_time`.

**Acceptance criteria:**
- All six `/api/info` responses show a `license_expiration_time` after 2026-08-25
- SSO + tracing still work on each env
- Tofu inputs updated so the next apply does not write the old key back
