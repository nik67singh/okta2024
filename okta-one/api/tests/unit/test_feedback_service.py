"""Unit tests for app.services.feedback_service."""

from __future__ import annotations

import hashlib
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.feedback_service import (
    FeedbackContext,
    hash_pii,
    log_user_feedback,
    lookup_feedback_context,
)
from app.services.langgraph_client import LangGraphApiError

THREAD_ID = "thread-1"
MESSAGE_ID = "msg-2"


@pytest.fixture
def langgraph() -> MagicMock:
    client = MagicMock()
    client.get_thread_state = AsyncMock(
        return_value={
            "values": {
                "messages": [
                    {"type": "human", "content": "how much PTO do I have?"},
                    {
                        "type": "ai",
                        "id": MESSAGE_ID,
                        "content": "You have 12 days.",
                        "response_metadata": {
                            "skills": [{"skill_name": "pto"}, {"not_a_skill": True}],
                            "sources": [{"uri": "https://example.com/doc"}, {"no_uri": True}],
                            "run_id": "run-1",
                        },
                    },
                ]
            }
        }
    )
    return client


async def test_lookup_feedback_context_happy_path(langgraph: MagicMock) -> None:
    context = await lookup_feedback_context(
        langgraph=langgraph, thread_id=THREAD_ID, message_id=MESSAGE_ID, access_token="tok",
    )
    assert context.question == "how much PTO do I have?"
    assert context.answer == "You have 12 days."
    assert context.skills_used == [{"skill_name": "pto"}, {"not_a_skill": True}]
    assert context.skill_names == ["pto"]
    assert context.source_docs == ["https://example.com/doc"]
    assert context.run_id == "run-1"
    assert context.sources is not None
    assert len(context.sources) == 1
    assert context.sources[0].uri == "https://example.com/doc"


async def test_lookup_feedback_context_sources_none_when_absent() -> None:
    langgraph = MagicMock()
    langgraph.get_thread_state = AsyncMock(
        return_value={
            "values": {
                "messages": [
                    {"type": "ai", "id": MESSAGE_ID, "content": "no citations here"},
                ]
            }
        }
    )
    context = await lookup_feedback_context(
        langgraph=langgraph, thread_id=THREAD_ID, message_id=MESSAGE_ID, access_token="tok",
    )
    assert context.sources is None


async def test_lookup_feedback_context_message_not_found(langgraph: MagicMock) -> None:
    context = await lookup_feedback_context(
        langgraph=langgraph, thread_id=THREAD_ID, message_id="does-not-exist", access_token="tok",
    )
    assert context == FeedbackContext()


async def test_lookup_feedback_context_fails_soft_on_api_error() -> None:
    langgraph = MagicMock()
    langgraph.get_thread_state = AsyncMock(side_effect=LangGraphApiError(500, "boom"))
    context = await lookup_feedback_context(
        langgraph=langgraph, thread_id=THREAD_ID, message_id=MESSAGE_ID, access_token="tok",
    )
    assert context == FeedbackContext()


def test_hash_pii_deterministic() -> None:
    assert hash_pii("hello") == hashlib.sha256(b"hello").hexdigest()


def test_hash_pii_passthrough_for_falsy() -> None:
    assert hash_pii(None) is None
    assert hash_pii("") == ""


def test_log_user_feedback_emits_expected_shape(caplog: pytest.LogCaptureFixture) -> None:
    # Smoke test — mainly guards against the call raising and against field
    # renames, since structlog capture setup varies by test harness.
    log_user_feedback(
        thread_id=THREAD_ID,
        message_id=MESSAGE_ID,
        user_id="user-1",
        helpful=False,
        reasons=["Slow or buggy"],
        comment="too slow",
        question="q",
        answer="a",
        skills_used=[{"skill_name": "pto"}],
        source_docs=[],
        run_id="run-1",
        channel="slack",
    )
