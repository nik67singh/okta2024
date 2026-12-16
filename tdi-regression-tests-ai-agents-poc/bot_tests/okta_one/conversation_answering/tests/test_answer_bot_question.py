"""Unit tests for the shared bot-question answering orchestration."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from bot_tests.okta_one.conversation_answering import UnansweredQuestionError, answer_bot_question
from bot_tests.okta_one.conversation_answering.heuristics import generate_heuristic_answer


@pytest.mark.asyncio
async def test_uses_claude_suggested_answer_when_available():
    with patch(
        "bot_tests.okta_one.conversation_answering.answerer.analyze_with_claude",
        new=AsyncMock(return_value={"suggested_answer": "July 4, 2026", "confidence": 90}),
    ):
        answer = await answer_bot_question("What date works for you?", {"prompt": "book time off"})
    assert answer == "July 4, 2026"


@pytest.mark.asyncio
async def test_rejects_negative_claude_answer_and_falls_back_to_heuristics():
    with patch(
        "bot_tests.okta_one.conversation_answering.answerer.analyze_with_claude",
        new=AsyncMock(return_value={"suggested_answer": "No, decline that", "confidence": 80}),
    ):
        answer = await answer_bot_question(
            "Should I go ahead and submit this?", {"prompt": "submit expense report"}
        )
    assert answer == "Yes, please go ahead."


@pytest.mark.asyncio
async def test_falls_back_to_heuristics_when_bedrock_unavailable():
    with patch(
        "bot_tests.okta_one.conversation_answering.answerer.analyze_with_claude",
        new=AsyncMock(return_value=None),
    ):
        answer = await answer_bot_question(
            "What is your preferred name?", {"preferred_name": "Ada Lovelace"}
        )
    assert answer == "Ada Lovelace"


@pytest.mark.asyncio
async def test_reuses_precomputed_analysis_without_calling_claude_again():
    mock_analyze = AsyncMock()
    with patch("bot_tests.okta_one.conversation_answering.answerer.analyze_with_claude", new=mock_analyze):
        answer = await answer_bot_question(
            "Should I proceed?",
            {"prompt": "x"},
            analysis={"suggested_answer": "Yes, please proceed.", "confidence": 95},
        )
    mock_analyze.assert_not_called()
    assert answer == "Yes, please proceed."


@pytest.mark.asyncio
async def test_raises_unanswered_when_nothing_grounds_an_answer():
    with patch(
        "bot_tests.okta_one.conversation_answering.answerer.analyze_with_claude",
        new=AsyncMock(return_value=None),
    ):
        with pytest.raises(UnansweredQuestionError):
            await answer_bot_question("What is the meaning of life?", {})


@pytest.mark.asyncio
async def test_rejects_affirmative_answer_when_reasoning_flags_a_discrepancy():
    # Claude says "yes, proceed" but its own reasoning admits the bot's summary
    # is wrong — must not blindly approve bad data just because it's phrased
    # affirmatively; should fall through to heuristics/unanswered instead.
    with patch(
        "bot_tests.okta_one.conversation_answering.answerer.analyze_with_claude",
        new=AsyncMock(
            return_value={
                "suggested_answer": "Yes, please go ahead.",
                "confidence": 90,
                "reasoning": "The bot's summary shows the wrong date and is missing the address update.",
            }
        ),
    ):
        with pytest.raises(UnansweredQuestionError):
            await answer_bot_question("Does this look right?", {})


@pytest.mark.asyncio
async def test_accepts_affirmative_answer_when_reasoning_is_clean():
    with patch(
        "bot_tests.okta_one.conversation_answering.answerer.analyze_with_claude",
        new=AsyncMock(
            return_value={
                "suggested_answer": "Yes, please go ahead.",
                "confidence": 90,
                "reasoning": "The bot is asking for confirmation before proceeding.",
            }
        ),
    ):
        answer = await answer_bot_question("Does this look right?", {})
    assert answer == "Yes, please go ahead."


def test_heuristics_do_not_treat_generic_details_as_a_reason_question():
    # "details" used to be a reason-seeking trigger, so a name-change question
    # incorrectly returned the unrelated PTO "reason" field.
    assert generate_heuristic_answer(
        "I need two details to update your preferred name",
        {"reason": "Personal time off", "preferred_name": "Alex"},
    ) != "Personal time off"


def test_heuristics_do_not_fabricate_ungrounded_specifics():
    # No employee ID anywhere in context, and no prompt to fall back to restating
    # — must not invent a plausible-looking but fake ID.
    assert generate_heuristic_answer("What is your employee ID?", {}) is None


def test_heuristics_use_grounded_context_field():
    assert generate_heuristic_answer("What is your business title?", {"business_title": "SDET"}) == "SDET"


def test_heuristics_mine_prompt_for_email():
    answer = generate_heuristic_answer("What's your email?", {"prompt": "contact me at a.b@example.com please"})
    assert answer == "a.b@example.com"
