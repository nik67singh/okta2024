"""Unit tests for app.services.slack_hitl.SlackHitlHandler."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import fakeredis
import pytest

from app.core.config import get_settings
from app.services.langgraph_client import LangGraphApiError
from app.services.slack_form_lock import get_form_pause, mark_form_pause
from app.services.slack_hitl import SlackHitlHandler

USER_SUB = "00u-slack-user"
LGP_THREAD = "01a0b699-9cf9-7230-bc00-0ee885c007b1"

DECISION = {
    "enterprise_id": "E1",
    "channel_id": "D123",
    "thread_ts": "1726790000.1",
    "card_message_ts": "1726790005.1",
    "clicking_slack_user_id": "U456",
    "decision": "approve",
}

_PAUSED_STATE = {
    "tasks": [
        {
            "interrupts": [
                {"value": {"type": "tool_approval", "decisions": ["approve", "reject"]}}
            ]
        }
    ]
}
_UNPAUSED_STATE = {"tasks": []}


@pytest.fixture
def slack_client() -> MagicMock:
    client = MagicMock()
    client.post_message = AsyncMock(return_value={"ok": True})
    client.update_message = AsyncMock(return_value={"ok": True})
    client.set_session_status = AsyncMock(return_value={"ok": True})
    client.open_view = AsyncMock(return_value={"ok": True, "view": {"id": "V1"}})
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
    client.get_thread_state = AsyncMock(return_value=_PAUSED_STATE)
    client.wait_run_streamed = AsyncMock(
        return_value=({"message": "Done — I filed the case."}, {})
    )
    return client


@pytest.fixture
def auth_store() -> MagicMock:
    store = MagicMock()
    store.users.get = AsyncMock(return_value={"user": {"sub": USER_SUB}, "token_ref_id": ""})
    store.okta_tokens.ensure_fresh = AsyncMock(return_value="fresh-token")
    return store


@pytest.fixture
def thread_lock() -> MagicMock:
    lock = MagicMock()
    lock.try_lock.return_value = "lock-token"
    lock.unlock.return_value = True
    return lock


@pytest.fixture
def redis_client() -> fakeredis.FakeRedis:
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture
def handler(
    slack_client, slack_repo, langgraph, auth_store, thread_lock, redis_client,
) -> SlackHitlHandler:
    delegation = MagicMock()
    delegation.enabled = False
    registry = MagicMock()
    registry.__iter__ = lambda self: iter([])
    return SlackHitlHandler(
        slack_client=slack_client,
        slack_repo=slack_repo,
        langgraph=langgraph,
        auth_store=auth_store,
        okta_auth=MagicMock(),
        delegation=delegation,
        registry=registry,
        settings=get_settings(),
        redis_client=redis_client,
        thread_lock=thread_lock,
    )


def _statuses(slack_client) -> list[str]:
    return [c.kwargs["status"] for c in slack_client.set_session_status.await_args_list]


# ---------------------------------------------------------------------------
# Happy path — approve / reject
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_approve_resumes_with_message_approve(handler, langgraph) -> None:
    await handler.handle_decision(**DECISION)
    langgraph.wait_run_streamed.assert_awaited_once()
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {"message": "approve"}


@pytest.mark.asyncio
async def test_reject_resumes_with_message_reject(handler, langgraph) -> None:
    await handler.handle_decision(**{**DECISION, "decision": "reject"})
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {"message": "reject"}


@pytest.mark.asyncio
async def test_resume_posts_the_reply(handler, slack_client, langgraph) -> None:
    langgraph.get_thread_state.side_effect = [_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_decision(**DECISION)
    assert slack_client.post_message.await_args.kwargs["text"] == "Done — I filed the case."


@pytest.mark.asyncio
async def test_resume_reply_fallback_text_is_escaped(handler, slack_client, langgraph) -> None:
    """The top-level ``text`` is Slack's notification fallback and is parsed as mrkdwn, so a
    hostile model reply must be escaped there as well as in the blocks."""
    langgraph.get_thread_state.side_effect = [_PAUSED_STATE, _UNPAUSED_STATE]
    langgraph.wait_run_streamed.return_value = ({"message": "ping <!channel> <@U0EVIL>"}, {})
    await handler.handle_decision(**DECISION)

    kwargs = slack_client.post_message.await_args.kwargs
    assert kwargs["text"] == "ping &lt;!channel&gt; &lt;@U0EVIL&gt;"
    assert "<!channel>" not in str(kwargs["blocks"])


@pytest.mark.asyncio
async def test_resume_reply_includes_sources_and_feedback_buttons(
    handler, slack_client, langgraph
) -> None:
    """Regression: a button-click resume used to post the bare answer text
    only, via ``_extract_reply`` discarding the AI message object — dropping
    both citations and the thumbs up/down buttons the normal flow attaches."""
    langgraph.get_thread_state.side_effect = [_PAUSED_STATE, _UNPAUSED_STATE]
    langgraph.wait_run_streamed.return_value = (
        {
            "messages": [
                {
                    "type": "ai",
                    "id": "msg-resume-1",
                    "content": "Done — I filed the case.",
                    "response_metadata": {"sources": [{"uri": "https://a", "title": "A"}]},
                }
            ]
        },
        {},
    )
    await handler.handle_decision(**DECISION)

    blocks = slack_client.post_message.await_args.kwargs["blocks"]
    sources_block = next(b for b in blocks if b.get("type") == "context")
    assert "https://a" in sources_block["elements"][0]["text"]
    actions_block = next(b for b in blocks if b.get("type") == "actions")
    assert any(el["value"] == "msg-resume-1" for el in actions_block["elements"])


@pytest.mark.asyncio
async def test_resume_reply_with_flat_message_has_no_sources_or_feedback(
    handler, slack_client, langgraph
) -> None:
    """Baseline: the flat ``{"message": ...}`` shape carries no AI message
    object, so neither sources nor feedback buttons are attached — same as
    before this fix, just no longer because of a discarded message object."""
    langgraph.get_thread_state.side_effect = [_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_decision(**DECISION)

    blocks = slack_client.post_message.await_args.kwargs["blocks"]
    assert all(b.get("type") not in ("context", "actions") for b in blocks)


@pytest.mark.asyncio
async def test_resume_on_a_chained_pause_posts_only_the_next_card(
    handler, slack_client, langgraph
) -> None:
    """A resume that pauses again before producing a real answer must not
    post the resolved control prompt (hitl_kind-marked, the latest AI
    message in the resume response) as a reply — it is stale text left over
    from the pause that was just resolved, not a new answer. Only the next
    pause's card should be posted, same as the non-resume stream path."""
    next_payload = {"type": "ask_user", "question": "One more thing? <!channel>"}
    langgraph.get_thread_state.side_effect = [
        _PAUSED_STATE,
        {"tasks": [{"interrupts": [{"value": next_payload}]}]},
    ]
    langgraph.wait_run_streamed.return_value = (
        {
            "messages": [
                {
                    "type": "ai",
                    "id": "msg-control-1",
                    "content": "I'd like to take this action on your behalf.",
                    "response_metadata": {"hitl_kind": "tool_approval"},
                },
                {"type": "human", "content": "approve"},
            ]
        },
        {},
    )
    await handler.handle_decision(**DECISION)

    slack_client.post_message.assert_awaited_once()
    kwargs = slack_client.post_message.await_args.kwargs
    # The fallback `text` is escaped, so the pause prompt cannot ping from there either.
    assert kwargs["text"] == "One more thing? &lt;!channel&gt;"
    assert "<!channel>" not in str(kwargs["blocks"])


@pytest.mark.asyncio
async def test_resume_reply_with_a_table_renders_as_a_fields_block(
    handler, slack_client, langgraph
) -> None:
    langgraph.get_thread_state.side_effect = [_PAUSED_STATE, _UNPAUSED_STATE]
    langgraph.wait_run_streamed.return_value = (
        {"message": "| Field | Details |\n|---|---|\n| Amount | $500 |"},
        {},
    )
    await handler.handle_decision(**DECISION)

    blocks = slack_client.post_message.await_args.kwargs["blocks"]
    assert blocks[0]["fields"] == [{"type": "mrkdwn", "text": "*Amount*\n$500"}]


@pytest.mark.asyncio
async def test_resume_updates_the_card_in_place(handler, slack_client) -> None:
    await handler.handle_decision(**DECISION)
    slack_client.update_message.assert_awaited_once()
    kwargs = slack_client.update_message.await_args.kwargs
    assert kwargs["channel"] == "D123"
    assert kwargs["ts"] == "1726790005.1"
    assert kwargs["text"] == "Submit — <@U456> approved this action"


@pytest.mark.asyncio
async def test_cancel_card_note_says_not_approved(handler, slack_client) -> None:
    await handler.handle_decision(**{**DECISION, "decision": "reject"})
    assert (
        slack_client.update_message.await_args.kwargs["text"]
        == "Cancel — <@U456> did not approve this action"
    )


@pytest.mark.asyncio
async def test_resume_sets_processing_then_active(handler, slack_client, langgraph) -> None:
    langgraph.get_thread_state.side_effect = [_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_decision(**DECISION)
    assert _statuses(slack_client) == ["processing", "active"]


# ---------------------------------------------------------------------------
# Ownership — only the bound Slack user may decide
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_unlinked_clicker_is_rejected(handler, slack_repo, langgraph, slack_client) -> None:
    slack_repo.get_user_sub.return_value = None
    await handler.handle_decision(**DECISION)

    langgraph.wait_run_streamed.assert_not_awaited()
    assert "don't have an active request" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_clicker_with_no_mapped_thread_is_rejected(
    handler, slack_repo, langgraph, slack_client
) -> None:
    """A non-owner's own user_sub resolves, but not to this Slack thread."""
    slack_repo.get_lgp_thread_id.return_value = None
    await handler.handle_decision(**DECISION)

    langgraph.wait_run_streamed.assert_not_awaited()
    assert "don't have an active request" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_ownership_check_scopes_lookup_to_the_clicker(handler, slack_repo) -> None:
    await handler.handle_decision(**DECISION)
    assert slack_repo.get_lgp_thread_id.await_args.kwargs["user_sub"] == USER_SUB
    assert slack_repo.get_user_sub.await_args.kwargs["slack_user_id"] == "U456"


# ---------------------------------------------------------------------------
# Double-click / contention protection
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_lock_contention_tells_the_user_and_skips_resume(
    handler, thread_lock, langgraph, slack_client
) -> None:
    thread_lock.try_lock.return_value = None
    await handler.handle_decision(**DECISION)

    langgraph.wait_run_streamed.assert_not_awaited()
    thread_lock.unlock.assert_not_called()
    assert "already acting" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_lock_taken_and_released_on_the_lgp_thread_id(handler, thread_lock) -> None:
    await handler.handle_decision(**DECISION)
    thread_lock.try_lock.assert_called_once_with(LGP_THREAD)
    thread_lock.unlock.assert_called_once_with(LGP_THREAD, "lock-token")


@pytest.mark.asyncio
async def test_lock_released_even_when_resume_fails(handler, thread_lock, langgraph) -> None:
    langgraph.wait_run_streamed.side_effect = LangGraphApiError(500, "boom")
    await handler.handle_decision(**DECISION)
    thread_lock.unlock.assert_called_once_with(LGP_THREAD, "lock-token")


@pytest.mark.asyncio
async def test_stale_card_already_resolved_is_a_noop(
    handler, langgraph, slack_client
) -> None:
    """A second click after the thread already resumed must not resume twice."""
    langgraph.get_thread_state.return_value = _UNPAUSED_STATE
    await handler.handle_decision(**DECISION)

    langgraph.wait_run_streamed.assert_not_awaited()
    assert "Already resolved" in slack_client.update_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_tool_call_id_mismatch_is_treated_as_already_resolved(
    handler, langgraph, slack_client
) -> None:
    """The thread is still paused, but on a DIFFERENT interrupt than the one
    this card's button was built for — a legitimate stale click (the thread
    moved on since this card was posted), not an error, so it must not
    resume THIS decision against that other interrupt."""
    langgraph.get_thread_state.return_value = {
        "tasks": [
            {"interrupts": [{"value": {
                "type": "tool_approval", "tool_call_id": "call_other", "decisions": ["approve", "reject"],
            }}]}
        ]
    }
    await handler.handle_decision(**{**DECISION, "expected_tool_call_id": "call_1"})

    langgraph.wait_run_streamed.assert_not_awaited()
    assert "Already resolved" in slack_client.update_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_matching_tool_call_id_resumes_normally(handler, langgraph) -> None:
    langgraph.get_thread_state.return_value = {
        "tasks": [
            {"interrupts": [{"value": {
                "type": "tool_approval", "tool_call_id": "call_1", "decisions": ["approve", "reject"],
            }}]}
        ]
    }
    await handler.handle_decision(**{**DECISION, "expected_tool_call_id": "call_1"})
    langgraph.wait_run_streamed.assert_awaited_once()


@pytest.mark.asyncio
async def test_no_expected_tool_call_id_accepts_whatever_is_paused(handler, langgraph) -> None:
    """A click whose card predates this field (expected_tool_call_id="")
    must not be rejected just because the live interrupt now carries one."""
    langgraph.get_thread_state.return_value = {
        "tasks": [
            {"interrupts": [{"value": {
                "type": "tool_approval", "tool_call_id": "call_1", "decisions": ["approve", "reject"],
            }}]}
        ]
    }
    await handler.handle_decision(**DECISION)
    langgraph.wait_run_streamed.assert_awaited_once()


# ---------------------------------------------------------------------------
# Chained multi-HITL pause
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_still_paused_after_resume_posts_next_card(
    handler, langgraph, slack_client
) -> None:
    next_payload = {"type": "tool_approval", "decisions": ["approve", "reject"], "prompt": "Second one?"}
    langgraph.get_thread_state.side_effect = [
        _PAUSED_STATE,
        {"tasks": [{"interrupts": [{"value": next_payload}]}]},
    ]
    await handler.handle_decision(**DECISION)

    # Only the next card is posted — a stale reply from the resume response
    # must not also be posted, since the thread paused again before
    # producing a real answer.
    slack_client.post_message.assert_awaited_once()
    assert slack_client.post_message.await_args.kwargs["text"] == "Second one?"
    assert slack_client.post_message.await_args.kwargs["blocks"] is not None


@pytest.mark.asyncio
async def test_still_paused_after_resume_sets_status_suspended(
    handler, langgraph, slack_client
) -> None:
    next_payload = {"type": "ask_user", "question": "Which env?"}
    langgraph.get_thread_state.side_effect = [
        _PAUSED_STATE,
        {"tasks": [{"interrupts": [{"value": next_payload}]}]},
    ]
    await handler.handle_decision(**DECISION)
    assert _statuses(slack_client) == ["processing", "suspended"]


# ---------------------------------------------------------------------------
# Error surfaces
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_upstream_error_is_generic_and_status_reset(
    handler, langgraph, slack_client
) -> None:
    langgraph.wait_run_streamed.side_effect = LangGraphApiError(500, "traceback: secrets")
    await handler.handle_decision(**DECISION)

    text = slack_client.post_message.await_args.kwargs["text"]
    assert "traceback" not in text
    assert _statuses(slack_client)[-1] == "active"


@pytest.mark.asyncio
async def test_upstream_error_restores_the_cards_buttons(
    handler, langgraph, slack_client
) -> None:
    """The buttons were stripped before the resume was attempted — on
    failure the thread is still paused on the same interrupt, so the card
    must get its buttons back rather than being left dead with nothing to
    retry."""
    langgraph.wait_run_streamed.side_effect = LangGraphApiError(500, "upstream exploded")
    await handler.handle_decision(**DECISION)

    last_update = slack_client.update_message.await_args_list[-1]
    assert last_update.kwargs["ts"] == DECISION["card_message_ts"]
    actions_block = next(
        b for b in last_update.kwargs["blocks"] if b.get("type") == "actions"
    )
    assert [b["value"] for b in actions_block["elements"]] == ["approve", "reject"]


@pytest.mark.asyncio
async def test_restored_card_fallback_text_is_escaped(handler, langgraph, slack_client) -> None:
    hostile = {
        "type": "tool_approval",
        "decisions": ["approve", "reject"],
        "prompt": "Approve <!channel> <@U0EVIL>?",
    }
    langgraph.get_thread_state.return_value = {"tasks": [{"interrupts": [{"value": hostile}]}]}
    langgraph.wait_run_streamed.side_effect = LangGraphApiError(500, "upstream exploded")
    await handler.handle_decision(**DECISION)

    last_update = slack_client.update_message.await_args_list[-1].kwargs
    assert last_update["text"] == "Approve &lt;!channel&gt; &lt;@U0EVIL&gt;?"
    assert "<!channel>" not in str(last_update["blocks"])


@pytest.mark.asyncio
async def test_resume_failure_restore_is_best_effort(
    handler, langgraph, slack_client
) -> None:
    """A failed restore attempt must not mask the original resume failure —
    handle_decision must still complete (never raise) and still reset
    status, same as any other upstream failure."""
    langgraph.wait_run_streamed.side_effect = LangGraphApiError(500, "upstream exploded")
    slack_client.update_message.side_effect = RuntimeError("slack down")
    await handler.handle_decision(**DECISION)

    assert _statuses(slack_client)[-1] == "active"


@pytest.mark.asyncio
async def test_expired_user_record_tells_user_to_reconnect(
    handler, auth_store, langgraph, slack_client
) -> None:
    auth_store.users.get.return_value = None
    await handler.handle_decision(**DECISION)

    langgraph.wait_run_streamed.assert_not_awaited()
    assert "expired" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_unrecognized_decision_is_ignored(handler, langgraph, slack_repo) -> None:
    await handler.handle_decision(**{**DECISION, "decision": "respond"})
    slack_repo.get_user_sub.assert_not_awaited()
    langgraph.wait_run_streamed.assert_not_awaited()


@pytest.mark.asyncio
async def test_handle_decision_never_raises(handler, slack_repo) -> None:
    slack_repo.get_user_sub.side_effect = RuntimeError("db down")
    await handler.handle_decision(**DECISION)


# ---------------------------------------------------------------------------
# handle_open_form_modal — "Fill out form" button click
# ---------------------------------------------------------------------------

_ASK_USER_FORM = {
    "title": "A few more details",
    "fields": [
        {
            "id": "q1",
            "component_type": "select",
            "label": "Issue type",
            "required": True,
            "options": [{"label": "Hardware Issue", "value": "hardware_issue"}],
        }
    ],
}

_ASK_USER_PAUSED_STATE = {
    "tasks": [
        {
            "interrupts": [
                {
                    "value": {
                        "type": "ask_user",
                        "tool_call_id": "call_ask_1",
                        "question": "Which env?",
                        "form": _ASK_USER_FORM,
                    }
                }
            ]
        }
    ]
}

OPEN_MODAL = {
    "enterprise_id": "E1",
    "channel_id": "D123",
    "thread_ts": "1726790000.1",
    "card_message_ts": "1726790005.1",
    "clicking_slack_user_id": "U456",
    "trigger_id": "T999",
}


@pytest.mark.asyncio
async def test_open_form_modal_calls_views_open_with_trigger_id(
    handler, langgraph, slack_client
) -> None:
    langgraph.get_thread_state.return_value = _ASK_USER_PAUSED_STATE
    await handler.handle_open_form_modal(**OPEN_MODAL)
    slack_client.open_view.assert_awaited_once()
    assert slack_client.open_view.await_args.kwargs["trigger_id"] == "T999"


@pytest.mark.asyncio
async def test_open_form_modal_view_has_one_block_per_form_field(
    handler, langgraph, slack_client
) -> None:
    langgraph.get_thread_state.return_value = _ASK_USER_PAUSED_STATE
    await handler.handle_open_form_modal(**OPEN_MODAL)
    view = slack_client.open_view.await_args.kwargs["view"]
    assert [b["block_id"] for b in view["blocks"]] == ["q1"]


@pytest.mark.asyncio
async def test_open_form_modal_private_metadata_carries_thread_location(
    handler, langgraph, slack_client
) -> None:
    langgraph.get_thread_state.return_value = _ASK_USER_PAUSED_STATE
    await handler.handle_open_form_modal(**OPEN_MODAL)
    view = slack_client.open_view.await_args.kwargs["view"]
    metadata = json.loads(view["private_metadata"])
    assert metadata == {
        "channel_id": "D123",
        "thread_ts": "1726790000.1",
        "card_message_ts": "1726790005.1",
        "tool_call_id": "call_ask_1",
    }


@pytest.mark.asyncio
async def test_open_form_modal_ownership_scoped_to_the_clicker(handler, slack_repo) -> None:
    await handler.handle_open_form_modal(**OPEN_MODAL)
    assert slack_repo.get_lgp_thread_id.await_args.kwargs["user_sub"] == USER_SUB
    assert slack_repo.get_user_sub.await_args.kwargs["slack_user_id"] == "U456"


@pytest.mark.asyncio
async def test_open_form_modal_non_owner_click_is_rejected(
    handler, slack_repo, slack_client
) -> None:
    slack_repo.get_lgp_thread_id.return_value = None
    await handler.handle_open_form_modal(**OPEN_MODAL)
    slack_client.open_view.assert_not_awaited()
    assert "don't have an active request" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_open_form_modal_stale_pause_already_resolved_is_a_noop(
    handler, langgraph, slack_client
) -> None:
    langgraph.get_thread_state.return_value = _UNPAUSED_STATE
    await handler.handle_open_form_modal(**OPEN_MODAL)
    slack_client.open_view.assert_not_awaited()
    assert "Already resolved" in slack_client.update_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_open_form_modal_does_not_take_the_thread_lock(
    handler, thread_lock, langgraph, slack_client
) -> None:
    """Opening a modal never touches the graph — no resume happens here — so
    it must not contend with an in-flight run the way a resume would."""
    langgraph.get_thread_state.return_value = _ASK_USER_PAUSED_STATE
    await handler.handle_open_form_modal(**OPEN_MODAL)
    thread_lock.try_lock.assert_not_called()


@pytest.mark.asyncio
async def test_handle_open_form_modal_never_raises(handler, slack_repo) -> None:
    slack_repo.get_user_sub.side_effect = RuntimeError("db down")
    await handler.handle_open_form_modal(**OPEN_MODAL)


@pytest.mark.asyncio
async def test_open_form_modal_stale_pause_clears_the_tracked_form_pause(
    handler, langgraph, redis_client,
) -> None:
    mark_form_pause(
        redis_client,
        channel_id=OPEN_MODAL["channel_id"],
        thread_ts=OPEN_MODAL["thread_ts"],
        card_message_ts=OPEN_MODAL["card_message_ts"],
    )
    langgraph.get_thread_state.return_value = _UNPAUSED_STATE
    await handler.handle_open_form_modal(**OPEN_MODAL)
    assert get_form_pause(
        redis_client, channel_id=OPEN_MODAL["channel_id"], thread_ts=OPEN_MODAL["thread_ts"],
    ) is None


@pytest.mark.asyncio
async def test_open_form_modal_empty_form_clears_the_tracked_form_pause(
    handler, langgraph, redis_client,
) -> None:
    mark_form_pause(
        redis_client,
        channel_id=OPEN_MODAL["channel_id"],
        thread_ts=OPEN_MODAL["thread_ts"],
        card_message_ts=OPEN_MODAL["card_message_ts"],
    )
    langgraph.get_thread_state.return_value = {
        "tasks": [{"interrupts": [{"value": {"type": "ask_user", "form": {"fields": []}}}]}]
    }
    await handler.handle_open_form_modal(**OPEN_MODAL)
    assert get_form_pause(
        redis_client, channel_id=OPEN_MODAL["channel_id"], thread_ts=OPEN_MODAL["thread_ts"],
    ) is None


# ---------------------------------------------------------------------------
# handle_form_modal_submission / handle_form_modal_closed
# ---------------------------------------------------------------------------

_MODAL_VIEW = {
    "private_metadata": (
        '{"channel_id": "D123", "thread_ts": "1726790000.1", '
        '"card_message_ts": "1726790005.1"}'
    ),
    "state": {"values": {"q1": {"q1": {"selected_option": {"value": "hardware_issue"}}}}},
}

SUBMIT = {
    "enterprise_id": "E1",
    "view": _MODAL_VIEW,
    "clicking_slack_user_id": "U456",
}


@pytest.mark.asyncio
async def test_submission_resumes_with_form_values(handler, langgraph) -> None:
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_form_modal_submission(**SUBMIT)
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {
        "form_values": {"q1": "hardware_issue"}
    }


@pytest.mark.asyncio
async def test_submission_with_multiple_fields_resumes_with_all_of_them(
    handler, langgraph, slack_client
) -> None:
    form = {
        "fields": [
            {"id": "q1", "component_type": "select", "label": "L1",
             "options": [{"label": "Hardware", "value": "hardware_issue"}]},
            {"id": "q2", "component_type": "input_text", "label": "L<2>"},
        ]
    }
    paused_state = {
        "tasks": [{"interrupts": [{"value": {"type": "ask_user", "form": form}}]}]
    }
    view = {
        "private_metadata": _MODAL_VIEW["private_metadata"],
        "state": {
            "values": {
                "q1": {"q1": {"selected_option": {"value": "hardware_issue"}}},
                "q2": {"q2": {"value": "It won't boot <@U123> <https://x.io|click> & co"}},
            }
        },
    }
    langgraph.get_thread_state.side_effect = [paused_state, _UNPAUSED_STATE]
    await handler.handle_form_modal_submission(**{**SUBMIT, "view": view})
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {
        "form_values": {
            "q1": "hardware_issue",
            "q2": "It won't boot <@U123> <https://x.io|click> & co",
        }
    }
    # Typed text and labels must not become live Slack mentions/links in the recap.
    summary = slack_client.update_message.await_args.kwargs["text"]
    assert "*L&lt;2&gt;:* It won't boot &lt;@U123&gt; &lt;https://x.io|click&gt; &amp; co" in summary
    assert "<@U123>" not in summary


@pytest.mark.asyncio
async def test_submission_reply_includes_sources_and_feedback_buttons(
    handler, langgraph, slack_client
) -> None:
    """Regression: a modal-submit resume used to post the bare answer text
    only, via ``_extract_reply`` discarding the AI message object — dropping
    both citations and the thumbs up/down buttons the normal flow attaches."""
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    langgraph.wait_run_streamed.return_value = (
        {
            "messages": [
                {
                    "type": "ai",
                    "id": "msg-resume-2",
                    "content": "Done — I filed the case.",
                    "response_metadata": {"sources": [{"uri": "https://a", "title": "A"}]},
                }
            ]
        },
        {},
    )
    await handler.handle_form_modal_submission(**SUBMIT)

    blocks = slack_client.post_message.await_args.kwargs["blocks"]
    sources_block = next(b for b in blocks if b.get("type") == "context")
    assert "https://a" in sources_block["elements"][0]["text"]


@pytest.mark.asyncio
async def test_submission_on_a_chained_pause_posts_only_the_next_card(
    handler, langgraph, slack_client
) -> None:
    """A modal-submit resume that pauses again before producing a real
    answer must not post the resolved control prompt (hitl_kind-marked,
    the latest AI message in the resume response) as a reply — only the
    next pause's card should be posted."""
    next_payload = {"type": "tool_approval", "decisions": ["approve", "reject"], "prompt": "Approve this?"}
    langgraph.get_thread_state.side_effect = [
        _ASK_USER_PAUSED_STATE,
        {"tasks": [{"interrupts": [{"value": next_payload}]}]},
    ]
    langgraph.wait_run_streamed.return_value = (
        {
            "messages": [
                {
                    "type": "ai",
                    "id": "msg-control-1",
                    "content": "What type of issue?",
                    "response_metadata": {"hitl_kind": "ask_user"},
                },
                {"type": "human", "content": "hardware"},
            ]
        },
        {},
    )
    await handler.handle_form_modal_submission(**SUBMIT)

    slack_client.post_message.assert_awaited_once()
    assert slack_client.post_message.await_args.kwargs["text"] == "Approve this?"


@pytest.mark.asyncio
async def test_closed_resumes_with_the_cancel_bridge_word(handler, langgraph) -> None:
    """Matches _handle_ask_user's _CANCEL_WORDS check in human_input.py."""
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_form_modal_closed(**{**SUBMIT})
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {"message": "cancel"}


@pytest.mark.asyncio
async def test_closed_does_not_read_the_view_state(handler, langgraph) -> None:
    """Even if the view carries filled-in values, closing must not submit them."""
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_form_modal_closed(**SUBMIT)
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {"message": "cancel"}


@pytest.mark.asyncio
async def test_submission_updates_the_card_with_the_answer(
    handler, langgraph, slack_client
) -> None:
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_form_modal_submission(**SUBMIT)
    kwargs = slack_client.update_message.await_args.kwargs
    summary = kwargs["blocks"][0]["text"]["text"]
    assert "Submitted summary" in summary
    assert "Issue type:* Hardware Issue" in summary
    assert "Continuing" not in kwargs["text"]
    assert len(kwargs["blocks"]) == 1
    assert kwargs["blocks"][0]["expand"] is True


@pytest.mark.asyncio
async def test_blank_submission_still_shows_the_summary_with_none_per_field(
    handler, langgraph, slack_client
) -> None:
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    view = {"private_metadata": _MODAL_VIEW["private_metadata"], "state": {"values": {}}}
    await handler.handle_form_modal_submission(**{**SUBMIT, "view": view})
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {"form_values": {}}
    kwargs = slack_client.update_message.await_args.kwargs
    assert "Submitted summary" in kwargs["text"]
    assert "Issue type:* None" in kwargs["text"]


@pytest.mark.asyncio
async def test_closed_updates_the_card_as_cancelled(handler, langgraph, slack_client) -> None:
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_form_modal_closed(**SUBMIT)
    assert "Cancelled" in slack_client.update_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_submission_resume_failure_restores_the_fill_out_form_button(
    handler, langgraph, slack_client,
) -> None:
    """The card lost its button (and the form-pause flag was cleared)
    before the resume was attempted — on failure both must come back so
    the user has something to retry with."""
    langgraph.get_thread_state.return_value = _ASK_USER_PAUSED_STATE
    langgraph.wait_run_streamed.side_effect = LangGraphApiError(500, "upstream exploded")
    await handler.handle_form_modal_submission(**SUBMIT)

    last_update = slack_client.update_message.await_args_list[-1]
    assert last_update.kwargs["ts"] == "1726790005.1"
    action_ids = {
        el["action_id"]
        for b in last_update.kwargs["blocks"]
        if b.get("type") == "actions"
        for el in b["elements"]
    }
    assert action_ids == {"hitl_ask_user_open_modal"}


@pytest.mark.asyncio
async def test_submission_resume_failure_re_marks_the_form_pause(
    handler, langgraph, redis_client,
) -> None:
    langgraph.get_thread_state.return_value = _ASK_USER_PAUSED_STATE
    langgraph.wait_run_streamed.side_effect = LangGraphApiError(500, "upstream exploded")
    await handler.handle_form_modal_submission(**SUBMIT)

    pause = get_form_pause(redis_client, channel_id="D123", thread_ts="1726790000.1")
    assert pause is not None


@pytest.mark.asyncio
async def test_submission_resume_failure_never_raises(handler, langgraph) -> None:
    langgraph.get_thread_state.return_value = _ASK_USER_PAUSED_STATE
    langgraph.wait_run_streamed.side_effect = LangGraphApiError(500, "upstream exploded")
    await handler.handle_form_modal_submission(**SUBMIT)


@pytest.mark.asyncio
async def test_submission_missing_private_metadata_is_ignored(handler, langgraph) -> None:
    await handler.handle_form_modal_submission(**{**SUBMIT, "view": {}})
    langgraph.wait_run_streamed.assert_not_awaited()


@pytest.mark.asyncio
async def test_submission_ownership_scoped_to_the_clicker(handler, slack_repo) -> None:
    await handler.handle_form_modal_submission(**SUBMIT)
    assert slack_repo.get_lgp_thread_id.await_args.kwargs["user_sub"] == USER_SUB
    assert slack_repo.get_user_sub.await_args.kwargs["slack_user_id"] == "U456"


@pytest.mark.asyncio
async def test_submission_non_owner_click_is_rejected(
    handler, slack_repo, langgraph, slack_client
) -> None:
    slack_repo.get_lgp_thread_id.return_value = None
    await handler.handle_form_modal_submission(**SUBMIT)
    langgraph.wait_run_streamed.assert_not_awaited()
    assert "don't have an active request" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_submission_lock_contention_tells_the_user(
    handler, thread_lock, langgraph, slack_client
) -> None:
    thread_lock.try_lock.return_value = None
    await handler.handle_form_modal_submission(**SUBMIT)
    langgraph.wait_run_streamed.assert_not_awaited()
    assert "already acting" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_submission_stale_pause_already_resolved_is_a_noop(
    handler, langgraph, slack_client
) -> None:
    langgraph.get_thread_state.return_value = _UNPAUSED_STATE
    await handler.handle_form_modal_submission(**SUBMIT)
    langgraph.wait_run_streamed.assert_not_awaited()
    assert "Already resolved" in slack_client.update_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_submission_tool_call_id_mismatch_is_treated_as_already_resolved(
    handler, langgraph, slack_client
) -> None:
    """The modal was opened for one pause; by submit time the thread has
    moved on to a different one — must not resume the new pause with this
    stale modal's answers."""
    view = {
        "private_metadata": (
            '{"channel_id": "D123", "thread_ts": "1726790000.1", '
            '"card_message_ts": "1726790005.1", "tool_call_id": "call_stale"}'
        ),
        "state": {"values": {"q1": {"q1": {"selected_option": {"value": "hardware_issue"}}}}},
    }
    langgraph.get_thread_state.return_value = _ASK_USER_PAUSED_STATE  # carries "call_ask_1"
    await handler.handle_form_modal_submission(**{**SUBMIT, "view": view})

    langgraph.wait_run_streamed.assert_not_awaited()
    assert "Already resolved" in slack_client.update_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_submission_matching_tool_call_id_resumes_normally(handler, langgraph) -> None:
    view = {
        "private_metadata": (
            '{"channel_id": "D123", "thread_ts": "1726790000.1", '
            '"card_message_ts": "1726790005.1", "tool_call_id": "call_ask_1"}'
        ),
        "state": {"values": {"q1": {"q1": {"selected_option": {"value": "hardware_issue"}}}}},
    }
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_form_modal_submission(**{**SUBMIT, "view": view})
    langgraph.wait_run_streamed.assert_awaited_once()


@pytest.mark.asyncio
async def test_submission_lock_taken_and_released_on_the_lgp_thread_id(
    handler, thread_lock, langgraph
) -> None:
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_form_modal_submission(**SUBMIT)
    thread_lock.try_lock.assert_called_once_with(LGP_THREAD)
    thread_lock.unlock.assert_called_once_with(LGP_THREAD, "lock-token")


@pytest.mark.asyncio
async def test_handle_form_modal_submission_never_raises(handler, slack_repo) -> None:
    slack_repo.get_user_sub.side_effect = RuntimeError("db down")
    await handler.handle_form_modal_submission(**SUBMIT)


@pytest.mark.asyncio
async def test_handle_form_modal_closed_never_raises(handler, slack_repo) -> None:
    slack_repo.get_user_sub.side_effect = RuntimeError("db down")
    await handler.handle_form_modal_closed(**SUBMIT)


# ---------------------------------------------------------------------------
# Form-pause tracking — resolving a modal submit/close clears it
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_submission_clears_the_tracked_form_pause(handler, langgraph, redis_client) -> None:
    mark_form_pause(
        redis_client, channel_id="D123", thread_ts="1726790000.1", card_message_ts="1726790005.1",
    )
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_form_modal_submission(**SUBMIT)
    assert get_form_pause(redis_client, channel_id="D123", thread_ts="1726790000.1") is None


@pytest.mark.asyncio
async def test_closed_clears_the_tracked_form_pause(handler, langgraph, redis_client) -> None:
    mark_form_pause(
        redis_client, channel_id="D123", thread_ts="1726790000.1", card_message_ts="1726790005.1",
    )
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.handle_form_modal_closed(**SUBMIT)
    assert get_form_pause(redis_client, channel_id="D123", thread_ts="1726790000.1") is None


@pytest.mark.asyncio
async def test_submission_stale_pause_clears_the_tracked_form_pause(
    handler, langgraph, redis_client,
) -> None:
    mark_form_pause(
        redis_client, channel_id="D123", thread_ts="1726790000.1", card_message_ts="1726790005.1",
    )
    langgraph.get_thread_state.return_value = _UNPAUSED_STATE
    await handler.handle_form_modal_submission(**SUBMIT)
    assert get_form_pause(redis_client, channel_id="D123", thread_ts="1726790000.1") is None


@pytest.mark.asyncio
async def test_chained_ask_user_pause_with_a_form_marks_a_new_form_pause(
    handler, langgraph, slack_client, redis_client,
) -> None:
    """A resume that immediately re-pauses on another ask_user-with-form
    card gets its own fresh mark via _post_interrupt."""
    next_payload = {"type": "ask_user", "question": "One more thing?", "form": _ASK_USER_FORM}
    langgraph.get_thread_state.side_effect = [
        _ASK_USER_PAUSED_STATE,
        {"tasks": [{"interrupts": [{"value": next_payload}]}]},
    ]
    slack_client.post_message.return_value = {"ok": True, "ts": "1726790099.1"}
    await handler.handle_form_modal_submission(**SUBMIT)

    pause = get_form_pause(redis_client, channel_id="D123", thread_ts="1726790000.1")
    assert pause == {"card_message_ts": "1726790099.1", "strikes": 0}


@pytest.mark.asyncio
async def test_chained_tool_approval_pause_does_not_mark_a_form_pause(
    handler, langgraph, slack_client, redis_client,
) -> None:
    next_payload = {"type": "tool_approval", "decisions": ["approve", "reject"], "prompt": "Approve?"}
    langgraph.get_thread_state.side_effect = [
        _ASK_USER_PAUSED_STATE,
        {"tasks": [{"interrupts": [{"value": next_payload}]}]},
    ]
    await handler.handle_form_modal_submission(**SUBMIT)
    assert get_form_pause(redis_client, channel_id="D123", thread_ts="1726790000.1") is None


# ---------------------------------------------------------------------------
# cancel_ask_user_pause — triggered by SlackAgentRunner's two-strike check,
# not a Slack interactivity payload
# ---------------------------------------------------------------------------

CANCEL_PAUSE = {
    "enterprise_id": "E1",
    "channel_id": "D123",
    "thread_ts": "1726790000.1",
    "card_message_ts": "1726790005.1",
    "clicking_slack_user_id": "U456",
}


@pytest.mark.asyncio
async def test_cancel_ask_user_pause_resumes_with_the_cancel_bridge_word(
    handler, langgraph,
) -> None:
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.cancel_ask_user_pause(**CANCEL_PAUSE)
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {"message": "cancel"}


@pytest.mark.asyncio
async def test_cancel_ask_user_pause_updates_the_card_as_cancelled(
    handler, langgraph, slack_client,
) -> None:
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.cancel_ask_user_pause(**CANCEL_PAUSE)
    assert "Cancelled" in slack_client.update_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_cancel_ask_user_pause_ownership_scoped_to_the_clicker(handler, slack_repo) -> None:
    await handler.cancel_ask_user_pause(**CANCEL_PAUSE)
    assert slack_repo.get_lgp_thread_id.await_args.kwargs["user_sub"] == USER_SUB
    assert slack_repo.get_user_sub.await_args.kwargs["slack_user_id"] == "U456"


@pytest.mark.asyncio
async def test_cancel_ask_user_pause_non_owner_is_rejected(
    handler, slack_repo, langgraph,
) -> None:
    slack_repo.get_lgp_thread_id.return_value = None
    await handler.cancel_ask_user_pause(**CANCEL_PAUSE)
    langgraph.wait_run_streamed.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_ask_user_pause_lock_contention_tells_the_user(
    handler, thread_lock, langgraph, slack_client,
) -> None:
    thread_lock.try_lock.return_value = None
    await handler.cancel_ask_user_pause(**CANCEL_PAUSE)
    langgraph.wait_run_streamed.assert_not_awaited()
    assert "already acting" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_cancel_ask_user_pause_stale_already_resolved_is_a_noop(
    handler, langgraph, slack_client,
) -> None:
    langgraph.get_thread_state.return_value = _UNPAUSED_STATE
    await handler.cancel_ask_user_pause(**CANCEL_PAUSE)
    langgraph.wait_run_streamed.assert_not_awaited()
    assert "Already resolved" in slack_client.update_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_cancel_ask_user_pause_clears_the_tracked_form_pause(
    handler, langgraph, redis_client,
) -> None:
    mark_form_pause(
        redis_client, channel_id="D123", thread_ts="1726790000.1", card_message_ts="1726790005.1",
    )
    langgraph.get_thread_state.side_effect = [_ASK_USER_PAUSED_STATE, _UNPAUSED_STATE]
    await handler.cancel_ask_user_pause(**CANCEL_PAUSE)
    assert get_form_pause(redis_client, channel_id="D123", thread_ts="1726790000.1") is None


@pytest.mark.asyncio
async def test_cancel_ask_user_pause_never_raises(handler, slack_repo) -> None:
    slack_repo.get_user_sub.side_effect = RuntimeError("db down")
    await handler.cancel_ask_user_pause(**CANCEL_PAUSE)
