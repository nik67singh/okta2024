# DPE-XXX — PR sandbox previews must not receive shared Dex secrets

> **DRAFT — not yet filed in Jira.** Local planning doc.
> **Type:** Story · **Status:** Draft · **Priority:** High · **Labels:** IA-DevProd-Scrum, TDI-DevProd, cicd, sandbox, security
> **Finding:** I-000276 — Pull-request previews receive reusable Dex secrets
> **Snapshot:** 2026-10-12
> **Owner:** Andrew Hummel
> **Effort (reviewer):** Small / Medium (~1–2 point)
> **Repos:** this platform repo (fix). okta-one owns secret *shape* (`SESSION_SECRET` / `TOKEN_SECRET`); no product-repo change required for the copy step.

Separate from [I-000278](./DPE-XXX-pr-pipeline-prod-mutation-iam.md) (PR **CI** pods using the CD IAM role). This finding is **runtime** secrets on `needs-sandbox` preview environments.

## Finding (as stated)

**I-000276 — Pull-request previews receive reusable Dex secrets**

- **Synopsis:** Unreviewed branch code in preview environments receives shared Dex credentials, including token-encryption material.
- **Risk:** A malicious or compromised pull request could steal credentials, decrypt protected values, or access shared development data.
- **Blocking rationale:** Blocks continued use of shared-secret previews and any release that depends on that preview pipeline.

## Verdict

**True** for the okta-one **sandbox** path (`needs-sandbox` → `okta-one-pipeline-sandbox` + `okta-one-sandbox` ApplicationSet). Not Storybook (no Dex SM). Not GitHub Actions.

Dex = okta-one (`okta-one/README.md`). Live **dev** api secret `ai-platform-internal/dev/okta-one/api` holds `SESSION_SECRET` (cookie signing), `TOKEN_SECRET` (Fernet for tokens in Redis), Okta client secret / private JWKs, connector creds (`okta-one/README.md` Configuration and Secrets).

The sandbox **create** step copies that entire JSON blob into `ai-platform-internal/dev/okta-one/sandbox-pr-{n}` and only overrides `OKTA_REDIRECT_URI`, `COOKIE_DOMAIN`, and `LANGGRAPH_DEPLOYMENT_ID`. Unreviewed PR images then boot with `AWS_SECRET_NAME` pointing at that copy.

## Evidence

`k8s/charts/agents-platform-workflow-templates/templates/okta-one-pipeline-sandbox.yaml` (`okta-app-create`):

```text
BASE_SM_SECRET="ai-platform-internal/dev/okta-one/api"
SANDBOX_SM_SECRET="ai-platform-internal/dev/okta-one/sandbox-pr-${PR_NUMBER}"
# get-secret-value BASE → jq override three keys → put-secret-value SANDBOX
```

`k8s/overlays/tooling/manages-dev/okta-one-sandbox-appset.yaml`:

- `AWS_SECRET_NAME` / `secretKey`: `ai-platform-internal/dev/okta-one/sandbox-pr-{{.number}}`
- Comment: “Per-PR SM copies dev api”
- `LANGGRAPH_API_URL: http://okta-one-agent.okta-one.svc.cluster.local:8000` (live Dex agent — residual; not required to close Fernet/cookie)
- Was: `langgraph.redisSecretKey: ai-platform-internal/dev/langchain/ai-agents-redis-url` (same Valkey as live Dex). Now: in-cluster `redis.enabled` + `REDIS_HOST=redis`.

`COOKIE_DOMAIN=""` in the copy makes sandbox cookies host-only (`pr-{n}.dev.atko.ai`), but **`SESSION_SECRET` is still the live Dex value**, so a stolen key can forge `okta1_session` for `one.dev.atko.ai`. **`TOKEN_SECRET` is still the live Fernet key**, so a sandbox pod that shares Redis can decrypt live stored OAuth tokens.

Also reused: shared Okta app `0oaztf7kgitIpevlH1d7` (redirect URI appended per PR) and the full Okta JWK / client secret from the api blob.

## Target state

A `needs-sandbox` preview must not be able to mint live Dex cookies or decrypt live Dex Redis tokens.

Minimum close for I-000276 (matches ~1–2 point): in `okta-app-create`, after copying the blob, **replace** at least:

| Key | Replacement |
| --- | --- |
| `SESSION_SECRET` | New random (same length/encoding as live; see api `config.py`) |
| `TOKEN_SECRET` | New Fernet key (`Fernet.generate_key()`), not a copy |

Do **not** copy those two from `…/okta-one/api`. Keep per-PR SM path and redirect-URI overlay.

Should also stop sharing **live** Redis / live agent if the reviewer reads “shared development data” strictly:

- Distinct Redis DB index (or omit LangGraph redis until sandbox has its own).
- Do not set `LANGGRAPH_API_URL` at the live `okta-one-agent` Service.

Okta client secret / JWKs on a **shared** preview app is a smaller, separate follow-up (dedicated sandbox Okta app vs shared `0oaztf7kgitIpevlH1d7`). Call it out on the ticket; not required to close the Fernet/cookie claim.

`okta-app-delete` already deletes `sandbox-pr-{n}` — keep that.

## Out of scope

- I-000278 PR CI ServiceAccount / prod ECR IAM.
- Storybook (`okta-one/storybook-preview`).
- okta-one product code (unless api refuses to boot without extra keys — then product documents the required set; DevProd still generates sandbox-only values).
- Prod/UAT sandboxes (this path is **dev only**).

## Ownership

| Owner | Work |
| --- | --- |
| **DevProd** | Rotate `SESSION_SECRET` / `TOKEN_SECRET`; in-cluster sandbox Redis; drop live `ai-agents-redis-url`. |
| **SRE** | None. In-cluster redis:7-alpine, no Valkey change. |
| **okta-one / AI-dev** | None for the copy-step fix. Confirm Fernet/session encoding if asked. |

## Implementation checklist

1. [x] In `okta-app-create`, after `jq` overlay, generate new `SESSION_SECRET` and `TOKEN_SECRET`; write those into `SANDBOX_SECRET` instead of the copied values.
2. [x] Confirm `okta-app-delete` still removes `ai-platform-internal/dev/okta-one/sandbox-pr-{n}` only (never the live `…/api` secret).
3. [x] In-cluster Redis: AppSet `redis.enabled: true`, `REDIS_HOST=redis` (and empty `REDIS_PASSWORD`) in env; drop `langgraph.redisSecretKey`; SM overlay points Redis at `redis` and deletes `REDIS_URI`. Live `LANGGRAPH_API_URL` left as residual (no per-PR agent).
4. [ ] On a throwaway `needs-sandbox` PR: `jq` the sandbox SM vs `…/okta-one/api` — `SESSION_SECRET` and `TOKEN_SECRET` must differ; login on `pr-{n}.dev.atko.ai` still works; forging a cookie with the **sandbox** secret must not authenticate to `one.dev.atko.ai`.
5. [ ] Reply on I-000276 with the workflow commit, the two-key diff evidence, and Redis isolation.

## Related

- `k8s/charts/agents-platform-workflow-templates/templates/okta-one-pipeline-sandbox.yaml` (`okta-app-create` / `okta-app-delete`)
- `k8s/overlays/tooling/manages-dev/okta-one-sandbox-appset.yaml`
- `okta-one/cicd/ci.yaml` (api SM contract: `SESSION_SECRET` + `TOKEN_SECRET`)
- `okta-one/api/src/app/core/config.py`
- [I-000278](./DPE-XXX-pr-pipeline-prod-mutation-iam.md) — PR checks / prod IAM, not this
