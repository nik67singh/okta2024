"""BTGAI-4126: appended disclaimers are not replayed to the model.

Postprocess records the disclaimer block it appended in the answer's
``response_metadata``. Every path that replays history to an LLM drops that
block, so the model never sees past disclaimers and starts copying them into
later answers — the duplicate-disclaimer bug seen in a two-turn local test.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent_core.graph.nodes.fallback import FallbackNode
from agent_core.graph.nodes.postprocess import PostprocessNode
from agent_core.utils.text import (
    DISCLAIMER_BLOCK_KEY,
    conversation_history,
    outer_turns,
    without_disclaimer_block,
)


ANSWER = "Partner pricing is set by the partner."
BLOCK = "**Disclaimers**\n- Not legal advice.\n- Confirm with your Partner Manager."


def _answer_with_block() -> AIMessage:
    return AIMessage(
        content=f"{ANSWER}\n\n{BLOCK}",
        response_metadata={DISCLAIMER_BLOCK_KEY: BLOCK, "sources": []},
    )


# ── without_disclaimer_block ────────────────────────────────────────────────


def test_block_is_removed_from_answer():
    assert without_disclaimer_block(_answer_with_block()) == ANSWER


def test_answer_without_recorded_block_is_unchanged():
    msg = AIMessage(content=f"{ANSWER}\n\n{BLOCK}")
    assert without_disclaimer_block(msg) == f"{ANSWER}\n\n{BLOCK}"


def test_block_not_at_end_is_left_alone():
    # Only an exact trailing block is removed (e.g. the content was edited).
    msg = AIMessage(content=f"{BLOCK}\n\n{ANSWER}", response_metadata={DISCLAIMER_BLOCK_KEY: BLOCK})
    assert without_disclaimer_block(msg) == f"{BLOCK}\n\n{ANSWER}"


def test_human_message_is_never_trimmed():
    msg = HumanMessage(content=f"Q?\n\n{BLOCK}", response_metadata={DISCLAIMER_BLOCK_KEY: BLOCK})
    assert without_disclaimer_block(msg) == f"Q?\n\n{BLOCK}"


# ── Replay paths ────────────────────────────────────────────────────────────


def test_conversation_history_drops_block():
    history = conversation_history([HumanMessage(content="q1"), _answer_with_block()])
    assert [m.content for m in history] == ["q1", ANSWER]


def test_outer_turns_drops_block():
    turns, _ = outer_turns([HumanMessage(content="q1"), _answer_with_block(), HumanMessage(content="q2")])
    assert [m.content for m in turns] == ["q1", ANSWER]


@pytest.mark.asyncio
async def test_fallback_replay_drops_block():
    llm = MagicMock()
    llm.ainvoke = AsyncMock(return_value=AIMessage(content="ok"))
    state = {
        "messages": [HumanMessage(content="q1"), _answer_with_block(), HumanMessage(content="q2")],
        "question": "q2",
        "router_result": None,
    }
    with patch("agent_core.graph.nodes.fallback.get_followup_llm", new=AsyncMock(return_value=llm)):
        await FallbackNode()(state, config=None, runtime=SimpleNamespace(context={}))
    sent = llm.ainvoke.await_args.args[0]
    replayed = [m.content for m in sent if isinstance(m, AIMessage)]
    assert replayed == [ANSWER]
    assert "Partner Manager" not in "".join(str(m.content) for m in sent)


# ── End to end: postprocess output → next turn's replay ─────────────────────


@pytest.mark.asyncio
async def test_two_turns_model_never_sees_turn_one_disclaimers():
    guardrails = MagicMock()
    guardrails.check_output = AsyncMock(return_value=SimpleNamespace(passed=True, reason=None, modified_content=None))
    prompts = MagicMock()
    prompts.get_prompt_optional = AsyncMock(return_value=None)
    node = PostprocessNode(guardrails=guardrails, prompts=prompts)

    legal = "**Disclaimer:** Not legal advice."
    partner = "**Disclaimer:** Confirm with your Partner Manager."
    state = {
        "messages": [HumanMessage(content="q1", id="h-1"), AIMessage(content=ANSWER, id="ai-1")],
        "final_answer": ANSWER,
        "reasoning_steps": [
            {"step_id": "a", "skill": "privacy", "status": "success", "response_disclaimer": legal},
            {"step_id": "b", "skill": "partner", "status": "success", "response_disclaimer": partner},
        ],
        "router_result": {
            "skill_id": "s", "skill_name": "privacy",
            "admitted_skills": [{"skill_name": "privacy"}, {"skill_name": "partner"}],
        },
        "is_fast_path": False,
        "_domains_routed": ["Legal"],
    }
    with patch("agent_core.graph.nodes.postprocess.get_tone_llm", new=AsyncMock(return_value=MagicMock())):
        result = await node(state, config=None, runtime=None)

    turn_one = result["messages"][0]
    assert "Partner Manager" in turn_one.content  # the user sees it

    replay = conversation_history([HumanMessage(content="q1"), turn_one, HumanMessage(content="q2")][:-1])
    assert [m.content for m in replay] == ["q1", ANSWER]  # the model does not
