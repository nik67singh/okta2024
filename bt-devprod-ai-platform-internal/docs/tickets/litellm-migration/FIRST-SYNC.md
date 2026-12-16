# What first Argo sync does (after BTSRE-4160)

Captured 23 Sep 2026 after [PR 140](https://github.com/atko-bt/bt-devprod-ai-platform-internal/pull/140) landed on `feature/okta-one-bootstrap`. The three addon Applications stay **manual-sync** until 4160 is in. This is the sequence when someone clicks Sync.

**DB auth is locked: IAM DB users + in-pod pgbouncer.** Same shape as [`litellm-infra-external` LiteLLM](https://github.com/atko-bt/litellm-infra-external/blob/feat/litellm-external-initial-setup/k8s/base/apps/litellm/deployment.yaml) and okta-one. Genai uses master password through RDS Proxy; there is no RDS Proxy internally. External has **no OpenWebUI** — internal OpenWebUI uses the same IAM + pgbouncer sidecar (jobs use `iam-db-url.sh`). SRE provisions IAM users + `rds-db:connect`, not password secrets. Ask: [SRE-ASK-btsre-4160.md](SRE-ASK-btsre-4160.md) §1.

**Do not Sync until 4160 has granted schema `CREATE`.** After the empty DBs exist, SRE must `GRANT rds_iam` + `ALL PRIVILEGES` on each database **and** on `public` to `litellm` / `openwebui` (same SQL as external / okta-one). Prisma and Alembic run as those IAM users. `CONNECT` only → `permission denied for schema public`. Exact statements: [SRE-ASK-btsre-4160.md](SRE-ASK-btsre-4160.md) §1. Not `cdc_apply`. Not a DevProd manifest change.

**Images pull from unprefixed ECR** (`litellm`, `openwebui`, `searxng`, `tika`, `open-terminal`) — GitOps overlays already match. Dest repos existed empty as of 28 Sep 2026; SSO cannot `PutImage` — SRE push via the Argo Workflows tooling role, or a grant. OpenWebUI is still a brand build, not a crane copy.

---

## Order

Sync **`litellm` first**. It owns Namespace `litellm` (`Prune=false`). `openwebui` and `open-terminal` set `CreateNamespace=false` and deploy into that namespace. OpenWebUI’s PostSync terminal-bootstrap Job talks to the open-terminal Service.

Do **not** turn `automated:` on until one manual sync has gone Healthy.

---

## LiteLLM Application

Waves in `k8s/base/litellm/`:

| Wave | What |
| --- | --- |
| −10 | Namespace |
| −5 | NetworkPolicies + PeerAuthentication |
| −2 | `litellm-sa` + ExternalSecrets → `litellm-secrets` from `ai-platform-internal/{dev,prod}/litellm/*` |
| −1 **Sync hook** | `litellm-db-migration`: mint RDS IAM token, `prisma db push --skip-generate` on the **empty** `litellm` logical DB. Schema only. No genai rows. |
| 0 | Deployment: `postgres-proxy-refresher` (IAM token → pgbouncer.ini, HUP every ~540s) + `pgbouncer` on `127.0.0.1:5432` + `litellm` (`DATABASE_URL=postgresql://litellm:@localhost:5432/litellm`, `DISABLE_SCHEMA_UPDATE=True`) |
| 1 | Service |
| 2 | VirtualService / DestinationRule / HPA / PDB on `llm.dev.atko.ai` / `llm.prod.atko.ai` via shared `agents-gateway` |

Once Ready, the proxy is attached to:

| Thing | How |
| --- | --- |
| Aurora `litellm` | IAM user → pgbouncer sidecar. Only the hook mutates schema. |
| Shared Redis, index **2** | TLS + AUTH from SM |
| Master / salt / license | SM `…/litellm/config`. Prod = genai verbatim, rotation frozen. Dev = rehearsal copy, then **new** master/salt on the **dev** path only. Same JSON must also have `GENERIC_CLIENT_ID` / `GENERIC_CLIENT_SECRET` (dest-dev Okta app `LiteLLM (llm.dev.atko.ai)`; prod reuses `llm.atko.ai`). |
| Model catalog | `config.yaml`. `STORE_MODEL_IN_DB=true` writes those rows on first boot. |
| Bedrock | Pod Identity on `litellm-sa` + assumable guardrail role |
| OpenAI / Vertex / Tavily / … | API keys from SM |
| Spend / usage logs | S3 prefix from SM |
| SSO | `/ui/` is Okta generic OIDC (`PROXY_BASE_URL` + `/sso/callback`). Env: `GENERIC_CLIENT_ID`/`SECRET` from SM, default-AS `GENERIC_*_ENDPOINT` (`okta.okta.com/oauth2/default`), `GENERIC_SCOPE` is `openid profile email offline_access` (same as genai; `groups` is not on the default AS), `AUTO_REDIRECT_UI_LOGIN_TO_SSO=true`, `EXPERIMENTAL_UI_LOGIN=false`, `disable_env_credential_login: true`. Master key is **API Bearer only** — it 401s on `/login`. JWT `role_mappings` `litellm.api.admin` → `proxy_admin` apply to **API JWTs**, not Generic dashboard SSO (no group-to-role map in these manifests). Dest-dev first `/ui/` login stays `internal_user`; promote with `/user/update`. Prod admins come from CDC `LiteLLM_UserTable` + the existing `llm.atko.ai` app. This is LiteLLM UI, not OpenWebUI chat history. |
| Ingress | Istio VS only |

Acceptance after a green sync: `/health/readiness` on `llm.{env}.atko.ai`, then a call with the **master key** (or a key minted **here**). Pre-existing genai virtual keys are **not** in this DB until [BTSRE-4259](SRE-ASK-litellm-db-seed-cdc.md).

---

## OpenWebUI, then open-terminal

Same namespace. ESO → Alembic on the `openwebui` DB (IAM via `iam-db-url.sh`) → EFS PVC → Deployment (OpenWebUI + Tika + SearXNG + the same pgbouncer sidecar) → VS on `chat.{env}.atko.ai`. `OPENAI_API_BASE_URL` is in-cluster LiteLLM. PostSync: register the terminal server, push model settings, sync gallery/skills. open-terminal is the tool server on its own EFS.

**Before `openwebui-db-migration` can succeed** (wave −1, `alembic upgrade head` from `/app/backend/open_webui` — tables live in the image, not this repo):

1. 4160: empty `openwebui` DB + IAM user with `rds_iam` + `ALL` on the DB and on `public` ([SRE-ASK-btsre-4160.md](SRE-ASK-btsre-4160.md) §1).
2. Image in **internal ECR** `openwebui` — brand build `v0.11.3-okta-brand.30` ([DPE-647](DPE-647-openwebui.md)). **Not** a crane copy of stock `ghcr.io/open-webui/open-webui`. Kyverno `restrict-image-registries` is Enforce.
3. Sync the OpenWebUI app → Job `Completed`.

Then dest is empty tables. Prod CDC ([BTSRE-4259](SRE-ASK-litellm-db-seed-cdc.md)) starts only after that Job is green.

Dev vs prod data rehearsal: [DEV-PROD-REHEARSAL.md](DEV-PROD-REHEARSAL.md). **Dev** Alembic stays empty. **Prod** Alembic first, then 4259 seeds + CDCs `openwebui` (~88 GB). EFS is copied near the chat flip. Do not weight `chat.atko.ai`. Do not weight `chat.atko.ai` across two EFS volumes.

---

## A green sync does **not** do

- CDC / row copy from genai ([BTSRE-4259](SRE-ASK-litellm-db-seed-cdc.md) — LiteLLM `LiteLLM_*` plus **prod** `openwebui`; runs **after** this sync)
- Genai virtual keys, teams, spend, or OpenWebUI chats (empty until 4259 on prod)
- `enable_tag_filtering` / BU token-spend routing ([DPE-664](DPE-664-token-distribution-collision.md))
- Headroom / Okta STS / ID-JAG (left out of the port)
- Ingress allow-list ([DPE-640](DPE-640-ingress-allowlist-audit.md))
- Weighted DNS ([DPE-648](DPE-648-phase2-weighted-dns.md))

Run this from [DPE-644](DPE-644-dev-standup-and-db-rehearsal.md) (dev) and [DPE-645](DPE-645-prod-standup.md) (prod).
