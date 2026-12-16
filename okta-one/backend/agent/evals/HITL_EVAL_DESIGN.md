# HITL Evaluation — Design Confirmation & API Flow

Status: design + a built `--remote` harness (see "Implementation & finding" below).
This documents (a) exactly how the eval harness hits the deployed agent, and (b) how
the new **HITL (human-in-the-loop)** flow can be evaluated, including what is feasible
now vs. what needs new plumbing.

> ## ⚠️ Implementation & finding (2026-06-08)
> A `--remote` HITL harness was built and is mechanically correct:
> `_build_hitl_target` (stateful thread + `Command(resume=…)`), interrupt + per-node
> capture in `_process_stream_chunk`, the `hitl_outcome` evaluator, and the
> `hitl-evals` dataset. **But an empirical probe showed the gate never fires on
> `--remote`:** for an MCP-backed action ("create a ServiceNow ticket…"), the agent
> took a RAG/answer path (`model_node → collect_result`, *"integration temporarily
> unavailable"*) and **never emitted the gated tool_call** — because the synthetic
> eval user has no linked connector, so the MCP tool isn't bound to the model.
> `HitlGateNode` only gates an *emitted* tool_call, so no tool_call ⇒ no gate.
>
> **Implication:** for MCP-backed gated tools, HITL **cannot be triggered on
> `--remote`** (the tool must be *available* to be called → needs connector context).
> So the gate, not just the approve→execute branch, realistically needs the `--api`
> path. The built harness + evaluators + dataset are ready and will work either (a)
> for a *non-connector* gated tool that IS bound on `--remote`, or (b) repointed at
> `--api` once PR #260's resume route ships (the same `hitl_outcome`/`hitl_gate_valid`
> evaluators apply; the API auto-resumes via a plain follow-up message).

---

## 1. How we hit the agent for evals today

There are **two** target paths in [`evals/run_local.py`](run_local.py). They authenticate
differently and have different capabilities — this matters for HITL.

### A. `--remote` — RemoteGraph (default for output-quality & trajectory)
- Built by `_build_remote_target()`.
- Auth: **Okta bearer token** via `ensure_auth_token()` (cached, now refreshed per-example).
- Calls `RemoteGraph.astream(inputs, stream_mode="updates", subgraphs=True)` **directly**
  against LangGraph Platform (`LANGGRAPH_URL`).
- **Stateless**: it does *not* pass a `thread_id`, so there is no checkpoint to resume.
- Captures the full node trajectory (`_trajectory_nodes`), `router_result`,
  `retrieval_context`, `iteration_count`, `final_answer`.
- **Cannot trigger MCP tools** (ServiceNow etc.) — it doesn't inject the per-user
  access token the way the API does.

### B. `--api` — FastAPI proxy (same path as the UI; required for MCP tools)
- Built by `_build_api_target()` (single-turn) and `_build_ticket_api_target()` (multi-turn).
- Auth: browser **`okta1_session` cookie** (`--session-cookie`).
- Request sequence (per example):
  1. `POST /api/v1/langgraph/threads` → `thread_id`  (`_api_create_thread`)
  2. `POST /api/v1/langgraph/threads/{thread_id}/runs/stream` with body **`{"message": "<text>"}`**,
     read the SSE stream, keep the **last `event: values`** payload
     (= `OutputState {messages, ui, final_answer}`).  (`_api_post_run_stream`)
  3. Multi-turn = POST again to the **same `thread_id`** (checkpointed).
- The proxy ([`api/src/app/api/v1/routers/langgraph.py`](../../../../api/src/app/api/v1/routers/langgraph.py)
  `stream_run` → [`langgraph_client.py`](../../../../api/src/app/services/langgraph_client.py)
  `stream_run`) wraps the message as `input.messages=[{role:"user", content}]`, attaches
  per-user `context` (`user_id`, `ref_id`, `user_meta`) and a **fresh Okta access token**
  (Bearer) — that token is what **enables MCP tool calls**.

| | `--remote` (RemoteGraph) | `--api` (FastAPI proxy) |
|---|---|---|
| Auth | Okta bearer (`ensure_auth_token`) | `okta1_session` cookie |
| Thread / checkpoint | none (stateless) | real `thread_id`, multi-turn |
| MCP tools fire | ❌ | ✅ |
| Node trajectory captured | ✅ (`_trajectory_nodes`) | ❌ (only `values`) |
| Used for | output-quality, trajectory | ticket creation, anything needing MCP |

---

## 2. The HITL flow (what we'd be evaluating)

Implemented on the `develop` pull. End-to-end:

1. **Gate decision** — `HitlGateNode` ([`agent_core/graph/nodes/hitl_gate.py`]) evaluates a
   skill's `hitl_rules` against an emitted `tool_call` (rule types: `always`,
   `arg_threshold`, `arg_match`, `arg_present`, `tool_pattern`; **fail-closed**). On a match
   it sets `pending_hitl.status="awaiting"` and exits the subgraph.
2. **Pause** — the outer graph routes to `HumanInputNode`
   ([`agent_core/graph/nodes/human_input.py`]), which calls LangGraph's
   **`interrupt(payload)`**. Execution suspends.
   - Interrupt payload: `{type:"tool_approval", tool_call_id, tool_name, tool_args,
     decisions:["approve","reject","respond"], reason}`.
3. **Resume** — caller sends a decision back via a **`Command(resume=...)`** handshake:
   `{"decision":"approve"|"reject"|"respond", "text": "...", "tool_call_id": "..."}`.
4. **Apply** — re-entry is routing-aware (`skill_subgraph.entry_router`): it skips
   `load_skill` and jumps to `execute_tool`. `approve` runs the gated tool via MCP;
   `reject`/`respond` emit a synthetic `ToolMessage` (no MCP call). `pending_hitl` clears.

State: `pending_hitl` (dict) + `pending_hitl_resume_text` in `AgentState`.

---

## 3. The blocker: **neither eval path can resume an interrupt today**

This is the key finding.

- **`--api` proxy has no resume route.** `grep -r resume api/src/app/` is empty. `stream_run`
  *always* posts a fresh `input.messages=[{user}]`. Posting `{"message":"approve"}` to the
  thread starts a **new turn**, it does **not** deliver the value that `interrupt()` is waiting
  for. A plain message ≠ `Command(resume=...)`. So the HITL handshake cannot complete over `--api`.
- **`--api` SSE parser is interrupt-blind.** `_api_post_run_stream` keeps only `event: values`
  and drops the `__interrupt__` event — so it can't even *see* the pause.
- **`--remote` target is stateless.** No `thread_id` is passed, so there's no checkpoint to
  resume with a `Command`.

> The existing flow-regression suite already acknowledges this: `evals/run_flows.py` marks HITL
> **out of scope** because it "requires `Command(resume=…)` handshakes the suite is not wired for."

---

## 4. How HITL **can** be evaluated — two tiers

### Tier 1 — Gating *decision* (feasible with today's primitives)
Evaluate the **pause itself**, no resume needed: given a query that triggers a gated tool, did
the agent gate correctly — and *not* gate when rules don't match?

- **Driver:** `--remote` (RemoteGraph) — its node-trajectory capture already records
  `hitl_gate` → `human_input` in `_trajectory_nodes`. (To read the `pending_hitl` payload at the
  pause, the target would also need to keep the `__interrupt__` chunk — a small capture, not a
  resume.)
- **Evaluators that already exist:**
  - `evals/evaluators/node_output.py::hitl_gate_valid()` — validates `pending_hitl` structure
    (status, `tool_name`, `tool_call_id`, `decisions`, `reason`).
  - `evals/datasets/trajectory_templates.py` — already includes a `hitl_gate`/`execute_tool`
    node sequence; `node_sequence` can assert the gate path is present (positive) or absent
    (negative).
- **Dataset needed:** queries labeled with expected outcome — *should-gate* (which tool, which
  rule) vs *should-not-gate*. **Prerequisite:** the deployed skill must actually have
  `hitl_rules` configured, or no gate will ever fire.

### Tier 2 — Resume *handshake* + branch execution (needs new plumbing)
Evaluate the full `approve` / `reject` / `respond` branches and what happens after.

- **Required:** a **thread-stateful** driver that (1) sends the query, (2) catches the
  `__interrupt__` and reads `tool_call_id` + `decisions`, (3) sends
  `Command(resume={"decision":…, "tool_call_id":…, "text":…})`, (4) observes the outcome.
- **Two ways to build it (pick one):**
  - **(Recommended) Stateful RemoteGraph target** — pass
    `config={"configurable":{"thread_id": <uuid>}}`, then re-invoke
    `remote_graph.ainvoke(Command(resume=…), config=…)`. RemoteGraph supports interrupts +
    `Command` natively; **no API change**. (A `_build_hitl_target`, analogous to
    `_build_ticket_api_target` but using the resume handshake instead of plain messages.)
  - **API resume route** — add `POST /threads/{id}/runs/resume` to the proxy that forwards
    `command={"resume": …}` to LGP, then an `--api` HITL driver. More work; only needed if HITL
    must be exercised through the exact UI proxy (incl. MCP execution).
- **Branch evaluators (new):** `approve` → gated tool actually executed + result surfaced;
  `reject` → no side effect + graceful decline; `respond` → operator feedback incorporated;
  plus `pending_hitl` cleared and no orphaned `tool_call`.
- **⚠️ Side effects:** the `approve` branch runs the **real** MCP tool (e.g. a real dev
  ServiceNow ticket), exactly like the ticket eval. Scope to dev, or test `reject`/`respond`
  (no side effect) for most cases.

---

## 5. Recommendation

1. **Now:** add a small **Tier-1 gating dataset** + reuse `hitl_gate_valid` + `node_sequence`
   over `--remote` to verify the agent gates the right tools and skips the rest. This catches
   the highest-value regressions (a sensitive tool *not* gated) without any resume machinery.
2. **Next:** build a **stateful RemoteGraph `_build_hitl_target`** for the Tier-2 resume
   handshake (no API change required) + per-branch evaluators, scoped to dev for the `approve`
   path.
3. The `--api` path stays the right choice for MCP-dependent, non-interrupt evals (e.g. the
   existing ticket flow). It is **not** suitable for HITL resume until a resume route is added.

---

### File reference
- Eval targets / API harness: [`evals/run_local.py`](run_local.py) —
  `_build_remote_target`, `_build_api_target`, `_api_create_thread`, `_api_post_run_stream`,
  `_build_ticket_api_target`.
- API proxy: `api/src/app/api/v1/routers/langgraph.py` (`stream_run`),
  `api/src/app/services/langgraph_client.py` (`stream_run`).
- HITL agent code: `agent_core/graph/nodes/hitl_gate.py`, `agent_core/graph/nodes/human_input.py`,
  `agent_core/services/human_interaction.py`, `agent_core/graph/skill_subgraph.py`.
- Existing HITL eval bits: `evals/evaluators/node_output.py::hitl_gate_valid`,
  `evals/datasets/trajectory_templates.py`, `evals/run_flows.py` (HITL noted out-of-scope).
