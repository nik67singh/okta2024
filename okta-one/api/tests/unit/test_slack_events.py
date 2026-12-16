"""Unit tests for app.services.slack_events — inbound event filtering."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import fakeredis
import pytest

from app.services.slack_events import (
    SLACK_EVENT_PREFIX,
    SLACK_EVENT_TTL,
    _already_processed,
    _enterprise_id,
    _enterprise_id_from_interactive,
    _is_app_authored,
    handle_event,
    handle_interactive,
)
from app.services.slack_feedback_render import (
    FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID,
    FEEDBACK_MODAL_CALLBACK_ID,
    FEEDBACK_UP_ACTION_ID,
)


@pytest.fixture
def redis_client() -> fakeredis.FakeRedis:
    return fakeredis.FakeRedis()


@pytest.fixture
def slack_client() -> MagicMock:
    client = MagicMock()
    client.post_message = AsyncMock(return_value={"ok": True})
    return client


@pytest.fixture
def agent_runner() -> MagicMock:
    runner = MagicMock()
    # True = the user was told something, so the de-dupe claim stands.
    runner.handle_message = AsyncMock(return_value=True)
    return runner


def _envelope(**event_overrides) -> dict:
    event = {
        "type": "message",
        "channel": "D123",
        "channel_type": "im",
        "user": "U456",
        "text": "hello dex",
        "ts": "1726790000.123456",
    }
    event.update(event_overrides)
    return {"event_id": "Ev123", "event": event}


# ---------------------------------------------------------------------------
# De-duplication
# ---------------------------------------------------------------------------


def test_already_processed_claims_once(redis_client) -> None:
    assert _already_processed(redis_client, "Ev1") is False
    assert _already_processed(redis_client, "Ev1") is True


def test_already_processed_sets_ttl(redis_client) -> None:
    _already_processed(redis_client, "Ev1")
    ttl = redis_client.ttl(f"{SLACK_EVENT_PREFIX}Ev1")
    assert 0 < ttl <= SLACK_EVENT_TTL


def test_already_processed_ignores_empty_id(redis_client) -> None:
    assert _already_processed(redis_client, "") is False


def test_already_processed_fails_open(redis_client) -> None:
    """Redis down must not drop a user's message — a duplicate reply is better."""
    broken = MagicMock()
    broken.set.side_effect = RuntimeError("redis down")
    assert _already_processed(broken, "Ev1") is False


@pytest.mark.asyncio
async def test_claim_released_when_nothing_reached_the_user(
    redis_client, slack_client, agent_runner
) -> None:
    """Otherwise the claim suppresses Slack's retry and the message is lost."""
    agent_runner.handle_message.return_value = False
    await handle_event(
        envelope=_envelope(),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    assert redis_client.get(f"{SLACK_EVENT_PREFIX}Ev123") is None


@pytest.mark.asyncio
async def test_claim_kept_when_the_user_was_told(redis_client, slack_client, agent_runner) -> None:
    await handle_event(
        envelope=_envelope(),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    assert redis_client.get(f"{SLACK_EVENT_PREFIX}Ev123") is not None


@pytest.mark.asyncio
async def test_retry_is_served_after_a_released_claim(
    redis_client, slack_client, agent_runner
) -> None:
    """The point of releasing: Slack's retry gets a real second attempt."""
    agent_runner.handle_message.return_value = False
    await handle_event(
        envelope=_envelope(),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    agent_runner.handle_message.return_value = True
    await handle_event(
        envelope=_envelope(),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    assert agent_runner.handle_message.await_count == 2


@pytest.mark.asyncio
async def test_claim_released_when_dispatch_raises(
    redis_client, slack_client, agent_runner
) -> None:
    agent_runner.handle_message.side_effect = RuntimeError("boom")
    await handle_event(
        envelope=_envelope(),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    assert redis_client.get(f"{SLACK_EVENT_PREFIX}Ev123") is None


@pytest.mark.asyncio
async def test_duplicate_event_is_not_dispatched(redis_client, slack_client, agent_runner) -> None:
    for _ in range(2):
        await handle_event(
            envelope=_envelope(),
            slack_client=slack_client,
            redis_client=redis_client,
            agent_runner=agent_runner,
        )
    agent_runner.handle_message.assert_awaited_once()


# ---------------------------------------------------------------------------
# App-authored suppression — stops Dex answering itself
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("event", "expected"),
    [
        ({"bot_id": "B123"}, True),
        ({"subtype": "bot_message"}, True),
        ({"bot_id": "B123", "subtype": "bot_message"}, True),
        ({"user": "U456", "text": "hi"}, False),
        ({}, False),
    ],
)
def test_is_app_authored(event: dict, expected: bool) -> None:
    assert _is_app_authored(event) is expected


@pytest.mark.asyncio
async def test_bot_message_not_dispatched(redis_client, slack_client, agent_runner) -> None:
    await handle_event(
        envelope=_envelope(bot_id="B999"),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    agent_runner.handle_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_ignored_subtype_not_dispatched(redis_client, slack_client, agent_runner) -> None:
    await handle_event(
        envelope=_envelope(subtype="message_changed"),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    agent_runner.handle_message.assert_not_awaited()


# ---------------------------------------------------------------------------
# enterprise_id resolution — never team_id
# ---------------------------------------------------------------------------


def test_enterprise_id_from_envelope() -> None:
    assert _enterprise_id({"enterprise_id": "E1"}, {}) == "E1"


def test_enterprise_id_from_event() -> None:
    assert _enterprise_id({}, {"enterprise_id": "E2"}) == "E2"


def test_enterprise_id_from_authorizations() -> None:
    envelope = {"authorizations": [{"enterprise_id": "E3"}]}
    assert _enterprise_id(envelope, {}) == "E3"


def test_enterprise_id_envelope_wins() -> None:
    envelope = {"enterprise_id": "E1", "authorizations": [{"enterprise_id": "E3"}]}
    assert _enterprise_id(envelope, {"enterprise_id": "E2"}) == "E1"


def test_enterprise_id_defaults_empty_for_non_grid() -> None:
    """'' matches the DB column default; never fall back to team_id."""
    assert _enterprise_id({"team_id": "T123"}, {"team": "T123"}) == ""


@pytest.mark.parametrize(
    "envelope",
    [
        {"authorizations": []},
        {"authorizations": None},
        {"authorizations": "not-a-list"},
        {"authorizations": [{}]},
    ],
)
def test_enterprise_id_tolerates_malformed_authorizations(envelope: dict) -> None:
    assert _enterprise_id(envelope, {}) == ""


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_message_dispatched_to_runner(redis_client, slack_client, agent_runner) -> None:
    await handle_event(
        envelope=_envelope(),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    agent_runner.handle_message.assert_awaited_once_with(
        enterprise_id="",
        slack_user_id="U456",
        channel_id="D123",
        thread_ts="1726790000.123456",
        text="hello dex",
        channel_type="im",
    )


# ---------------------------------------------------------------------------
# Session threading — the whole DM is ONE conversation until "New chat"
#
# Slack's thread_ts IS the session anchor: with Agents enabled every DM is a
# thread, so messages in one conversation share a thread_ts and "New chat"
# produces a new one. We read it rather than tracking sessions ourselves.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_messages_sharing_a_thread_ts_share_one_conversation(
    redis_client, slack_client, agent_runner
) -> None:
    """The core requirement: Dex must remember earlier questions in the same DM.

    Each message has its own ts but they carry the same thread_ts, so all three
    must resolve to one anchor — and therefore one LangGraph thread.
    """
    for event_id, ts in (("Ev1", "1000.1"), ("Ev2", "2000.2"), ("Ev3", "3000.3")):
        envelope = _envelope(ts=ts, thread_ts="1000.1")
        envelope["event_id"] = event_id
        await handle_event(
            envelope=envelope,
            slack_client=slack_client,
            redis_client=redis_client,
            agent_runner=agent_runner,
        )

    anchors = [c.kwargs["thread_ts"] for c in agent_runner.handle_message.await_args_list]
    assert anchors == ["1000.1", "1000.1", "1000.1"]


@pytest.mark.asyncio
async def test_a_new_thread_ts_starts_a_new_conversation(
    redis_client, slack_client, agent_runner
) -> None:
    """What "New chat" looks like on the wire — a different thread_ts."""
    first = _envelope(ts="1000.1", thread_ts="1000.1")
    first["event_id"] = "Ev1"
    second = _envelope(ts="4000.4", thread_ts="9999.9")
    second["event_id"] = "Ev2"
    for envelope in (first, second):
        await handle_event(
            envelope=envelope,
            slack_client=slack_client,
            redis_client=redis_client,
            agent_runner=agent_runner,
        )

    anchors = [c.kwargs["thread_ts"] for c in agent_runner.handle_message.await_args_list]
    assert anchors == ["1000.1", "9999.9"]


@pytest.mark.asyncio
async def test_first_message_of_a_session_anchors_on_its_own_ts(
    redis_client, slack_client, agent_runner
) -> None:
    """Observed live: a session's first message carries no thread_ts — it IS the
    anchor, and every later message arrives carrying this ts as its thread_ts."""
    envelope = _envelope(ts="5000.5")
    envelope["event"].pop("thread_ts", None)
    await handle_event(
        envelope=envelope,
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    assert agent_runner.handle_message.await_args.kwargs["thread_ts"] == "5000.5"


@pytest.mark.asyncio
async def test_thread_ts_preferred_over_ts(redis_client, slack_client, agent_runner) -> None:
    """A reply in an existing thread must map to that thread, not a new one."""
    await handle_event(
        envelope=_envelope(thread_ts="1111.1", ts="2222.2"),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    assert agent_runner.handle_message.await_args.kwargs["thread_ts"] == "1111.1"


@pytest.mark.asyncio
async def test_empty_text_replies_without_dispatch(
    redis_client, slack_client, agent_runner
) -> None:
    """File-only message: ask for text rather than sending an empty prompt."""
    await handle_event(
        envelope=_envelope(text="   "),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    agent_runner.handle_message.assert_not_awaited()
    slack_client.post_message.assert_awaited_once()


@pytest.mark.asyncio
async def test_missing_user_is_dropped(redis_client, slack_client, agent_runner) -> None:
    await handle_event(
        envelope=_envelope(user=""),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    agent_runner.handle_message.assert_not_awaited()
    slack_client.post_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_no_runner_tells_the_user(redis_client, slack_client) -> None:
    await handle_event(
        envelope=_envelope(),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=None,
    )
    slack_client.post_message.assert_awaited_once()
    assert "not fully configured" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_unknown_event_type_is_ignored(redis_client, slack_client, agent_runner) -> None:
    await handle_event(
        envelope=_envelope(type="reaction_added"),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    agent_runner.handle_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_handle_event_never_raises(redis_client, slack_client, agent_runner) -> None:
    """An escaping exception would leave the envelope unacked → Slack retries."""
    agent_runner.handle_message.side_effect = RuntimeError("boom")
    await handle_event(
        envelope=_envelope(),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )


@pytest.mark.asyncio
async def test_malformed_envelope_never_raises(redis_client, slack_client, agent_runner) -> None:
    await handle_event(
        envelope={},
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
    )
    agent_runner.handle_message.assert_not_awaited()


# ---------------------------------------------------------------------------
# handle_interactive — block_actions (HITL button clicks)
# ---------------------------------------------------------------------------


@pytest.fixture
def hitl_handler() -> MagicMock:
    handler = MagicMock()
    handler.handle_decision = AsyncMock(return_value=None)
    handler.handle_open_form_modal = AsyncMock(return_value=None)
    handler.handle_form_modal_submission = AsyncMock(return_value=None)
    handler.handle_form_modal_closed = AsyncMock(return_value=None)
    return handler


def _block_actions(**overrides) -> dict:
    payload = {
        "type": "block_actions",
        "actions": [{"action_id": "hitl_decision:approve", "value": "approve"}],
        "channel": {"id": "D123"},
        "message": {"ts": "1726790005.1", "thread_ts": "1726790000.1"},
        "user": {"id": "U456"},
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_block_actions_dispatched_to_hitl_handler(hitl_handler) -> None:
    await handle_interactive(payload=_block_actions(), hitl=hitl_handler)
    hitl_handler.handle_decision.assert_awaited_once_with(
        enterprise_id="",
        channel_id="D123",
        thread_ts="1726790000.1",
        card_message_ts="1726790005.1",
        clicking_slack_user_id="U456",
        decision="approve",
        expected_tool_call_id="",
    )


@pytest.mark.asyncio
async def test_block_actions_value_with_embedded_tool_call_id_is_parsed_apart(hitl_handler) -> None:
    """value is "<decision>:<tool_call_id>" when the card carried one (see
    build_approval_blocks/_encode_decision_value) — must be split, not passed
    through as a decision string Slack-side mangles the moment it has a colon."""
    payload = _block_actions(
        actions=[{"action_id": "hitl_decision:approve", "value": "approve:call_123"}]
    )
    await handle_interactive(payload=payload, hitl=hitl_handler)
    kwargs = hitl_handler.handle_decision.await_args.kwargs
    assert kwargs["decision"] == "approve"
    assert kwargs["expected_tool_call_id"] == "call_123"


@pytest.mark.asyncio
async def test_non_hitl_action_id_is_ignored(hitl_handler) -> None:
    payload = _block_actions(actions=[{"action_id": "slack_connect_okta", "value": "x"}])
    await handle_interactive(payload=payload, hitl=hitl_handler)
    hitl_handler.handle_decision.assert_not_awaited()


@pytest.mark.asyncio
async def test_no_actions_is_ignored(hitl_handler) -> None:
    await handle_interactive(payload=_block_actions(actions=[]), hitl=hitl_handler)
    hitl_handler.handle_decision.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_channel_is_ignored(hitl_handler) -> None:
    await handle_interactive(payload=_block_actions(channel={}), hitl=hitl_handler)
    hitl_handler.handle_decision.assert_not_awaited()


@pytest.mark.asyncio
async def test_falls_back_to_message_ts_when_no_thread_ts(hitl_handler) -> None:
    """A card posted with no thread_ts (shouldn't happen on this bot, but defensive)."""
    payload = _block_actions(message={"ts": "1726790005.1"})
    await handle_interactive(payload=payload, hitl=hitl_handler)
    assert hitl_handler.handle_decision.await_args.kwargs["thread_ts"] == "1726790005.1"


@pytest.mark.asyncio
async def test_no_handler_is_a_safe_noop(hitl_handler) -> None:
    await handle_interactive(payload=_block_actions(), hitl=None)
    hitl_handler.handle_decision.assert_not_awaited()


@pytest.mark.asyncio
async def test_handle_interactive_never_raises(hitl_handler) -> None:
    hitl_handler.handle_decision.side_effect = RuntimeError("boom")
    await handle_interactive(payload=_block_actions(), hitl=hitl_handler)


@pytest.mark.asyncio
async def test_malformed_interactive_payload_never_raises(hitl_handler) -> None:
    await handle_interactive(payload={}, hitl=hitl_handler)
    hitl_handler.handle_decision.assert_not_awaited()


# ---------------------------------------------------------------------------
# handle_interactive — "Fill out form" button (block_actions, opens a modal)
# ---------------------------------------------------------------------------


def _open_modal_click(**overrides) -> dict:
    payload = {
        "type": "block_actions",
        "actions": [{"action_id": "hitl_ask_user_open_modal", "value": "open"}],
        "channel": {"id": "D123"},
        "message": {"ts": "1726790005.1", "thread_ts": "1726790000.1"},
        "user": {"id": "U456"},
        "trigger_id": "T999",
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_open_modal_click_dispatched_to_hitl_handler(hitl_handler) -> None:
    await handle_interactive(payload=_open_modal_click(), hitl=hitl_handler)
    hitl_handler.handle_open_form_modal.assert_awaited_once_with(
        enterprise_id="",
        channel_id="D123",
        thread_ts="1726790000.1",
        card_message_ts="1726790005.1",
        clicking_slack_user_id="U456",
        trigger_id="T999",
    )


@pytest.mark.asyncio
async def test_open_modal_click_does_not_dispatch_to_handle_decision(hitl_handler) -> None:
    await handle_interactive(payload=_open_modal_click(), hitl=hitl_handler)
    hitl_handler.handle_decision.assert_not_awaited()


@pytest.mark.asyncio
async def test_open_modal_click_missing_trigger_id_is_ignored(hitl_handler) -> None:
    payload = _open_modal_click()
    del payload["trigger_id"]
    await handle_interactive(payload=payload, hitl=hitl_handler)
    hitl_handler.handle_open_form_modal.assert_not_awaited()


@pytest.mark.asyncio
async def test_open_modal_click_missing_channel_is_ignored(hitl_handler) -> None:
    await handle_interactive(payload=_open_modal_click(channel={}), hitl=hitl_handler)
    hitl_handler.handle_open_form_modal.assert_not_awaited()


# ---------------------------------------------------------------------------
# handle_interactive — view_submission / view_closed (the form modal)
# ---------------------------------------------------------------------------


def _view_payload(payload_type: str, **overrides) -> dict:
    payload = {
        "type": payload_type,
        "view": {
            "private_metadata": '{"channel_id": "D123", "thread_ts": "1726790000.1"}',
            "state": {"values": {"q1": {"q1": {"selected_option": {"value": "hardware"}}}}},
        },
        "user": {"id": "U456"},
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_view_submission_dispatched_to_form_modal_submission(hitl_handler) -> None:
    payload = _view_payload("view_submission")
    await handle_interactive(payload=payload, hitl=hitl_handler)
    hitl_handler.handle_form_modal_submission.assert_awaited_once_with(
        enterprise_id="", view=payload["view"], clicking_slack_user_id="U456",
    )


@pytest.mark.asyncio
async def test_view_submission_missing_user_is_ignored(hitl_handler) -> None:
    payload = _view_payload("view_submission", user={})
    await handle_interactive(payload=payload, hitl=hitl_handler)
    hitl_handler.handle_form_modal_submission.assert_not_awaited()


@pytest.mark.asyncio
async def test_view_closed_dispatched_to_form_modal_closed(hitl_handler) -> None:
    payload = _view_payload("view_closed")
    await handle_interactive(payload=payload, hitl=hitl_handler)
    hitl_handler.handle_form_modal_closed.assert_awaited_once_with(
        enterprise_id="", view=payload["view"], clicking_slack_user_id="U456",
    )


@pytest.mark.asyncio
async def test_view_closed_missing_user_is_ignored(hitl_handler) -> None:
    payload = _view_payload("view_closed", user={})
    await handle_interactive(payload=payload, hitl=hitl_handler)
    hitl_handler.handle_form_modal_closed.assert_not_awaited()


@pytest.mark.asyncio
async def test_view_submission_does_not_dispatch_to_handle_decision(hitl_handler) -> None:
    await handle_interactive(payload=_view_payload("view_submission"), hitl=hitl_handler)
    hitl_handler.handle_decision.assert_not_awaited()


@pytest.mark.asyncio
async def test_view_submission_never_raises(hitl_handler) -> None:
    hitl_handler.handle_form_modal_submission.side_effect = RuntimeError("boom")
    await handle_interactive(payload=_view_payload("view_submission"), hitl=hitl_handler)


# ---------------------------------------------------------------------------
# _enterprise_id_from_interactive
# ---------------------------------------------------------------------------


def test_enterprise_id_from_interactive_payload() -> None:
    assert _enterprise_id_from_interactive({"enterprise": {"id": "E1"}}) == "E1"


def test_enterprise_id_from_interactive_defaults_empty_for_non_grid() -> None:
    assert _enterprise_id_from_interactive({}) == ""


def test_enterprise_id_from_interactive_tolerates_malformed_enterprise() -> None:
    assert _enterprise_id_from_interactive({"enterprise": "not-a-dict"}) == ""
    assert _enterprise_id_from_interactive({"enterprise": {}}) == ""


# ---------------------------------------------------------------------------
# App Home — app_home_opened publishing
# ---------------------------------------------------------------------------


@pytest.fixture
def home_handler() -> MagicMock:
    handler = MagicMock()
    handler.publish = AsyncMock(return_value=None)
    handler.handle_prompt_click = AsyncMock(return_value=None)
    return handler


@pytest.mark.asyncio
async def test_home_tab_open_publishes_the_view(redis_client, slack_client, home_handler) -> None:
    await handle_event(
        envelope=_envelope(type="app_home_opened", tab="home", text=""),
        slack_client=slack_client,
        redis_client=redis_client,
        home=home_handler,
    )
    home_handler.publish.assert_awaited_once()
    assert home_handler.publish.await_args.kwargs["slack_user_id"] == "U456"


@pytest.mark.asyncio
async def test_messages_tab_open_does_not_publish(
    redis_client, slack_client, home_handler
) -> None:
    """Under agent_view the same event signals "user opened the DM" — publishing
    a Home tab view off it would be wrong."""
    await handle_event(
        envelope=_envelope(type="app_home_opened", tab="messages", text=""),
        slack_client=slack_client,
        redis_client=redis_client,
        home=home_handler,
    )
    home_handler.publish.assert_not_awaited()


@pytest.mark.asyncio
async def test_home_tab_open_without_a_handler_is_survivable(
    redis_client, slack_client
) -> None:
    await handle_event(
        envelope=_envelope(type="app_home_opened", tab="home", text=""),
        slack_client=slack_client,
        redis_client=redis_client,
    )


@pytest.mark.asyncio
async def test_home_tab_open_does_not_reach_the_agent(
    redis_client, slack_client, agent_runner, home_handler
) -> None:
    await handle_event(
        envelope=_envelope(type="app_home_opened", tab="home", text=""),
        slack_client=slack_client,
        redis_client=redis_client,
        agent_runner=agent_runner,
        home=home_handler,
    )
    agent_runner.handle_message.assert_not_awaited()


# ---------------------------------------------------------------------------
# App Home — chicklet clicks
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_home_prompt_click_dispatched_to_home_handler(home_handler) -> None:
    payload = _block_actions(actions=[{"action_id": "home:prompt:0", "value": "1"}])
    await handle_interactive(payload=payload, hitl=None, home=home_handler)
    kwargs = home_handler.handle_prompt_click.await_args.kwargs
    assert kwargs["value"] == "1"
    assert kwargs["slack_user_id"] == "U456"


@pytest.mark.asyncio
async def test_home_prompt_click_works_without_a_hitl_handler(home_handler) -> None:
    """One surface being unconfigured must not disable the other's clicks."""
    payload = _block_actions(actions=[{"action_id": "home:prompt:0", "value": "0"}])
    await handle_interactive(payload=payload, hitl=None, home=home_handler)
    home_handler.handle_prompt_click.assert_awaited_once()


@pytest.mark.asyncio
async def test_home_prompt_click_does_not_need_channel_or_message(home_handler) -> None:
    """A Home tab block_actions payload carries neither."""
    payload = {
        "type": "block_actions",
        "actions": [{"action_id": "home:prompt:0", "value": "0"}],
        "user": {"id": "U456"},
        "container": {"type": "view", "view_id": "V1"},
    }
    await handle_interactive(payload=payload, hitl=None, home=home_handler)
    home_handler.handle_prompt_click.assert_awaited_once()


@pytest.mark.asyncio
async def test_home_prompt_click_without_a_user_is_dropped(home_handler) -> None:
    payload = _block_actions(
        actions=[{"action_id": "home:prompt:0", "value": "0"}], user={},
    )
    await handle_interactive(payload=payload, hitl=None, home=home_handler)
    home_handler.handle_prompt_click.assert_not_awaited()


@pytest.mark.asyncio
async def test_home_prompt_click_without_a_handler_is_survivable() -> None:
    payload = _block_actions(actions=[{"action_id": "home:prompt:0", "value": "0"}])
    await handle_interactive(payload=payload, hitl=None, home=None)


@pytest.mark.asyncio
async def test_sign_in_click_is_acked_without_touching_either_handler(
    hitl_handler, home_handler
) -> None:
    """A url button: Slack opens the link itself and still sends a payload."""
    payload = _block_actions(actions=[{"action_id": "home:sign_in", "value": ""}])
    await handle_interactive(payload=payload, hitl=hitl_handler, home=home_handler)
    home_handler.handle_prompt_click.assert_not_awaited()
    hitl_handler.handle_decision.assert_not_awaited()


@pytest.mark.asyncio
async def test_hitl_click_still_refuses_without_its_handler(home_handler) -> None:
    """The per-branch guard must not have made HITL silently pass through."""
    await handle_interactive(payload=_block_actions(), hitl=None, home=home_handler)
    home_handler.handle_prompt_click.assert_not_awaited()


@pytest.mark.asyncio
async def test_connect_click_is_acked_without_running_anything(
    hitl_handler, home_handler
) -> None:
    """Connect is a url button — Slack opens the page itself."""
    payload = _block_actions(actions=[{"action_id": "home:connect:servicenow", "value": ""}])
    await handle_interactive(payload=payload, hitl=hitl_handler, home=home_handler)
    home_handler.handle_prompt_click.assert_not_awaited()
    hitl_handler.handle_decision.assert_not_awaited()


@pytest.mark.asyncio
async def test_manage_all_click_is_acked_without_running_anything(
    hitl_handler, home_handler
) -> None:
    payload = _block_actions(actions=[{"action_id": "home:manage_all", "value": ""}])
    await handle_interactive(payload=payload, hitl=hitl_handler, home=home_handler)
    home_handler.handle_prompt_click.assert_not_awaited()
    hitl_handler.handle_decision.assert_not_awaited()


@pytest.mark.asyncio
async def test_connect_prefix_does_not_collide_with_prompt_dispatch(home_handler) -> None:
    """home:connect:* and home:prompt:* share a namespace — keep them distinct."""
    payload = _block_actions(actions=[{"action_id": "home:connect:0", "value": "0"}])
    await handle_interactive(payload=payload, hitl=None, home=home_handler)
    home_handler.handle_prompt_click.assert_not_awaited()


@pytest.mark.asyncio
async def test_view_tickets_click_is_acked_without_running_anything(
    hitl_handler, home_handler
) -> None:
    """The "View N more" button is a url button into the web UI."""
    payload = _block_actions(actions=[{"action_id": "home:view_tickets", "value": ""}])
    await handle_interactive(payload=payload, hitl=hitl_handler, home=home_handler)
    home_handler.handle_prompt_click.assert_not_awaited()
    hitl_handler.handle_decision.assert_not_awaited()


# ---------------------------------------------------------------------------
# handle_interactive — feedback button clicks / modal dispatch
# ---------------------------------------------------------------------------


@pytest.fixture
def feedback_handler() -> MagicMock:
    handler = MagicMock()
    handler.handle_thumbs_up = AsyncMock(return_value=None)
    handler.handle_open_feedback_modal = AsyncMock(return_value=None)
    handler.handle_feedback_modal_submission = AsyncMock(return_value=None)
    return handler


def _block_actions_payload(action_id: str, *, value: str = "msg-1", trigger_id: str = "trig-1") -> dict:
    return {
        "type": "block_actions",
        "actions": [{"action_id": action_id, "value": value}],
        "channel": {"id": "D123"},
        "message": {"ts": "100.2", "thread_ts": "100.1"},
        "user": {"id": "U456"},
        "enterprise": {"id": "E1"},
        "trigger_id": trigger_id,
    }


@pytest.mark.asyncio
async def test_handle_interactive_routes_thumbs_up(feedback_handler) -> None:
    payload = _block_actions_payload(FEEDBACK_UP_ACTION_ID)
    await handle_interactive(payload=payload, feedback_handler=feedback_handler)
    feedback_handler.handle_thumbs_up.assert_awaited_once()
    kwargs = feedback_handler.handle_thumbs_up.await_args.kwargs
    assert kwargs["message_id"] == "msg-1"
    assert kwargs["channel_id"] == "D123"
    assert kwargs["thread_ts"] == "100.1"
    assert kwargs["message_ts"] == "100.2"
    assert kwargs["clicking_slack_user_id"] == "U456"


@pytest.mark.asyncio
async def test_handle_interactive_routes_thumbs_down_open_modal(feedback_handler) -> None:
    payload = _block_actions_payload(FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID)
    await handle_interactive(payload=payload, feedback_handler=feedback_handler)
    feedback_handler.handle_open_feedback_modal.assert_awaited_once()
    kwargs = feedback_handler.handle_open_feedback_modal.await_args.kwargs
    assert kwargs["message_id"] == "msg-1"
    assert kwargs["trigger_id"] == "trig-1"


@pytest.mark.asyncio
async def test_handle_interactive_ignores_unhandled_action_id(feedback_handler) -> None:
    payload = _block_actions_payload("some_other_action")
    await handle_interactive(payload=payload, feedback_handler=feedback_handler)
    feedback_handler.handle_thumbs_up.assert_not_awaited()
    feedback_handler.handle_open_feedback_modal.assert_not_awaited()


@pytest.mark.asyncio
async def test_handle_interactive_thumbs_up_missing_handler_logged(feedback_handler) -> None:
    payload = _block_actions_payload(FEEDBACK_UP_ACTION_ID)
    await handle_interactive(payload=payload, feedback_handler=None)
    feedback_handler.handle_thumbs_up.assert_not_awaited()


@pytest.mark.asyncio
async def test_handle_interactive_thumbs_down_missing_trigger_id(feedback_handler) -> None:
    payload = _block_actions_payload(FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID, trigger_id="")
    await handle_interactive(payload=payload, feedback_handler=feedback_handler)
    feedback_handler.handle_open_feedback_modal.assert_not_awaited()


@pytest.mark.asyncio
async def test_handle_interactive_routes_feedback_modal_submission(feedback_handler) -> None:
    payload = {
        "type": "view_submission",
        "view": {"callback_id": FEEDBACK_MODAL_CALLBACK_ID, "state": {"values": {}}},
        "user": {"id": "U456"},
        "enterprise": {"id": "E1"},
    }
    await handle_interactive(payload=payload, feedback_handler=feedback_handler)
    feedback_handler.handle_feedback_modal_submission.assert_awaited_once()


@pytest.mark.asyncio
async def test_handle_interactive_ignores_unhandled_view_submission_callback(feedback_handler) -> None:
    payload = {
        "type": "view_submission",
        "view": {"callback_id": "some_other_modal", "state": {"values": {}}},
        "user": {"id": "U456"},
        "enterprise": {"id": "E1"},
    }
    await handle_interactive(payload=payload, feedback_handler=feedback_handler)
    feedback_handler.handle_feedback_modal_submission.assert_not_awaited()


@pytest.mark.asyncio
async def test_handle_interactive_malformed_view_submission_missing_user(feedback_handler) -> None:
    payload = {"type": "view_submission", "view": {"callback_id": FEEDBACK_MODAL_CALLBACK_ID}}
    await handle_interactive(payload=payload, feedback_handler=feedback_handler)
    feedback_handler.handle_feedback_modal_submission.assert_not_awaited()


@pytest.mark.asyncio
async def test_handle_interactive_feedback_click_never_raises(feedback_handler) -> None:
    feedback_handler.handle_thumbs_up.side_effect = RuntimeError("boom")
    payload = _block_actions_payload(FEEDBACK_UP_ACTION_ID)
    await handle_interactive(payload=payload, feedback_handler=feedback_handler)
