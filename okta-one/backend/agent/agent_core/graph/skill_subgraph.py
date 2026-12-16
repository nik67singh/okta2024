"""
Skill Execution Subgraph - Self-contained pipeline that executes ONE skill.

Reused by both the fast path (called once) and the reasoner path (called in a loop).

Topology:
  START → load_skill → [after_load_skill_inner]:
    rag     → retrieval_executor → collect_result → END
    hybrid  → retrieval_executor → model_node ⟲ → collect_result → END
    action  → model_node ⟲ → collect_result → END
    blocked → collect_result → END

  model_node ⟲ → [after_model_node]:
    tool_calls   → hitl_gate → execute_tool → model_node (loop)
    max_iters    → collect_result → END
    done         → collect_result → END

HITL: hitl_gate is decision-only — it sets pending_hitl and exits the subgraph
      when approval is required. The outer graph's HumanInputNode owns
      interrupt(). On resume, the outer graph sets
      ``subgraph_entry_action="resume"`` and the subgraph re-enters at
      execute_tool so the gated AIMessage is preserved.

SkillExecutionState: Subset of AgentState — only fields the inner nodes read/write.
LangGraph's subgraph-as-node auto-maps matching field names between parent and child state.
"""
import operator
import time
import uuid
from datetime import datetime, timezone
from observability import get_logger, ensure_request_context
from typing import TypedDict, Annotated, Optional

from langchain_core.messages import BaseMessage, AIMessage, SystemMessage, ToolMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.graph.ui import AnyUIMessage, ui_message_reducer

from agent_core.graph.nodes.load_skill import LoadSkillNode
from agent_core.graph.nodes.a2a_node import A2ANode
from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
from agent_core.graph.nodes.model_node import ModelNode, MAX_ITERATIONS
from agent_core.core.prompt_config import PromptConfig
from agent_core.utils.text import normalize_content, strip_internal_tool_markup

MAX_CONSECUTIVE_ERRORS = PromptConfig.MAX_CONSECUTIVE_ERRORS
from agent_core.graph.nodes.hitl_gate import HitlGateNode
from agent_core.graph.nodes.execute_mcp_tool import ExecuteMCPToolNode
from agent_core.services.tools.a2ui import a2ui_prompt
from agent_core.graph.state import (
    _keep_latest,
    _skill_messages_reducer,
    _accumulate_or_clear,
    _accumulate_or_reset,
    merge_reasoning_steps,
)  # must match AgentState channel types for shared keys

logger = get_logger(__name__)


# ── SkillExecutionState ────────────────────────────────────────────────────
# Subset of AgentState for the inner subgraph. LangGraph auto-maps matching
# field names between outer and inner state.

class SkillExecutionState(TypedDict):
    # ── Private execution channel — NOT shared with outer AgentState ─────────
    # Skill-internal messages (SystemMessage, AIMessage, ToolMessages) live
    # here and never reach the outer graph's history.
    skill_messages: Annotated[list[BaseMessage], _skill_messages_reducer]

    # ── Outer conversation history (READ-ONLY inside subgraph) ──────────────
    # Auto-mapped from AgentState.messages on entry. No subgraph node writes
    # to this field — it exists solely so retrieval_executor can read prior
    # Human/AI messages for followup context (e.g. "What about India?" after
    # expense policy discussion). Without it, state.get("messages") returns []
    # inside the subgraph and followup RAG answers lose conversation context.
    messages: Annotated[list[BaseMessage], add_messages]

    # ── Immutable-by-convention (must match AgentState channel types exactly) ──
    # _keep_latest required here because LangGraph's subgraph-as-node writes back
    # ALL shared fields on exit. Parallel Send branches would collide without it.
    ui: Annotated[list[AnyUIMessage], ui_message_reducer]
    question: Annotated[str, _keep_latest]
    session_id: Annotated[str, _keep_latest]
    agent_name: Annotated[Optional[str], _keep_latest]
    # Not written by any inner node — declared so ensure_request_context(state)
    # can restore it for logging/metrics inside the subgraph (execute_tool,
    # model_node, hitl_gate, retrieval_executor). Without this, LangGraph's
    # name-based auto-mapping never carries thread_id from AgentState in, and
    # every log/metric emitted from inside the subgraph is missing it.
    thread_id: Annotated[Optional[str], _keep_latest]
    # Advisory log tags, same rationale as thread_id above: declared so
    # ensure_request_context(state) can restore client/traffic_type inside the
    # subgraph. Must also be in SkillSubgraphInput or the input schema drops them.
    client: Annotated[Optional[str], _keep_latest]
    traffic_type: Annotated[Optional[str], _keep_latest]
    relation: Annotated[Optional[str], _keep_latest]
    # user_id and access_token in Runtime[UserContext]

    # ── Last-write-wins fields (branch-local working state) ────────────────
    router_result: Annotated[Optional[dict], _keep_latest]          # {skill_id, skill_name}
    is_fast_path: Annotated[bool, _keep_latest]                     # routes output channel
    current_skill_type: Annotated[Optional[str], _keep_latest]      # "retrieval"|"action"|"hybrid"|"a2a"

    # ── Working state (internal to subgraph, also in AgentState) ─────────────
    active_skill: Annotated[Optional[dict], _keep_latest]
    a2a_config: Annotated[Optional[dict], _keep_latest]
    a2a_contexts: Annotated[dict[str, str], operator.or_]
    # Skills admitted to this turn by the intent node. Used by execute_mcp_tool
    # as the allowlist for Kendra `source_name` so the model can query sibling
    # sources curated for this intent.
    # Serializable config refs — model_node recreates live objects from these.
    # NEVER store live LLM/MCP objects in state (breaks checkpointing).
    skill_tool_configs: Annotated[Optional[list[dict]], _keep_latest]
    skill_messages_start_index: Annotated[Optional[int], _keep_latest]
    iteration_count: Annotated[int, _keep_latest]
    consecutive_errors: Annotated[int, _keep_latest]  # resets on success, increments on tool failure
    skill_blocked: Annotated[Optional[bool], _keep_latest]

    # ── HITL ─────────────────────────────────────────────────────────────────
    # Single canonical record. ``resume_text`` rides on the record itself.
    pending_hitl: Annotated[Optional[dict], _keep_latest]
    # Resume routing: callers set "resume" to skip load_skill; load_skill
    # resets to "fresh" on the way out.
    subgraph_entry_action: Annotated[Optional[str], _keep_latest]

    # ── Per-skill guardrail overrides ─────────────────────────────────────────
    pii_policy: Annotated[Optional[str], _keep_latest]
    escalation_rule: Annotated[Optional[str], _keep_latest]
    skill_guardrail_config: Annotated[Optional[dict], _keep_latest]

    # ── Output (read by outer graph after subgraph ends) ─────────────────────
    # Fast path:    writes final_answer/status to outer AgentState.
    # Reasoner path: appends a single reasoning_steps entry (idempotent merge by
    #   step_id — safe across parallel Send branches AND HITL-resume re-entry).
    skill_status: Annotated[Optional[str], _keep_latest]            # "success"|"error"|"timeout"|"unauthorized"
    final_answer: Annotated[Optional[str], _keep_latest]
    # Per-turn Kendra retrieval payload — written by retrieval_executor inside
    # the subgraph and propagated back to outer AgentState via SkillSubgraphOutput.
    kendra_context: Annotated[Optional[dict], _keep_latest]

    # ── Reasoner skill-completion log (idempotent append by step_id) ─────────
    reasoning_steps: Annotated[list[dict], merge_reasoning_steps]

    # ── Per-turn MCP tool-call log ────────────────────────────────────────────
    # execute_mcp_tool runs INSIDE the subgraph and writes [{name, status}]
    # entries here. Must be declared on the subgraph schema (matching
    # AgentState's reducer) — otherwise LangGraph drops the inner write on
    # exit and postprocess + evals see an empty list. Hidden bug: HITL-approve
    # → ticket created → assertion "tool_call_succeeded" fails because the
    # success entry never propagated up.
    last_turn_tool_calls: Annotated[list[dict], _accumulate_or_clear]
    # A2UI components returned by tools this skill run (see services/tools/a2ui.py).
    a2ui_components: Annotated[list[dict], _accumulate_or_reset]

    # ── Follow-up resolver field (read by model_node / retrieval_executor / load_skill) ──
    resolved_request: Annotated[Optional[str], _keep_latest]

    # ── Session tracking passthrough ─────────────────────────────────────────
    _session_start_ms: Annotated[Optional[float], _keep_latest]
    # Per-skill start time — set by load_skill, read by collect_result to
    # compute this skill instance's own latency (distinct from the outer
    # session's total duration).
    _skill_start_ms: Annotated[Optional[float], _keep_latest]

    # ── Branch-specific (injected per Send, also in AgentState) ───────────────
    # _keep_latest reducer required: parallel reasoner Send branches each inject
    # distinct values, and LangGraph's subgraph-as-node writes back ALL shared
    # fields on exit. Without a reducer, the parent would see InvalidUpdateError
    # when >1 branch returns different values.
    _reasoner_tool_call: Annotated[Optional[dict], _keep_latest]   # per-branch tool call metadata
    _reasoner_skill_query: Annotated[Optional[str], _keep_latest]  # per-branch composed query (query + queries + context; used by model_node)
    _reasoner_kendra_queries: Annotated[Optional[list[str]], _keep_latest]  # per-branch distinct search phrasings (no PII; fanned out by retrieval_executor)
    _reasoner_step_id: Annotated[Optional[str], _keep_latest]      # per-branch step_id (anchors reasoning_steps + HITL records)
    # UI message ID for this branch's thinking steps — injected by Send payload
    # so each parallel skill execution emits to its own UI card.
    _thinking_message_id: Annotated[Optional[str], _keep_latest]
    # Per-turn routing scope. Must be declared here so LangGraph maps it from
    # AgentState into the subgraph.
    _pinned_skill_ids: Annotated[Optional[list[str]], _keep_latest]
    _pinned_category_ids: Annotated[Optional[list[str]], _keep_latest]


# ── Subgraph I/O contract ──────────────────────────────────────────────────
# Explicit input/output schemas make the subgraph boundary a real contract
# (instead of "every shared key is written back on exit", which is why the
# immutable fields above carry _keep_latest as a workaround).
#
#   input_schema  = every field an inner node may READ on entry (incl. the HITL
#                   resume path, where the entry router skips load_skill and the
#                   working fields must already be present).
#   output_schema = ONLY the fields inner nodes actually WRITE. Anything a node
#                   writes that is omitted here is silently dropped. Channel
#                   types/reducers MUST match SkillExecutionState exactly.

class SkillSubgraphInput(TypedDict, total=False):
    """Fields the subgraph reads on entry (incl. HITL resume re-entry)."""
    skill_messages: Annotated[list[BaseMessage], _skill_messages_reducer]
    skill_messages_start_index: Annotated[Optional[int], _keep_latest]
    messages: Annotated[list[BaseMessage], add_messages]
    ui: Annotated[list[AnyUIMessage], ui_message_reducer]
    question: Annotated[str, _keep_latest]
    session_id: Annotated[str, _keep_latest]
    agent_name: Annotated[Optional[str], _keep_latest]
    thread_id: Annotated[Optional[str], _keep_latest]
    client: Annotated[Optional[str], _keep_latest]
    traffic_type: Annotated[Optional[str], _keep_latest]
    relation: Annotated[Optional[str], _keep_latest]
    resolved_request: Annotated[Optional[str], _keep_latest]
    router_result: Annotated[Optional[dict], _keep_latest]
    is_fast_path: Annotated[bool, _keep_latest]
    current_skill_type: Annotated[Optional[str], _keep_latest]
    active_skill: Annotated[Optional[dict], _keep_latest]
    a2a_config: Annotated[Optional[dict], _keep_latest]
    a2a_contexts: Annotated[dict[str, str], operator.or_]
    skill_tool_configs: Annotated[Optional[list[dict]], _keep_latest]
    iteration_count: Annotated[int, _keep_latest]
    consecutive_errors: Annotated[int, _keep_latest]
    skill_blocked: Annotated[Optional[bool], _keep_latest]
    pii_policy: Annotated[Optional[str], _keep_latest]
    escalation_rule: Annotated[Optional[str], _keep_latest]
    skill_guardrail_config: Annotated[Optional[dict], _keep_latest]
    pending_hitl: Annotated[Optional[dict], _keep_latest]
    subgraph_entry_action: Annotated[Optional[str], _keep_latest]
    reasoning_steps: Annotated[list[dict], merge_reasoning_steps]
    last_turn_tool_calls: Annotated[list[dict], _accumulate_or_clear]
    _reasoner_tool_call: Annotated[Optional[dict], _keep_latest]
    _reasoner_skill_query: Annotated[Optional[str], _keep_latest]
    _reasoner_kendra_queries: Annotated[Optional[list[str]], _keep_latest]
    _reasoner_step_id: Annotated[Optional[str], _keep_latest]
    _thinking_message_id: Annotated[Optional[str], _keep_latest]
    _pinned_skill_ids: Annotated[Optional[list[str]], _keep_latest]
    _pinned_category_ids: Annotated[Optional[list[str]], _keep_latest]
    _session_start_ms: Annotated[Optional[float], _keep_latest]
    _skill_start_ms: Annotated[Optional[float], _keep_latest]


class SkillSubgraphOutput(TypedDict, total=False):
    """Fields the subgraph writes back to the outer AgentState on exit.

    Branch-injected fields (``_reasoner_*``, ``_thinking_message_id``) are
    declared here even though no inner node WRITES them — they are *read* by
    inner nodes and arrive via the Send payload. Declaring them on Output is
    what makes them round-trip through a HITL pause: subgraph exit writes the
    branch's value back to the outer parent, the ``human_input`` interrupt
    checkpoints the parent state, and the resume re-enters the subgraph with
    the branch fields still populated. Without these declarations, the
    parent's pre-subgraph value (``None``, set by ``reasoner_think``'s
    per_skill_resets) is what comes back on resume — causing the model_node
    to fall through to the unscoped full user question and the branch to
    re-pick already-completed user requests.
    """
    skill_messages: Annotated[list[BaseMessage], _skill_messages_reducer]
    skill_messages_start_index: Annotated[Optional[int], _keep_latest]
    ui: Annotated[list[AnyUIMessage], ui_message_reducer]
    active_skill: Annotated[Optional[dict], _keep_latest]
    a2a_config: Annotated[Optional[dict], _keep_latest]
    a2a_contexts: Annotated[dict[str, str], operator.or_]
    skill_tool_configs: Annotated[Optional[list[dict]], _keep_latest]
    current_skill_type: Annotated[Optional[str], _keep_latest]
    iteration_count: Annotated[int, _keep_latest]
    consecutive_errors: Annotated[int, _keep_latest]
    skill_blocked: Annotated[Optional[bool], _keep_latest]
    pii_policy: Annotated[Optional[str], _keep_latest]
    escalation_rule: Annotated[Optional[str], _keep_latest]
    skill_guardrail_config: Annotated[Optional[dict], _keep_latest]
    pending_hitl: Annotated[Optional[dict], _keep_latest]
    subgraph_entry_action: Annotated[Optional[str], _keep_latest]
    skill_status: Annotated[Optional[str], _keep_latest]
    final_answer: Annotated[Optional[str], _keep_latest]
    reasoning_steps: Annotated[list[dict], merge_reasoning_steps]
    last_turn_tool_calls: Annotated[list[dict], _accumulate_or_clear]
    # Output-only (not on SkillSubgraphInput): the subgraph starts empty, so it
    # writes back just this run's components ([] when none — which the reducer
    # treats as "no update", so a plain sibling never erases an A2UI branch).
    a2ui_components: Annotated[list[dict], _accumulate_or_reset]
    # Surface Kendra retrieval payload to outer AgentState so /eval can read it.
    kendra_context: Annotated[Optional[dict], _keep_latest]
    _skill_start_ms: Annotated[Optional[float], _keep_latest]
    # Branch-injected (round-trip through HITL pause/resume) — see class docstring.
    _reasoner_tool_call: Annotated[Optional[dict], _keep_latest]
    _reasoner_skill_query: Annotated[Optional[str], _keep_latest]
    _reasoner_kendra_queries: Annotated[Optional[list[str]], _keep_latest]
    _reasoner_step_id: Annotated[Optional[str], _keep_latest]
    _thinking_message_id: Annotated[Optional[str], _keep_latest]


# ── CollectResultNode ──────────────────────────────────────────────────────
# Tiny exit node: extracts the skill's final answer and either:
#   - fast path: writes final_answer/skill_status to outer AgentState; or
#   - reasoner path: appends a single entry to reasoning_steps (idempotent
#     merge by step_id — safe under parallel Send fan-in AND HITL resume
#     re-entry).
# There is exactly ONE skill-completion channel — reasoning_steps. No shadow
# parallel_skill_results channel.

class CollectResultNode:
    """Extract the skill's final answer into final_answer / reasoning_steps."""

    async def __call__(self, state: SkillExecutionState) -> dict:
        logger.debug("CollectResultNode started")
        ensure_request_context(state)

        # ── 1. Determine the answer ──────────────────────────────────────
        final_answer = state.get("final_answer")
        a2ui_components = state.get("a2ui_components") or []
        if final_answer:
            answer = final_answer
            is_error = False
        elif a2ui_components:
            # The skill ended on an A2UI component (after_execute_tool skipped
            # the model): the component is the answer, the text just leads in.
            answer = a2ui_prompt(a2ui_components)
            is_error = False
        else:
            # Check max iterations
            iteration_count = state.get("iteration_count", 0)
            from agent_core.graph.nodes.model_node import MAX_ITERATIONS
            if iteration_count >= MAX_ITERATIONS:
                logger.warning(f"CollectResultNode: hit max iterations ({iteration_count})")
                answer = "I was unable to complete this task within the allowed steps."
                is_error = True
            else:
                # Action/hybrid: answer is in the last AIMessage in skill_messages
                answer = None
                is_error = False
                for msg in reversed(state.get("skill_messages") or []):
                    if isinstance(msg, AIMessage):
                        answer = normalize_content(msg.content)
                        is_error = answer.startswith("Error") or "unable to complete" in answer.lower()
                        break
                if answer is None:
                    logger.warning("CollectResultNode: no answer found in state")
                    answer = "No answer generated."
                    is_error = True

        sanitized_answer = strip_internal_tool_markup(answer)
        if sanitized_answer != answer:
            logger.warning(
                "Removed internal tool protocol from final answer",
                event_type="output_sanitized",
                removed_chars=len(answer) - len(sanitized_answer),
            )
            answer = sanitized_answer
            if not answer:
                answer = "I was unable to produce a valid answer from the available tool results."
                is_error = True

        # source_docs are stashed in skill_messages[0].response_metadata by
        # retrieval_executor to avoid a separate checkpoint field.
        sources: list[dict] = []
        for msg in (state.get("skill_messages") or []):
            if isinstance(msg, SystemMessage):
                sources = (msg.response_metadata or {}).get("source_docs") or []
                break

        # Detect explicit user rejection by checking the LAST ToolMessage in
        # skill_messages for the canonical rejection prefix injected by
        # execute_mcp_tool. Using skill_messages (scoped to this skill's
        # subgraph run) instead of last_turn_tool_calls (a turn-level
        # accumulator) avoids false positives in multi-skill turns: a prior
        # skill's HITL rejection would otherwise persist in the accumulator
        # and contaminate subsequent knowledge-search skills that have no HITL
        # of their own. Checking the LAST ToolMessage (not any) preserves
        # correct behaviour when a skill executes multiple tools — only a
        # rejection on the final tool call overrides the answer.
        _last_tool_msg = next(
            (m for m in reversed(state.get("skill_messages") or []) if isinstance(m, ToolMessage)),
            None,
        )
        was_rejected = bool(
            _last_tool_msg
            and isinstance(_last_tool_msg.content, str)
            and _last_tool_msg.content.startswith("You rejected this action")
        )
        if state.get("skill_blocked") and final_answer:
            status = "blocked"
            is_error = False
        elif was_rejected:
            status = "rejected"
            is_error = False
            # Keep model's answer (extracted from last AIMessage above) — the
            # model was instructed to confirm the cancellation naturally.
            # Overriding with a hardcoded string stored a terse failure-looking
            # message in outer messages, which caused followup_check to treat
            # the next question as dissatisfied + retry_same of the same skill.
        else:
            status = "error" if is_error else "success"

        if state.get("current_skill_type") == "a2a" and not state.get("skill_blocked"):
            status = state.get("skill_status") or status

        # ── 2. Route output to the right channel ─────────────────────────
        # Resolve skill_name early so the completion message can name the skill.
        active_skill = state.get("active_skill") or {}
        # _reasoner_tool_call resets to _CLEAR each turn; on the fast path it is
        # never overwritten with a real dict, and _CLEAR is a truthy object() so
        # `or {}` does NOT replace it — guard with isinstance so the .get() calls
        # here and on the reasoner path can't hit "'object' has no attribute 'get'".
        _tci = state.get("_reasoner_tool_call")
        tool_call_info = _tci if isinstance(_tci, dict) else {}
        skill_name = active_skill.get("skill_name", tool_call_info.get("tool_name", "unknown"))

        is_fast_path = state.get("is_fast_path", True)

        skill_start_ms = state.get("_skill_start_ms")
        latency_ms = round(time.time() * 1000 - skill_start_ms) if skill_start_ms else None

        logger.info(
            "Skill complete",
            event_type="node_output",
            node="collect_result",
            skill_name=skill_name,
            skill_status=status,
            answer_chars=len(answer or ""),
            is_fast_path=is_fast_path,
        )
        # latency_ms spans load_skill start → collect_result — includes any
        # HITL/ask_user pause the skill hit along the way, since the human's
        # response time is wall-clock time this skill instance was "open."
        # If you need pure processing time excluding human wait, this isn't it.
        logger.info(
            "skill_latency",
            event_id=str(uuid.uuid4()),
            event_type="skill_latency",
            event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            tags="business",
            payload={
                "skill_name": skill_name,
                "skill_status": status,
                "latency_ms": latency_ms,
                "is_fast_path": is_fast_path,
            },
        )

        if is_fast_path:
            return {
                "final_answer": answer,
                "skill_status": status,
            }

        # Reasoner path — append exactly one reasoning_steps entry. The
        # idempotent merge_reasoning_steps reducer makes a re-write of the same
        # step_id (HITL resume re-entry) a no-op.
        step_id = state.get("_reasoner_step_id") or ""
        new_step = {
            "step_id": step_id,
            "skill": skill_name,
            "input": tool_call_info.get("args", {}),
            "result": answer,
            "sources": sources,
            "status": status,
            "reasoning": tool_call_info.get("reasoning", ""),
            # Carried per step so postprocess can append the disclaimer of
            # every skill that ran (BTGAI-4126).
            "response_disclaimer": active_skill.get("response_disclaimer"),
        }
        logger.debug(
            f"CollectResultNode (reasoner path): skill={skill_name} step_id={step_id} appended to reasoning_steps"
        )
        return {
            "reasoning_steps": [new_step],
        }


# ── Inner Routing Functions ────────────────────────────────────────────────

def after_load_skill_inner(state: SkillExecutionState) -> str:
    """Route based on skill_type after loading skill config."""
    if state.get("skill_blocked"):
        return "collect_result"

    if state.get("current_skill_type") == "a2a":
        return "a2a_node"

    # Escalation tool-firing: load_skill may inject a synthetic AIMessage tool
    # call (deterministic, not model-decided). Route it straight to hitl_gate so
    # the tool's own hitl_rules govern auto-fire vs. pause — the same route a
    # model-issued tool call takes.
    last = (state.get("skill_messages") or [])[-1:] or [None]
    if isinstance(last[0], AIMessage) and getattr(last[0], "tool_calls", None):
        return "hitl_gate"

    skill_type = state.get("current_skill_type", "hybrid")
    if skill_type in ("rag", "hybrid"):
        return "retrieval_executor"
    return "model_node"


def after_retrieval_inner(state: SkillExecutionState) -> str:
    """Route after retrieval_executor finishes."""
    if state.get("skill_blocked"):
        return "collect_result"
    skill_type = state.get("current_skill_type", "hybrid")
    if skill_type != "rag":
        return "model_node"
    # RAG: answer was generated inside retrieval_executor
    return "collect_result"


def after_model_node(state: SkillExecutionState) -> str:
    """
    Exit-criteria for the inner ReAct loop (single-skill).
    Replaces the old after_skill_executor_inner + force_exit node.
    """
    # Max iterations check (replaces ForceExitNode)
    if state.get("iteration_count", 0) >= MAX_ITERATIONS:
        logger.warning(
            f"Max iterations ({MAX_ITERATIONS}) reached — forcing exit. "
            f"skill={state.get('active_skill', {}).get('skill_name', 'unknown')}"
        )
        return "collect_result"

    # Consecutive tool failures — stop early instead of burning 10 iterations
    if state.get("consecutive_errors", 0) >= MAX_CONSECUTIVE_ERRORS:
        logger.warning(
            f"Consecutive errors ({MAX_CONSECUTIVE_ERRORS}) reached — forcing exit. "
            f"skill={state.get('active_skill', {}).get('skill_name', 'unknown')}"
        )
        return "collect_result"

    # Check if the LLM wants to call tools
    messages = state.get("skill_messages") or []
    if messages:
        last = messages[-1]
        if hasattr(last, "tool_calls") and last.tool_calls:
            return "hitl_gate"

    # No tool calls → skill is done
    return "collect_result"


def entry_action_router(state: SkillExecutionState) -> str:
    """Subgraph entry — single source of truth for fresh vs. resume.

    The outer graph sets ``subgraph_entry_action="resume"`` when re-invoking
    the subgraph after a HITL pause is resolved (so we skip load_skill, which
    would rebuild skill_messages from a single SystemMessage and the
    _skill_messages_reducer's full-replacement semantics would destroy the
    gated AIMessage carrying pending_hitl.tool_call_id).

    Every other entry path (fast path, reasoner Send fan-out, dissatisfaction
    retry) defaults to ``"fresh"`` — load_skill resets the field on the way
    out so the action is never sticky beyond a single resume.
    """
    if state.get("subgraph_entry_action") == "resume":
        pending = state.get("pending_hitl")
        if isinstance(pending, dict) and pending.get("kind") == "a2a_input":
            return "a2a_node"
        return "execute_tool"
    return "load_skill"


def after_a2a_node(state: SkillExecutionState) -> str:
    pending = state.get("pending_hitl")
    if isinstance(pending, dict) and pending.get("status") == "awaiting":
        return END
    return "collect_result"


def after_hitl_gate(state: SkillExecutionState) -> str:
    """
    Route after HITL evaluation by ``pending_hitl["status"]``:
      - awaiting                                 → END (subgraph exits;
                                                    outer graph pauses in
                                                    HumanInputNode)
      - approved / auto_approved / rejected /
        responded / answered                     → execute_tool
                                                    (execute_mcp_tool runs
                                                    the tool for approved/
                                                    auto_approved, or emits
                                                    a synthetic ToolMessage
                                                    for the others)
      - missing / unknown                        → END (defensive)
    """
    pending = state.get("pending_hitl") or {}
    status = pending.get("status") if isinstance(pending, dict) else None
    if status == "awaiting":
        return END
    if status in {"approved", "auto_approved", "rejected", "responded", "answered"}:
        return "execute_tool"
    logger.warning(f"after_hitl_gate: unexpected pending_hitl status={status!r} — exiting subgraph")
    return END


def after_execute_tool(state: SkillExecutionState) -> str:
    """
    Route after ExecuteMCPToolNode runs:
      - pending_hitl status="awaiting" (ask_user interception) → END
      - an A2UI component was returned                         → collect_result
                                                                 (the component IS
                                                                 the answer — no
                                                                 extra model turn
                                                                 to narrate it)
      - everything else                                          → model_node
    """
    pending = state.get("pending_hitl") or {}
    status = pending.get("status") if isinstance(pending, dict) else None
    if status == "awaiting":
        return END
    if state.get("a2ui_components"):
        return "collect_result"
    return "model_node"

# ── Build Function ─────────────────────────────────────────────────────────

def build_skill_execution_subgraph(container):
    """
    Build the skill execution pipeline as a reusable compiled subgraph.

    Topology (simplified from original 7-node to 6-node):
      load_skill → retrieval_executor → model_node ⟲ hitl_gate → execute_tool → model_node
                                                                               → collect_result

    Args:
        container: ServiceContainer with all wired services.

    Returns:
        CompiledStateGraph that executes a single skill end-to-end.
    """
    # Instantiate nodes
    load_skill         = LoadSkillNode(registry=container.registry, loader=container.loader, guardrails=container.guardrails)
    retrieval_executor = RetrievalExecutorNode(
        token_manager=container.auth0_token_manager,
        loader=container.loader,
        session_pool=container.mcp_session_pool,
    )
    model_node         = ModelNode(loader=container.loader)
    hitl_gate          = HitlGateNode()
    execute_tool       = ExecuteMCPToolNode(loader=container.loader)
    collect_result     = CollectResultNode()
    a2a_node           = A2ANode(client=container.a2a_client, guardrails=container.guardrails)

    # Explicit I/O contract: the subgraph only writes back SkillSubgraphOutput
    # fields (immutables/inputs are no longer clobbered on exit). Channel types
    # in the schemas match SkillExecutionState exactly.
    sg = StateGraph(
        SkillExecutionState,
        input_schema=SkillSubgraphInput,
        output_schema=SkillSubgraphOutput,
    )

    # ── Nodes ─────────────────────────────────────────────
    sg.add_node("load_skill",          load_skill)
    sg.add_node("retrieval_executor",  retrieval_executor)
    sg.add_node("model_node",          model_node)
    sg.add_node("hitl_gate",           hitl_gate)
    sg.add_node("execute_tool",        execute_tool)
    sg.add_node("collect_result",      collect_result)
    sg.add_node("a2a_node",            a2a_node)

    # ── Edges ─────────────────────────────────────────────
    # Resume-aware entry: a fresh invocation starts at load_skill; a HITL
    # resume (caller set subgraph_entry_action="resume") skips straight to
    # execute_tool so load_skill never wipes the gated AIMessage.
    sg.add_conditional_edges(START, entry_action_router, {
        "load_skill":   "load_skill",
        "execute_tool": "execute_tool",
        "a2a_node":     "a2a_node",
    })

    sg.add_conditional_edges("load_skill", after_load_skill_inner, {
        "retrieval_executor": "retrieval_executor",
        "model_node":         "model_node",
        "hitl_gate":          "hitl_gate",
        "collect_result":     "collect_result",
        "a2a_node":           "a2a_node",
    })

    sg.add_conditional_edges("retrieval_executor", after_retrieval_inner, {
        "model_node":     "model_node",
        "collect_result": "collect_result",
    })

    sg.add_conditional_edges("model_node", after_model_node, {
        "hitl_gate":      "hitl_gate",
        "collect_result": "collect_result",
    })

    sg.add_conditional_edges("hitl_gate", after_hitl_gate, {
        "execute_tool": "execute_tool",
        END:            END,
    })
    sg.add_conditional_edges("execute_tool", after_execute_tool, {
        "model_node":     "model_node",
        "collect_result": "collect_result",
        END:              END,
    })
    sg.add_edge("collect_result", END)
    sg.add_conditional_edges("a2a_node", after_a2a_node, {"collect_result": "collect_result", END: END})

    # No interrupt_before / no checkpointer here — HITL pausing is owned by the
    # outer graph's HumanInputNode (interrupt() lives there). The subgraph exits
    # cleanly on awaiting and re-enters via entry_action_router on resume.
    return sg.compile()
