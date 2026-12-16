"""
Reasoner Nodes - Outer ReAct loop where skills are tools.

Two lightweight graph nodes that form the Reasoner's think-observe cycle
with the skill execution subgraph running between them.

ReasonerThinkNode:
  - Reads prior cross-skill memory directly from ``reasoning_steps`` (idempotent
    merge by step_id — no flush/slice gymnastics, no shadow channels).
  - Drains ``pending_skill_queue`` BEFORE invoking the LLM (drain-before-LLM
    invariant). The queue holds: (a) the deferred siblings of a HITL-safe split
    from a prior step; (b) anything else a future caller wants to enqueue.
  - Builds LangChain tool schemas from available_skills (name + description from DB)
    and invokes a strong LLM (Sonnet/Opus) with tool-calling.
  - If LLM returns tool_calls → mints a fresh step_id per call, applies
    HITL-safe serialization, and writes the dispatchable head as the queue
    drain target while pushing any deferred tail back onto the queue.
  - If LLM returns text (no tool_calls) → sets final_answer, reasoning done.
  - When two or more skills are admitted (see ``_should_offer_ask_user``) the LLM also
    gets ``ask_user``, to use when the skill descriptions leave the request ambiguous. A call to it sets ``pending_hitl`` and ends the step with no
    dispatch. ``human_input`` pauses, writes the Q&A into ``messages``, and routes
    back here to pick the skill.

Loop safety: MAX_REASONER_STEPS limits the total number of skill calls.
"""
from observability import get_logger, ensure_request_context, emit_metric
import random
import time
import uuid
from typing import Optional

from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage, AIMessage, ToolMessage
from langgraph.runtime import Runtime

from agent_core.graph.state import AgentState, UserContext, _CLEAR
from agent_core.core.llm import get_reasoner_llm, astream_to_message
from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.prompt_config import PromptConfig
from agent_core.services.status import get_all_thinking_steps, push_thinking_step, team_label
from agent_core.services.tools.a2ui import a2ui_prompt
from agent_core.services.tools.ask_user import (
    ASK_USER_TOOL,
    ASK_USER_TOOL_NAME,
    build_ask_user_form,
    clean_questions,
    format_questions,
)
from agent_core.services.skills.skill_query_tool import (
    build_a2a_skill_tools,
    build_local_skill_tools,
    compose_kendra_queries,
    compose_skill_query,
)
from agent_core.utils.text import (
    conversation_history,
    inject_user_info_into_system_messages,
    inject_utc_date_into_system_messages,
    normalize_content,
    resolve_user_info,
    sanitize_skill_name,
)

logger = get_logger(__name__)


# Randomized filler variants for reasoner_think status labels.
_TAKING_STOCK_VARIANTS = [
    "Taking stock of what I've found so far...",
    "Let me organize what I've learned so far...",
    "Reviewing what I've gathered...",
    "Pausing to piece things together...",
    "Gathering my thoughts...",
    "Reviewing progress so far...",
    "Bringing everything together...",
    "Consolidating what I've found...",
    "Taking a moment to synthesize...",
    "Wrapping my head around what I've collected...",
]

_ANSWER_ASSEMBLY_VARIANTS = [
    "Putting together a comprehensive answer",
    "Drafting your answer now...",
    "Assembling everything into a clear response...",
    "Composing your reply...",
    "Bringing it all together...",
    "Writing up the answer...",
    "Formulating a final response...",
    "Piecing it all together...",
    "Preparing your answer...",
    "Weaving the results into a reply...",
]

# Skill-dispatch phrasing. Deliberately team-facing rather than skill-facing:
# the user cares which team is being asked, not which internal skill runs. One
# list serves both the single and the parallel case — ``{team}`` is filled with
# a comma-joined list of teams, which already conveys "more than one" without
# leaking a count or the word "skills".
_TEAM_DISPATCH_VARIANTS = [
    "Checking with {team}…",
    "Asking {team} on this…",
    "Bringing {team} in…",
]

# Used when none of the dispatched skills has a category to name. Says the same
# thing without inventing a team — see status.team_label on why the skill slug
# is not an acceptable substitute here.
_UNTEAMED_DISPATCH_VARIANTS = [
    "Checking on this…",
    "Looking into this now…",
    "Digging into this…",
]


_ASK_USER_STEP = "Checking which option fits your request best…"

_ASK_USER_CANCELLED_ANSWER = "Okay, I've stopped here since you cancelled. Let me know if you'd like to try something else."

_ASK_USER_MALFORMED_ANSWER = (
    "I am not sure which of my skills fits your request. "
    "Please tell me more about what you need."
)


def _labelled_fields(fields: object) -> list[dict]:
    """Keep only the fields that carry a question: dicts with a non-blank string label.

    A field without a label would pause the run with an empty question. Dropping it lets
    valid ``questions`` be used, or the malformed-call answer run when nothing is left.
    """
    if not isinstance(fields, list):
        return []
    return [
        f for f in fields
        if isinstance(f, dict) and isinstance(f.get("label"), str) and f["label"].strip()
    ]


def _toggle_to_yes_no(fields: list) -> list:
    """Replace ``toggle`` fields with a required Yes/No ``select``.

    A toggle starts "off" and is optional, so an untouched toggle reads as "No" or as
    no answer. The skill choice depends on this answer, so it must be explicit.
    """
    out = []
    for f in fields:
        if isinstance(f, dict) and f.get("type") == "toggle":
            f = {**f, "type": "select", "options": ["Yes", "No"], "required": True}
        out.append(f)
    return out


def _should_offer_ask_user(
    state: AgentState,
    available_skills: list[dict],
    reasoning_steps: list[dict],
    at_limit: bool,
) -> bool:
    """Decide whether this Reasoner step can bind ``ask_user``.

    These guards only decide whether asking is possible. Whether it is needed is
    the LLM's judgement from the skill descriptions (see reasoner_ask_user.txt).
    Router scores are not used: they are embedding similarities, and two skills
    often score close without the request being ambiguous between them.

    The tool is not offered when:
      - the flag is off, or the step limit forced a final answer;
      - fewer than two skills are admitted (nothing to choose between);
      - a skill already ran this turn (the ask is a pre-dispatch choice);
      - the Reasoner already asked once this turn (cap, even for a cancelled
        reply that left nothing in ``messages``);
      - the pre-routing clarify pause was already answered this turn
        (``clarified_this_turn``), so the user is never asked twice.
    """
    if not PromptConfig.ENABLE_REASONER_ASK_USER or at_limit:
        return False
    if len(available_skills) < 2:
        return False
    if reasoning_steps or state.get("reasoner_ask_count"):
        return False
    return not state.get("clarified_this_turn")


def _dispatch_step(teams: list[str]) -> str:
    """Pick the dispatch thinking step for this batch of teams."""
    if teams:
        return random.choice(_TEAM_DISPATCH_VARIANTS).format(team=", ".join(teams))
    return random.choice(_UNTEAMED_DISPATCH_VARIANTS)


def _get_max_reasoner_steps() -> int:
    """Get MAX_REASONER_STEPS from PromptConfig."""
    return PromptConfig.MAX_REASONER_STEPS

# Imported from PromptConfig — edit in src/core/prompt_config.py
REASONER_SYSTEM_PROMPT = PromptConfig.REASONER_SYSTEM_PROMPT


def _mint_step_id() -> str:
    """Stable, opaque per-skill-call identifier used as the join key for
    reasoning_steps' idempotent merge and any HITL record's anchor_step_id."""
    return f"rs_{uuid.uuid4().hex[:12]}"


def _build_skill_name_map(available_skills: list[dict]) -> dict:
    """Build a mapping from sanitized tool name to branch routing metadata."""
    mapping = {}
    for skill in available_skills:
        skill_name = skill.get("skill_name", "unknown")
        safe_name = sanitize_skill_name(skill_name)
        mapping[safe_name] = {
            "skill_id": skill["skill_id"],
            "skill_name": skill_name,
            "category_name": skill.get("category_name"),
        }
    return mapping


def _split_for_hitl_serialization(
    skills: list[dict], available_skills: list[dict]
) -> tuple[list[dict], list[dict]]:
    """Split a skill batch into (dispatch_now, deferred) for HITL safety.

    Parallel ``Send`` fan-out is safe ONLY when at most one branch can write
    ``pending_hitl`` (last-write-wins; two awaiting branches in the same
    superstep would silently drop one decision). Pure ``rag`` skills never
    touch ``pending_hitl`` (retrieval_executor → collect_result), so any
    number of them can run in parallel. Action/hybrid/unknown skills CAN
    gate.

    Mixed RAG+action batches: dispatch RAGs first (all in parallel), queue
    ALL gating-capable skills. When the RAG branch(es) complete the reasoner
    re-enters via the drain path (no LLM call) and dispatches the first
    queued action. This prevents the RAG completion from triggering the LLM
    while an action skill is still in-flight at a HITL gate, which would
    cause the reasoner to re-dispatch the already-running action.

    Pure-action batches: dispatch exactly one per step (original behaviour).
    Pure-RAG batches: dispatch all in parallel (always safe).

    Mixed batches intentionally dispatch all RAG skills before gating-capable
    skills; the queued (deferred) skills preserve the LLM-emitted order (FIFO).

    Returns (head, queued):
      head    — skills to dispatch now
      queued  — skills deferred to subsequent reasoner steps, FIFO
    """
    if len(skills) <= 1:
        return skills, []
    skill_type_by_id = {
        s.get("skill_id"): (s.get("skill_type") or "") for s in available_skills
    }

    rag_skills: list[dict] = []
    gating_skills: list[dict] = []
    for s in skills:
        stype = skill_type_by_id.get(s["router_result"]["skill_id"], "")
        if stype == "rag":
            rag_skills.append(s)
        else:
            gating_skills.append(s)

    if not gating_skills:
        # All RAG — fully parallel-safe, dispatch everything now.
        return skills, []

    if rag_skills:
        # Mixed batch: dispatch RAGs now, queue ALL gating-capable skills so
        # the reasoner never calls the LLM while an action is at a HITL gate.
        return rag_skills, gating_skills

    # Pure gating-capable batch: dispatch exactly one, queue the rest.
    return [gating_skills[0]], gating_skills[1:]


def _dedup_skill_labels(pending_skills: list[dict], available_skills: list[dict]) -> list[str]:
    """Build deduplicated "Skill (Domain)" labels for the thinking-step UI."""
    skill_id_to_domain = {
        s["skill_id"]: s.get("category_name", "") for s in available_skills
    }
    labels = [
        f"{s['router_result']['skill_name']}"
        + (f" ({skill_id_to_domain[s['router_result']['skill_id']]} domain)"
           if skill_id_to_domain.get(s['router_result']['skill_id']) else "")
        for s in pending_skills
    ]
    return list(dict.fromkeys(labels))


def _team_labels(pending_skills: list[dict], available_skills: list[dict]) -> list[str]:
    """Build deduplicated owning-team names for the dispatch thinking step.

    Uses the skill's category ("People" → "People team") because that is the team
    the user recognizes. Skills with no category contribute nothing — the caller
    falls back to team-less phrasing rather than naming an internal skill slug at
    the user. So an empty return is a normal outcome, not a failure.

    Deduplicated and order-preserving, so two skills in the same category
    collapse to one team.

    Kept separate from ``_dedup_skill_labels`` on purpose: that one still feeds
    ``execution_plan``, which is internal plan text and wants the skill
    identity, not the team.
    """
    skill_id_to_domain = {
        s["skill_id"]: s.get("category_name") for s in available_skills
    }
    labels = [
        label
        for skill in pending_skills
        if (label := team_label(skill_id_to_domain.get(skill["router_result"]["skill_id"])))
    ]
    return list(dict.fromkeys(labels))


def _build_reasoning_messages(
    question: str,
    reasoning_steps: list[dict],
    summary_text: str = "",
    history: list[BaseMessage] | None = None,
    original_question: str = "",
    extra_system: str = "",
) -> list:
    """
    Build the message history for the Reasoner LLM from reasoning_steps.

    Each prior step becomes an AIMessage (with tool_call) + ToolMessage (result) pair,
    giving the LLM the illusion of a continuous conversation with tool usage.

    ``history`` is the whole retained outer conversation IN ORDER, including this
    turn's request and any same-turn ``ask_user`` Q&A appended after it.

    ``question`` is the effective request (masked, or the resolver's
    ``resolved_request``). It replaces the last Human turn matching
    ``original_question`` in place — appending it instead is what put the request
    after the clarification exchange it preceded. When nothing matches it IS
    appended: on a clarification resume ``question`` is a reply never written to
    ``messages``, and ``summarize`` can compress this turn away, so the scan has no
    anchor and misplaced beats missing.

    ``summary_text`` still covers turns already compressed away by the summarize node.
    """
    system_content = REASONER_SYSTEM_PROMPT + extra_system
    if summary_text:
        system_content += (
            "\n\n## Prior Conversation Summary\n"
            "The following is a compressed summary of earlier conversation turns. "
            "Use it to understand context the user may reference.\n\n"
            + summary_text
        )
    messages: list = [SystemMessage(content=system_content)]

    # Substitute in place so same-turn ask_user Q&A stays after the request.
    # Backward: the current turn is the latest match. The ``else`` append is what
    # carries the paths where nothing matches (clarification resume, summarize).
    turns = list(history or [])
    for index in range(len(turns) - 1, -1, -1):
        message = turns[index]
        if isinstance(message, HumanMessage) and message.content == original_question:
            turns[index] = HumanMessage(content=question)
            break
    else:
        turns.append(HumanMessage(content=question))
    messages.extend(turns)

    for idx, step in enumerate(reasoning_steps, start=1):
        skill_name = step.get("skill", "unknown")
        safe_name = sanitize_skill_name(skill_name)

        # Use step_id as the tool_call_id so the AIMessage / ToolMessage pair the
        # LLM sees stays internally consistent. Fall back to a positional id for
        # legacy entries.
        tool_call_id = step.get("step_id") or f"reasoner_step_{idx}"
        step_args = step.get("input", {})
        if not step_args or not isinstance(step_args, dict):
            step_args = {"query": question}

        ai_msg = AIMessage(
            content=step.get("reasoning", ""),
            tool_calls=[{
                "id": tool_call_id,
                "name": safe_name,
                "args": step_args,
            }],
        )
        messages.append(ai_msg)

        result_text = step.get("result", "No result.")
        status = step.get("status", "success")
        if status == "error":
            result_text = f"[SKILL FAILED] {result_text}"
        elif status == "timeout":
            result_text = f"[SKILL TIMED OUT] {result_text}"
        elif status == "unauthorized":
            result_text = (
                f"[SKILL NOT AUTHORIZED] This skill could not be used for this user, and "
                f"calling it again will not help. Relay this to the user: {result_text}"
            )
        elif status == "rejected":
            result_text = (
                f"[USER REJECTED THIS ACTION] The user explicitly rejected this action "
                f"and it was NOT executed. Do not say it 'couldn't be filed' or imply a "
                f"system error — say clearly that the user chose not to proceed. "
                f"Skill response: {result_text}"
            )
        elif status == "blocked":
            result_text = f"[ESCALATION MESSAGE] {result_text}"
        tool_msg = ToolMessage(
            content=result_text,
            tool_call_id=tool_call_id,
        )
        messages.append(tool_msg)

    return messages


class ReasonerThinkNode:
    """
    Reasoner THINK step: drain queue → invoke LLM → mint step_ids → fan out.

    - At start: ``reasoning_steps`` is already populated by the subgraph's
      idempotent merge — there is nothing to flush. Drain
      ``pending_skill_queue`` deterministically before calling the LLM
      (drain-before-LLM invariant).
    - If LLM returns tool_calls → mint a step_id per call, apply HITL-safe
      serialization, and write the dispatch head + deferred tail.
    - If LLM returns text → set final_answer.
    """

    async def __call__(self, state: AgentState, runtime: Optional[Runtime[UserContext]] = None) -> dict:
        ensure_request_context(state)
        reasoning_steps = list(state.get("reasoning_steps") or [])

        # Reset per-skill fields now that we're between batches.
        # These resets happen here (runs once, before fan-out) so no concurrent
        # write collisions across parallel branches.
        per_skill_resets = {
            "active_skill": None,
            "skill_tool_configs": None,
            "iteration_count": 0,
            "skill_status": _CLEAR,
            "_reasoner_tool_call": None,
            "_reasoner_skill_query": None,
            "_reasoner_kendra_queries": None,
            "_reasoner_step_id": None,
            "skill_messages_start_index": None,
            "pending_hitl": _CLEAR,
            "subgraph_entry_action": "fresh",
        }

        max_steps = _get_max_reasoner_steps()
        step_num = len(reasoning_steps) + 1
        logger.debug(
            f"ReasonerThinkNode step={step_num} reasoning_steps={len(reasoning_steps)} "
            f"queued={len(state.get('pending_skill_queue') or [])}"
        )
        agent_name = state.get("agent_name")
        available_skills = (state.get("router_result") or {}).get("admitted_skills") or []
        skill_tools = build_local_skill_tools(
            [s for s in available_skills if s.get("skill_type") != "a2a"]
        ) + build_a2a_skill_tools(
            [s for s in available_skills if s.get("skill_type") == "a2a"]
        )
        skill_name_map = _build_skill_name_map(available_skills)

        # ── Rejected short-circuit ───────────────────────────────────────────
        # The user cancelled or declined something, which withdraws the whole request:
        # end the turn and drop any queued skills (the drain below never looks at a
        # step's status) rather than carry on.
        #   - this node's own skill-choice form was cancelled (``pending_hitl`` still
        #     set, no step has run yet, so there is no skill reply to pass through), or
        #   - a skill's last step was rejected: a cancelled ask_user form or a declined
        #     approval. Its own reply already acknowledges that; pass it through.
        # HumanInputNode already recorded the cancel in ``messages``.
        pending = state.get("pending_hitl")
        skill_choice_cancelled = (
            isinstance(pending, dict)
            and pending.get("asked_by") == "reasoner"
            and pending.get("status") == "rejected"
        )
        last_skill_rejected = bool(reasoning_steps) and reasoning_steps[-1].get("status") == "rejected"
        if skill_choice_cancelled or last_skill_rejected:
            rejected_msg = (last_skill_rejected and reasoning_steps[-1].get("result")) or _ASK_USER_CANCELLED_ANSWER
            return {
                **per_skill_resets,
                "pending_skill_queue": [],
                "_reasoner_dispatch_head": [],
                "final_answer": rejected_msg,
                "messages": [AIMessage(content=rejected_msg)],
            }

        # ── Blocked-topic short-circuit ──────────────────────────────────────
        # If the last completed step was blocked by the topic classifier the
        # custom escalation message is already in reasoning_steps[-1]["result"].
        # Pass it through verbatim — no LLM synthesis.
        if reasoning_steps and reasoning_steps[-1].get("status") == "blocked":
            blocked_msg = reasoning_steps[-1].get("result", "")
            return {
                **per_skill_resets,
                "pending_skill_queue": [],
                "_reasoner_dispatch_head": [],
                "final_answer": blocked_msg,
                "messages": [AIMessage(content=blocked_msg)],
            }

        # ── A2UI short-circuit ───────────────────────────────────────────────
        # A dispatched skill returned an A2UI component: the component IS the
        # turn's answer (same contract as the fast path), so end now with its
        # lead-in — no synthesis LLM call to narrate it, and any still-queued
        # skills wait for the user's submission (a new turn).
        a2ui_components = state.get("a2ui_components") or []
        if a2ui_components:
            lead_in = a2ui_prompt(a2ui_components)
            return {
                **per_skill_resets,
                "pending_skill_queue": [],
                "_reasoner_dispatch_head": [],
                "final_answer": lead_in,
                "messages": [AIMessage(content=lead_in)],
            }

        # ── Drain-before-LLM invariant ───────────────────────────────────────
        # If the queue carries skills (HITL-safe deferral from a prior step),
        # dispatch from it WITHOUT calling the LLM. Re-apply the same
        # one-at-a-time split so each deferred gating-capable skill still gets
        # its own step to pause on.
        carried = list(state.get("pending_skill_queue") or [])
        if carried:
            next_batch, still_queued = _split_for_hitl_serialization(carried, available_skills)
            labels = _dedup_skill_labels(next_batch, available_skills)
            label_str = ", ".join(labels)
            push_thinking_step(
                "reasoner_think",
                _dispatch_step(_team_labels(next_batch, available_skills)),
            )
            logger.info(
                "Re-issuing queued skills: queued=%d, dispatching=%d, still_queued=%d",
                len(carried), len(next_batch), len(still_queued),
            )
            return {
                **per_skill_resets,
                # Replace the queue with the leftover tail. The reducer treats
                # [] as a clear, so a fully-drained queue resets cleanly.
                "pending_skill_queue": still_queued,
                # Stash the dispatch head on a transient channel — graph_builder
                # reads it in after_reasoner_think to fan out via Send. The
                # channel is reset on every reasoner_think entry via the resets
                # above, so it never leaks across batches.
                "_reasoner_dispatch_head": next_batch,
                "execution_plan": f"Continuing planned skills: {label_str}",
            }

        llm = await get_reasoner_llm()

        at_limit = len(reasoning_steps) >= max_steps
        offer_ask_user = False
        if at_limit:
            logger.info(f"Reasoner hit step limit ({max_steps}) — forcing final response")
            push_thinking_step("reasoner_think", random.choice(_TAKING_STOCK_VARIANTS))
            llm_with_tools = llm
        else:
            offer_ask_user = _should_offer_ask_user(state, available_skills, reasoning_steps, at_limit)
            llm_with_tools = llm.bind_tools(
                skill_tools + [ASK_USER_TOOL] if offer_ask_user else skill_tools
            )

        # Prefer resolved_request (the follow-up resolver's faithful rewrite, and
        # the merged clarification reply from human_input) so the reasoner sees the
        # full self-contained request rather than the raw short user message.
        # Mirrors intent_check.
        question = state.get("resolved_request") or state["question"]

        _summary_text = (state.get("summary") or {}).get("summary", "")

        # Whole retained thread, unsliced and in order. No exclude_text: the builder
        # substitutes ``question`` into the transcript instead of appending its own
        # copy, so there is no duplicate to filter. ``conversation_history`` replays
        # the turns as plain text — the per-turn retrieval payload that postprocess
        # stamps into response_metadata stays out of the window.
        _history = conversation_history(state.get("messages") or [])

        invoke_messages = _build_reasoning_messages(
            question=question,
            reasoning_steps=reasoning_steps,
            summary_text=_summary_text,
            history=_history,
            original_question=state.get("question") or "",
            extra_system=PromptConfig.REASONER_ASK_USER_GUIDANCE if offer_ask_user else "",
        )

        user_info = resolve_user_info(runtime)
        invoke_messages = inject_user_info_into_system_messages(invoke_messages, user_info)
        invoke_messages = inject_utc_date_into_system_messages(invoke_messages)

        _llm_start = time.time()
        try:
            response = await astream_to_message(
                llm_with_tools,
                invoke_messages,
                thinking_node="reasoner_think",
            )
        except Exception as e:
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)
            logger.exception(
                "Reasoner LLM invocation failed",
                event_type="llm_invocation",
                node_name="reasoner",
                phase="skill",
                skill_ids=[s.get("skill_id") for s in available_skills if s.get("skill_id")],
                latency_ms=_llm_latency_ms,
                **error_log_fields(e, default_code=ErrorCode.LLM_INVOCATION_FAILED),
            )
            emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "reasoner"})
            raise
        _llm_latency_ms = round((time.time() - _llm_start) * 1000)

        usage = getattr(response, "usage_metadata", None) or {}
        input_tokens = usage.get("input_tokens") or usage.get("prompt_tokens")
        output_tokens = usage.get("output_tokens") or usage.get("completion_tokens")
        total_tokens = usage.get("total_tokens")
        model_id = getattr(response, "response_metadata", {}).get("model_id", "unknown")

        logger.info(
            "Reasoner LLM invocation",
            event_type="llm_invocation",
            node_name="reasoner",
            phase="skill",
            skill_ids=[s.get("skill_id") for s in available_skills if s.get("skill_id")],
            latency_ms=_llm_latency_ms,
            model_id=model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            step=step_num,
            ask_user_offered=offer_ask_user,
            admitted_skill_count=len(available_skills),
        )
        emit_metric(
            "LLMInvocationLatency",
            _llm_latency_ms,
            unit="Milliseconds",
            dimensions={"model_id": model_id, "node_name": "reasoner"},
        )

        result: dict = {**per_skill_resets}

        all_tool_calls = (response.tool_calls or []) if hasattr(response, "tool_calls") else []

        ask_calls = [tc for tc in all_tool_calls if tc.get("name") == ASK_USER_TOOL_NAME]
        if ask_calls:
            skill_calls = [tc for tc in all_tool_calls if tc.get("name") != ASK_USER_TOOL_NAME]
            if skill_calls or not offer_ask_user:
                # A skill call wins: the pause would orphan it. An unbound ask_user
                # is a model slip. Either way, dispatch what is left.
                logger.warning(
                    "Reasoner ask_user ignored",
                    offered=offer_ask_user,
                    skill_calls=len(skill_calls),
                )
                all_tool_calls = skill_calls
            else:
                return self._pause_for_skill_choice(ask_calls[0], state, result)

        if all_tool_calls and not at_limit:
            reasoning_text = normalize_content(response.content)

            # ── Build skill calls (one entry per tool_call), minting step_id ──
            pending_skills: list[dict] = []
            for tool_call in all_tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call.get("args", {})
                skill_info = skill_name_map.get(tool_name)
                if not skill_info:
                    logger.warning(f"Reasoner called unknown tool: {tool_name} — skipping")
                    continue

                # Redundancy check — only relevant for a single re-call
                if len(all_tool_calls) == 1 and reasoning_steps:
                    last = reasoning_steps[-1]
                    same_skill = last.get("skill") == skill_info["skill_name"]
                    last_query = last.get("input", {}).get("query", "")
                    new_query = tool_args.get("query", "")
                    similar_query = (
                        last_query == new_query
                        or (last_query and new_query
                            and last_query.strip().lower() == new_query.strip().lower())
                    )
                    if same_skill and similar_query:
                        logger.warning(f"Redundant call: {skill_info['skill_name']} same query — forcing synthesis")
                        push_thinking_step(
                            "reasoner_think",
                            "Already have what I need — putting together your answer.",
                        )
                        final_text = last.get("result", "No result available.")
                        result["pending_skill_queue"] = []
                        result["_reasoner_dispatch_head"] = []
                        result["final_answer"] = final_text
                        result["messages"] = [AIMessage(content=final_text)]
                        return result

                pending_skills.append({
                    "step_id": _mint_step_id(),
                    "router_result": {
                        "skill_id": skill_info["skill_id"],
                        "skill_name": skill_info["skill_name"],
                        "category_name": skill_info.get("category_name"),
                    },
                    "tool_call_info": {
                        "tool_name": tool_name,
                        "args": tool_args,
                        "reasoning": reasoning_text,
                    },
                    "query": compose_skill_query(tool_args),
                    "kendra_queries": compose_kendra_queries(tool_args),
                })

            # Enforce step budget so the reasoner can't smash past max_steps in
            # a single oversized batch.
            budget = max_steps - len(reasoning_steps)
            if len(pending_skills) > budget:
                logger.warning(
                    f"Capping skill batch from {len(pending_skills)} to {budget} to enforce max_steps={max_steps}"
                )
                pending_skills = pending_skills[:budget]

            # ── HITL-safe serialization ─────────────────────────────────────
            # If ANY skill in the batch can gate, dispatch exactly ONE this step
            # and queue the rest. Next reasoner_think drains the queue.
            head, tail = _split_for_hitl_serialization(pending_skills, available_skills)
            if tail:
                logger.info(
                    "HITL-safe serialization: dispatching 1 this step, queueing %d (%s)",
                    len(tail),
                    ", ".join(d["router_result"]["skill_name"] for d in tail),
                )

            if head:
                unique_labels = _dedup_skill_labels(head, available_skills)
                label_str = ", ".join(unique_labels)
                push_thinking_step(
                    "reasoner_think",
                    _dispatch_step(_team_labels(head, available_skills)),
                )
                result["_reasoner_dispatch_head"] = head
                result["pending_skill_queue"] = tail
                result["execution_plan"] = reasoning_text or f"Calling {label_str}"
            else:
                result["pending_skill_queue"] = []
                result["_reasoner_dispatch_head"] = []
                result["final_answer"] = "I couldn't find matching skills for the requested actions."
                result["messages"] = [AIMessage(content=result["final_answer"])]
        else:
            # LLM responded with text — reasoning is done
            final_text = normalize_content(response.content)

            # Guard: at_limit invocations have no tools bound and may return
            # only tool-use content blocks → empty string.
            if not final_text and at_limit and reasoning_steps:
                logger.warning(
                    "Reasoner at_limit but LLM returned empty content — synthesizing from last skill result"
                )
                final_text = reasoning_steps[-1].get("result", "")
            if not final_text:
                final_text = (
                    "I've reached the maximum number of research steps. "
                    "Please try rephrasing your question for a more focused answer."
                )

            logger.info("Reasoner complete", answer_chars=len(final_text), steps=len(reasoning_steps))
            push_thinking_step("reasoner_think", random.choice(_ANSWER_ASSEMBLY_VARIANTS))

            result["pending_skill_queue"] = []
            result["_reasoner_dispatch_head"] = []
            result["final_answer"] = final_text
            result["messages"] = [AIMessage(content=final_text)]

        return result

    @staticmethod
    def _pause_for_skill_choice(ask_call: dict, state: AgentState, result: dict) -> dict:
        """Turn the LLM's ``ask_user`` call into an awaiting ``pending_hitl``.

        Same record shape as the in-skill ask_user, plus ``asked_by="reasoner"`` so
        ``human_input`` and ``after_human_input`` send the answer back here instead
        of into a skill subgraph. The ask call is not written to ``messages``:
        ``HumanInputNode`` writes the prompt and the answer as a plain pair, so no
        tool_call is left without a result.
        """
        args = ask_call.get("args") or {}
        fields_arg = _labelled_fields(args.get("fields"))
        questions = clean_questions(args.get("questions") or args.get("question"))
        result["pending_skill_queue"] = []
        result["_reasoner_dispatch_head"] = []

        if not fields_arg and not questions:
            logger.warning("Reasoner ask_user call had no fields or questions")
            result["final_answer"] = _ASK_USER_MALFORMED_ANSWER
            result["messages"] = [AIMessage(content=_ASK_USER_MALFORMED_ANSWER)]
            return result

        if fields_arg:
            fields_arg = _toggle_to_yes_no(fields_arg)
        form = build_ask_user_form(questions=questions or None, fields=fields_arg or None)
        logger.info(
            "Reasoner ask_user invoked — pausing to choose a skill",
            event_type="reasoner_ask_user",
            tool_call_id=ask_call["id"],
            question_count=len(form["fields"]),
        )
        emit_metric("ReasonerAskUser", 1, unit="Count", dimensions={"node_name": "reasoner"})
        push_thinking_step("reasoner_think", _ASK_USER_STEP)
        result["reasoner_ask_count"] = (state.get("reasoner_ask_count") or 0) + 1
        result["pending_hitl"] = {
            "kind": "ask_user",
            "asked_by": "reasoner",
            "tool_call_id": ask_call["id"],
            "question": format_questions([f.get("label") or "" for f in form["fields"]]),
            "form": form,
            "status": "awaiting",
            "thinking_steps": get_all_thinking_steps(),
        }
        return result
