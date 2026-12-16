# Agent Troubleshooting

A living reference for diagnosing non-obvious agent issues. Add a new section whenever you solve something that took more than a few minutes to track down.

---

## On-Call Runbook: Verify → Debug → Fix Locally → Verify

End-to-end checklist for triaging a reported agent issue (Jira ticket, Slack report, or a raw thread ID), in **prod, uat, or dev**. Follow it top to bottom; each step says explicitly what changes when the environment is prod.

> **Prod DB access.** There is no direct Postgres access to the prod database for on-call debugging. `fetch_thread_values.py` (Step 2b) only works against dev/uat/local — it connects using whatever `backend/agent/.env` currently points at, and that's never wired to prod. **For a prod incident, skip Step 2b and lean on Step 2a (LangSmith trace) + Step 2c (CloudWatch logs) instead** — between the two you can usually reconstruct everything the DB snapshot would have given you (the trace has the full step-by-step state history, which is actually a superset of what the DB gives you anyway — the DB only ever holds the final checkpointed state).

### Step 0 — Collect the inputs

- **Thread ID(s)** — from the Jira ticket, the UI URL/network tab, or the API logs. A ticket may reference more than one.
- **Environment** — dev, uat, or prod. Confirm this explicitly; don't assume. It determines the LangSmith project, the CloudWatch log group, and whether the DB step is even possible.
- **Jira ticket** (if any) — pull full details/description/comments via the Atlassian MCP tool and extract every thread ID mentioned. Skip this if you were handed a thread ID directly.

### Step 1 — Verify the issue is real and current

Before spending time on root cause, confirm the symptom actually reproduces and isn't already fixed:

1. Skim the Jira description/comments (or reporter's message) for the exact expected vs. actual behavior — vague reports ("agent was weird") need a follow-up question before you can verify anything.
2. Check `git log --oneline -10 -- backend/agent/agent_core/graph/nodes/` (or a specific node once you have a hypothesis) to see if a fix already landed after the incident. If so, this may just need live-verification (Step 4) rather than a new fix.
3. Note the incident's approximate timestamp — you'll need it to bound the CloudWatch query in Step 2c.

### Step 2 — Gather evidence

Pull evidence from every source that applies to the environment; don't stop at the first one that returns something, since each source shows a different slice of the failure.

**2a. LangSmith trace (all environments, first choice)**

```bash
uv run backend/agent/scripts/local/download_thread_traces.py <thread-uuid> [<thread-uuid> ...]
```

Or set `DOWNLOAD_TRACES_THREAD_IDS=<thread-uuid>` in `.env` (avoids a noisy git diff when rerunning repeatedly) and run with no arguments. Output: `.localdev/agent/traces_<thread_id>.json`.

Requires `LANGSMITH_ENDPOINT` / `LANGSMITH_API_KEY` / `LANGSMITH_WORKSPACE_ID` / `DOWNLOAD_TRACE_LANGSMITH_PROJECT` in `backend/agent/.env` — assume these are already configured.

If the trace is missing or expired (LangSmith retention window passed, common for older dev/uat threads — retention is effectively indefinite for prod but still check), that's expected; fall through to 2b (non-prod) or rely more heavily on 2c (prod).

**2b. Persisted DB state — dev/uat/local only, *not* prod**

The `public.thread.values` column holds the latest checkpointed LangGraph state for a thread:

```bash
uv run backend/agent/scripts/local/fetch_thread_values.py <thread-uuid> [<thread-uuid> ...]
```

Or set `FETCH_THREAD_VALUES_THREAD_IDS=<thread-uuid>` in `.env` and run with no arguments. Output: `.localdev/agent/thread_values_<thread_id>.json`.

- DB credentials resolve from `backend/agent/.env` with the same precedence as `SecretsManager.get_database_credentials`: `USE_LOCAL_DB=1` (+ `LOCAL_DB_HOST`/`LOCAL_DB_PORT`/`LOCAL_DB_USER`/`LOCAL_DB_PASS`/`LOCAL_DB_NAME`) → `DATABASE_URI` → `DB_SECRET_NAME` + `DB_HOST`. Whatever it resolves to is whichever DB the active `.env` happens to point at right now — **double-check the target before trusting the result**, since a thread from uat traffic queried against a dev-pointed `.env` will silently return nothing or the wrong row. Confirm the thread's actual environment via the `environment` field in the CloudWatch logs (2c) if unsure, then ask whoever owns the `.env`/secrets to point it at the right dev/uat DB before retrying — never guess or hardcode credentials.
- **This only gives you the *current* state** (no history of intermediate steps) — prefer the LangSmith trace (2a) whenever it's available; use this as the fallback when it isn't, or to sanity-check the trace.
- **Not available for prod, full stop.** There is no prod DB connection to point `.env` at from a laptop. Do not attempt this for a prod thread — rely on 2a + 2c instead.

**2c. CloudWatch application logs (all environments, including prod)**

```bash
AWS_REGION=us-west-2 AWS_PROFILE=<profile-for-the-environment> aws logs ... --log-group-name <group> --filter-pattern '"<thread_id>"'
```

- Log group by environment: `/aws/eks/platform-pipeline-eks-cluster-dev/application` (dev), `/aws/eks/platform-pipeline-eks-cluster-uat/application` (uat), `/aws/eks/platform-pipeline-eks-cluster-prod/application` (prod). Use the AWS profile your on-call role grants for that environment (dev/uat on-call profile is `okta-bt-bt-sre-platform-dev-DeveloperReadOnly-<acct>`; use the equivalent prod-scoped read-only profile for prod — request access through the usual SRE on-call channel if you don't have it yet).
- Logs are JSON per line — filter on the `thread_id` key to isolate the relevant events, and on `error_code` (see the taxonomy in `agent_core/core/errors.py` — `MCP_CALL_FAILED`, `LLM_INVOCATION_FAILED`, `DB_QUERY_FAILED`, `SKILL_ROUTING_FAILED`, `RETRIEVAL_FAILED`, `AUTH_TOKEN_INVALID`, `SECRET_FETCH_FAILED`, `TOKEN_EXCHANGE_FAILED`, `PROMPT_FETCH_FAILED`, `PII_DETECTION_FAILED`, `EMBEDDING_FAILED`, `UNCLASSIFIED`, ...) once you have a hypothesis — every app-level error is tagged with one of these, so it's grep-able instead of parsing free-text messages.
- **For prod this is your primary structured-evidence source alongside the trace** — since there's no DB fallback, if both the trace and the logs come up empty for the window in question, say so explicitly rather than guessing; that's a real gap, not something to paper over.

### Step 3 — Investigate the trace / DB state / logs

Whichever sources you pulled, look for:

- **Run order** — sort trace runs by `start_time` to reconstruct the exact execution sequence across multiple LangGraph invocations (one per user turn).
- **Node inputs/outputs** — check `inputs`/`outputs` on each run to see what state entered and left each node (`agent_core/graph/nodes/`: `setup`, `intent_check`, `reasoner`, `load_skill`, `execute_mcp_tool`, `hitl_gate`, `human_input`, `retrieval_executor`, `model_node`, `followup_check`, `fallback`, `summarize`, `postprocess`).
- **`pending_hitl` state** — for HITL issues, trace `awaiting` → `approved`/`rejected`, and the `human_input` node's resume payload.
- **`skill_messages`** — for skill-execution issues, what messages were in scope at each step.
- **Interrupt payload** — `__interrupt__` in run outputs shows exactly what was sent to the UI for user approval.
- **The active skill prompt** — if the misbehaving turn ran through `load_skill`/a skill's ReAct loop (wrong tone, missed instruction, bad tool-usage decision), the exact prompt is recorded in state, no guessing required:
  - `active_skill.system_prompt_name` — the LangSmith Hub prompt reference resolved for that turn (`agent_core/graph/state.py`); this is what's actually configured in the DB for that skill (`skill.system_prompt_name`, see `backend/agent/scripts/create_skills_schema.sql`).
  - `skill_messages[0]` — the *resolved* SystemMessage text as actually injected into the ReAct loop that turn. Diff this against the current Hub prompt to catch drift (e.g. the DB pinned to a stale commit).
  - Both fields are present in the trace's node output and in `.localdev/agent/thread_values_<thread_id>.json` alike (state-shape-identical; the DB snapshot just has no per-node/per-run breakdown, only the final state).
  - Pull the live Hub prompt for comparison (same `LANGSMITH_API_KEY`/`LANGSMITH_ENDPOINT` in `.env` used for traces also authenticates Hub prompt pulls; mirrors `PromptService.get_prompt_optional` in `agent_core/services/prompts.py`):
    ```python
    from langsmith import Client
    client = Client(api_url="<LANGSMITH_ENDPOINT>")
    # Mirrors _qualify_prompt_name: only prefix when the name doesn't already carry an owner
    # (owner/name or owner/name:commit).
    name = "<system_prompt_name>"
    qualified = name if "/" in name.split(":", 1)[0] else f"<LANGSMITH_PROMPT_OWNER>/{name}"
    prompt = client.pull_prompt(qualified)
    print(prompt)
    ```
- **Cross-reference with recent commits** — once you know which node behaved unexpectedly: `git log --oneline -10 -- backend/agent/agent_core/graph/nodes/<node>.py`.

### Common symptom → where-to-look reference

| Symptom | Where to look | Likely `error_code` (CloudWatch) |
|---------|---------------|-----------------------------------|
| HITL card shows no action details | `hitl_gate` node output — `pending_hitl.summary`/`pending_hitl.prompt` | — |
| User's approval treated as rejection | `human_input` node — resume payload + `normalize_resume` result | — |
| Skill not executing after approval | `execute_mcp_tool` node — `pending_hitl.status` and `tool_call_id` match | `MCP_CALL_FAILED`, `MCP_TOOL_NOT_FOUND` |
| Agent response missing after HITL | `postprocess` node — `messages` output, whether the AI message was overwritten | — |
| Skill gives a wrong/incomplete/off-tone answer | `active_skill.system_prompt_name` + `skill_messages[0]` vs. live Hub prompt | `PROMPT_FETCH_FAILED` |
| Tool call to an MCP server fails outright | `execute_mcp_tool` inputs/outputs; check tool auth | `MCP_NOT_CONNECTED`, `MCP_LOAD_FAILED`, `MCP_AUTH_FAILED` |
| Wrong/missing retrieved sources (RAG) | `retrieval_executor` node outputs; compare against live retrieval | `RETRIEVAL_FAILED`, `EMBEDDING_FAILED` |
| Agent picked the wrong skill entirely | `intent_check`/`load_skill` node inputs; `router_result` | `SKILL_ROUTING_FAILED`, `SKILL_NOT_FOUND` |
| 401/403 or auth errors from the agent itself | request path before graph entry (`auth.py`) | `AUTH_TOKEN_INVALID`, `AUTH_UNEXPECTED` |
| Agent can't reach a secret/external token | wherever the failing call happens; check Secrets Manager / OAuth config | `SECRET_FETCH_FAILED`, `TOKEN_EXCHANGE_FAILED` |
| Response looks truncated/garbled/timed out | `model_node` inputs/outputs | `LLM_INVOCATION_FAILED` |
| Errors mentioning the DB (dev/uat only — see prod caveat above) | connection pool sizing, query in question | `DB_POOL_EXHAUSTED`, `DB_QUERY_FAILED` |
| Nothing above fits | grep the raw CloudWatch line for `error_code` and cross-reference `agent_core/core/errors.py` | `UNCLASSIFIED` (means a new `ErrorCode` may be worth adding) |

### Step 4 — Verify current behavior live (before writing any fix)

Historical traces/DB state/logs reflect whatever code was live *at the time of the incident*. If commits have landed since, or you're not yet sure the bug still reproduces, replay the same (or a similar) query against a local `langgraph dev` server first:

```bash
cd backend/agent
uv run -m evals.chat --stream --print-response
# or, once you have a specific ref_id for the reported user/config:
uv run -m evals.chat --ref-id <ref-id> --stream --print-response
```

- Via Makefile: `make chat` (non-streaming) / `make chat-stream` (streaming).
- **Ask the user/reporter for the latest `ref_id`** at the start of a session rather than guessing or reusing a stale one from a prior debugging session.
- `--print-response` prints the full API payload (retrieved sources, final answer) per turn — the clearest picture of what was actually retrieved and returned.
- `--stream` shows interim status events (`intent_check`, `reasoner_think`, `model_node`, etc.) so you can see which node/skill handled the query as it happens.
- Non-interactive/multi-turn: pipe input, e.g. `printf '<query>\nquit\n' | uv run -m evals.chat --stream --print-response` — stack multiple lines before `quit` to replay a multi-turn sequence (e.g. a follow-up question that triggers the actual failure) in one thread.
- State explicitly whether live behavior **matches or has diverged** from the historical incident — this is corroboration alongside the trace/DB/log evidence, not a replacement for it, and "already fixed" vs. "still broken" changes what you do next.

### Step 5 — Root cause + fix locally

1. **Root Cause Analysis (RCA):** write a clear, technical breakdown of why the failure occurred, correlating trace/DB steps with log output (and live-verification results).
2. **Possible fix approaches:** list the viable ways to resolve it (code fix in a node, a skill-prompt edit in LangSmith Hub, a DB config change like `skill.system_prompt_name`, a data/embedding fix, etc.).
3. **Recommended approach:** pick one and state why.
4. Apply the fix:
   - **Code fix** — edit the relevant node/service under `agent_core/`.
   - **Skill prompt fix** — edit the prompt as a **new commit** in LangSmith Hub, never in place on the live commit (other environments/skills may reference it unpinned by name, so an in-place edit changes behavior for everyone immediately). Only repoint `skill.system_prompt_name` in the DB to the new commit after it's verified (Step 6).

### Step 6 — Verify the fix locally

Pick the check(s) that match the fix:

- **Re-run the exact failing conversation** against your local `langgraph dev` server the same way as Step 4, now with the fix applied — confirm the specific symptom is gone.
- **Skill prompt change** — re-run the same conversation (or the relevant flow in `backend/agent/evals/`) against the new Hub commit *before* repointing `skill.system_prompt_name` in the DB.
- **Graph routing / node logic change** — run the flow regression suite to catch routing regressions fast (pre-quality-eval gate, no LangSmith dataset required):
  ```bash
  make eval-flows   # requires LANGGRAPH_DEV_URL / local langgraph dev running
  ```
  Check `backend/agent/evals/run_flows.py` for the scenario list (`G1`–`G28`+, e.g. HITL approve/reject/respond paths, dissatisfaction routing, multi-skill reasoner, grounding checks). If your bug falls into a path not covered by an existing scenario, add one rather than only fixing the code — the RCA in Step 5 should call out whether an existing scenario should have caught this and didn't.
- **Broader quality regression** — `make eval-local` (full sanity-small dataset with G-Eval judging) or `make eval-local-no-judge` (faster, skips Bedrock-judged scoring) for changes with wider blast radius (prompt-wide changes, shared node logic, retrieval changes).
- **Known-bad regression set** — `make eval-local-known-bad` to make sure the fix doesn't reintroduce a previously-fixed issue.
- **Single-turn smoke check** — `make eval-smoke` for a fast sanity pass against a running local dev server.
- Only after local verification passes, ship the fix (PR + review) and, for a skill-prompt fix, repoint `skill.system_prompt_name` in the DB to the new Hub commit.

### Step 7 — Suggest eval coverage

Study `backend/agent/evals/run_flows.py`'s scenario list and decide:
- Which existing scenario(s) should be run to confirm this class of bug is covered.
- Whether a scenario is **missing** — either a new case within an existing scenario, or a wholly new scenario — and if so, propose it explicitly rather than leaving the gap implicit.

---

## Reference: Debugging a Broken Conversation with LangSmith Traces

The detailed walkthrough behind Steps 2–3 above, kept here for the field-by-field specifics.

### Steps

1. **Get the thread ID** from the UI (URL bar, network tab) or from the API response logs.

2. **Download the trace** — pass the thread ID directly as an argument:
   ```bash
   uv run backend/agent/scripts/local/download_thread_traces.py <thread-uuid>
   ```
   Or set it in `.env` to avoid a noisy git diff (useful when rerunning repeatedly):
   ```
   DOWNLOAD_TRACES_THREAD_IDS=<thread-uuid>
   ```
   Then run without arguments:
   ```bash
   uv run backend/agent/scripts/local/download_thread_traces.py
   ```
   Output: `.localdev/agent/traces_<thread_id>.json`

3. **If the trace is missing or expired** (LangSmith retention window passed, or the run was never traced), fall back to fetching the persisted graph state directly from Postgres — the `public.thread.values` column holds the latest checkpointed state for the thread. **This step is only possible for dev/uat/local — there is no prod DB access; for a prod thread, skip straight to CloudWatch logs (step 5) instead.**
   ```bash
   uv run backend/agent/scripts/local/fetch_thread_values.py <thread-uuid>
   ```
   Or set it in `.env` the same way:
   ```
   FETCH_THREAD_VALUES_THREAD_IDS=<thread-uuid>
   ```
   Then run without arguments:
   ```bash
   uv run backend/agent/scripts/local/fetch_thread_values.py
   ```
   Output: `.localdev/agent/thread_values_<thread_id>.json`

   DB credentials are resolved from `backend/agent/.env` with the same precedence as `SecretsManager.get_database_credentials`: `USE_LOCAL_DB=1` → `DATABASE_URI` → `DB_SECRET_NAME` + `DB_HOST`. This only gives you the *current* state (no history of intermediate steps), so prefer the LangSmith trace when it's available.

4. **Investigate the trace.** Key things to look for:
   - **Run order** — sort by `start_time` to reconstruct the exact execution sequence across multiple LangGraph invocations (one per user turn).
   - **Node inputs/outputs** — check `inputs` and `outputs` fields on each run to see what state entered and left each node.
   - **`pending_hitl` state** — for HITL issues, trace how `pending_hitl` evolves: `awaiting` → `approved`/`rejected`. Look at the `human_input` node's resume payload.
   - **`skill_messages`** — for skill execution issues, inspect what messages were in scope at each step.
   - **Interrupt payload** — look for `__interrupt__` in the run outputs to see exactly what was sent to the UI for user approval.

   When working from `thread_values_<thread_id>.json` instead (no trace), the same fields (`pending_hitl`, `skill_messages`, `messages`, etc.) are present directly at the top level of the JSON — there's just no per-node/per-run breakdown, only the final state.

5. **Fetch CloudWatch application logs** — this works in every environment, including prod, and is the primary evidence source when the DB step above isn't available:
   - `AWS_REGION=us-west-2`, and an `AWS_PROFILE` scoped to the target environment (dev/uat on-call profile: `okta-bt-bt-sre-platform-dev-DeveloperReadOnly-<acct>`; use the prod-scoped equivalent for prod).
   - Log group: `/aws/eks/platform-pipeline-eks-cluster-dev/application` (dev), `/aws/eks/platform-pipeline-eks-cluster-uat/application` (uat), `/aws/eks/platform-pipeline-eks-cluster-prod/application` (prod).
   - Logs are JSON per line — filter on the `thread_id` key to isolate relevant events, and on `error_code` once you have a hypothesis (see `agent_core/core/errors.py` for the full taxonomy — `MCP_CALL_FAILED`, `LLM_INVOCATION_FAILED`, `DB_QUERY_FAILED`, `SKILL_ROUTING_FAILED`, `RETRIEVAL_FAILED`, etc.).

6. **Check whether the skill prompt itself is the cause.** If the misbehaving turn ran through `load_skill`/a skill's ReAct loop (wrong tone, missed instruction, bad tool-usage decision), the exact prompt that was active is recorded in state — no guessing required:
   - `active_skill.system_prompt_name` — the LangSmith Hub prompt reference resolved for that turn (`agent_core/graph/state.py`). This is what's actually configured in the DB for that skill (`skill.system_prompt_name`, see `backend/agent/scripts/create_skills_schema.sql`).
   - `skill_messages[0]` — the *resolved* SystemMessage text as actually injected into the ReAct loop that turn. Diff this against the current Hub prompt to catch drift (e.g. the DB is pinned to a stale commit).

   Both fields are present in the trace's node output and in `.localdev/agent/thread_values_<thread_id>.json` alike.

   Since the same `LANGSMITH_API_KEY`/`LANGSMITH_ENDPOINT` in `backend/agent/.env` used to fetch traces also authenticate Hub prompt pulls, fetch the live prompt for comparison with a quick one-off script (mirrors `PromptService.get_prompt_optional` in `agent_core/services/prompts.py`):
   ```python
   from langsmith import Client
   client = Client(api_url="<LANGSMITH_ENDPOINT>")
   # Mirrors _qualify_prompt_name (agent_core/services/prompts.py): only prefix
   # when the name doesn't already carry an owner (owner/name or owner/name:commit).
   name = "<system_prompt_name>"
   qualified = name if "/" in name.split(":", 1)[0] else f"<LANGSMITH_PROMPT_OWNER>/{name}"
   prompt = client.pull_prompt(qualified)
   print(prompt)
   ```
   If the prompt wording is the root cause, edit it as a new commit in LangSmith Hub, then re-run the same conversation (or the relevant flow in `backend/agent/evals/`) against the new commit before repointing `skill.system_prompt_name` in the DB — don't edit the live commit in place, since other environments/skills may reference it by name without a pinned commit hash.

7. **Cross-reference with recent commits** — once you identify which node behaved unexpectedly, run `git log --oneline -10 -- backend/agent/agent_core/graph/nodes/<node>.py` to find what changed recently.

8. **Verify against a live local agent for the best picture of the actual response.** Historical traces/DB state reflect whatever code was live at the time of the incident — if changes have since landed, replay the same (or a similar) query against a locally running `langgraph dev` server to see current behavior directly:
   ```bash
   cd backend/agent
   uv run -m evals.chat --ref-id <ref-id> --stream --print-response
   ```
   - **Ask the user for the latest `ref_id`** at the start of a new debugging session — don't guess or reuse a stale one from a prior session.
   - `--print-response` prints the full API payload (retrieved sources, final answer) for every turn, giving the clearest picture of what was actually retrieved and returned.
   - `--stream` shows interim status events (`intent_check`, `reasoner_think`, `model_node`, etc.) as the agent thinks, useful for spotting which node/skill handled the query.
   - Drive it non-interactively by piping input, e.g. `printf '<query>\nquit\n' | uv run -m evals.chat --ref-id <ref-id> --stream --print-response`; pipe multiple lines before `quit` to replay a multi-turn sequence in one thread.
   - Treat this as corroboration alongside the trace/DB evidence, not a replacement — state explicitly whether live behavior matches or has diverged from the historical incident.

### Common patterns

| Symptom | Where to look |
|---------|---------------|
| HITL card shows no action details | `hitl_gate` node output — check `pending_hitl.summary` and `pending_hitl.prompt` |
| User's approval treated as rejection | `human_input` node — inspect the resume payload and `normalize_resume` result |
| Skill not executing after approval | `execute_mcp_tool` node — check `pending_hitl.status` and `tool_call_id` match |
| Agent response missing after HITL | `postprocess` node — check `messages` output and whether the AI message was overwritten |
| Skill gives a wrong/incomplete/off-tone answer | `active_skill.system_prompt_name` + `skill_messages[0]` — pull the same prompt from LangSmith Hub and check for missing guidance or a stale pinned commit |
