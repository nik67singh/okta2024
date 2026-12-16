# Cutover state — keys, DNS, chat threads

Captured 2 Sep 2026 after working through how virtual keys, weighted DNS,
and “losing a thread” actually behave. Ticket owners below still do the
work; this is the shared mental model so those tickets do not contradict
each other.

Epic [DPE-638](DPE-638-epic.md) · pack [README](README.md).

---

## 1. There is no genai-dev to migrate

Genai LiteLLM is **one** environment: `llm.atko.ai`, treated as prod. There
is no second genai cluster to move onto `llm.dev.atko.ai`.

| Env | What it is |
| --- | --- |
| Genai `llm.atko.ai` | Sole source of truth until cutover |
| Internal `llm.dev.atko.ai` | **New box.** App/auth rehearsal: thin key slice + copied master/salt, then new dest keys. **Not** standing CDC / 112 GB ([DPE-644](DPE-644-dev-standup-and-db-rehearsal.md), [DEV-PROD-REHEARSAL.md](DEV-PROD-REHEARSAL.md)) |
| Internal prod (`llm.prod.atko.ai` then `llm.atko.ai`) | **The real carry** ([DPE-645](DPE-645-prod-standup.md) + [DPE-648](DPE-648-phase2-weighted-dns.md)) |

If someone says “dev migration,” they mean the rehearsal, not a second live
estate.

---

## 2. Virtual keys and `LITELLM_MASTER_KEY`

Virtual keys are LiteLLM `sk-…` tokens (`LiteLLM_VerificationToken`), hashed
with `LITELLM_MASTER_KEY`. Provider creds in the DB are encrypted with
`LITELLM_SALT_KEY`. They are **not** Okta JWTs and not Bedrock/OpenAI
provider keys.

Same `sk-…` string + **same** master key + **row present** on that instance
= 200. Same string + different master = 401. Secrets already have two
paths: `ai-platform-internal/dev/litellm/*` vs `…/prod/litellm/*`.

| When | Master / salt | Key table | A prod `sk-…` works on… |
| --- | --- | --- | --- |
| **DPE-644 rehearsal** | Copy genai values into **dev** (proof only) | Thin `VerificationToken` slice (Query Editor / Data API), not 112 GB | `llm.dev.atko.ai` **for the test** |
| **Internal dev after the proof** | **Generate new** values in the **dev** path only | Wipe / do not keep prod `VerificationToken` rows | **Not** on dev. Mint fresh keys if needed |
| **Internal prod, forever until a planned rotation** | **Copy genai verbatim. Freeze rotation.** | CDC from genai (all `LiteLLM_*` tables) | Both genai and internal prod during weights |
| **Two prod backends behind `llm.atko.ai`** | Same copied master | Same rows via one-way CDC; **mint only on genai** until 100% | Whichever ALB DNS picks |

**Do not** generate a new prod master “for hygiene” as part of this
migration. That invalidates every existing customer key unless you
re-issue. Confirm shape/length only — never print the values.

**Steady state is not “one key on llm.dev and llm.atko.”** That is only
the rehearsal trick. After rehearsal, env keys diverge on purpose.

---

## 2b. Dashboard SSO vs master key

`https://llm.{env}.atko.ai/ui/` is **Okta generic OIDC**, not the master
key. `disable_env_credential_login: true` + `EXPERIMENTAL_UI_LOGIN=false`
mean pasting `LITELLM_MASTER_KEY` into `/login` returns 401. Use the
master key as **API Bearer** (`/user/list`, `/user/update`, `/key/*`).

| Surface | Auth |
| --- | --- |
| `/ui/` / `/sso/callback` | Okta OIDC (`GENERIC_CLIENT_*` in SM `…/litellm/config`, default AS `https://okta.okta.com/oauth2/default/v1/{authorize,token,userinfo}`). `GENERIC_SCOPE` is `openid profile email offline_access` (genai; no `groups` — default AS rejects it). |
| API | `sk-…` virtual keys or `LITELLM_MASTER_KEY` Bearer. JWT `role_mappings` (`litellm.api.admin` → `proxy_admin`) apply here, not to `/ui/`. |
| Promote a dashboard user | Dest-dev: `POST /user/update` with master key (`user_role: proxy_admin`) after first SSO. Generic SSO has no group-to-role map in these manifests. |

Dest-dev uses a **new** Okta app (`LiteLLM (llm.dev.atko.ai)`, callback
`https://llm.dev.atko.ai/sso/callback`). Prod **reuses** the existing
`llm.atko.ai` app; CDC carries `LiteLLM_UserTable` so prod admins do not
need a second `/user/update` sweep.

GitOps does **not** pin genai `team_id` `831c2431-…` on
`default_internal_user_params` — dest-dev’s empty DB does not have that
row. New SSO upserts land as `internal_user` until assigned.

Do **not** copy genai’s kube Secret `litellm-dennis-dashboard-password`
as the dest product-admin story. That is genai break-glass only.

---

## 3. Weighted DNS is per request, not per person

Route 53 weights are **percentage of queries**, not “10% of users glued to
internal.” Clients, resolvers, and connection pools will send the **same
caller** to both ALBs. There is no DNS stickiness and no user identity.

The genai Service has Istio `istio.io/persistent-session: litellm-session`.
That sticks to a **pod inside one cluster**. It does **not** follow a
client across two ALBs.

So a 10% weight is **not** safe unless **existing keys already work on
both prod backends** (copied master + CDC). A key minted on one side only
401s on the other and the next retry may “work” — looks like flapping
auth.

**During DPE-648, check:**

1. Before weight > 0: mint on genai, call internal (`llm.prod.atko.ai`),
   expect 200. Do not mint on internal if source is the sole writer.
2. After the first small weight: **401 / auth-error rate on both
   instances**, not just latency.
3. **CDC lag.** New keys and user/team writes break first under non-sticky
   DNS.
4. **Constrain key creation to genai** until 100% and CDC is off
   (simplest of the three options in DPE-648). If Slack/OCM is the mint
   path, lock it to genai for the window.

Budgets / daily spend split is **accepted as lossy**. Keys are not.

---

## 4. LiteLLM does not store chat threads in the DB

A `/v1/chat/completions` (and the OpenAI-family rewrite
`route_all_chat_openai_to_responses: true`) is answered from the **JSON
the client just sent**. The proxy does not `SELECT` the last N messages
for that user.

| What | Where | CDC / weights |
| --- | --- | --- |
| Conversation transcript for the next API call | **Client body** (`messages`) | Not in Postgres. CDC cannot drop it. |
| `LiteLLM_SpendLogs` (`messages` / `response` jsonb) | Request **diary** (~76 GB) | **Carried** (21 Sep; all `LiteLLM_*`). Still not the conversation store for the next `/v1/chat/completions` — that is the client body. Admin replay on internal matches genai once CDC catches up. |
| Redis cache | Embeddings only (`supported_call_types: [embedding, aembedding]`) | Cache miss / extra latency, not a 401. |
| Redis transaction buffer | Spend write aggregation | Split/lossy budgets (accepted). |
| OpenAI `previous_response_id` | **Provider**-side if the client chains Responses | Either LiteLLM can call the same provider. Not proven that LiteLLM also caches ids locally; nothing in source config turns that on. |
| MCP | Connection/session | New connect to the other cluster = new session / possible DCR re-register (DPE-646). |
| `langgraph-react-agent` / `ai-governance-assistant` | In-cluster backends **left behind** | Those model names fail on internal; not “lost memory.” |

A single HTTP/stream stays on **one** connection. DNS only affects the
**next** connect.

---

## 5. Losing a thread = OpenWebUI Postgres + EFS, not LiteLLM CDC

Chat UI history is **not** in `LiteLLM_*`. Genai `openwebui` (23 Sep 2026):
`document_chunk` 53 GB, `chat` 14 GB / 120k, `chat_message` 11 GB / 1.1M,
`file` 8.8 GB, 8.6k users. EFS `/app/backend/data` still holds on-disk
uploads/license. **Prod seeds + CDCs that DB** ([BTSRE-4259](SRE-ASK-litellm-db-seed-cdc.md));
**dev stays empty.** EFS is a copy near flip, not CDC.

| Choice | What users see |
| --- | --- |
| **Start clean** | Everyone loses history **once**. **Rejected 23 Sep** for prod. Dev still starts clean. |
| **Weight `chat.atko.ai`** while both UIs are live | Same person hits old UI then new UI. New messages on one side never appear on the other — CDC is one-way. **Vanishing thread.** |
| **Seed + CDC Postgres, copy EFS, keep chat 100% on genai until a flip** | **The plan.** Idle `chat.prod.atko.ai` stays current. Flip once. |
| **Weight only `llm.atko.ai` first** | Chat UI unchanged. API callers do not lose threads. |

Milestones say chat is ready **the same week** as the first `llm` weight.
They do **not** require the same gradual weights on `chat.atko.ai`. **Do
not** run chat at 10/90 even with CDC.

Nearby, not threads: Redis session bounce = logged out. open-terminal EFS
= lost homedir files ([DPE-649](DPE-649-open-terminal.md)) — decide with
OpenWebUI, same day.

---

## Which tickets own this

| Topic | Ticket |
| --- | --- |
| Rehearsal copy + key proof on `llm.dev` | [DPE-644](DPE-644-dev-standup-and-db-rehearsal.md) |
| Prod seed + CDC + copied master/salt | [DPE-645](DPE-645-prod-standup.md) |
| Weights, 401 watch, mint-only-on-source | [DPE-648](DPE-648-phase2-weighted-dns.md) |
| EFS history / do not dual-run chat | [DPE-647](DPE-647-openwebui.md) |
| What is not in the DB carry | [DPE-639-findings](DPE-639-findings.md) |
