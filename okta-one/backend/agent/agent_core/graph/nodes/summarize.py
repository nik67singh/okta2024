"""
Summarize Node — Compresses conversation history using langmem short-term memory.

Runs after SetupNode, before FollowupCheckNode.
If the message history is under the token threshold → pass-through (no LLM call).
If over threshold → calls asummarize_messages (Nova Micro, ~$0.001/turn).

The compressed messages REPLACE state["messages"] so every downstream node
(followup_check, intent_check, reasoner, model_node) sees a shorter history.
The RunningSummary is persisted in state["summary"] so incremental
summarization works across turns.

Injected services: None (uses LLM factory).
"""
from observability import get_logger, ensure_request_context, emit_metric
import random
import time
from typing import Optional

from langchain_core.messages import BaseMessage
from langmem.short_term import asummarize_messages, RunningSummary

from agent_core.graph.state import AgentState
from agent_core.core.llm import _get_or_create_llm
from agent_core.core.prompt_config import PromptConfig
from agent_core.services.status import push_thinking_step
from agent_core.utils.text import DISCLAIMER_BLOCK_KEY, without_disclaimer_block

logger = get_logger(__name__)

# Randomized filler variants for the history-compression status label.
_COMPRESSION_VARIANTS = [
    "Compressing conversation history to stay focused...",
    "Trimming down our chat history a bit...",
    "Condensing what we've discussed so far...",
    "Making room in memory — summarizing prior turns...",
    "Tucking away older messages so I can focus...",
    "Streamlining our chat history...",
    "Boiling down earlier turns to stay sharp...",
    "Freshening up context — compressing history...",
    "Simplifying prior context to stay efficient...",
    "Consolidating older messages...",
]


def _summary_from_dict(d: Optional[dict]) -> Optional[RunningSummary]:
    """Deserialize a dict (from LangGraph checkpoint) back to RunningSummary."""
    if not d:
        return None
    return RunningSummary(
        summary=d.get("summary", ""),
        summarized_message_ids=set(d.get("summarized_message_ids", [])),
        last_summarized_message_id=d.get("last_summarized_message_id"),
    )


def _summary_to_dict(rs: Optional[RunningSummary]) -> Optional[dict]:
    """Serialize RunningSummary to a JSON-safe dict for the checkpoint."""
    if not rs:
        return None
    return {
        "summary": rs.summary,
        "summarized_message_ids": list(rs.summarized_message_ids),
        "last_summarized_message_id": rs.last_summarized_message_id,
    }


def _without_disclaimer_copy(message: BaseMessage) -> BaseMessage:
    """``message`` itself, or a same-id copy without its appended disclaimer block."""
    if not (message.response_metadata or {}).get(DISCLAIMER_BLOCK_KEY):
        return message
    return message.model_copy(update={"content": without_disclaimer_block(message)})


class SummarizeNode:
    """Compress long conversation history via langmem summarize_messages."""

    async def __call__(self, state: AgentState) -> dict:
        ensure_request_context(state)
        messages: list[BaseMessage] = state.get("messages", [])
        agent_name = state.get("agent_name")

        # Short-circuit: nothing to summarize on turn 1
        if len(messages) <= 2:
            logger.debug("SummarizeNode: 2 messages — skipping")
            return {}

        # Fast pre-check: skip model instantiation + token counting entirely
        # when history is obviously well under threshold. Uses a cheap char-based
        # approximation (~4 chars/token) to avoid invoking the summarizer model
        # just to decide pass-through. Errs on the side of running the full
        # path when in doubt (50% safety margin).
        threshold = PromptConfig.SUMMARIZE_THRESHOLD_TOKENS
        approx_tokens = sum(
            len(m.content) if isinstance(m.content, str) else 200
            for m in messages
        ) // 4
        if approx_tokens < threshold // 2:
            logger.debug(
                f"SummarizeNode: ~{approx_tokens} tokens < {threshold // 2} — fast skip"
            )
            return {}

        # Reconstruct the running summary from the previous turn (if any)
        running_summary = _summary_from_dict(state.get("summary"))

        try:
            model = await _get_or_create_llm(
                PromptConfig.SUMMARIZE_MODEL,
                temperature=0.0,
                max_tokens=PromptConfig.SUMMARIZE_SUMMARY_TOKENS,
            )

            _llm_start = time.time()
            # The summarizer must not see appended disclaimers either (BTGAI-4126):
            # they would land in the persisted summary, which has no metadata to
            # strip them from later. Summarize id-preserving clean copies, then map
            # the retained messages back to the originals so the user-visible
            # history keeps its disclaimers.
            originals = {m.id: m for m in messages if getattr(m, "id", None)}
            result = await asummarize_messages(
                [_without_disclaimer_copy(m) for m in messages],
                running_summary=running_summary,
                model=model,
                max_tokens=PromptConfig.SUMMARIZE_MAX_TOKENS,
                max_tokens_before_summary=PromptConfig.SUMMARIZE_THRESHOLD_TOKENS,
                max_summary_tokens=PromptConfig.SUMMARIZE_SUMMARY_TOKENS,
            )
            _llm_latency_ms = round((time.time() - _llm_start) * 1000)

            # asummarize_messages decides internally whether the threshold is
            # actually crossed — result.running_summary stays None (with no
            # prior summary) when it skipped the LLM call entirely. Only log
            # llm_invocation when a call actually happened, else the node
            # would falsely appear as invoking on every turn.
            if result.running_summary is None and running_summary is None:
                logger.debug("SummarizeNode: under token threshold — pass-through")
                return {}

            logger.info(
                "Summarize LLM invocation",
                event_type="llm_invocation",
                node_name="summarize",
                phase="core_agent",
                latency_ms=_llm_latency_ms,
                model_id=PromptConfig.SUMMARIZE_MODEL,
            )
            emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds", dimensions={"model_id": PromptConfig.SUMMARIZE_MODEL, "node_name": "summarize"})

            # Summarization happened (or we have an existing summary carried forward)
            new_summary = result.running_summary or running_summary
            new_msg_count = len(result.messages)
            old_msg_count = len(messages)

            if new_msg_count < old_msg_count:
                logger.info(
                    f"SummarizeNode: compressed {old_msg_count}{new_msg_count} messages"
                )

                push_thinking_step("summarize", random.choice(_COMPRESSION_VARIANTS))
            else:
                logger.debug("SummarizeNode: no compression needed this turn")

            return {
                "messages": [originals.get(getattr(m, "id", None), m) for m in result.messages],
                "summary": _summary_to_dict(new_summary),
            }

        except Exception as exc:
            # Fail-open: summarization is a nice-to-have, not mission-critical.
            # If it fails, proceed with the full message history.
            logger.warning(f"SummarizeNode: summarization failed — continuing with full history: {exc}")
            return {}
