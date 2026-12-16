"""
Agent State - Core state schema for the Skills-based LangGraph agent.

Architecture: Reasoner Orchestrator (outer graph + skill execution subgraph)
  - Outer graph: setup → intent_check → [fast path | reasoner loop] → postprocess
  - Subgraph:   load_skill → retrieval/model_node ⟲ hitl_gate → execute_tool → collect_result

HITL design (single source of truth):
  - ``pending_hitl: HitlRecord`` is the ONLY HITL channel. One TypedDict shape
        covers tool approval, user input, A2A interruptions, and clarification.
        Resume text rides on the record itself (``resume_text``); there is no
        parallel ``pending_hitl_resume_text`` field.
  - ``reasoning_steps`` is the ONLY skill-completion channel. Idempotent merge
    by ``step_id`` makes parallel ``Send`` fan-in and HITL-resume re-entry safe.
    No parallel/shadow ``parallel_skill_results`` channel.
  - ``pending_skill_queue`` is the ONLY dispatch queue. The reasoner drains it
    before invoking the LLM (drain-before-LLM invariant), and the HITL-safe
    serializer pushes deferred siblings back onto it.
  - ``subgraph_entry_action`` ("fresh"|"resume") is the ONLY subgraph routing
    signal. Set by the outer graph, reset by ``LoadSkillNode``. No state
    sniffing in the subgraph entry router.

Other key decisions:
- active_skill is slim metadata (skill_id, skill_name, skill_description, category_name, system_prompt_name)
- skill_tool_configs holds serializable tool configs (model_node recreates live MCP objects from these)
- admitted_skills embedded in router_result["admitted_skills"] by intent_check (not a separate state field)
- prompt name resolved by load_skill and stored in active_skill["system_prompt_name"]
- retrieval_context is injected directly into skill_messages[0] by retrieval_executor (not stored in state)
- source_docs are stashed in skill_messages[0].response_metadata (not a separate state field)
- iteration_count guards against infinite loops (inner ReAct)
- reasoning_steps accumulates cross-skill context for the Reasoner's outer ReAct loop
- is_fast_path controls whether the subgraph routes back to postprocess or reasoner_observe
- default_per_turn_state() returns all fields that must be reset between turns — add new
  resettable fields THERE so SetupNode picks them up automatically.

User Metadata:
- User metadata (user_id, ref_id, user_meta, access_token) passed via Runtime[Context]; ref_id is optional (auto-generated if absent)
- Immutable per-run metadata, not checkpointed in State
- AgentState contains only conversation data
"""
from typing import TypedDict, Annotated, Optional, Literal, Any
import operator
from langgraph.graph.message import add_messages
from langgraph.graph.ui import AnyUIMessage, ui_message_reducer
from langchain_core.messages import BaseMessage


# ══════════════════════════════════════════════════════════════════════
# User Context Schema (Runtime[Context] - not checkpointed)
# ══════════════════════════════════════════════════════════════════════

class UserContext(TypedDict):
    """
    User metadata for Runtime context (not checkpointed).

    Immutable per-run metadata injected via context parameter.
    Note: access_token is NOT stored here — it lives in config["configurable"]
    under the "__"-prefixed key "__access_token". Only "__"-prefixed configurable
    keys are excluded from LangSmith trace metadata, so the prefix is what keeps
    the bearer token out of traces (a plain "access_token" key would leak).

    Access in nodes:
        runtime: Runtime[UserContext]
        user_id = runtime.context.get("user_id")
        ref_id = runtime.context.get("ref_id")
        user_meta = runtime.context.get("user_meta", {})

        # access_token: read from config, NOT runtime.context
        config: RunnableConfig
        access_token = (config or {}).get("configurable", {}).get("__access_token")
    """
    user_id: str                          # Required - User identifier from API caller
    ref_id: Optional[str]                  # Optional - User reference ID for per-user MCP token fetching; auto-generated if absent
    user_meta: Optional[dict]             # Optional - Flexible dict: email, name, location, etc.
    user_info: Optional[str]              # Optional - Extracted user context for prompt injection (e.g. "country : India")



# ── State field reducer strategy ───────────────────────────────────────────
#
# Every field in AgentState falls into one of three categories:
#
#   ACCUMULATE      Annotated[..., operator.add / add_messages / merge_*]
#                   Multiple branches append; all values merge.
#                   → messages, reasoning_steps, ui
#
#   LAST-WRITE-WINS Annotated[..., _keep_latest]
#                   Branch-local working state. Parallel branches may each write
#                   a different value; we don't care which wins because the field
#                   is reset before the next use.
#                   → active_skill, iteration_count, skill_status, ...
#
#   IMMUTABLE-BY-CONVENTION
#                   Annotated[..., _keep_latest]  (same as last-write-wins)
#                   Set once per turn by the outer graph. No subgraph node SHOULD
#                   write these, but _keep_latest is required because LangGraph's
#                   subgraph-as-node writes back ALL shared fields on exit — even
#                   unmodified ones. True immutability requires the input/output
#                   schema pattern on the subgraph (deferred).
#                   → question, user_id, session_id, access_token, agent_name
#
# Sentinel value to distinguish "intentionally cleared" from "not updated".
# _keep_latest ignores None updates, so use _CLEAR to explicitly reset a field.
_CLEAR = object()


def _keep_latest(current, update):
    """Return update if not None/_CLEAR sentinel, else keep current.

    Use ``_CLEAR`` as the update value to explicitly reset a field to None.
    Plain ``None`` is treated as "no update" and preserves the current value.

    The secondary ``type(update) is object`` guard defends against a
    ``langgraph dev`` hot-reload edge case: when ``state.py`` is reloaded a
    new ``_CLEAR = object()`` is created. Modules that imported the old
    sentinel still emit the old ``object()`` instance, which fails the ``is``
    identity check.  Since no legitimate state value is ever a bare
    ``object()`` instance, catching it by type is safe and sufficient.

    The ``type(current) is object`` guard heals checkpoints that already
    contain a stale sentinel — the next time the reducer runs for that field
    (even with a ``None`` update), the corrupted value is evicted.
    """
    if update is _CLEAR or type(update) is object:
        return None
    if type(current) is object:  # stale sentinel persisted in checkpoint
        current = None
    return update if update is not None else current


def _accumulate_or_clear(current: list, update: list) -> list:
    """Reducer for lists that need both fan-in accumulation and explicit per-turn reset.

    This reducer treats [] as an explicit clear, matching the intent of the reset.
    Non-empty updates are appended as with operator.add.
    """
    if not update:      # [] → explicit clear (setup / default_per_turn_state)
        return []
    return current + update


def _accumulate_or_reset(current, update) -> list:
    """Reducer for lists accumulated across subgraph runs, reset only by ``_CLEAR``.

    Unlike ``_accumulate_or_clear``, an empty update is NOT a clear: a compiled
    subgraph writes every output-schema channel back on exit, so a branch that
    produced nothing writes ``[]`` — which must not erase what a sibling branch
    (or an earlier reasoner step) contributed. The per-turn reset sends
    ``_CLEAR`` instead (see default_per_turn_state).
    """
    if update is _CLEAR or type(update) is object:
        return []
    if type(current) is object:  # stale sentinel persisted in checkpoint
        current = None
    return (current or []) + (update or [])


def _skill_messages_reducer(current: list, update) -> list:
    """Reducer for skill_messages.

    - Empty list → explicit clear (used by default_per_turn_state and postprocess).
    - List starting with a SystemMessage → full replacement (load_skill).
    - Otherwise → append via add_messages (model_node / execute_mcp_tool turns).
    """
    from langchain_core.messages import SystemMessage as _SM
    if isinstance(update, list) and not update:
        return []
    if isinstance(update, list) and update and isinstance(update[0], _SM):
        # Full reset — load_skill is starting a new skill execution
        return list(update)
    return add_messages(current, update)


def merge_reasoning_steps(current: list, update: list) -> list:
    """Reducer for reasoning_steps.

    Idempotent append-by-step_id:
      - Empty update → explicit clear (per-turn reset).
      - Otherwise → append entries whose ``step_id`` is not already present.
        Re-writes of the same ``step_id`` (HITL resume re-entry) are no-ops;
        parallel ``Send`` fan-in is safe because ``step_id`` is minted upstream
        (per branch) by ``ReasonerThinkNode``.

    Entries without a ``step_id`` (legacy / fast path) are appended as-is
    and are therefore not deduplicated.
    """
    if isinstance(update, list) and not update:
        return []
    if not isinstance(update, list):
        return current
    out = list(current or [])
    seen = {s.get("step_id") for s in out if isinstance(s, dict) and s.get("step_id")}
    for entry in update:
        if not isinstance(entry, dict):
            continue
        sid = entry.get("step_id")
        if sid and sid in seen:
            continue
        if sid:
            seen.add(sid)
        out.append(entry)
    return out


# ══════════════════════════════════════════════════════════════════════
# HITL — Single Record Shape
# ══════════════════════════════════════════════════════════════════════

# Lifecycle:
#   awaiting       → set by hitl_gate / followup_check / execute_mcp_tool when a
#                    pause is required. The outer human_input node owns the
#                    interrupt(); on resume it transitions to a terminal status.
#   approved       → tool_approval, run the gated tool via MCP.
#   auto_approved  → same-turn marker (no tool_call_id), every call runs.
#   rejected       → tool_approval declined; synthetic ToolMessage explains.
#   responded      → tool_approval responded with free text instead of running.
#   answered       → ask_user reply provided.
#
# Wire contract preserved for the API + evals: ``kind``, ``status``, ``question``,
# ``tool_call_id``, ``tool_name``, ``tool_args``, ``decisions``, ``reason``,
# ``form`` (ask_user).
class HitlRecord(TypedDict, total=False):
    # Data classification: Okta Restricted — Okta Data Classification and
    # Handling Standard. This record captures conversation/interaction content
    # (question, origin_question, resume_text free text, form, and collected
    # tool_args) that can carry employee personal information, so it is
    # Restricted — consistent with the conversation content it is derived from.
    kind: Literal["tool_approval", "ask_user", "clarification", "a2a_input"]
    status: Literal[
        "awaiting", "approved", "auto_approved", "rejected", "responded", "answered"
    ]
    # Tool-bound fields (None for clarification, None on auto_approved):
    tool_name: Optional[str]
    tool_args: Optional[dict]
    tool_call_id: Optional[str]
    tool_id: Optional[str]
    # Approval prompt fields:
    decisions: Optional[list[str]]
    reason: Optional[str]
    rule: Optional[dict]
    approver: Optional[str]
    # Ask / clarify fields:
    question: Optional[str]
    origin_question: Optional[str]
    # ask_user form spec (fields the client renders to collect the reply). The
    # ``question`` string above stays populated as a text fallback.
    form: Optional[dict]
    a2a_message_id: str
    a2a_task_id: Optional[str]
    a2a_context_id: Optional[str]
    # Resume payload (replaces the legacy pending_hitl_resume_text channel):
    resume_text: Optional[str]
    # Who raised an ask_user pause. "reasoner" = the outer Reasoner asking which
    # shortlisted skill to dispatch; the answer routes back to reasoner_think, not
    # into a skill subgraph. Absent or "skill" = the in-skill ask_user.
    asked_by: Optional[Literal["skill", "reasoner"]]
    # Anchor back to the originating reasoner step (for HITL during reasoner path).
    # CollectResultNode persists this so the eventual result is recorded under the
    # correct step_id even if the resume re-enters as a single-branch invocation.
    anchor_step_id: Optional[str]


# ══════════════════════════════════════════════════════════════════════
# Reasoner skill dispatch — queued shape
# ══════════════════════════════════════════════════════════════════════

class SkillCall(TypedDict, total=False):
    """One reasoner-issued skill invocation.

    ``step_id`` is minted in ReasonerThinkNode at fan-out and persists through
    Send → subgraph → HITL pause → resume → CollectResultNode, so each call has
    a stable identity for the idempotent reasoning_steps merge and any HITL
    record's ``anchor_step_id``.
    """
    step_id: str
    router_result: dict          # {skill_id, skill_name}
    tool_call_info: dict         # {tool_name, args, reasoning}
    query: str                   # composed query (query + queries + context)
    kendra_queries: list[str]    # distinct clean search-only phrasings (no PII), capped at MAX_KENDRA_QUERIES


def default_per_turn_state() -> dict:
    """Return default values for all fields that must be reset between turns.

    SetupNode calls this once per invocation. When you add a new per-turn
    field to AgentState, add its default here — that's the ONLY place you
    need to touch. No more forgetting to add a reset line in setup.py.
    """
    return {
        "iteration_count": 0,
        "consecutive_errors": 0,
        # Use _CLEAR not None: _keep_latest ignores None, so a stale router_result
        # from a prior turn persists — after_intent_check sees it as truthy and
        # routes to reasoner_think, dispatching the wrong skill from the prior turn.
        "router_result": _CLEAR,
        "is_fast_path": False,
        "reasoning_steps": [],
        "reasoner_ask_count": 0,
        "clarified_this_turn": False,
        "execution_plan": None,
        "skill_status": _CLEAR,
        "category_agent_unavailable": _CLEAR,
        "active_skill": None,
        # Use _CLEAR not None: _keep_latest ignores None, so a prior turn's MCP tool
        # configs persist and model_node binds the wrong tools for the new skill.
        "skill_tool_configs": _CLEAR,
        "a2a_config": _CLEAR,
        # Use _CLEAR not None: _keep_latest ignores None, so a stale skill_blocked=True
        # from a prior turn's block/escalation would persist in the thread checkpoint
        # and short-circuit every later action/hybrid skill straight to collect_result.
        "skill_blocked": _CLEAR,
        # Use "" not None: _keep_latest ignores None, so None would NOT reset
        # final_answer between turns — old answer would bleed into the next turn.
        "final_answer": "",
        "pending_hitl": _CLEAR,
        # NOTE: hitl_log is deliberately NOT reset here — it is thread-cumulative
        # so HITL exchanges survive a UI refresh across turns (see AgentState).
        "current_skill_type": None,
        "skill_messages_start_index": None,
        "skill_messages": [],
        # Use _CLEAR not None: _keep_latest ignores None, so stale per-branch
        # queries from a prior turn would bleed into the next turn and cause
        # the agent to repeat its own history on slow/ask_user paths.
        "_reasoner_tool_call": _CLEAR,
        "_reasoner_skill_query": _CLEAR,
        "_reasoner_kendra_queries": _CLEAR,
        # Per-branch step_id for the active skill execution (parallel Send branches).
        # Defaults to None on fresh turns; minted by reasoner_think at fan-out.
        "_reasoner_step_id": None,
        # Use _CLEAR not None: _keep_latest ignores None, so a stale ID from a
        # prior reasoner-path Send persists — fast-path turns append thinking-step
        # events to the previous turn's UI card instead of creating a new one.
        "_thinking_message_id": _CLEAR,
        # Subgraph entry action — set by callers, reset by load_skill.
        "subgraph_entry_action": "fresh",
        # Reasoner dispatch queue.
        # Use [] not None: _keep_latest ignores None, so a stale queue from a
        # prior turn would be drained on this turn (the loop bug class).
        "pending_skill_queue": [],
        "_reasoner_dispatch_head": None,
        # Session-level tracking for completion log
        "_session_start_ms": None,
        # Per-skill tracking for skill_latency log — set by load_skill on
        # every fresh load; left untouched (None here is a no-op via
        # _keep_latest) so a HITL/ask_user resume that skips load_skill keeps
        # the original start time.
        "_skill_start_ms": None,
        # Dissatisfaction recovery (per-turn; dissatisfaction_context is persistent)
        "last_turn_tool_calls": [],
        # A2UI components (per-turn; set by execute_mcp_tool, read by postprocess).
        # _CLEAR, not []: its reducer ignores [] (see _accumulate_or_reset).
        "a2ui_components": _CLEAR,
        # Multi-intent sub-questions (per-turn; set by followup_check)
        "sub_questions": _CLEAR,
        # Follow-up resolver axes (per-turn; set by followup_check).
        # Use _CLEAR not None: _keep_latest ignores None, so a stale relation/
        # handling/resolved_request from a prior turn would persist and misroute
        # the next turn (and for handling=="escalate", repeat the canned
        # escalation message forever).
        "relation": _CLEAR,
        "handling": _CLEAR,
        "resolved_request": _CLEAR,
        # Clarification resume context (per-turn; set by human_input on resume).
        # Use _CLEAR not None: _keep_latest ignores None, so a resolved
        # clarification would persist and keep forcing followup_check's turn-2+
        # branch — and its attempt_count would suppress a legitimate clarify on
        # every later turn in the thread.
        "clarification_context": _CLEAR,
        # Per-skill-turn guardrail/PII/escalation config — loaded by load_skill,
        # cleared by postprocess.  Use _CLEAR (not None) so stale checkpoint
        # values (including any corrupted sentinel objects) are wiped at turn
        # start even if load_skill never runs (e.g. fallback path).
        "skill_guardrail_config": _CLEAR,
        "pii_policy": _CLEAR,
        "escalation_rule": _CLEAR,
        # Per-turn Kendra retrieval payload — populated by retrieval_executor when
        # a hybrid/RAG skill runs. Reset here so a prior turn's context never
        # leaks into a new turn (e.g. an action-only turn that follows).
        "kendra_context": _CLEAR,
    }


class AgentState(TypedDict):
    # ── Accumulate ─────────────────────────────────────────────
    messages: Annotated[list[BaseMessage], add_messages]
    ui: Annotated[list[AnyUIMessage], ui_message_reducer]

    # ── Immutable per turn ──
    # Use _keep_latest reducer for subgraph compatibility (see file docstring).
    # user_id and access_token in Runtime[UserContext], not here.
    question: Annotated[str, _keep_latest]
    session_id: Annotated[str, _keep_latest]
    thread_id: Annotated[Optional[str], _keep_latest]
    # Advisory log tags (client / traffic type) set by SetupNode from the run's
    # configurable; carried in state so ensure_request_context(state) can
    # restore them in parallel Send branches and the skill subgraph.
    client: Annotated[Optional[str], _keep_latest]
    traffic_type: Annotated[Optional[str], _keep_latest]
    agent_name: Annotated[Optional[str], _keep_latest]
    # Optional per-turn routing scope. Explicit skill pins may include drafts;
    # category pins resolve to active skills only.
    _pinned_skill_ids: Annotated[Optional[list[str]], _keep_latest]
    _pinned_category_ids: Annotated[Optional[list[str]], _keep_latest]
    # ── Guardrails ───────────────────────────────────────────
    guardrail_status: Optional[str]     # "passed" | "blocked"
    guardrail_reason: Optional[str]     # raw Bedrock actionReason, if blocked — logging/audit only
    guardrail_block_category: Optional[str]  # coarse block cause ("profanity"|"topic"|"content") — drives user-facing message

    # ── Routing / Intent ─────────────────────────────────────
    router_result: Annotated[Optional[dict], _keep_latest]   # { skill_id, skill_name, admitted_skills } — admits list embedded by intent_check
    is_fast_path: Annotated[bool, _keep_latest]              # True = high-confidence single skill, skip reasoner
    current_skill_type: Annotated[Optional[str], _keep_latest]  # "retrieval" | "action" | "hybrid" | "a2a" — drives executor branching

    # ── Follow-up Resolver (Nova Micro, turn 2+) ─────────────
    # Two orthogonal axes emitted by followup_check + a faithful request.
    relation: Annotated[Optional[str], _keep_latest]     # "continuation" | "new_topic" | "conversation_only" | "negative_feedback" | None (turn 1)
    handling: Annotated[Optional[str], _keep_latest]     # "route" | "direct" | "clarify" | "escalate" | None — drives after_followup_check
    resolved_request: Annotated[Optional[str], _keep_latest]  # per-turn: faithful self-contained request (operation+polarity+referents+constraints); NOT a search query. None when handling=="direct"
    previous_skill: Optional[dict]          # { skill_id, skill_name } from the prior turn, carried forward
    previous_skills: Annotated[Optional[list[dict]], _keep_latest]   # All skills from the prior turn (multi-skill reasoner path); persists across turns

    # ── Dissatisfaction Recovery ────────────────────────────────
    dissatisfaction_context: Annotated[Optional[dict], _keep_latest]  # persistent: {attempt_count, excluded_skill_ids, original_query, accumulated_refinements}

    # ── Clarification resume (set by human_input, read by followup_check) ──
    # The clarifying Q&A the user just answered, handed to followup_check so the
    # resolver classifies the reply IN CONTEXT. Deliberately a typed field rather
    # than a write into `messages`: clarification stays UI-only in `hitl_log` (see
    # that field's note), and writing the pair into `messages` would double-render
    # in the API's history merge, shift the `_human_msgs[-2]` anchoring below, and
    # expose the exchange to the summarizer. Per-turn: cleared by
    # default_per_turn_state, so a fresh turn never sees a stale clarification.
    # {question, reply, origin_question, attempt_count}
    clarification_context: Annotated[Optional[dict], _keep_latest]

    # ── Multi-intent (set by followup_check) ────────
    sub_questions: Annotated[Optional[list[str]], _keep_latest]  # per-turn: split sub-questions for multi-intent routing

    # ── Near-miss skills (for fallback suggestions) ───────────
    near_miss_skills: Optional[list[dict]]  # skills that partially matched (>50% conf) but didn't route

    # ── Reasoner State (outer ReAct loop) ────────────────────
    # Idempotent merge by step_id — safe under parallel Send fan-in AND HITL
    # resume re-entry. The single source of truth for "what skill ran".
    reasoning_steps: Annotated[list[dict], merge_reasoning_steps]   # [{step_id, step, skill, input, result, sources, status}]
    execution_plan: Optional[str]       # Reasoner's current plan (shown in UI "thinking")
    # Per-turn count of ask_user pauses the Reasoner raised to choose a skill.
    # Caps the loop: a cancelled or unhelpful answer leaves nothing in ``messages``
    # to show the question was already asked.
    reasoner_ask_count: Annotated[int, _keep_latest]
    # Per-turn marker that the pre-routing clarify pause was answered. Separate from
    # ``clarification_context``: the resolver clears that field on every outcome except
    # another clarify, so it is gone before the Reasoner runs.
    clarified_this_turn: Annotated[bool, _keep_latest]
    # Reasoner dispatch queue — drained FIFO before the LLM is invoked. Replaces
    # the legacy reasoner_pending_skills + deferred_skills pair.
    # REPLACE semantics, not accumulate: ReasonerThinkNode is the sole writer
    # and always returns the *new* (post-drain) queue. An accumulating reducer
    # would re-append the new tail on top of the old queue every round —
    # blowing the queue up geometrically and looping the dispatch on the same
    # head element (caught by trace 019ecfd7).
    pending_skill_queue: Annotated[Optional[list[dict]], _keep_latest]  # list[SkillCall]; [] resets

    # ── Active Skill (loaded lazily after routing) ────────────
    active_skill: Annotated[Optional[dict], _keep_latest]       # slim metadata: skill_id, skill_name, skill_description, category_name, system_prompt_name
    # Serializable config refs — model_node recreates live LLM/tool objects from these.
    # NEVER store live LLM (ChatBedrock) or MCP tool objects in state — they hold
    # botocore clients that can't be pickled by LangGraph's checkpointer.
    skill_tool_configs: Annotated[Optional[list[dict]], _keep_latest]  # MCP tool configs → model_node reconnects
    a2a_config: Annotated[Optional[dict], _keep_latest]
    # Remote contextId per A2A skill, so later turns of the thread stay in the same
    # remote conversation. Thread-scoped: deliberately NOT in default_per_turn_state.
    a2a_contexts: Annotated[dict[str, str], operator.or_]
    skill_messages_start_index: Annotated[Optional[int], _keep_latest]  # index of this skill's SystemMessage in the accumulated messages list
    skill_messages: Annotated[list[BaseMessage], _skill_messages_reducer]  # private ReAct loop messages for the active skill (system + tool turns)
    skill_blocked: Annotated[Optional[bool], _keep_latest]             # True if this skill's topic was blocked before execution

    # ── Loop Safety ──────────────────────────────────────────
    iteration_count: Annotated[int, _keep_latest]     # increments each time model_node runs (inner loop)
    consecutive_errors: Annotated[int, _keep_latest]  # resets on success, increments on tool failure — force exit at MAX

    # ── HITL ─────────────────────────────────────────────────
    # Single canonical record (HitlRecord). status drives the subgraph + outer
    # graph routing; cleared per-turn via _CLEAR. Resume text rides on the
    # record itself (resume_text), not a separate channel.
    pending_hitl: Annotated[Optional[HitlRecord], _keep_latest]
    # Subgraph entry action — set by graph_builder for the resume path,
    # reset by LoadSkillNode at the end of every fresh skill load.
    subgraph_entry_action: Annotated[Optional[str], _keep_latest]  # "fresh" | "resume"
    # UI-only transcript of this thread's HITL exchanges (prompt + decision pairs),
    # appended by HumanInputNode on each resume. Deliberately a SEPARATE channel
    # from `messages`: tool_approval / clarification are control turns, NOT
    # model-facing conversation. ask_user is the lone exception — it writes the
    # Q&A into `messages` directly because the model needs to remember the answer.
    # The API merges hitl_log into history for display only. List of {role, content,
    # anchor} dicts where `anchor` is the id of the human message the exchange
    # belongs to. THREAD-CUMULATIVE: NOT reset by default_per_turn_state.
    hitl_log: Annotated[list[dict], _accumulate_or_clear]

    # ── Per-skill guardrail overrides (from load_skill) ──────
    pii_policy: Annotated[Optional[str], _keep_latest]               # "allow" | "mask-and-log" | "block"
    escalation_rule: Annotated[Optional[str], _keep_latest]          # human-readable escalation trigger
    skill_guardrail_config: Annotated[Optional[dict], _keep_latest]  # { pii_policy, pii_entities }

    # ── Skill Execution Output (set by collect_result in subgraph) ──
    skill_status: Annotated[Optional[str], _keep_latest]              # "success" | "error" | "timeout" | "unauthorized" — set by collect_result
    category_agent_unavailable: Annotated[Optional[bool], _keep_latest]  # category authorization failed before subgraph entry
    final_answer: Annotated[Optional[str], _keep_latest]              # set by collect_result (fast path) or reasoner (text response)
    last_turn_tool_calls: Annotated[list[dict], _accumulate_or_clear]  # [{name, status}] accumulated by execute_mcp_tool each ReAct iteration; reset by default_per_turn_state
    # A2UI components ({scope, component, parameters, skill_id}) returned by MCP
    # tools this turn — postprocess attaches them to the turn's AIMessage
    # (response_metadata.a2ui). Accumulates across parallel skill branches and
    # reasoner steps; a branch with no component never erases another's.
    a2ui_components: Annotated[list[dict], _accumulate_or_reset]
    # Per-turn Kendra retrieval payload populated by retrieval_executor. Kept as
    # a dedicated state field so it survives in the terminal checkpoint (skill_messages
    # gets cleared by postprocess) and so the API/eval flow can read raw context_text
    # + source_docs (with excerpt+confidence) without parsing skill_messages.
    # Shape: {"context_text": str, "source_docs": list[{"title","uri","confidence","excerpt"}]}
    # Reset per turn via default_per_turn_state.
    kendra_context: Annotated[Optional[dict], _keep_latest]

    # ── Summarization (langmem short-term memory) ────────────
    summary: Annotated[Optional[dict], _keep_latest]            # RunningSummary serialized as dict; persists across turns

    # ── Session Tracking ─────────────────────────────────────
    _session_start_ms: Annotated[Optional[float], _keep_latest]  # epoch ms set by setup node
    # epoch ms set by load_skill; must round-trip through AgentState (not just
    # SkillExecutionState) because a HITL/ask_user pause exits the subgraph and
    # re-enters on resume — without a channel here the value is dropped across
    # that boundary and collect_result's latency_ms comes back None.
    _skill_start_ms: Annotated[Optional[float], _keep_latest]
    # ── Parallel branch thinking-step ID (injected per Send, reset after fan-in) ──
    _thinking_message_id: Annotated[Optional[str], _keep_latest]  # set by after_reasoner_think, cleared by setup

    # ── Per-branch reasoner fields (injected per Send, used by subgraph nodes) ──
    _reasoner_tool_call: Annotated[Optional[dict], _keep_latest]   # per-branch tool call metadata from reasoner
    _reasoner_skill_query: Annotated[Optional[str], _keep_latest]  # per-branch composed query (query + queries + context; used by model_node)
    _reasoner_kendra_queries: Annotated[Optional[list[str]], _keep_latest]  # per-branch distinct search phrasings (no PII; fanned out by retrieval_executor — see skill_query_tool module docstring)
    _reasoner_step_id: Annotated[Optional[str], _keep_latest]      # per-branch step_id (minted by reasoner_think; persists through HITL)
    # Transient dispatch head for after_reasoner_think — a list of SkillCall
    # records to fan out via Send right after this reasoner_think run. Reset
    # at the start of every reasoner_think entry; never read by anything else.
    _reasoner_dispatch_head: Annotated[Optional[list[dict]], _keep_latest]

# ══════════════════════════════════════════════════════════════════════
# Output Schema — public contract returned to callers by the graph.
# Only these fields appear in invoke() / stream() output events.
# All other AgentState fields remain internal (checkpointed but not exposed).
# ══════════════════════════════════════════════════════════════════════

class OutputState(TypedDict):
    """Subset of AgentState exposed to callers and the LangGraph Platform API.

    sources is intentionally excluded — the frontend reads sources from
    response_metadata on individual AIMessages.
    """
    messages: list[BaseMessage]
    ui: list[AnyUIMessage]
    final_answer: Optional[str]
    # Per-turn Kendra retrieval payload — exposed so /eval and other callers
    # can surface raw context_text + source_docs (with excerpt + confidence)
    # without parsing skill_messages. Written by retrieval_executor, reset
    # per turn via default_per_turn_state. None when retrieval didn't run.
    kendra_context: Optional[dict]
