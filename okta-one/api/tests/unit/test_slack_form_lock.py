"""Unit tests for app.services.slack_form_lock — per-pause form-wait state."""

from __future__ import annotations

from unittest.mock import MagicMock

import fakeredis
import pytest

from app.services.slack_form_lock import (
    clear_form_pause,
    get_form_pause,
    mark_form_pause,
    record_stray_message,
)

CHANNEL = "D123"
THREAD_TS = "1726790000.1"
CARD_TS = "1726790005.1"


@pytest.fixture
def redis_client() -> fakeredis.FakeRedis:
    return fakeredis.FakeRedis(decode_responses=True)


# ---------------------------------------------------------------------------
# mark / get / clear round-trip
# ---------------------------------------------------------------------------


def test_mark_then_get_round_trips(redis_client) -> None:
    mark_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS, card_message_ts=CARD_TS)
    pause = get_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS)
    assert pause == {"card_message_ts": CARD_TS, "strikes": 0}


def test_get_returns_none_when_nothing_tracked(redis_client) -> None:
    assert get_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS) is None


def test_clear_removes_the_tracked_pause(redis_client) -> None:
    mark_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS, card_message_ts=CARD_TS)
    clear_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS)
    assert get_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS) is None


def test_clear_on_untracked_thread_is_a_safe_noop(redis_client) -> None:
    clear_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS)


def test_mark_is_scoped_per_thread(redis_client) -> None:
    mark_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS, card_message_ts=CARD_TS)
    assert get_form_pause(redis_client, channel_id=CHANNEL, thread_ts="other-thread") is None


# ---------------------------------------------------------------------------
# record_stray_message — the strike counter
# ---------------------------------------------------------------------------


def test_record_stray_message_increments_from_zero(redis_client) -> None:
    mark_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS, card_message_ts=CARD_TS)
    assert record_stray_message(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS) == 1


def test_record_stray_message_increments_again_on_second_call(redis_client) -> None:
    mark_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS, card_message_ts=CARD_TS)
    record_stray_message(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS)
    assert record_stray_message(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS) == 2


def test_record_stray_message_persists_the_count(redis_client) -> None:
    mark_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS, card_message_ts=CARD_TS)
    record_stray_message(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS)
    pause = get_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS)
    assert pause == {"card_message_ts": CARD_TS, "strikes": 1}


def test_record_stray_message_returns_zero_when_no_pause_tracked(redis_client) -> None:
    assert record_stray_message(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS) == 0


def test_fresh_mark_resets_strikes_to_zero(redis_client) -> None:
    """A chained pause (a new ask_user form right after a resume) must not
    inherit the strike count from whatever pause preceded it."""
    mark_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS, card_message_ts=CARD_TS)
    record_stray_message(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS)
    record_stray_message(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS)

    mark_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS, card_message_ts="new-ts")
    pause = get_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS)
    assert pause == {"card_message_ts": "new-ts", "strikes": 0}


# ---------------------------------------------------------------------------
# Fail-open on Redis errors — never block a real message
# ---------------------------------------------------------------------------


def test_get_fails_open_on_redis_error() -> None:
    broken = MagicMock()
    broken.get.side_effect = RuntimeError("redis down")
    assert get_form_pause(broken, channel_id=CHANNEL, thread_ts=THREAD_TS) is None


def test_record_stray_message_fails_open_on_redis_error() -> None:
    broken = MagicMock()
    broken.get.side_effect = RuntimeError("redis down")
    assert record_stray_message(broken, channel_id=CHANNEL, thread_ts=THREAD_TS) == 0


def test_mark_swallows_redis_error() -> None:
    broken = MagicMock()
    broken.set.side_effect = RuntimeError("redis down")
    mark_form_pause(broken, channel_id=CHANNEL, thread_ts=THREAD_TS, card_message_ts=CARD_TS)


def test_clear_swallows_redis_error() -> None:
    broken = MagicMock()
    broken.delete.side_effect = RuntimeError("redis down")
    clear_form_pause(broken, channel_id=CHANNEL, thread_ts=THREAD_TS)


def test_get_returns_none_for_malformed_json(redis_client) -> None:
    redis_client.set("okta1:slack:form_pause:D123:1726790000.1", "not json")
    assert get_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS) is None


def test_get_returns_none_for_json_missing_card_message_ts(redis_client) -> None:
    redis_client.set("okta1:slack:form_pause:D123:1726790000.1", '{"strikes": 0}')
    assert get_form_pause(redis_client, channel_id=CHANNEL, thread_ts=THREAD_TS) is None
