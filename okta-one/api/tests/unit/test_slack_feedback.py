"""Unit tests for app.services.slack_feedback.SlackFeedbackHandler."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import fakeredis
import pytest

from app.core.config import get_settings
from app.services.slack_feedback import SlackFeedbackHandler
from app.services.slack_feedback_render import encode_feedback_private_metadata

USER_SUB = "00u-slack-user"
LGP_THREAD = "01a0b699-9cf9-7230-bc00-0ee885c007b1"
MESSAGE_ID = "msg-1"
CHANNEL_ID = "D123"
THREAD_TS = "1726790000.1"
MESSAGE_TS = "1726790000.2"
ENTERPRISE_ID = "E1"
SLACK_USER_ID = "U456"
ANSWER = "You have 12 days."


@pytest.fixture
def slack_client() -> MagicMock:
    client = MagicMock()
    client.post_message = AsyncMock(return_value={"ok": True})
    client.update_message = AsyncMock(return_value={"ok": True})
    client.open_view = AsyncMock(return_value={"ok": True})
    return client


@pytest.fixture
def slack_repo() -> MagicMock:
    repo = MagicMock()
    repo.get_user_sub = AsyncMock(return_value=USER_SUB)
    repo.get_lgp_thread_id = AsyncMock(return_value=LGP_THREAD)
    return repo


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
                        "content": ANSWER,
                        "response_metadata": {"skills": [], "sources": [], "run_id": "run-1"},
                    },
                ]
            }
        }
    )
    return client


@pytest.fixture
def auth_store() -> MagicMock:
    store = MagicMock()
    store.users.get = AsyncMock(
        return_value={"user": {"sub": USER_SUB, "email": "a@example.com"}, "token_ref_id": ""}
    )
    store.okta_tokens.ensure_fresh = AsyncMock(return_value="fresh-token")
    return store


@pytest.fixture
def feedback_repo() -> MagicMock:
    repo = MagicMock()
    repo.insert = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def handler(slack_client, slack_repo, langgraph, auth_store, feedback_repo) -> SlackFeedbackHandler:
    delegation = MagicMock()
    delegation.enabled = False
    registry = MagicMock()
    registry.__iter__ = lambda self: iter([])
    return SlackFeedbackHandler(
        slack_client=slack_client,
        slack_repo=slack_repo,
        langgraph=langgraph,
        auth_store=auth_store,
        okta_auth=MagicMock(),
        delegation=delegation,
        registry=registry,
        settings=get_settings(),
        redis_client=fakeredis.FakeRedis(),
        feedback_repo=feedback_repo,
    )


async def test_handle_thumbs_up_happy_path(handler, feedback_repo, slack_client) -> None:
    await handler.handle_thumbs_up(
        enterprise_id=ENTERPRISE_ID,
        channel_id=CHANNEL_ID,
        thread_ts=THREAD_TS,
        message_ts=MESSAGE_TS,
        clicking_slack_user_id=SLACK_USER_ID,
        message_id=MESSAGE_ID,
    )
    feedback_repo.insert.assert_awaited_once()
    kwargs = feedback_repo.insert.await_args.kwargs
    assert kwargs["helpful"] is True
    assert kwargs["reasons"] == []
    assert kwargs["thread_id"] == LGP_THREAD
    assert kwargs["message_id"] == MESSAGE_ID
    assert kwargs["channel"] == "slack"
    slack_client.update_message.assert_awaited_once()
    update_kwargs = slack_client.update_message.await_args.kwargs
    actions = next(b for b in update_kwargs["blocks"] if b["type"] == "actions")
    up, down = actions["elements"]
    assert up["text"]["text"] == "👍 ✓"
    assert up["style"] == "primary"
    assert down["text"]["text"] == "👎"
    assert "style" not in down


async def test_handle_thumbs_up_keeps_sources_in_the_update(handler, langgraph, slack_client) -> None:
    """Regression: a feedback-click re-render used to drop citations
    present on the original post entirely."""
    langgraph.get_thread_state = AsyncMock(
        return_value={
            "values": {
                "messages": [
                    {"type": "human", "content": "how much PTO do I have?"},
                    {
                        "type": "ai",
                        "id": MESSAGE_ID,
                        "content": ANSWER,
                        "response_metadata": {
                            "skills": [],
                            "sources": [{"uri": "https://example.com/doc", "title": "PTO Policy"}],
                            "run_id": "run-1",
                        },
                    },
                ]
            }
        }
    )
    await handler.handle_thumbs_up(
        enterprise_id=ENTERPRISE_ID,
        channel_id=CHANNEL_ID,
        thread_ts=THREAD_TS,
        message_ts=MESSAGE_TS,
        clicking_slack_user_id=SLACK_USER_ID,
        message_id=MESSAGE_ID,
    )
    blocks = slack_client.update_message.await_args.kwargs["blocks"]
    sources_block = next(b for b in blocks if b["type"] == "context" and "Sources" in b["elements"][0]["text"])
    assert "https://example.com/doc" in sources_block["elements"][0]["text"]


async def test_handle_thumbs_up_unauthorized_when_not_linked(handler, slack_repo, feedback_repo, slack_client) -> None:
    slack_repo.get_user_sub = AsyncMock(return_value=None)
    await handler.handle_thumbs_up(
        enterprise_id=ENTERPRISE_ID,
        channel_id=CHANNEL_ID,
        thread_ts=THREAD_TS,
        message_ts=MESSAGE_TS,
        clicking_slack_user_id=SLACK_USER_ID,
        message_id=MESSAGE_ID,
    )
    feedback_repo.insert.assert_not_awaited()
    slack_client.post_message.assert_awaited_once()
    assert "don't have an active request" in slack_client.post_message.await_args.kwargs["text"]


async def test_handle_thumbs_up_unauthorized_when_no_thread(handler, slack_repo, feedback_repo) -> None:
    slack_repo.get_lgp_thread_id = AsyncMock(return_value=None)
    await handler.handle_thumbs_up(
        enterprise_id=ENTERPRISE_ID,
        channel_id=CHANNEL_ID,
        thread_ts=THREAD_TS,
        message_ts=MESSAGE_TS,
        clicking_slack_user_id=SLACK_USER_ID,
        message_id=MESSAGE_ID,
    )
    feedback_repo.insert.assert_not_awaited()


async def test_handle_thumbs_up_without_feedback_repo_still_confirms(
    slack_client, slack_repo, langgraph, auth_store,
) -> None:
    delegation = MagicMock()
    delegation.enabled = False
    registry = MagicMock()
    registry.__iter__ = lambda self: iter([])
    handler = SlackFeedbackHandler(
        slack_client=slack_client,
        slack_repo=slack_repo,
        langgraph=langgraph,
        auth_store=auth_store,
        okta_auth=MagicMock(),
        delegation=delegation,
        registry=registry,
        settings=get_settings(),
        redis_client=fakeredis.FakeRedis(),
        feedback_repo=None,
    )
    await handler.handle_thumbs_up(
        enterprise_id=ENTERPRISE_ID,
        channel_id=CHANNEL_ID,
        thread_ts=THREAD_TS,
        message_ts=MESSAGE_TS,
        clicking_slack_user_id=SLACK_USER_ID,
        message_id=MESSAGE_ID,
    )
    slack_client.update_message.assert_awaited_once()


async def test_handle_open_feedback_modal_opens_view_with_callback_id(handler, slack_client) -> None:
    await handler.handle_open_feedback_modal(
        enterprise_id=ENTERPRISE_ID,
        channel_id=CHANNEL_ID,
        thread_ts=THREAD_TS,
        message_ts=MESSAGE_TS,
        clicking_slack_user_id=SLACK_USER_ID,
        message_id=MESSAGE_ID,
        trigger_id="trigger-1",
    )
    slack_client.open_view.assert_awaited_once()
    kwargs = slack_client.open_view.await_args.kwargs
    assert kwargs["trigger_id"] == "trigger-1"
    assert kwargs["view"]["callback_id"] == "feedback_modal"


async def test_handle_feedback_modal_submission_happy_path(handler, feedback_repo, slack_client) -> None:
    private_metadata = encode_feedback_private_metadata(
        channel_id=CHANNEL_ID, thread_ts=THREAD_TS, message_ts=MESSAGE_TS, message_id=MESSAGE_ID,
    )
    view = {
        "private_metadata": private_metadata,
        "state": {
            "values": {
                "feedback_reasons": {
                    "feedback_reasons": {"selected_options": [{"value": "Slow or buggy"}]}
                },
                "feedback_comment": {"feedback_comment": {"value": "too slow"}},
            }
        },
    }
    await handler.handle_feedback_modal_submission(
        enterprise_id=ENTERPRISE_ID, view=view, clicking_slack_user_id=SLACK_USER_ID,
    )
    feedback_repo.insert.assert_awaited_once()
    kwargs = feedback_repo.insert.await_args.kwargs
    assert kwargs["helpful"] is False
    assert kwargs["reasons"] == ["Slow or buggy"]
    assert kwargs["comment"] == "too slow"
    update_kwargs = slack_client.update_message.await_args.kwargs
    actions = next(b for b in update_kwargs["blocks"] if b["type"] == "actions")
    up, down = actions["elements"]
    assert "style" not in up
    assert down["text"]["text"] == "👎 ✓"
    assert down["style"] == "danger"


async def test_handle_feedback_modal_submission_malformed_metadata(handler, feedback_repo) -> None:
    view = {"private_metadata": "{not json", "state": {"values": {}}}
    await handler.handle_feedback_modal_submission(
        enterprise_id=ENTERPRISE_ID, view=view, clicking_slack_user_id=SLACK_USER_ID,
    )
    feedback_repo.insert.assert_not_awaited()
