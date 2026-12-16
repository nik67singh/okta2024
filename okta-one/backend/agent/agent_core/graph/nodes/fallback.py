"""
Fallback Node - No skill was matched, or small-talk detected.

Responsibilities:
  1. Use a general-purpose LLM response (no tools)
  2. Either answer from general knowledge or ask the user to clarify
  3. Optionally suggest which skills are available

Called when:
  - SkillRouter returns None (router_result is None or skill_id is None)
  - FollowupCheckNode classifies the message as "direct"
  - Dissatisfaction recovery escalates (returns canned escalation message)

No services injected - uses get_followup_llm() factory (Nova Micro, ultra-cheap).
"""
from observability import get_logger, ensure_request_context, emit_metric
import time
from typing import Optional
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime
from agent_core.graph.state import AgentState, UserContext, _CLEAR
from agent_core.core.llm import get_followup_llm
from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.prompt_config import PromptConfig
from agent_core.utils.text import (
    inject_user_info_into_system_messages,
    inject_utc_date_into_system_messages,
    normalize_content,
    resolve_user_info,
    without_disclaimer_block,
)

# Maximum number of messages to include from conversation history.
# Keeps token usage bounded while giving the LLM enough context.
_MAX_HISTORY_MESSAGES = 20

logger = get_logger(__name__)

FALLBACK_SYSTEM_PROMPT = PromptConfig.FALLBACK_SYSTEM_PROMPT


class FallbackNode:
    def __init__(self, loader=None):
        # `loader` retained for backward-compatible construction; unused.
        self.loader = loader

    async def __call__(
        self,
        state: AgentState,
        config: Optional[RunnableConfig] = None,
        runtime: Optional[Runtime[UserContext]] = None,
    ) -> dict:
        logger.debug("FallbackNode started")
        ensure_request_context(state)

        # Dissatisfaction escalation — return canned portal message; ticket
        # creation is handled by the new HITL primitive (ask_user / approval).
        if state.get("handling") == "escalate":
            logger.info("Dissatisfaction escalation — returning portal link")
            return {
                "final_answer": PromptConfig.ESCALATION_MESSAGE,
                "dissatisfaction_context": _CLEAR,
            }

        # Build skill suggestions from near-miss list, falling back to admitted skills.
        near_misses = state.get("near_miss_skills") or []
        if near_misses:
            skill_names = ", ".join(
                f"{m['skill_name']} ({m['confidence']:.0%})" for m in near_misses
            )
        else:
            _rr = state.get("router_result")
            available_skills = (_rr.get("admitted_skills") if isinstance(_rr, dict) else None) or []
            skill_names = ", ".join(s["skill_name"] for s in available_skills) or "none configured"

        system_prompt = FALLBACK_SYSTEM_PROMPT.format(skill_names=skill_names)

        llm = await get_followup_llm()

        # Pass full conversation history so the LLM can answer questions like
        # "what was my previous query?" or "summarise our conversation".
        all_messages = state.get("messages") or []
        history = all_messages[-_MAX_HISTORY_MESSAGES:] if len(all_messages) > _MAX_HISTORY_MESSAGES else all_messages
        history = [
            AIMessage(content=without_disclaimer_block(m)) if isinstance(m, AIMessage) else m
            for m in history if isinstance(m, (HumanMessage, AIMessage))
        ]

        # The user has CHANGED SUBJECT and nothing matched, so prior turns are
        # contamination, not context: handed the old thread, the LLM answers the
        # new question out of it ("what's the weather in SF" replied to with travel
        # policy). Drop history and answer the resolved new request alone.
        # Deliberately scoped to new_topic — conversation_only ("what did I just
        # ask?", "summarise this") NEEDS the history, and relation is None on the
        # router-no-match path, so both keep the full window.
        if state.get("relation") == "new_topic":
            _resolved = state.get("resolved_request")
            _fresh = (_resolved if isinstance(_resolved, str) and _resolved.strip()
                      else state.get("question") or "")
            if _fresh:
                logger.debug("Fallback: new_topic — trimming history to the new request")
                history = [HumanMessage(content=_fresh)]

        # Bedrock requires at least one HumanMessage after SystemMessage.
        if not history:
            question = state.get("question") or ""
            if not question:
                logger.warning("Fallback node reached with no history and no question — returning canned response")
                return {"skill_messages": [AIMessage(content="I'm sorry, I didn't receive a question. Could you please try again?")]}
            history = [HumanMessage(content=question)]

        invoke_messages = [SystemMessage(content=system_prompt)] + history

        # Inject user_info into the SystemMessage for this LLM call only.
        # ``resolve_user_info`` covers the HITL-resume case where SetupNode's
        # cache is absent by deriving from user_meta on demand.
        user_info = resolve_user_info(runtime)
        invoke_messages = inject_user_info_into_system_messages(invoke_messages, user_info)
        invoke_messages = inject_utc_date_into_system_messages(invoke_messages)

        _llm_start = time.time()
        try:
            response = await llm.ainvoke(invoke_messages)
        except Exception as e:
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)
            logger.exception("Fallback LLM invocation failed",
                event_type="llm_invocation",
                node_name="fallback",
                latency_ms=_llm_latency_ms,
                **error_log_fields(e, default_code=ErrorCode.LLM_INVOCATION_FAILED),
            )
            emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "fallback"})
            raise
        _llm_latency_ms = round((time.time() - _llm_start) * 1000)

        content = normalize_content(response.content)

        usage = getattr(response, "usage_metadata", None) or {}
        input_tokens = usage.get("input_tokens") or usage.get("prompt_tokens")
        output_tokens = usage.get("output_tokens") or usage.get("completion_tokens")

        logger.info("Fallback response generated",
            event_type="llm_invocation",
            node_name="fallback",
            latency_ms=_llm_latency_ms,
            answer_chars=len(content),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds", dimensions={"model_id": PromptConfig.FOLLOWUP_MODEL, "node_name": "fallback"})
        return {"final_answer": content}
