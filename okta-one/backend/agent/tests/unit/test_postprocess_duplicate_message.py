"""Regression tests for BTGAI-1559: duplicate AIMessage on direct-answer reasoner path.

Bug: when the Reasoner answers directly (no skill calls), it writes
``messages: [AIMessage(content=final_text)]`` AND postprocess also writes
``messages: [AIMessage(content=final_answer, response_metadata=...)]``.
Both AIMessages have no id, so ``add_messages`` keeps both — the user sees the
same answer rendered twice in the UI.

Root cause: postprocess gates the write on
``if not state.get("reasoning_steps"):``, but ``reasoning_steps`` is the
per-skill outcome ledger and is empty when the Reasoner answers without
dispatching any skill — so the guard fails to fire on this path.

These tests pin the expected behavior:
  1. PostprocessNode must not append a second, distinct AIMessage when the
     state already ends with an AIMessage (the one the reasoner just wrote).
  2. After both writes are merged through the ``add_messages`` reducer,
     thread state must contain exactly ONE AIMessage for the turn.
"""

from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph.message import add_messages

from agent_core.graph.nodes.postprocess import PostprocessNode


# ── Test doubles ────────────────────────────────────────────────────────────


@dataclass
class _GuardResult:
    passed: bool = True
    reason: str | None = None
    modified_content: str | None = None


def _make_node() -> PostprocessNode:
    """PostprocessNode with all external services stubbed out.

    The bug lives in the message-write path, not in tone wrapping or
    guardrails — those are stubbed to no-op so the test is hermetic.
    """
    guardrails = MagicMock()
    guardrails.check_output = AsyncMock(return_value=_GuardResult(passed=True))
    prompts = MagicMock()
    prompts.get_prompt_optional = AsyncMock(return_value=None)  # short-circuits tone wrapper

    node = PostprocessNode(guardrails=guardrails, prompts=prompts)
    return node


# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture
def reasoner_direct_answer_state() -> dict:
    """State that the reasoner produces when it answers directly without skills.

    Mirrors the LangSmith trace from original bug:
      - User typed "yes" with no actionable intent
      - Reasoner LLM responded with text (no tool_calls)
      - reasoner_think wrote AIMessage(content=final_text) and final_answer
      - reasoning_steps stayed empty (no skill dispatched)
    """
    final_text = (
        'Hi John! It looks like your message just came through as "yes" '
        "— I'm not sure what you're responding to."
    )
    return {
        "messages": [
            HumanMessage(content="yes", id="h-1"),
            AIMessage(content=final_text, id="ai-from-reasoner"),
        ],
        "final_answer": final_text,
        "reasoning_steps": [],          # ← empty: no skills ran
        "router_result": None,
        "active_skill": None,
        "is_fast_path": False,
        "needs_clarification": False,
        "skill_guardrail_config": None,
        "guardrail_status": None,
        "_session_start_ms": None,
        "_domains_routed": [],
        "_channel": "web",
        "agent_name": "okta-one-orchestrator",
        "session_id": "test-session",
        "ui": [],
    }


# ── Tests ───────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_postprocess_does_not_append_second_aimessage_on_direct_reasoner_path(
    reasoner_direct_answer_state,
):
    """RED: postprocess must not write a NEW (distinct-id) AIMessage when the
    state already ends with an AIMessage from the reasoner.

    Today this fails because the guard
        ``if not state.get("reasoning_steps"):``
    is True when the reasoner short-circuited without dispatching any skill,
    so postprocess appends a second AIMessage with a fresh id, producing the
    duplicate the user sees in the UI.
    """
    node = _make_node()
    state = reasoner_direct_answer_state
    existing_ai_id = state["messages"][-1].id

    with patch(
        "agent_core.graph.nodes.postprocess.get_tone_llm",
        new=AsyncMock(return_value=MagicMock()),
    ):
        result = await node(state, config=None, runtime=None)

    written = result.get("messages") or []
    assert len(written) <= 1, (
        f"postprocess wrote {len(written)} messages; expected 0 or 1 "
        "(replacement of existing AIMessage). Writing 2+ produces the "
        "duplicate UI bubble."
    )

    if written:
        msg = written[0]
        assert isinstance(msg, AIMessage), (
            "postprocess should only ever write AIMessages on this path"
        )
        # If postprocess writes anything, it MUST reuse the existing AI id
        # so add_messages dedupes in place.
        assert msg.id == existing_ai_id, (
            f"postprocess wrote AIMessage with a NEW id ({msg.id!r}); "
            f"expected reuse of existing reasoner AIMessage id ({existing_ai_id!r}) "
            "so the add_messages reducer collapses them into one."
        )


@pytest.mark.asyncio
async def test_postprocess_does_not_reuse_previous_turn_ai_message_id(
    reasoner_direct_answer_state,
):
    """Guard against the inverse failure: when no upstream node has written
    an AIMessage *for the current turn* (e.g. the action/skill path where
    model_node was called but the only AI in history is from an earlier
    turn), postprocess MUST mint a fresh id. Reusing a prior turn's id would
    cause add_messages to overwrite that prior turn's AIMessage in history.
    """
    node = _make_node()
    state = reasoner_direct_answer_state
    # State now ends with HumanMessage — current turn has no AIMessage yet.
    prior_turn_ai = state["messages"][-1]
    state["messages"] = [
        HumanMessage(content="earlier question", id="h-0"),
        prior_turn_ai,                           # AIMessage from prior turn
        HumanMessage(content="yes", id="h-1"),   # current turn human, no AI yet
    ]

    with patch(
        "agent_core.graph.nodes.postprocess.get_tone_llm",
        new=AsyncMock(return_value=MagicMock()),
    ):
        result = await node(state, config=None, runtime=None)

    written = result.get("messages") or []
    assert len(written) == 1
    msg = written[0]
    assert isinstance(msg, AIMessage)
    assert msg.id != prior_turn_ai.id, (
        f"postprocess reused the prior turn's AIMessage id ({prior_turn_ai.id!r}) — "
        "this would clobber that turn's answer in thread history via add_messages."
    )


@pytest.mark.asyncio
async def test_postprocess_skips_aimessage_with_tool_calls_when_reusing_id(
    reasoner_direct_answer_state,
):
    """An AIMessage with tool_calls is an intermediate model_node turn, not
    a final answer. postprocess must not collapse the final answer onto it.
    """
    node = _make_node()
    state = reasoner_direct_answer_state
    final_ai = state["messages"][-1]
    # Insert an intermediate tool-calling AI between the human and the final AI.
    state["messages"] = [
        HumanMessage(content="yes", id="h-1"),
        AIMessage(
            content="",
            id="ai-tool-call",
            tool_calls=[{"name": "lookup", "args": {}, "id": "tc-1"}],
        ),
        final_ai,
    ]

    with patch(
        "agent_core.graph.nodes.postprocess.get_tone_llm",
        new=AsyncMock(return_value=MagicMock()),
    ):
        result = await node(state, config=None, runtime=None)

    written = result.get("messages") or []
    assert len(written) == 1
    assert written[0].id == final_ai.id, (
        "postprocess should reuse the id of the most recent NON-tool-call "
        "AIMessage for this turn, skipping past intermediate tool-call AIs."
    )


@pytest.mark.asyncio
async def test_thread_state_has_exactly_one_ai_message_after_reasoner_then_postprocess(
    reasoner_direct_answer_state,
):
    """RED (end-state): simulate the full reducer pipeline for the turn and
    assert thread state ends with exactly one AIMessage.

    This is the user-visible invariant — _map_history maps every AIMessage in
    state to a separate UI bubble, so two AIMessages == two bubbles.
    """
    node = _make_node()
    state = reasoner_direct_answer_state
    existing_messages = list(state["messages"])

    with patch(
        "agent_core.graph.nodes.postprocess.get_tone_llm",
        new=AsyncMock(return_value=MagicMock()),
    ):
        result = await node(state, config=None, runtime=None)

    # Apply postprocess's messages update through the same reducer LangGraph uses.
    updated_messages = add_messages(existing_messages, result.get("messages") or [])

    ai_messages = [m for m in updated_messages if isinstance(m, AIMessage)]
    assert len(ai_messages) == 1, (
        f"Thread state has {len(ai_messages)} AIMessages for this turn "
        f"(expected exactly 1). _map_history will surface every AIMessage "
        f"as a separate UI bubble, so >1 means the user sees the answer "
        f"duplicated. ids={[m.id for m in ai_messages]!r}"
    )


# ── HITL turns live in a UI-only channel, never in model-facing `messages` ──


@pytest.mark.asyncio
async def test_postprocess_does_not_write_hitl_log_into_messages():
    """HITL control turns must never reach `messages` (the model channel) —
    they live in `hitl_log`. postprocess writes exactly one real AIMessage
    (the answer) and does not touch hitl_log."""
    final_text = "Your HR case CS0042 has been submitted."
    state = {
        "messages": [HumanMessage(content="create a ticket", id="h-1")],
        "hitl_log": [
            {"role": "ai", "content": "I'd like to take this action..."},
            {"role": "human", "content": "Approved"},
        ],
        "final_answer": final_text,
        "reasoning_steps": [],
        "router_result": None,
        "active_skill": None,
        "is_fast_path": True,
        "needs_clarification": False,
        "skill_guardrail_config": None,
        "guardrail_status": None,
        "_session_start_ms": None,
        "_domains_routed": [],
        "_channel": "web",
        "agent_name": "okta-one-orchestrator",
        "session_id": "test-session",
        "ui": [],
    }
    node = _make_node()
    with patch(
        "agent_core.graph.nodes.postprocess.get_tone_llm",
        new=AsyncMock(return_value=MagicMock()),
    ):
        result = await node(state, config=None, runtime=None)

    written = result.get("messages") or []
    assert len(written) == 1
    assert isinstance(written[0], AIMessage)
    assert written[0].content == final_text
    # postprocess must not mirror HITL turns into the model-facing channel.
    assert all(m.content != "Approved" for m in written)
    assert "hitl_log" not in result
