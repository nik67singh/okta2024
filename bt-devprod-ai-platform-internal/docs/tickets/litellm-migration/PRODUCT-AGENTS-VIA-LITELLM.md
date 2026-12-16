# Product agents through internal LiteLLM (okta-one first, then others)

Captured 24 Sep 2026. Not a Jira ticket yet. Ask from the AI dev team (okta-one
repo) and future agents on this platform: once internal LiteLLM is up, route
their model calls through it for a **consistent cost and reporting** pattern.

Epic [DPE-638](DPE-638-epic.md). LiteLLM is an addon ([PLATFORM-HOME.md](PLATFORM-HOME.md)),
not a `products.yaml` product. This file is what has to change **after** standup
([FIRST-SYNC.md](FIRST-SYNC.md), [DPE-644](DPE-644-dev-standup-and-db-rehearsal.md) /
[DPE-645](DPE-645-prod-standup.md)) so a product can actually send traffic.

**Does not block** 4160 / first Sync / dest key proof. Dest-dev LiteLLM is
Healthy as of 30 Sep 2026 (`llm.dev.atko.ai` / in-cluster `:4000`). Dest-prod
LiteLLM is not stood up. No UAT LiteLLM.

---

## Status (30 Sep 2026)

Landed in this repo (no product secrets yet):

- [x] Product-namespace egress `allow-egress-to-litellm` to LiteLLM proxy pods on TCP 80/4000. Fans out to every `products.yaml` namespace.
- [x] LiteLLM ingress `allow-ingress-from-product-agents` pinned to proxy pods, TCP 80/4000.
- [x] No per-product user header. Same as genai `litellm-infra`: products send optional `X-Atko-User-Email` (already mapped). Do not add `X-Okta-One-User-Email`.

---

## Remaining

### Platform (this repo / ops)

- [ ] Dest-dev virtual key + LiteLLM team for the okta-one **agent** (the service). Store the `sk-` on `ai-platform-internal/dev/okta-one/agent` (not the LiteLLM master key, not `okta-one-AgentApp` PIA). Personal keys are off (`allowed_user_roles: []`). Dest has no atko.ai Slack mint — hand-mint into product SM when they are ready to call.
- [ ] Catalog aliases for okta-one’s current IDs **or** they switch env to LiteLLM `model_name`s. Wait for their list before aliasing. Known gaps:
  - `us.anthropic.claude-sonnet-4-6` → `claude-sonnet-4-6`
  - `us.anthropic.claude-haiku-4-5-20251001-v1:0` → `claude-haiku-4-5`
  - `us.amazon.nova-2-lite-v1:0` (`ROUTER_MODEL`) — catalog has `nova-lite` (`nova-lite-v1:0`) only
  - `us.amazon.nova-micro-v1:0` (`TOPIC_DETECTION_MODEL`)
- [ ] Dest-dev `BEDROCK_GUARDRAIL_ID` in LiteLLM SM **or** they keep agent `GUARDRAIL_IDENTIFIER` (`ApplyGuardrail` in `guardrails.py`). LiteLLM already has `default_guardrails: bedrock-comprehensive`. Do not run both by accident.
- [ ] Dest-prod LiteLLM standup (DPE-645). Then mint prod key/team on `ai-platform-internal/prod/okta-one/agent`.
- [ ] UAT routing decision (no UAT LiteLLM in this epic). Do not point UAT `ci.yaml` at LiteLLM until decided.
- [ ] DPE-640 allow-list only if they use public `llm.{dev,prod}.atko.ai` instead of in-cluster `:4000`.

### okta-one repo — dest-dev LangGraph (required for first traffic)

- [ ] `backend/agent/agent_core/core/llm.py`: non-GPT path → `ChatOpenAI` / OpenAI-compat with `base_url=http://litellm.litellm.svc.cluster.local:4000/v1` + dest-dev virtual `sk-`. Stop `ChatBedrockConverse` → `bedrock-runtime` for that chat path.
- [ ] Keep real OpenAI key for `gpt-` / `o1-` / `o3-` unless they explicitly want those through LiteLLM too.
- [ ] `cicd/ci.yaml` dest-dev `envOverrides`: LiteLLM base URL + which field in `AWS_SECRET_NAME` (`ai-platform-internal/dev/okta-one/agent`) holds the `sk-`. Model env vars that LiteLLM serves (unless platform aliases land first): `DEFAULT_MODEL`, `TONE_MODEL`, `FOLLOWUP_MODEL`, `ROUTER_MODEL`, `TOPIC_DETECTION_MODEL`.
- [ ] Optional: send `X-Atko-User-Email` on each call (request user’s Okta email). LiteLLM does not require it. No header → spend is the okta-one team/key only. Do not invent `X-Okta-One-User-Email`.
- [ ] `model_node.py`: `isinstance(llm, ChatBedrockConverse)` (`output_config`, adaptive thinking) must work on the LiteLLM/`ChatOpenAI` client. `THINKING_EFFORT` via Bedrock `additional_model_request_fields` will not follow unless passed through LiteLLM extra body. Update unit tests that stub `ChatBedrockConverse`.
- [ ] Guardrail: keep `GUARDRAIL_IDENTIFIER` / `guardrails.py` Bedrock `ApplyGuardrail`, **or** rely on LiteLLM `bedrock-comprehensive` — pick one.

Do **not** change UAT `ci.yaml` until the UAT decision. Do **not** change prod until DPE-645.

### okta-one repo — decide, then maybe

- [ ] UAT: keep Bedrock, call dest-dev LiteLLM, or stand up UAT LiteLLM later (out of epic).
- [ ] Studio `Studio/apps/api` `get_bedrock_client()` / `invoke_model` / `converse` — same client+key if they want Studio in LiteLLM spend.
- [ ] Eval/judge scripts that construct `ChatBedrockConverse` themselves.
- [ ] Rerank (`BEDROCK_RERANKING_MODEL_ARN`) — different API than `/v1/chat/completions`; leave on Bedrock unless they adopt LiteLLM rerank.
- [ ] After chat moves: whether `okta-one-AgentApp` still needs `bedrock:InvokeModel*` (Studio / evals / rerank / `ApplyGuardrail`).
- [ ] In-cluster `:4000` vs public `llm.dev.atko.ai` (in-cluster matches OpenWebUI; do not bind apex `llm.atko.ai` until DPE-648).
- [ ] Key cardinality: one `sk-` per product, per service, or per env.

---

## Why

okta-one and Studio invoke Bedrock **directly** today (`ChatBedrockConverse` /
`boto3` on `okta-one-AgentApp` PIA). Those calls never appear in LiteLLM spend
logs or Cyber Defense’s usage-log bucket. The ask is one gateway so cost and
reporting look the same as OpenWebUI / other LiteLLM clients.

This is **not** DPE-664 BU tag-routing / cross-account chargeback. That program
is still absent on genai and internal ([TOKEN-DISTRIBUTION-COLLISION.md](TOKEN-DISTRIBUTION-COLLISION.md)).
Product-through-LiteLLM only needs LiteLLM spend rows + S3 usage logs + a
key/team (and optional user header) so the rows are separable.

---

## What they do today (okta-one)

| Path | How it calls a model | IDs |
| --- | --- | --- |
| LangGraph agent (`backend/agent/agent_core/core/llm.py`) | Non-GPT → `ChatBedrockConverse` + `bedrock-runtime`. GPT / o1 / o3 → `ChatOpenAI` (OpenAI key from SM). | `DEFAULT_MODEL=us.anthropic.claude-sonnet-4-6`. Router / follow-up default `us.amazon.nova-2-lite-v1:0` (`PromptConfig`). |
| `model_node` | Special-cases `ChatBedrockConverse` (`output_config`, adaptive thinking). Non-Bedrock uses `with_structured_output`. | — |
| Studio API (`Studio/apps/api`) | `get_bedrock_client()` → `invoke_model` / `converse`. | `BEDROCK_PROMPT_MODEL_ID` / `BEDROCK_SKILLS_MODEL_ID` = `us.anthropic.claude-haiku-4-5-20251001-v1:0` |
| Evals / judges / local scripts | Construct `ChatBedrockConverse` themselves. | Same Bedrock IDs |

`cicd/ci.yaml` also sets `GUARDRAIL_IDENTIFIER` to the env’s Bedrock guardrail
ARN (dev `3gn6ystli0oz`, uat `u4crwixuyqqi`, prod `mublmkbk049p`). LiteLLM
already has `default_guardrails: bedrock-comprehensive`. Both fire if both stay
on.

IAM: chat spend is on `okta-one-AgentApp-{env}` (`bedrock:InvokeModel*`). After
a switch, those chat calls would be LiteLLM’s PIA, not the agent role.

---

## What LiteLLM already is (once stood up)

| Thing | Value |
| --- | --- |
| In-cluster | `http://litellm.litellm.svc.cluster.local:4000/v1` — OpenWebUI already uses this (`OPENAI_API_BASE_URL`) |
| Public (dev / prod only) | `llm.dev.atko.ai` / `llm.prod.atko.ai`. No UAT host. Apex `llm.atko.ai` stays genai until DPE-648 weight. |
| Auth | Virtual `sk-…` **or** Okta JWT. Workloads use a team-scoped virtual key (LiteLLM “service account key”), not Bedrock IAM on the caller. |
| Spend | S3 usage logs (`LITELLM_USAGE_LOGS_*`) + DB spend. `user_attribution.py` copies JWT `manager` / `cost_center_id`. |
| User headers | Same as genai: `X-OpenWebUI-User-Email`, `X-Maestro-User-Email`, `X-idDB-User-Email`, `X-Atko-User-Email`. Trusted verbatim — attribution, not authz. Not required for the call. Products use `X-Atko-User-Email` if they want per-person spend. |
| Catalog names | LiteLLM `model_name`s (`claude-sonnet-4-6`, `claude-haiku-4-5`, `nova-lite`, …). YAML maps those to `bedrock/global.*` (PR 141). Not the `us.anthropic.*` strings okta-one sends today. |
| Router model gap | Catalog has `nova-lite` (`us.amazon.nova-lite-v1:0`), not `us.amazon.nova-2-lite-v1:0`. |
| Ingress NP | `allow-ingress-from-product-agents` — namespaces labeled `agents-platform: "true"`, dest proxy pods only, TCP 80/4000. The product-namespace chart already sets the namespace label (okta-one, okta-one-studio, udp-rag). |
| Egress NP | Product namespaces have `allow-egress-https` (`:443`), `allow-egress-to-langchain`, and `allow-egress-to-litellm` (proxy pods, TCP 80/4000). |

Mint existing genai keys only on genai until DPE-648 is 100% ([CUTOVER-STATE.md](CUTOVER-STATE.md)).
A **new** product key can be created on **internal** after standup and used on
`llm.dev` / `llm.prod` / in-cluster without waiting for apex weight.

### Service account key (okta-one → dest LiteLLM)

LiteLLM “service account” here is **not** a Kubernetes SA, not an Okta app, and
not `okta-one-AgentApp` PIA. It is a **team-scoped virtual `sk-`** that
represents the calling *service*.

Dest-dev:

1. Create a LiteLLM team (e.g. `okta-one`) and mint a key on that team
   (`key_type: llm_api`, same idea as genai). Personal keys are disabled.
2. Put the `sk-` in `ai-platform-internal/dev/okta-one/agent` (the agent
   already mounts that secret).
3. Agent pods call `http://litellm.litellm.svc.cluster.local:4000/v1` with
   `Authorization: Bearer sk-…`.

Spend is that key/team (okta-one the product). The human on `one.dev.atko.ai`
is a different identity: optional `X-Atko-User-Email` attaches the row to
them. Genai mints the same object via the atko.ai Slack app; dest hand-mints
into product SM.

---

## Required changes

### This repo (platform)

1. **Product → LiteLLM path.**
   - in-cluster `:4000` — **done:** product-namespace `allow-egress-to-litellm` (proxy pods, TCP 80/4000). LiteLLM `allow-ingress-from-product-agents` matches that on the dest side.
   - public `https://llm.{dev,prod}.atko.ai` — existing `:443` egress is enough at L3; DPE-640 allow-list must include the caller if it leaves the mesh.
2. **Virtual key + LiteLLM team per product (and env).** Still open. This is
   the LiteLLM “service account”: a team-scoped `sk-` that identifies the
   *workload* (okta-one LangGraph agent), not the human on `one.dev.atko.ai`,
   not the K8s SA, not `okta-one-AgentApp` PIA. Mount it from
   `ai-platform-internal/{env}/{product}/…` (product SM, not the LiteLLM
   master key OpenWebUI uses). Genai mints these via the atko.ai Slack app;
   dest does not — hand-mint into SM when they are ready to call.
3. **Optional user header.** Already on the proxy as `X-Atko-User-Email`
   (same four mappings as genai `litellm-infra`). Not required. Agent may send
   it so spend also lands on the end user; otherwise rows are the team/key
   only. Do not add `X-Okta-One-User-Email` — that would be a per-product
   LiteLLM config change.
4. **Catalog aliases or name change.** Either register `us.anthropic.*` /
   `us.amazon.nova-2-lite-v1:0` as aliases, or products switch env to LiteLLM
   `model_name`s. `store_model_in_db: true` may add more rows after CDC; do not
   assume YAML-only.
5. **Do not** add LiteLLM to `products.yaml`. Future products reuse the same
   addon + chart egress + a new key/team.

### okta-one repo (AI dev)

1. **LangGraph factory** (`llm.py`): send the chat path through LiteLLM
   (`ChatOpenAI` / OpenAI-compat client with `base_url` + virtual key), not
   `ChatBedrockConverse` → `bedrock-runtime`. The GPT branch already uses
   `ChatOpenAI`; it does not point at LiteLLM today.
2. **`model_node`** Bedrock-only bind (`output_config`, thinking) has to work
   on the LiteLLM client or stay on a Bedrock leftover path.
3. **`cicd/ci.yaml`:** `OPENAI_API_BASE` (or equivalent) + key ref; model env
   vars that LiteLLM actually serves.
4. **Guardrail:** keep `GUARDRAIL_IDENTIFIER` **or** rely on LiteLLM
   `bedrock-comprehensive` — not both without meaning to.
5. **Studio + eval/judge** — **open** (below). If they move, same client/key
   change in `Studio/apps/api` and the eval scripts that construct
   `ChatBedrockConverse` themselves.

### Future products

Same motion: namespace already has `agents-platform: "true"` once they are in
`products.yaml`. Chart egress (`allow-egress-to-litellm`) fans out. Each product
gets its own virtual key + team + `ci.yaml` base URL. No new LiteLLM Application.

---

## Open questions

### UAT

LiteLLM standup is **dev + prod only**. okta-one (and Studio) have UAT.

Unset. Options in play, not decided:

- UAT keeps calling Bedrock directly (split reporting: UAT absent from LiteLLM).
- UAT calls dest (`llm.dev.atko.ai` / dest in-cluster) — couples UAT spend to dest.
- UAT calls prod LiteLLM — wrong blast radius.
- Stand up a UAT LiteLLM later (out of current epic scope).

Decide before any UAT `ci.yaml` points at a LiteLLM URL.

### Studio and eval/judge vs LangGraph only

Unset. The cost/reporting ask does not say whether Studio
`invoke_model` / `converse` and the eval/judge Bedrock clients move with the
agent.

- **LangGraph only:** chat/reasoner/router spend lands in LiteLLM; Studio
  skill-gen and judges stay on `okta-one-AgentApp` Bedrock and stay out of
  LiteLLM reports.
- **All Bedrock chat-like calls:** Studio + evals need the same OpenAI-compat
  client and key; more code, one reporting pile.

Rerank (`BEDROCK_RERANKING_MODEL_ARN` / Cohere rerank) is a different API than
`/v1/chat/completions`. Treat as its own decision; LiteLLM has a rerank catalog
entry (`cohere.rerank-v3-5:0`) but Studio/agent may still call Bedrock rerank
directly.

### In-cluster `:4000` vs public hostname

Unset. In-cluster matches OpenWebUI and avoids DPE-640 / weighted DNS.
Public `llm.dev` / `llm.prod` works with existing `:443` egress and is what
off-cluster callers already use. Do not bind products to apex `llm.atko.ai`
until DPE-648.

### Key cardinality

Unset. One `sk-` per product, per service, or per env changes how spend is
sliced. Master key is for OpenWebUI / admin — not for product workloads.

### Bedrock IAM leftover

After the chat path moves, whether `okta-one-AgentApp` still needs
`InvokeModel` depends on Studio / evals / rerank staying on Bedrock.

---

## What this is not

- Standing up LiteLLM itself (DPE-642 / 644 / 645, 4160, 4259).
- Putting LiteLLM in `products.yaml`.
- Minting product keys on genai for this (new internal keys after standup).
- DPE-664 `enable_tag_filtering` / seven BU roles.
- Weighting `llm.atko.ai` or `chat.atko.ai`.
