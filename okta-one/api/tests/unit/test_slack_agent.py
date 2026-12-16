"""Unit tests for app.services.slack_agent.SlackAgentRunner."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis
import pytest

from app.api.v1.routers import langgraph as langgraph_router
from app.api.v1.routers.langgraph import (
    _completed_turn,
    _submitted_question,
)
from app.api.v1.schemas import Source
from app.core.config import get_settings
from app.services.langgraph_client import LangGraphApiError
from app.services.session import AgentAuthError
from app.services.slack_agent import (
    _WEB_TURN_MARKER,
    SlackAgentRunner,
    _fallback_title,
    make_slack_turn_listener,
    mirror_web_turn,
)
from app.services.slack_form_lock import get_form_pause, mark_form_pause
from app.services.slack_markdown import escape_mrkdwn, markdown_to_slack_blocks
from app.services.turn_listeners import ORIGIN_WEB, CompletedTurn, TurnListeners

USER_SUB = "00u-slack-user"
LGP_THREAD = "01a0b699-9cf9-7230-bc00-0ee885c007b1"
STREAM_TS = "1790622212.516859"
ANSWER = "You have 12 days."

TURN = {
    "enterprise_id": "E1",
    "slack_user_id": "U456",
    "channel_id": "D123",
    "thread_ts": "1726790000.1",
    "text": "how much PTO do I have?",
}


async def _aiter(items):
    for item in items:
        yield item


async def _failing_aiter(items):
    """Yields, then raises — a run that dies partway through streaming."""
    for item in items:
        yield item
    raise LangGraphApiError(500, "upstream exploded")


async def _cancelled_aiter(items):
    """Yields, then cancels — the socket runner's drain-timeout task.cancel()."""
    for item in items:
        yield item
    raise asyncio.CancelledError()


@pytest.fixture
def slack_client() -> MagicMock:
    client = MagicMock()
    client.post_message = AsyncMock(return_value={"ok": True})
    client.set_session_status = AsyncMock(return_value={"ok": True})
    client.start_stream = AsyncMock(return_value=STREAM_TS)
    client.append_task = AsyncMock(return_value={"ok": True})
    client.set_plan_title = AsyncMock(return_value={"ok": True})
    client.stop_stream = AsyncMock(return_value={"ok": True})
    client.post_ephemeral = AsyncMock(return_value={"ok": True})
    client.update_message = AsyncMock(return_value={"ok": True})
    return client


@pytest.fixture
def slack_repo() -> MagicMock:
    repo = MagicMock()
    repo.get_user_sub = AsyncMock(return_value=USER_SUB)
    repo.get_lgp_thread_id = AsyncMock(return_value=LGP_THREAD)
    repo.map_thread = AsyncMock(return_value=LGP_THREAD)
    repo.repoint_thread = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def langgraph() -> MagicMock:
    client = MagicMock()
    client.wait_run = AsyncMock(return_value={"message": ANSWER})
    client.create_thread = AsyncMock(return_value={"thread_id": LGP_THREAD})
    # Ownership metadata — the default thread belongs to the default caller.
    client.get_thread = AsyncMock(
        return_value={"thread_id": LGP_THREAD, "metadata": {"user_sub": USER_SUB}}
    )
    # Streamed path: thinking steps, then the answer read back from thread state.
    client.stream_thinking_steps = MagicMock(
        side_effect=lambda *a, **k: _aiter(["Understanding", "Looking up", "Composing"])
    )
    client.get_thread_state = AsyncMock(
        return_value={"values": {"messages": [{"type": "ai", "content": ANSWER}]}}
    )
    client.wait_run_streamed = AsyncMock(return_value=({"message": ANSWER}, {}))
    return client


@pytest.fixture
def auth_store() -> MagicMock:
    store = MagicMock()
    store.users.get = AsyncMock(return_value={"user": {"sub": USER_SUB}, "token_ref_id": ""})
    store.okta_tokens.ensure_fresh = AsyncMock(return_value="fresh-token")
    store.slack_links.create = MagicMock(return_value="link-token-abc")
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
def hitl_handler() -> MagicMock:
    handler = MagicMock()
    handler.cancel_ask_user_pause = AsyncMock(return_value=None)
    return handler


@pytest.fixture
def runner(
    slack_client, slack_repo, langgraph, auth_store, thread_lock, redis_client, hitl_handler,
) -> SlackAgentRunner:
    delegation = MagicMock()
    delegation.enabled = False
    registry = MagicMock()
    registry.__iter__ = lambda self: iter([])
    return SlackAgentRunner(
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
        hitl_handler=hitl_handler,
    )


@pytest.fixture
def streaming_runner(runner) -> SlackAgentRunner:
    """Alias kept so the streaming-specific tests read as such. Streaming is the
    only path now — there is no blocking fallback to contrast it with."""
    return runner


def _statuses(slack_client) -> list[str]:
    return [c.kwargs["status"] for c in slack_client.set_session_status.await_args_list]


def _stop_stream_text(slack_client) -> str:
    """The rendered text of the most recent stop_stream call — read from
    ``blocks`` (the only thing that actually renders now; ``markdown_text``
    was dropped to stop it duplicating the same content Slack-side)."""
    blocks = slack_client.stop_stream.await_args.kwargs.get("blocks") or []
    section = next((b for b in blocks if b.get("type") == "section" and "text" in b), None)
    return section["text"]["text"] if section else ""


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reply_posted_for_linked_user(runner, slack_client, langgraph) -> None:
    await runner.handle_message(**TURN)
    langgraph.stream_thinking_steps.assert_called_once()
    assert _stop_stream_text(slack_client) == ANSWER


@pytest.mark.asyncio
async def test_reply_with_a_table_renders_as_a_fields_block(runner, slack_client, langgraph) -> None:
    """GFM tables in the agent's reply must not reach Slack as literal pipes."""
    table_reply = "| Field | Details |\n|---|---|\n| Case Number | CS0172040 |"
    langgraph.get_thread_state.return_value = {
        "values": {"messages": [{"type": "ai", "content": table_reply}]}
    }
    await runner.handle_message(**TURN)

    blocks = slack_client.stop_stream.await_args.kwargs["blocks"]
    assert blocks[0]["fields"] == [{"type": "mrkdwn", "text": "*Case Number*\nCS0172040"}]


@pytest.mark.asyncio
async def test_existing_thread_is_reused(runner, langgraph, slack_repo) -> None:
    await runner.handle_message(**TURN)
    langgraph.create_thread.assert_not_awaited()
    slack_repo.map_thread.assert_not_awaited()


@pytest.mark.asyncio
async def test_new_thread_created_and_mapped(runner, slack_repo, langgraph) -> None:
    slack_repo.get_lgp_thread_id.return_value = None
    await runner.handle_message(**TURN)

    metadata = langgraph.create_thread.await_args.kwargs["metadata"]
    # channel="slack" is what lets the web UI filter these threads.
    assert metadata["channel"] == "slack"
    # The Agent reads these from thread metadata to tag its own logs.
    assert metadata["client"] == "slack"
    assert metadata["traffic_type"] == "organic"
    assert metadata["user_sub"] == USER_SUB
    assert metadata["slack_channel_id"] == "D123"
    assert metadata["slack_thread_ts"] == "1726790000.1"
    assert metadata["slack_enterprise_id"] == "E1"
    slack_repo.map_thread.assert_awaited_once()


# ---------------------------------------------------------------------------
# Streaming — thinking steps live, then the answer (matches the web UI)
# ---------------------------------------------------------------------------


def _tasks(slack_client) -> list[tuple[str, str, str]]:
    return [
        (c.kwargs["task_id"], c.kwargs["title"], c.kwargs["status"])
        for c in slack_client.append_task.await_args_list
    ]


@pytest.mark.asyncio
async def test_each_step_is_posted_then_completed(streaming_runner, slack_client) -> None:
    """One row per step; the previous flips to complete as the next starts, so
    exactly one row is spinning at any moment."""
    await streaming_runner.handle_message(**TURN)
    assert _tasks(slack_client) == [
        ("step-1", "Understanding", "in_progress"),
        ("step-1", "Understanding", "complete"),
        ("step-2", "Looking up", "in_progress"),
        ("step-2", "Looking up", "complete"),
        ("step-3", "Composing", "in_progress"),
        ("step-3", "Composing", "complete"),
    ]


@pytest.mark.asyncio
async def test_stream_opened_on_the_conversation_thread(streaming_runner, slack_client) -> None:
    await streaming_runner.handle_message(**TURN)
    assert slack_client.start_stream.await_args.kwargs == {
        "channel": "D123",
        "thread_ts": "1726790000.1",
    }


@pytest.mark.asyncio
async def test_plan_title_is_set_before_the_first_step(streaming_runner, slack_client) -> None:
    """Ordering is the whole fix: with no plan title yet, Slack promotes the running
    task to the header, so the collapsed view churns through every step. Titling
    first keeps "Thinking" steady and the steps inside, visible on expand."""
    calls: list[str] = []
    slack_client.set_plan_title.side_effect = lambda **_kw: calls.append("title")
    slack_client.append_task.side_effect = lambda **kw: calls.append(f"task:{kw['status']}")

    await streaming_runner.handle_message(**TURN)

    assert calls[0] == "title"
    assert calls.count("title") == 1  # set once, not per step
    assert calls[1] == "task:in_progress"


@pytest.mark.asyncio
async def test_steps_collapse_under_a_thinking_header(streaming_runner, slack_client) -> None:
    """plan mode groups the rows under one expandable header, so a long run stays
    scannable instead of filling the message."""
    await streaming_runner.handle_message(**TURN)
    assert slack_client.set_plan_title.await_args.kwargs["title"] == "Thinking"


@pytest.mark.asyncio
async def test_no_plan_header_when_there_were_no_steps(
    streaming_runner, slack_client, langgraph
) -> None:
    """Nothing to collapse — an empty "Thinking" header would just be noise."""
    langgraph.stream_thinking_steps = MagicMock(side_effect=lambda *a, **k: _aiter([]))
    await streaming_runner.handle_message(**TURN)
    slack_client.set_plan_title.assert_not_awaited()


@pytest.mark.asyncio
async def test_plan_title_failure_does_not_abort_the_turn(streaming_runner, slack_client) -> None:
    slack_client.set_plan_title.side_effect = RuntimeError("slack 500")
    await streaming_runner.handle_message(**TURN)
    assert _stop_stream_text(slack_client) == ANSWER


@pytest.mark.asyncio
async def test_answer_delivered_via_stop_stream(streaming_runner, slack_client) -> None:
    await streaming_runner.handle_message(**TURN)
    kwargs = slack_client.stop_stream.await_args.kwargs
    assert kwargs["ts"] == STREAM_TS
    assert _stop_stream_text(slack_client) == ANSWER
    # stop_stream carries session_status, so no separate spinner clear is needed.
    assert kwargs["session_status"] == "active"
    slack_client.post_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_answer_comes_from_thread_state_not_the_stream(streaming_runner, langgraph) -> None:
    """postprocess rewrites the answer after the stream emits final_answer.

    Called twice overall: once by the pre-run is-paused check (finds the
    thread not paused, so a fresh run starts), once after the stream to read
    the answer — this test only cares that the second (answer-bearing) read
    happened at all.
    """
    await streaming_runner.handle_message(**TURN)
    assert langgraph.get_thread_state.await_count == 2


@pytest.mark.asyncio
async def test_spinner_covers_the_work_before_the_stream_opens(
    streaming_runner, slack_client
) -> None:
    """Identity, credential checks and the token refresh all run before any stream
    exists, and leg-2 OAuth can make that take seconds — without the spinner the DM
    looks ignored for that whole window."""
    await streaming_runner.handle_message(**TURN)
    assert _statuses(slack_client) == ["processing", "active"]


@pytest.mark.asyncio
async def test_stream_is_stopped_when_the_run_fails(
    streaming_runner, slack_client, langgraph
) -> None:
    """An open stream is the streaming-era stuck spinner — it must always close."""
    langgraph.stream_thinking_steps = MagicMock(
        side_effect=lambda *a, **k: _failing_aiter(["Understanding"])
    )
    await streaming_runner.handle_message(**TURN)

    slack_client.stop_stream.assert_awaited_once()
    assert "went wrong" in _stop_stream_text(slack_client)


@pytest.mark.asyncio
async def test_failed_step_is_marked_error(streaming_runner, slack_client, langgraph) -> None:
    langgraph.stream_thinking_steps = MagicMock(
        side_effect=lambda *a, **k: _failing_aiter(["Understanding"])
    )
    await streaming_runner.handle_message(**TURN)
    assert ("step-1", "Understanding", "error") in _tasks(slack_client)


@pytest.mark.asyncio
async def test_error_is_not_posted_twice(streaming_runner, slack_client, langgraph) -> None:
    """The error goes inside the stream; a second copy as a new message would be
    the visible symptom of letting the exception propagate."""
    langgraph.stream_thinking_steps = MagicMock(side_effect=lambda *a, **k: _failing_aiter([]))
    await streaming_runner.handle_message(**TURN)
    slack_client.post_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancellation_still_stops_the_stream(
    streaming_runner, slack_client, langgraph
) -> None:
    """CancelledError is a BaseException, so `except Exception` misses it. The socket
    runner cancels runs at its drain timeout, so without a finally every rollout that
    catches a slow run would leave a stream spinning forever."""
    langgraph.stream_thinking_steps = MagicMock(
        side_effect=lambda *a, **k: _cancelled_aiter(["Understanding"])
    )
    with pytest.raises(asyncio.CancelledError):
        await streaming_runner.handle_message(**TURN)

    slack_client.stop_stream.assert_awaited_once()


@pytest.mark.asyncio
async def test_cancellation_marks_the_running_step_failed(
    streaming_runner, slack_client, langgraph
) -> None:
    """Otherwise the row keeps spinning in the collapsed panel for a turn that is
    over — the stream is closed but the step still looks in flight."""
    langgraph.stream_thinking_steps = MagicMock(
        side_effect=lambda *a, **k: _cancelled_aiter(["Understanding"])
    )
    with pytest.raises(asyncio.CancelledError):
        await streaming_runner.handle_message(**TURN)

    assert ("step-1", "Understanding", "error") in _tasks(slack_client)


@pytest.mark.asyncio
async def test_answer_read_failure_does_not_mislabel_completed_steps(
    streaming_runner, slack_client, langgraph
) -> None:
    """Every step finished; only the state read failed. Marking the last step 'error'
    would tell the user a step failed when none did."""
    langgraph.get_thread_state.side_effect = LangGraphApiError(502, "lgp down")
    await streaming_runner.handle_message(**TURN)

    assert [s for _id, _t, s in _tasks(slack_client) if s == "error"] == []
    assert ("step-3", "Composing", "complete") in _tasks(slack_client)
    # The user still gets told, inside the stream.
    assert "went wrong" in _stop_stream_text(slack_client)


@pytest.mark.asyncio
async def test_cancellation_does_not_swallow_the_cancel(
    streaming_runner, slack_client, langgraph
) -> None:
    """Cleanup must not convert a cancellation into a normal return — asyncio needs
    the CancelledError to propagate for the drain to complete."""
    langgraph.stream_thinking_steps = MagicMock(side_effect=lambda *a, **k: _cancelled_aiter([]))
    with pytest.raises(asyncio.CancelledError):
        await streaming_runner.handle_message(**TURN)


@pytest.mark.asyncio
async def test_successful_turn_stops_the_stream_once(streaming_runner, slack_client) -> None:
    """The finally must not double-stop a stream the success path already closed."""
    await streaming_runner.handle_message(**TURN)
    slack_client.stop_stream.assert_awaited_once()
    assert _stop_stream_text(slack_client) == ANSWER


@pytest.mark.asyncio
async def test_failed_stop_stream_reports_undelivered(streaming_runner, slack_client) -> None:
    """Nothing reached the user, so the de-dupe claim must be released."""
    slack_client.stop_stream.side_effect = RuntimeError("slack down")
    slack_client.post_message.side_effect = RuntimeError("slack down")
    assert await streaming_runner.handle_message(**TURN) is False


@pytest.mark.asyncio
async def test_task_update_failure_does_not_abort_the_turn(streaming_runner, slack_client) -> None:
    """A dropped progress row must not cost the user their answer."""
    slack_client.append_task.side_effect = RuntimeError("slack 500")
    await streaming_runner.handle_message(**TURN)
    assert _stop_stream_text(slack_client) == ANSWER


@pytest.mark.asyncio
async def test_run_with_no_steps_still_answers(streaming_runner, slack_client, langgraph) -> None:
    langgraph.stream_thinking_steps = MagicMock(side_effect=lambda *a, **k: _aiter([]))
    await streaming_runner.handle_message(**TURN)
    assert _tasks(slack_client) == []
    assert _stop_stream_text(slack_client) == ANSWER


@pytest.mark.asyncio
async def test_streaming_is_the_only_path(runner, slack_client, langgraph) -> None:
    """The blocking wait_run fallback is gone — every turn streams."""
    await runner.handle_message(**TURN)
    langgraph.stream_thinking_steps.assert_called_once()
    slack_client.start_stream.assert_awaited_once()
    langgraph.wait_run.assert_not_awaited()


# ---------------------------------------------------------------------------
# Per-thread lock — two runs must not race one LangGraph checkpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_lock_taken_on_the_lgp_thread_id(runner, thread_lock) -> None:
    """Must key on the LGP thread so a Slack run and a web run also serialize."""
    await runner.handle_message(**TURN)
    thread_lock.try_lock.assert_called_once_with(LGP_THREAD)


@pytest.mark.asyncio
async def test_lock_released_after_a_successful_run(runner, thread_lock) -> None:
    await runner.handle_message(**TURN)
    thread_lock.unlock.assert_called_once_with(LGP_THREAD, "lock-token")


@pytest.mark.asyncio
async def test_lock_released_when_the_run_fails(runner, thread_lock, langgraph) -> None:
    """finally, not a happy-path release — a stuck lock blocks the thread for 300s."""
    langgraph.stream_thinking_steps.side_effect = lambda *a, **k: _failing_aiter([])
    await runner.handle_message(**TURN)
    thread_lock.unlock.assert_called_once_with(LGP_THREAD, "lock-token")


@pytest.mark.asyncio
async def test_contention_tells_the_user_and_skips_the_run(
    runner, thread_lock, langgraph, slack_client
) -> None:
    thread_lock.try_lock.return_value = None
    await runner.handle_message(**TURN)

    langgraph.stream_thinking_steps.assert_not_called()
    thread_lock.unlock.assert_not_called()
    assert "still working" in slack_client.post_message.await_args.kwargs["text"]


# ---------------------------------------------------------------------------
# De-dupe claim release — the caller must learn nothing reached the user
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_returns_true_when_the_reply_lands(runner) -> None:
    assert await runner.handle_message(**TURN) is True


@pytest.mark.asyncio
async def test_returns_true_when_an_error_reply_lands(runner, langgraph) -> None:
    """The user was told; a Slack retry would only duplicate the error."""
    langgraph.stream_thinking_steps.side_effect = lambda *a, **k: _failing_aiter([])
    assert await runner.handle_message(**TURN) is True


@pytest.mark.asyncio
async def test_returns_false_when_nothing_reaches_the_user(runner, langgraph, slack_client) -> None:
    """Run failed AND the error reply failed — the only case worth retrying."""
    langgraph.stream_thinking_steps.side_effect = lambda *a, **k: _failing_aiter([])
    # Both delivery routes fail: the in-stream error AND the plain-post fallback.
    slack_client.stop_stream.side_effect = RuntimeError("slack down")
    slack_client.post_message.side_effect = RuntimeError("slack down")
    assert await runner.handle_message(**TURN) is False


# ---------------------------------------------------------------------------
# Thread isolation — no caller may ever reach another user's Dex thread
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_lookup_is_scoped_to_the_caller(runner, slack_repo) -> None:
    """The mapping query must filter on user_sub, not just channel + thread_ts."""
    await runner.handle_message(**TURN)
    assert slack_repo.get_lgp_thread_id.await_args.kwargs["user_sub"] == USER_SUB


@pytest.mark.asyncio
async def test_thread_owned_by_another_user_is_never_used(runner, slack_repo, langgraph) -> None:
    """A mapping row pointing at someone else's thread must not be served."""
    slack_repo.get_lgp_thread_id.return_value = "alice-thread"
    langgraph.get_thread.return_value = {
        "thread_id": "alice-thread",
        "metadata": {"user_sub": "00u-alice"},
    }
    langgraph.create_thread.return_value = {"thread_id": "bob-fresh-thread"}

    await runner.handle_message(**TURN)

    # Ran against a brand-new thread, never Alice's.
    assert langgraph.stream_thinking_steps.call_args.args[0] == "bob-fresh-thread"
    langgraph.stream_thinking_steps.assert_called_once()


@pytest.mark.asyncio
async def test_bad_mapping_is_repointed_not_left_in_place(runner, slack_repo, langgraph) -> None:
    """Must use repoint_thread — map_thread's DO NOTHING would keep the bad row
    and hand back the rejected thread on every later turn."""
    slack_repo.get_lgp_thread_id.return_value = "alice-thread"
    langgraph.get_thread.return_value = {"metadata": {"user_sub": "00u-alice"}}
    langgraph.create_thread.return_value = {"thread_id": "bob-fresh-thread"}

    await runner.handle_message(**TURN)

    slack_repo.repoint_thread.assert_awaited_once()
    slack_repo.map_thread.assert_not_awaited()
    assert slack_repo.repoint_thread.await_args.kwargs["lgp_thread_id"] == "bob-fresh-thread"
    assert slack_repo.repoint_thread.await_args.kwargs["user_sub"] == USER_SUB


@pytest.mark.asyncio
async def test_unverifiable_thread_fails_closed(runner, slack_repo, langgraph) -> None:
    """If LangGraph cannot confirm ownership, do not reuse the thread."""
    slack_repo.get_lgp_thread_id.return_value = "unknown-thread"
    langgraph.get_thread.side_effect = RuntimeError("lgp unreachable")
    langgraph.create_thread.return_value = {"thread_id": "safe-new-thread"}

    await runner.handle_message(**TURN)
    assert langgraph.stream_thinking_steps.call_args.args[0] == "safe-new-thread"


@pytest.mark.asyncio
async def test_thread_without_owner_metadata_fails_closed(runner, slack_repo, langgraph) -> None:
    """Every Slack thread is stamped at creation, so a blank owner is untrusted."""
    slack_repo.get_lgp_thread_id.return_value = "unstamped-thread"
    langgraph.get_thread.return_value = {"metadata": {}}
    langgraph.create_thread.return_value = {"thread_id": "safe-new-thread"}

    await runner.handle_message(**TURN)
    assert langgraph.stream_thinking_steps.call_args.args[0] == "safe-new-thread"


@pytest.mark.asyncio
async def test_owned_thread_is_reused_without_repair(runner, slack_repo, langgraph) -> None:
    """The check must not make every turn create a new thread."""
    await runner.handle_message(**TURN)
    langgraph.create_thread.assert_not_awaited()
    slack_repo.repoint_thread.assert_not_awaited()
    assert langgraph.stream_thinking_steps.call_args.args[0] == LGP_THREAD


@pytest.mark.asyncio
async def test_channel_type_recorded_on_new_mapping(runner, slack_repo, langgraph) -> None:
    """Captured now so channel rows are distinguishable without a backfill."""
    slack_repo.get_lgp_thread_id.return_value = None
    await runner.handle_message(**TURN, channel_type="im")
    assert slack_repo.map_thread.await_args.kwargs["channel_type"] == "im"


@pytest.mark.asyncio
async def test_mapping_winner_is_used_on_race(runner, slack_repo, langgraph) -> None:
    """Concurrent creation: use the mapping that won, not the one we minted."""
    slack_repo.get_lgp_thread_id.return_value = None
    langgraph.create_thread.return_value = {"thread_id": "mine-lost"}
    slack_repo.map_thread.return_value = "winner-thread"

    await runner.handle_message(**TURN)
    assert langgraph.stream_thinking_steps.call_args.args[0] == "winner-thread"


# ---------------------------------------------------------------------------
# Session status — the spinner has no auto-clear or timeout
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_status_cleared_on_success(runner, slack_client) -> None:
    await runner.handle_message(**TURN)
    assert _statuses(slack_client) == ["processing", "active"]


@pytest.mark.asyncio
async def test_status_cleared_on_agent_error(runner, slack_client, langgraph) -> None:
    langgraph.stream_thinking_steps.side_effect = lambda *a, **k: _failing_aiter([])
    await runner.handle_message(**TURN)
    assert _statuses(slack_client) == ["processing", "active"]


@pytest.mark.asyncio
async def test_status_cleared_on_unexpected_error(runner, slack_client, slack_repo) -> None:
    slack_repo.get_user_sub.side_effect = RuntimeError("db down")
    await runner.handle_message(**TURN)
    assert _statuses(slack_client) == ["processing", "active"]


@pytest.mark.asyncio
async def test_status_failure_does_not_break_the_run(runner, slack_client, langgraph) -> None:
    """A failed indicator must not kill an otherwise good run."""
    slack_client.set_session_status.side_effect = RuntimeError("slack 500")
    await runner.handle_message(**TURN)
    langgraph.stream_thinking_steps.assert_called_once()


# ---------------------------------------------------------------------------
# Unlinked / stale-record users get the connect prompt
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_unlinked_user_gets_connect_button(
    runner, slack_client, slack_repo, langgraph, auth_store
) -> None:
    slack_repo.get_user_sub.return_value = None
    await runner.handle_message(**TURN)

    langgraph.stream_thinking_steps.assert_not_called()
    auth_store.slack_links.create.assert_called_once()
    blocks = slack_client.post_message.await_args.kwargs["blocks"]
    button = blocks[1]["elements"][0]
    assert "slack_link=link-token-abc" in button["url"]


@pytest.mark.asyncio
async def test_expired_user_record_gets_connect_button(
    runner, slack_client, auth_store, langgraph
) -> None:
    """Linked but the Redis record aged out (90-day TTL) — must re-link."""
    auth_store.users.get.return_value = None
    await runner.handle_message(**TURN)

    langgraph.stream_thinking_steps.assert_not_called()
    assert slack_client.post_message.await_args.kwargs["blocks"] is not None


@pytest.mark.asyncio
async def test_connect_prompt_carries_fallback_text(runner, slack_client, slack_repo) -> None:
    """Slack needs `text` for notifications even when blocks are present."""
    slack_repo.get_user_sub.return_value = None
    await runner.handle_message(**TURN)
    assert slack_client.post_message.await_args.kwargs["text"]


# ---------------------------------------------------------------------------
# Error surfaces
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_relogin_error_offers_the_signin_button(
    runner, slack_client, auth_store, langgraph
) -> None:
    """Telling someone to sign in with no button leaves them stuck — Slack has no
    other entry point, so an expired session must offer the same one-click link an
    unlinked user gets."""
    auth_store.okta_tokens.ensure_fresh.side_effect = AgentAuthError(
        "Your session has expired. Please sign in again to continue.",
        needs_relogin=True,
    )
    await runner.handle_message(**TURN)

    langgraph.stream_thinking_steps.assert_not_called()
    auth_store.slack_links.create.assert_called_once()
    kwargs = slack_client.post_message.await_args.kwargs
    button = kwargs["blocks"][1]["elements"][0]
    assert "slack_link=link-token-abc" in button["url"]
    # Same label as the first-time prompt — one consistent call to action.
    assert button["text"]["text"] == "Connect Okta account"
    # The reason is the lead, so the user knows why they are being asked.
    assert "session has expired" in kwargs["blocks"][0]["text"]["text"]


@pytest.mark.asyncio
async def test_relogin_prompt_on_the_streamed_path_opens_no_stream(
    streaming_runner, slack_client, auth_store
) -> None:
    """Auth runs before start_stream, so an expired session must not leave an
    orphaned stream open — the button arrives as a normal message."""
    auth_store.okta_tokens.ensure_fresh.side_effect = AgentAuthError(
        "Your session has expired.", needs_relogin=True
    )
    await streaming_runner.handle_message(**TURN)

    slack_client.start_stream.assert_not_awaited()
    slack_client.stop_stream.assert_not_awaited()
    assert slack_client.post_message.await_args.kwargs["blocks"] is not None


@pytest.mark.asyncio
async def test_non_relogin_auth_error_stays_plain_text(runner, slack_client, auth_store) -> None:
    """A transient store failure is not the user's to fix — no button."""
    auth_store.okta_tokens.ensure_fresh.side_effect = AgentAuthError(
        "I can't reach the credential store right now. Please try again shortly."
    )
    await runner.handle_message(**TURN)

    auth_store.slack_links.create.assert_not_called()
    assert slack_client.post_message.await_args.kwargs.get("blocks") is None


@pytest.mark.asyncio
async def test_failed_relogin_prompt_reports_undelivered(runner, slack_client, auth_store) -> None:
    auth_store.okta_tokens.ensure_fresh.side_effect = AgentAuthError(
        "Your session has expired.", needs_relogin=True
    )
    # Both delivery routes fail: the in-stream error AND the plain-post fallback.
    slack_client.stop_stream.side_effect = RuntimeError("slack down")
    slack_client.post_message.side_effect = RuntimeError("slack down")
    assert await runner.handle_message(**TURN) is False


@pytest.mark.asyncio
async def test_auth_error_message_shown_verbatim(
    runner, slack_client, auth_store, langgraph
) -> None:
    auth_store.okta_tokens.ensure_fresh.side_effect = AgentAuthError(
        "Your session has expired. Please sign in again to continue.",
        needs_relogin=True,
    )
    await runner.handle_message(**TURN)

    langgraph.stream_thinking_steps.assert_not_called()
    assert "session has expired" in slack_client.post_message.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_upstream_error_is_generic(runner, slack_client, langgraph) -> None:
    """Never leak upstream detail into Slack."""
    langgraph.stream_thinking_steps.side_effect = lambda *a, **k: _failing_aiter([])
    await runner.handle_message(**TURN)

    text = _stop_stream_text(slack_client)
    assert "traceback" not in text
    assert "secrets here" not in text


@pytest.mark.asyncio
async def test_empty_reply_falls_back_to_error(runner, slack_client, langgraph) -> None:
    langgraph.get_thread_state.return_value = {"values": {"messages": []}}
    await runner.handle_message(**TURN)
    answer = _stop_stream_text(slack_client)
    assert "something went wrong" in answer.lower()


@pytest.mark.asyncio
async def test_handle_message_never_raises(runner, slack_client) -> None:
    slack_client.post_message.side_effect = RuntimeError("slack unreachable")
    await runner.handle_message(**TURN)


@pytest.mark.asyncio
async def test_missing_thread_id_is_handled(runner, slack_repo, langgraph, slack_client) -> None:
    slack_repo.get_lgp_thread_id.return_value = None
    langgraph.create_thread.return_value = {}
    await runner.handle_message(**TURN)
    assert slack_client.post_message.await_args.kwargs["text"]


# ---------------------------------------------------------------------------
# _final_answer — answer text, sources, and feedback message_id together
# ---------------------------------------------------------------------------


def test_final_answer_returns_message_id_from_matched_ai_message(runner) -> None:
    state = {"values": {"messages": [{"type": "ai", "content": "a", "id": "msg-123"}]}}
    reply, _sources, message_id = runner._final_answer(state)
    assert reply == "a"
    assert message_id == "msg-123"


def test_final_answer_flat_message_has_no_message_id(runner) -> None:
    """The flat {"message": ...} shape carries no message id — no feedback
    buttons can be attached when the agent's response uses this shape."""
    state = {"values": {"message": "hello"}}
    reply, _sources, message_id = runner._final_answer(state)
    assert reply == "hello"
    assert message_id == ""


def test_final_answer_no_assistant_message_has_no_message_id(runner) -> None:
    _reply, sources, message_id = runner._final_answer({"values": {}})
    assert message_id == ""
    assert sources is None


# ---------------------------------------------------------------------------
# _fallback_title
# ---------------------------------------------------------------------------


def test_fallback_title_truncates_words() -> None:
    title = _fallback_title("one two three four five six seven eight")
    assert title == "one two three four five six"


def test_fallback_title_caps_length() -> None:
    assert len(_fallback_title("x" * 200)) <= 48


def test_fallback_title_handles_empty() -> None:
    assert _fallback_title("") == "New conversation"


# ---------------------------------------------------------------------------
# mirror_web_turn — a turn taken in the web UI echoed into its Slack thread
# ---------------------------------------------------------------------------

ANSWER = "You have 12 days."
WEB_QUESTION = "what about next year?"
SLACK_LOCATION = {
    "enterprise_id": "E1",
    "slack_channel_id": "D123",
    "slack_thread_ts": "1726790000.1",
    "slack_user_id": "U456",
    "user_sub": USER_SUB,
    "channel_type": "im",
}


def _mirror_deps(*, location=SLACK_LOCATION) -> dict:
    repo = MagicMock()
    repo.get_slack_location = AsyncMock(return_value=location)
    client = MagicMock()
    client.post_message = AsyncMock(return_value={"ok": True})
    return {"slack_repo": repo, "slack_client": client}


async def _mirror(**overrides) -> tuple[bool, dict]:
    deps = _mirror_deps(**{k: v for k, v in overrides.items() if k == "location"})
    posted = await mirror_web_turn(
        lgp_thread_id=LGP_THREAD,
        user_sub=overrides.get("user_sub", USER_SUB),
        question=overrides.get("question", WEB_QUESTION),
        answer=overrides.get("answer", ANSWER),
        **deps,
    )
    return posted, deps


@pytest.mark.asyncio
async def test_web_turn_is_posted_to_the_mapped_slack_thread() -> None:
    posted, deps = await _mirror()
    assert posted is True

    for call in deps["slack_client"].post_message.await_args_list:
        assert call.kwargs["channel"] == "D123"
        assert call.kwargs["thread_ts"] == "1726790000.1"


@pytest.mark.asyncio
async def test_question_and_answer_are_separate_messages() -> None:
    """One blob makes it near-impossible to see where the question ends."""
    _posted, deps = await _mirror()
    calls = deps["slack_client"].post_message.await_args_list
    assert len(calls) == 2

    question_text = calls[0].kwargs["text"]
    assert question_text.startswith(f"_{_WEB_TURN_MARKER}_")
    assert WEB_QUESTION in question_text
    # The answer must NOT be bundled into the question's bubble.
    assert ANSWER not in question_text
    assert calls[1].kwargs["text"] == ANSWER


@pytest.mark.asyncio
async def test_answer_is_rendered_through_the_slack_converter() -> None:
    """The mirrored answer goes through the same GFM-to-Block-Kit converter as the streamed
    one, so it is escaped and link-restricted rather than handed to Slack as raw Markdown."""
    _posted, deps = await _mirror()
    answer_call = deps["slack_client"].post_message.await_args_list[1]
    assert answer_call.kwargs["blocks"] == markdown_to_slack_blocks(ANSWER)
    assert all(b["type"] != "markdown" for b in answer_call.kwargs["blocks"])
    # text= is still sent, as Slack's notification/accessibility fallback.
    assert answer_call.kwargs["text"] == ANSWER


@pytest.mark.asyncio
async def test_hostile_question_and_answer_are_neutralised() -> None:
    """The question and the answer's blocks and ``text`` fallback all escape control syntax."""
    _posted, deps = await _mirror(
        question="hi <!here> <@U0EVIL>", answer="ping <!channel> [login](javascript:alert(1))"
    )
    question_call, answer_call = deps["slack_client"].post_message.await_args_list
    texts = [
        question_call.kwargs["text"],
        answer_call.kwargs["text"],
        answer_call.kwargs["blocks"][0]["text"]["text"],
    ]
    for text in texts:
        for bad in ("<!here>", "<@U0EVIL>", "<!channel>", "<javascript"):
            assert bad not in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "long_answer",
    [
        "\n".join(f"line {i}" for i in range(4000)),
        "<" * 4000,  # escapes to 4x its length, so the raw cut alone would overshoot
        "&" * 10000,  # worst case: 5x
    ],
    ids=["plain", "expanding-lt", "expanding-amp"],
)
async def test_long_answer_is_split_not_truncated(long_answer: str) -> None:
    """Slack's 12,000 cap is per payload, so a long answer needs its own messages —
    extra blocks in one would not help, and dropping the tail is silent data loss. The cap
    applies to the escaped fallback text actually sent, not the raw answer."""
    assert len(long_answer) > 3000

    _posted, deps = await _mirror(answer=long_answer)
    calls = deps["slack_client"].post_message.await_args_list
    # One question bubble, then the answer across however many pieces it needs.
    answer_calls = calls[1:]
    assert len(answer_calls) > 1

    # Every piece is its own message, and the fallback text still adds up to the answer.
    assert "".join(c.kwargs["text"] for c in answer_calls) == escape_mrkdwn(long_answer)
    for call in answer_calls:
        assert len(call.kwargs["text"]) <= 12000
        assert call.kwargs["blocks"]


@pytest.mark.asyncio
async def test_answer_only_when_there_is_no_question() -> None:
    """No question text means no empty bubble in front of the answer."""
    _posted, deps = await _mirror(question="")
    calls = deps["slack_client"].post_message.await_args_list
    assert len(calls) == 1
    assert calls[0].kwargs["text"] == ANSWER


@pytest.mark.asyncio
async def test_web_only_thread_posts_nothing() -> None:
    """The common case: a thread that never came from Slack."""
    posted, deps = await _mirror(location=None)
    assert posted is False
    deps["slack_client"].post_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_owner_mismatch_does_not_post() -> None:
    """Fails closed — posting here would disclose one user's turn to another."""
    posted, deps = await _mirror(user_sub="00u-somebody-else")
    assert posted is False
    deps["slack_client"].post_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_no_answer_posts_nothing() -> None:
    """The caller reads the answer under the thread lock; "" means do not mirror."""
    posted, deps = await _mirror(answer="")
    assert posted is False
    deps["slack_client"].post_message.assert_not_awaited()
    # Cheap guard first — no point querying the DB for a turn we will not post.
    deps["slack_repo"].get_slack_location.assert_not_awaited()


@pytest.mark.asyncio
async def test_slack_failure_is_swallowed() -> None:
    """A courtesy echo must never surface as an error on the web response."""
    deps = _mirror_deps()
    deps["slack_client"].post_message.side_effect = RuntimeError("slack down")
    posted = await mirror_web_turn(
        lgp_thread_id=LGP_THREAD,
        user_sub=USER_SUB,
        question=WEB_QUESTION,
        answer=ANSWER,
        **deps,
    )
    assert posted is False


@pytest.mark.asyncio
async def test_lookup_failure_is_swallowed() -> None:
    deps = _mirror_deps()
    deps["slack_repo"].get_slack_location.side_effect = RuntimeError("db gone")
    posted = await mirror_web_turn(
        lgp_thread_id=LGP_THREAD,
        user_sub=USER_SUB,
        question=WEB_QUESTION,
        answer=ANSWER,
        **deps,
    )
    assert posted is False


# ---------------------------------------------------------------------------
# A Slack turn is announced to the other surfaces
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_slack_turn_is_announced(
    slack_client, slack_repo, langgraph, auth_store, thread_lock
) -> None:
    """Slack-initiated turns must reach other surfaces too, or a conversation only
    stays in step in one direction."""
    heard: list[CompletedTurn] = []

    async def _elsewhere(turn: CompletedTurn) -> None:
        heard.append(turn)

    registry = TurnListeners()
    registry.register("elsewhere", _elsewhere)

    delegation = MagicMock()
    delegation.enabled = False
    registry_mock = MagicMock()
    registry_mock.__iter__ = lambda self: iter([])
    runner = SlackAgentRunner(
        slack_client=slack_client,
        slack_repo=slack_repo,
        langgraph=langgraph,
        auth_store=auth_store,
        okta_auth=MagicMock(),
        delegation=delegation,
        registry=registry_mock,
        settings=get_settings(),
        redis_client=fakeredis.FakeRedis(),
        thread_lock=thread_lock,
        turn_listeners=registry,
    )

    await runner.handle_message(**TURN)
    await asyncio.sleep(0)
    await asyncio.sleep(0)

    assert len(heard) == 1
    assert heard[0].origin == "slack"
    assert heard[0].thread_id == LGP_THREAD
    assert heard[0].question == TURN["text"]
    assert heard[0].answer == ANSWER


@pytest.mark.asyncio
async def test_failed_slack_turn_is_not_announced(
    streaming_runner, langgraph, slack_client
) -> None:
    """Nothing to propagate when the run never produced an answer."""
    heard: list[CompletedTurn] = []

    async def _elsewhere(turn: CompletedTurn) -> None:
        heard.append(turn)

    streaming_runner._listeners.register("elsewhere", _elsewhere)
    langgraph.stream_thinking_steps = MagicMock(side_effect=lambda *a, **k: _failing_aiter([]))

    await streaming_runner.handle_message(**TURN)
    await asyncio.sleep(0)

    assert heard == []


# ---------------------------------------------------------------------------
# make_slack_turn_listener — the registered mirror for a completed web turn
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_listener_mirrors_the_turn_into_slack(slack_client) -> None:
    repo = MagicMock()
    repo.get_slack_location = AsyncMock(return_value=SLACK_LOCATION)
    listener = make_slack_turn_listener(slack_repo=repo, slack_client=slack_client)

    await listener(
        CompletedTurn(
            thread_id=LGP_THREAD,
            user_sub=USER_SUB,
            question=WEB_QUESTION,
            answer=ANSWER,
            origin=ORIGIN_WEB,
        )
    )

    calls = slack_client.post_message.await_args_list
    assert WEB_QUESTION in calls[0].kwargs["text"]
    assert calls[1].kwargs["text"] == ANSWER


@pytest.mark.asyncio
async def test_listener_renders_sources_into_block_kit(slack_client) -> None:
    """CompletedTurn carries plain Source objects so each surface formats them its
    own way — Block Kit is this module's concern, not the router's."""
    repo = MagicMock()
    repo.get_slack_location = AsyncMock(return_value=SLACK_LOCATION)
    listener = make_slack_turn_listener(slack_repo=repo, slack_client=slack_client)

    await listener(
        CompletedTurn(
            thread_id=LGP_THREAD,
            user_sub=USER_SUB,
            question=WEB_QUESTION,
            answer=ANSWER,
            origin=ORIGIN_WEB,
            sources=[Source(uri="https://docs/pto", title="PTO Policy")],
        )
    )

    blocks = slack_client.post_message.await_args_list[1].kwargs["blocks"]
    assert blocks[-1]["type"] == "context"
    assert "<https://docs/pto|PTO Policy (docs)>" in blocks[-1]["elements"][0]["text"]


# ---------------------------------------------------------------------------
# Citation sources — rendered under the answer, as the web UI does
# ---------------------------------------------------------------------------


SOURCED_STATE = {
    "values": {
        "messages": [
            {
                "type": "ai",
                "content": ANSWER,
                "response_metadata": {
                    "sources": [
                        {"uri": "https://docs/pto", "title": "PTO Policy"},
                        {"uri": "https://docs/leave", "title": "Leave Guide"},
                    ]
                },
            }
        ]
    }
}


def _stop_blocks(slack_client) -> list[dict] | None:
    """The citation ``context`` blocks from the most recent ``stop_stream``
    call, or ``None`` when there are none — ``blocks`` itself always carries
    the converted answer too (see ``_stop_stream``), so citations are picked
    out by type rather than assumed to be the whole list or at a fixed index."""
    blocks = slack_client.stop_stream.await_args.kwargs.get("blocks") or []
    context_blocks = [b for b in blocks if b.get("type") == "context"]
    return context_blocks or None


@pytest.mark.asyncio
async def test_sources_render_under_the_answer(streaming_runner, slack_client, langgraph) -> None:
    langgraph.get_thread_state.return_value = SOURCED_STATE
    await streaming_runner.handle_message(**TURN)

    blocks = _stop_blocks(slack_client)
    assert blocks is not None
    text = blocks[0]["elements"][0]["text"]
    # Slack's own link syntax, so the title renders as the label.
    assert "<https://docs/pto|PTO Policy (docs)>" in text
    assert "<https://docs/leave|Leave Guide (docs)>" in text
    # A context block keeps them visually subordinate to the answer.
    assert blocks[0]["type"] == "context"
    # The answer itself is unchanged — rendered via blocks (GFM-to-Slack
    # conversion), not the separate markdown_text chunk.
    assert _stop_stream_text(slack_client) == ANSWER


@pytest.mark.asyncio
async def test_no_blocks_when_there_are_no_sources(streaming_runner, slack_client) -> None:
    """Most answers have no citations — they must not get an empty block."""
    await streaming_runner.handle_message(**TURN)
    assert _stop_blocks(slack_client) is None


@pytest.mark.asyncio
async def test_a_divider_separates_the_sources_from_the_answer(
    streaming_runner, slack_client, langgraph
) -> None:
    """Without it a long citation list reads as a continuation of the answer."""
    langgraph.get_thread_state.return_value = SOURCED_STATE
    await streaming_runner.handle_message(**TURN)

    blocks = slack_client.stop_stream.await_args.kwargs["blocks"]
    types = [b.get("type") for b in blocks]
    assert "divider" in types
    # Immediately before the citations, and after the answer.
    assert types.index("divider") == types.index("context") - 1
    assert types.index("divider") > 0


@pytest.mark.asyncio
async def test_no_divider_when_there_are_no_sources(streaming_runner, slack_client) -> None:
    """A citation-free answer must not grow a trailing rule."""
    await streaming_runner.handle_message(**TURN)
    blocks = slack_client.stop_stream.await_args.kwargs.get("blocks") or []
    assert not [b for b in blocks if b.get("type") == "divider"]


@pytest.mark.asyncio
async def test_every_source_is_shown(streaming_runner, slack_client, langgraph) -> None:
    """No cap: an answer citing 50 documents must show all 50. Slack limits a single
    context element to 3,000 characters, so they are packed across elements rather
    than dropped."""
    langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {
                    "type": "ai",
                    "content": ANSWER,
                    "response_metadata": {
                        "sources": [
                            {
                                "uri": f"https://okta.sharepoint.com/sites/policies/doc-{i}.pdf",
                                "title": f"Policy Document Number {i}",
                            }
                            for i in range(50)
                        ]
                    },
                }
            ]
        }
    }
    await streaming_runner.handle_message(**TURN)

    blocks = _stop_blocks(slack_client)
    rendered = "".join(e["text"] for b in blocks for e in b["elements"])
    for i in range(50):
        assert f"doc-{i}.pdf" in rendered

    # Every element stays inside Slack's own ceilings, so nothing is rejected.
    for block in blocks:
        assert len(block["elements"]) <= 10
        for element in block["elements"]:
            assert len(element["text"]) <= 3000


@pytest.mark.asyncio
async def test_long_titles_are_not_truncated(streaming_runner, slack_client, langgraph) -> None:
    """The label is what makes a citation recognisable — cutting it loses meaning."""
    title = "Okta Global Travel, Meeting and Expense Reimbursement Policy, Revision 3, 2026"
    langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {
                    "type": "ai",
                    "content": ANSWER,
                    "response_metadata": {
                        "sources": [{"uri": "https://docs/long", "title": title}]
                    },
                }
            ]
        }
    }
    await streaming_runner.handle_message(**TURN)

    text = _stop_blocks(slack_client)[0]["elements"][0]["text"]
    assert f"<https://docs/long|{title} (docs)>" in text


@pytest.mark.asyncio
async def test_source_title_falls_back_to_the_uri(
    streaming_runner, slack_client, langgraph
) -> None:
    """An untitled citation still needs a readable label."""
    langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {
                    "type": "ai",
                    "content": ANSWER,
                    "response_metadata": {"sources": [{"uri": "https://docs/untitled"}]},
                }
            ]
        }
    }
    await streaming_runner.handle_message(**TURN)

    text = _stop_blocks(slack_client)[0]["elements"][0]["text"]
    assert "<https://docs/untitled|https://docs/untitled (docs)>" in text


@pytest.mark.asyncio
async def test_hostile_source_is_not_a_live_link_or_mention(
    streaming_runner, slack_client, langgraph
) -> None:
    langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {
                    "type": "ai",
                    "content": ANSWER,
                    "response_metadata": {
                        "sources": [
                            {"uri": "javascript:alert(1)", "title": "x <!channel>"},
                            {"uri": "https://ok.example/a>b|c", "title": "<@U0EVIL>"},
                            {"uri": "https://\u043ekta.com/x", "title": "Okta"},
                        ]
                    },
                }
            ]
        }
    }
    await streaming_runner.handle_message(**TURN)

    text = "".join(e["text"] for e in _stop_blocks(slack_client)[0]["elements"])
    assert "<javascript" not in text and "<!channel>" not in text
    assert "1. x &lt;!channel&gt;" in text  # unsafe URI: shown as text, not a link
    assert "<https://ok.example/a%3Eb%7Cc|&lt;@U0EVIL&gt; (ok.example)>" in text
    assert "<https://xn--kta-red.com/x|Okta (xn--kta-red.com)>" in text  # homograph shown as punycode


@pytest.mark.asyncio
async def test_pipe_in_a_title_cannot_break_the_link(
    streaming_runner, slack_client, langgraph
) -> None:
    """`|` separates uri from label in Slack's syntax, so a raw one would corrupt it."""
    langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {
                    "type": "ai",
                    "content": ANSWER,
                    "response_metadata": {"sources": [{"uri": "https://docs/a", "title": "A|B>C"}]},
                }
            ]
        }
    }
    await streaming_runner.handle_message(**TURN)

    text = _stop_blocks(slack_client)[0]["elements"][0]["text"]
    # `|` becomes `-` (it is the link delimiter); `>` is escaped, not deleted.
    assert "<https://docs/a|A-B&gt;C (docs)>" in text


@pytest.mark.asyncio
async def test_mirrored_turn_shows_sources_on_its_last_message(slack_client) -> None:
    """Citations belong under the END of the answer — repeating them per split piece
    would read as separate answers."""
    repo = MagicMock()
    repo.get_slack_location = AsyncMock(return_value=SLACK_LOCATION)
    blocks = [{"type": "context", "elements": [{"type": "mrkdwn", "text": "*Sources:* x"}]}]

    await mirror_web_turn(
        lgp_thread_id=LGP_THREAD,
        user_sub=USER_SUB,
        question=WEB_QUESTION,
        answer=ANSWER,
        source_blocks=blocks,
        slack_repo=repo,
        slack_client=slack_client,
    )

    calls = slack_client.post_message.await_args_list
    # [0] is the question bubble, [1] the answer.
    assert calls[0].kwargs.get("blocks") is None
    assert calls[1].kwargs["blocks"][-1] == blocks[0]


# ---------------------------------------------------------------------------
# Web-side mirror helpers (app.api.v1.routers.langgraph)
# ---------------------------------------------------------------------------
# These live in the router but belong to this feature, so they are tested here
# beside mirror_web_turn rather than in a file of their own.
#
# The ordering is the point: ``_mirrorable_answer`` runs while the caller still
# holds the thread lock, because reading state after release would race the next
# turn's checkpoint and could pair this turn's question with that turn's answer.


MIRROR_ANSWER = "You have 12 days."
MIRROR_READY_STATE = {"values": {"messages": [{"type": "ai", "content": MIRROR_ANSWER}]}}


def _mirror_request(
    *,
    listeners: int = 1,
    state: object = MIRROR_READY_STATE,
    raises: Exception | None = None,
) -> MagicMock:
    """A request whose app.state carries only what the router now knows about.

    ``listeners`` is a count because the router's single question is "is anyone
    listening?" — it has no idea which surfaces those are.
    """
    langgraph = MagicMock()
    langgraph.get_thread_state = (
        AsyncMock(side_effect=raises) if raises else AsyncMock(return_value=state)
    )
    registry = TurnListeners()
    for i in range(listeners):
        registry.register(f"surface-{i}", AsyncMock())
    request = MagicMock()
    request.app.state = SimpleNamespace(
        turn_listeners=registry,
        langgraph=langgraph,
    )
    return request


async def _mirrorable(**kwargs) -> str:
    """The announced answer, or "" when the turn must not be announced."""
    request = _mirror_request(**{k: v for k, v in kwargs.items() if k != "completed"})
    turn = await _completed_turn(
        request,
        thread_id="t1",
        user_sub=USER_SUB,
        question="follow-up",
        access_token="tok",
        completed=kwargs.get("completed", True),
    )
    return turn.answer if turn is not None else ""


# ── _web_turn_question ────────────────────────────────────────────────────────


def test_plain_text_turn_uses_the_message() -> None:
    assert _submitted_question("how much PTO?", None) == "how much PTO?"


def test_hitl_form_submission_renders_its_values() -> None:
    """A v2 form submission puts the user's answer in form_values and is allowed to
    send an empty message, so using message alone would echo a reply to nothing."""
    rendered = _submitted_question("", {"environment": "prod", "urgency": "high"})
    assert "environment: prod" in rendered
    assert "urgency: high" in rendered


def test_message_wins_over_form_values() -> None:
    assert _submitted_question("real question", {"q1": "ignored"}) == "real question"


def test_blank_message_and_no_form_values_render_nothing() -> None:
    assert _submitted_question("   ", None) == ""


# ── _slack_mirror_enabled ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_nothing_announced_when_no_one_is_listening() -> None:
    """An unregistered surface IS the off switch — no second flag to keep in step."""
    assert await _mirrorable(listeners=0) == ""


# ── _mirrorable_answer ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_completed_turn_yields_its_answer() -> None:
    assert await _mirrorable() == MIRROR_ANSWER


@pytest.mark.asyncio
async def test_incomplete_turn_yields_nothing() -> None:
    """A browser disconnect mid-run leaves the PREVIOUS turn's answer in state, so
    mirroring it would pair this question with the last answer."""
    assert await _mirrorable(completed=False) == ""


@pytest.mark.asyncio
async def test_paused_turn_yields_nothing() -> None:
    """A HITL prompt cannot be actioned from Slack yet — a dead end there."""
    paused = {
        "values": {"messages": [{"type": "ai", "content": "Approve this?"}]},
        "tasks": [{"interrupts": [{"value": {"question": "Approve?"}}]}],
    }
    assert await _mirrorable(state=paused) == ""


@pytest.mark.asyncio
async def test_state_read_failure_yields_nothing() -> None:
    assert await _mirrorable(raises=RuntimeError("lgp down")) == ""


@pytest.mark.asyncio
async def test_no_state_read_when_slack_is_off() -> None:
    """Every web turn hits this path, so it must not cost an LGP round trip when
    Slack is not even configured."""
    request = _mirror_request(listeners=0)
    await _completed_turn(
        request,
        thread_id="t1",
        user_sub=USER_SUB,
        question="q",
        access_token="tok",
        completed=True,
    )
    request.app.state.langgraph.get_thread_state.assert_not_awaited()


# ── wiring ────────────────────────────────────────────────────────────────────
# The helpers above are unit-tested, but a helper that is never called is no fix.


def test_route_reads_state_before_releasing_the_lock() -> None:
    """Order is load-bearing: once the lock is free the next turn can advance the
    checkpoint, and a later read would pair this question with that answer."""
    source = Path(langgraph_router.__file__).read_text()
    body = source.split("async def _stream_run_impl")[1]
    # The iterator's finally — sliced from the state read so the earlier
    # setup-failure unlock is not what gets compared.
    read = body.index("_completed_turn(")
    assert read < body.index("thread_lock.unlock(", read)


def test_route_passes_form_values_to_the_question_renderer() -> None:
    """A v2 HITL submission sends an empty message, so passing `message` alone would
    echo the answer with no sign of what the user submitted."""
    source = Path(langgraph_router.__file__).read_text()
    body = source.split("async def _stream_run_impl")[1]
    assert "question=_submitted_question(message, form_values)" in body
# HITL pause — a wait_run response can pause instead of completing
# ---------------------------------------------------------------------------

_APPROVAL_PAYLOAD = {
    "type": "tool_approval",
    "tool_call_id": "call_1",
    "tool_name": "submit_hr_case",
    "tool_args": {"user_message": "File a case"},
    "decisions": ["approve", "reject"],
}

_ASK_USER_PAYLOAD = {
    "type": "ask_user",
    "tool_call_id": "call_2",
    "question": "What date did this start?",
}

_ASK_USER_WITH_SELECT_PAYLOAD = {
    "type": "ask_user",
    "tool_call_id": "call_3",
    "question": "What type of issue do you need help with?",
    "form": {
        "fields": [
            {
                "id": "q1",
                "component_type": "select",
                "label": "Issue type",
                "options": [
                    {"label": "Hardware Issue", "value": "hardware_issue"},
                    {"label": "Software Access", "value": "software_access"},
                ],
            }
        ]
    },
}


def _paused_state(payload: dict) -> dict:
    """A ``/threads/{id}/state`` response carrying one pending interrupt —
    the shape ``extract_interrupts`` reads, which the streamed path now
    checks via ``get_thread_state`` instead of a ``wait_run`` response."""
    return {"tasks": [{"interrupts": [{"value": payload}]}]}


_UNPAUSED_STATE = {"tasks": []}


def _pause_on_this_turn(langgraph, payload: dict) -> None:
    """Thread starts unpaused (the pre-run is-paused check sees nothing to
    resume) and ends paused after this turn's own run (the post-stream
    check reads the fresh interrupt) — the shape a *new* pause takes,
    as opposed to a message arriving on an *already*-paused thread."""
    langgraph.get_thread_state = AsyncMock(
        side_effect=[_UNPAUSED_STATE, _paused_state(payload)]
    )


@pytest.mark.asyncio
async def test_tool_approval_pause_posts_a_card_with_buttons(runner, langgraph, slack_client) -> None:
    _pause_on_this_turn(langgraph, _APPROVAL_PAYLOAD)
    await runner.handle_message(**TURN)

    blocks = slack_client.stop_stream.await_args.kwargs["blocks"]
    actions_block = next(b for b in blocks if b.get("type") == "actions")
    # Each button's value carries the interrupt's own tool_call_id so a
    # resume can notice a stale click against an interrupt that already
    # resolved — see build_approval_blocks/_encode_decision_value.
    assert [b["value"] for b in actions_block["elements"]] == ["approve:call_1", "reject:call_1"]
    assert "File a case" in _stop_stream_text(slack_client)


@pytest.mark.asyncio
async def test_ask_user_with_form_posts_fill_out_form_button(
    runner, langgraph, slack_client
) -> None:
    """ask_user with a form gets a "Fill out form" button (opens a modal —
    build_ask_user_modal_view), not the Submit/Cancel tool_approval buttons
    and not any inline per-field elements — the two interrupt kinds have
    different action_id namespaces and resume contracts."""
    _pause_on_this_turn(langgraph, _ASK_USER_WITH_SELECT_PAYLOAD)
    await runner.handle_message(**TURN)

    blocks = slack_client.stop_stream.await_args.kwargs.get("blocks") or []
    actions_blocks = [b for b in blocks if b.get("type") == "actions"]
    assert actions_blocks, "expected a 'Fill out form' actions block"
    action_ids = {el["action_id"] for b in actions_blocks for el in b["elements"]}
    assert action_ids == {"hitl_ask_user_open_modal"}
    assert "What type of issue" in _stop_stream_text(slack_client)


@pytest.mark.asyncio
async def test_ask_user_without_form_posts_plain_text_no_button(
    runner, langgraph, slack_client
) -> None:
    """An ask_user/clarification pause with no form at all has nothing to
    fill out, so it must render as plain text with no button."""
    _pause_on_this_turn(langgraph, _ASK_USER_PAYLOAD)
    await runner.handle_message(**TURN)

    blocks = slack_client.stop_stream.await_args.kwargs.get("blocks") or []
    assert not any(b.get("type") == "actions" for b in blocks)
    assert "What date did this start?" in _stop_stream_text(slack_client)


@pytest.mark.asyncio
async def test_single_text_question_pause_is_answered_by_a_typed_reply(
    runner, langgraph, slack_client, redis_client,
) -> None:
    """The backend always attaches a form, even to a plain clarifying question
    (one ``input_text`` field). Like the web UI, Slack must treat that as a plain
    question — no "Fill out form" button, no form-pause flag — so the user's
    typed reply resumes the thread instead of being nudged toward a modal."""
    payload = {
        **_ASK_USER_PAYLOAD,
        "form": {
            "fields": [
                {"id": "q1", "component_type": "input_text", "label": "What date did this start?"},
            ],
        },
    }
    langgraph.get_thread_state = AsyncMock(
        side_effect=[_UNPAUSED_STATE, _paused_state(payload), _paused_state(payload), _UNPAUSED_STATE]
    )

    await runner.handle_message(**TURN)  # the question arrives

    blocks = slack_client.stop_stream.await_args.kwargs.get("blocks") or []
    assert not any(b.get("type") == "actions" for b in blocks)
    assert "What date did this start?" in _stop_stream_text(slack_client)
    assert get_form_pause(redis_client, channel_id=TURN["channel_id"], thread_ts=TURN["thread_ts"]) is None

    await runner.handle_message(**TURN)  # the user types their answer

    slack_client.post_ephemeral.assert_not_awaited()
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {"message": TURN["text"]}
    assert slack_client.post_message.await_args.kwargs["text"] == ANSWER


@pytest.mark.asyncio
async def test_pause_sets_status_suspended_not_active(runner, langgraph, slack_client) -> None:
    """A pause's "suspended" status rides stop_stream's own session_status
    param, not a separate set_session_status call — so the finally block's
    unconditional "active" set must be the one skipped, not asserted away."""
    _pause_on_this_turn(langgraph, _APPROVAL_PAYLOAD)
    await runner.handle_message(**TURN)
    assert _statuses(slack_client) == ["processing"]
    assert slack_client.stop_stream.await_args.kwargs["session_status"] == "suspended"


@pytest.mark.asyncio
async def test_no_pause_sets_status_active_as_before(runner, slack_client) -> None:
    """Regression: the pause branch must not change the ordinary completion path."""
    await runner.handle_message(**TURN)
    assert _statuses(slack_client) == ["processing", "active"]


@pytest.mark.asyncio
async def test_pause_releases_the_lock(runner, langgraph, thread_lock) -> None:
    _pause_on_this_turn(langgraph, _APPROVAL_PAYLOAD)
    await runner.handle_message(**TURN)
    thread_lock.unlock.assert_called_once_with(LGP_THREAD, "lock-token")


@pytest.mark.asyncio
async def test_handle_message_returns_true_on_pause(runner, langgraph) -> None:
    """A posted card counts as delivered — the de-dupe claim must not be released."""
    _pause_on_this_turn(langgraph, _APPROVAL_PAYLOAD)
    assert await runner.handle_message(**TURN) is True


# ---------------------------------------------------------------------------
# Two-strike handling for a typed reply during an active form-modal pause
# ---------------------------------------------------------------------------

FORM_CARD_TS = "1726790010.1"


@pytest.mark.asyncio
async def test_first_stray_message_gets_an_ephemeral_nudge(
    runner, redis_client, slack_client, langgraph,
) -> None:
    mark_form_pause(
        redis_client,
        channel_id=TURN["channel_id"],
        thread_ts=TURN["thread_ts"],
        card_message_ts=FORM_CARD_TS,
    )
    result = await runner.handle_message(**TURN)

    slack_client.post_ephemeral.assert_awaited_once()
    kwargs = slack_client.post_ephemeral.await_args.kwargs
    assert kwargs["channel"] == TURN["channel_id"]
    assert kwargs["user"] == TURN["slack_user_id"]
    assert "Fill out form" in kwargs["text"]
    assert result is True

    # The agent is never consulted on a first stray message.
    langgraph.stream_thinking_steps.assert_not_called()
    # Nothing about the pause itself changes — the button stays live.
    pause = get_form_pause(redis_client, channel_id=TURN["channel_id"], thread_ts=TURN["thread_ts"])
    assert pause == {"card_message_ts": FORM_CARD_TS, "strikes": 1}


@pytest.mark.asyncio
async def test_second_stray_message_cancels_the_pause_and_runs_a_fresh_turn(
    runner, redis_client, slack_client, langgraph, hitl_handler,
) -> None:
    mark_form_pause(
        redis_client,
        channel_id=TURN["channel_id"],
        thread_ts=TURN["thread_ts"],
        card_message_ts=FORM_CARD_TS,
    )
    await runner.handle_message(**TURN)  # strike 1
    await runner.handle_message(**TURN)  # strike 2

    hitl_handler.cancel_ask_user_pause.assert_awaited_once_with(
        enterprise_id=TURN["enterprise_id"],
        channel_id=TURN["channel_id"],
        thread_ts=TURN["thread_ts"],
        card_message_ts=FORM_CARD_TS,
        clicking_slack_user_id=TURN["slack_user_id"],
    )
    # The typed text that triggered the cancel becomes an ordinary new turn.
    langgraph.stream_thinking_steps.assert_called_once()
    # The pause is fully cleared — a later message is treated normally.
    assert get_form_pause(redis_client, channel_id=TURN["channel_id"], thread_ts=TURN["thread_ts"]) is None


@pytest.mark.asyncio
async def test_second_stray_message_without_a_wired_hitl_handler_still_runs_the_turn(
    slack_client, slack_repo, langgraph, auth_store, thread_lock, redis_client,
) -> None:
    """No hitl_handler constructor arg (e.g. Slack HITL disabled) must not
    strand the pause state or block the fresh turn."""
    delegation = MagicMock()
    delegation.enabled = False
    registry = MagicMock()
    registry.__iter__ = lambda self: iter([])
    runner_without_hitl = SlackAgentRunner(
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
    mark_form_pause(
        redis_client,
        channel_id=TURN["channel_id"],
        thread_ts=TURN["thread_ts"],
        card_message_ts=FORM_CARD_TS,
    )
    await runner_without_hitl.handle_message(**TURN)  # strike 1
    await runner_without_hitl.handle_message(**TURN)  # strike 2

    langgraph.stream_thinking_steps.assert_called_once()
    assert get_form_pause(redis_client, channel_id=TURN["channel_id"], thread_ts=TURN["thread_ts"]) is None


@pytest.mark.asyncio
async def test_no_pause_tracked_runs_the_turn_normally(runner, redis_client, langgraph) -> None:
    """Regression: a thread with no tracked pause must behave exactly as
    before this feature existed."""
    assert get_form_pause(redis_client, channel_id=TURN["channel_id"], thread_ts=TURN["thread_ts"]) is None
    await runner.handle_message(**TURN)
    langgraph.stream_thinking_steps.assert_called_once()


@pytest.mark.asyncio
async def test_ephemeral_nudge_failure_returns_false(runner, redis_client, slack_client) -> None:
    """Nothing reached the user — the de-dupe claim must be released."""
    mark_form_pause(
        redis_client,
        channel_id=TURN["channel_id"],
        thread_ts=TURN["thread_ts"],
        card_message_ts=FORM_CARD_TS,
    )
    slack_client.post_ephemeral.side_effect = RuntimeError("slack down")
    assert await runner.handle_message(**TURN) is False


@pytest.mark.asyncio
async def test_ask_user_pause_with_a_form_marks_the_thread_as_awaiting_it(
    runner, langgraph, redis_client,
) -> None:
    _pause_on_this_turn(langgraph, _ASK_USER_WITH_SELECT_PAYLOAD)
    await runner.handle_message(**TURN)

    pause = get_form_pause(redis_client, channel_id=TURN["channel_id"], thread_ts=TURN["thread_ts"])
    assert pause is not None
    assert pause["card_message_ts"] == STREAM_TS
    assert pause["strikes"] == 0


@pytest.mark.asyncio
async def test_tool_approval_pause_does_not_mark_a_form_pause(
    runner, langgraph, redis_client,
) -> None:
    """Only an ask_user/clarification pause with a form posts a "Fill out
    form" button — a tool_approval Submit/Cancel card must not be tracked
    as one."""
    _pause_on_this_turn(langgraph, _APPROVAL_PAYLOAD)
    await runner.handle_message(**TURN)

    assert get_form_pause(redis_client, channel_id=TURN["channel_id"], thread_ts=TURN["thread_ts"]) is None


@pytest.mark.asyncio
async def test_ask_user_pause_without_a_form_does_not_mark_a_form_pause(
    runner, langgraph, redis_client,
) -> None:
    """A form-less ask_user/clarification pause has no button to track."""
    _pause_on_this_turn(langgraph, _ASK_USER_PAYLOAD)
    await runner.handle_message(**TURN)

    assert get_form_pause(redis_client, channel_id=TURN["channel_id"], thread_ts=TURN["thread_ts"]) is None


# ---------------------------------------------------------------------------
# Resuming a thread already paused with no tracked form (Copilot finding #6)
#
# Unlike the structured-form two-strike flow above (which checks a Redis
# flag the "Fill out form" button posting sets), a form-less ask_user/
# clarification pause has no flag at all — the only way to notice it is
# reading LGP's own checkpointed state before deciding fresh-vs-resume,
# the same thing the web router's /runs/stream route already does.
# ---------------------------------------------------------------------------


def _already_paused(langgraph, payload: dict) -> None:
    """Thread is paused *before* this message ever arrives — contrast with
    ``_pause_on_this_turn``, where the pause is a product of this turn's own
    run. The resume's own post-resume check reads state again, so pausing
    only applies to the first (pre-run) read; by default the resume finishes
    the turn (the second read finds nothing left pending)."""
    langgraph.get_thread_state = AsyncMock(
        side_effect=[_paused_state(payload), _UNPAUSED_STATE]
    )


@pytest.mark.asyncio
async def test_typed_reply_to_a_paused_noform_thread_resumes_instead_of_a_fresh_run(
    runner, langgraph,
) -> None:
    _already_paused(langgraph, _ASK_USER_PAYLOAD)
    await runner.handle_message(**TURN)

    langgraph.stream_thinking_steps.assert_not_called()
    langgraph.wait_run_streamed.assert_awaited_once()
    assert langgraph.wait_run_streamed.await_args.kwargs["resume_value"] == {"message": TURN["text"]}


@pytest.mark.asyncio
async def test_resumed_reply_is_posted_directly_not_via_the_stream(
    runner, langgraph, slack_client,
) -> None:
    """No live stream exists for this reply — it must go through a plain
    ``chat.postMessage``, not ``start_stream``/``stop_stream``."""
    _already_paused(langgraph, _ASK_USER_PAYLOAD)
    await runner.handle_message(**TURN)

    slack_client.start_stream.assert_not_awaited()
    slack_client.stop_stream.assert_not_awaited()
    slack_client.post_message.assert_awaited_once()
    assert slack_client.post_message.await_args.kwargs["text"] == ANSWER


@pytest.mark.asyncio
async def test_resumed_reply_fallback_text_is_escaped(runner, langgraph, slack_client) -> None:
    """``text`` is Slack's notification fallback and is parsed as mrkdwn, so it is escaped
    like the blocks are."""
    _already_paused(langgraph, _ASK_USER_PAYLOAD)
    langgraph.wait_run_streamed = AsyncMock(return_value=({"message": "hi <!channel> <@U0EVIL>"}, {}))
    await runner.handle_message(**TURN)

    kwargs = slack_client.post_message.await_args.kwargs
    assert kwargs["text"] == "hi &lt;!channel&gt; &lt;@U0EVIL&gt;"
    assert "<!channel>" not in str(kwargs["blocks"])


@pytest.mark.asyncio
async def test_resuming_a_paused_thread_sets_status_processing_then_active(
    runner, langgraph, slack_client,
) -> None:
    """Two "processing"/"active" pairs: ``handle_message``'s own bracketing
    plus ``_resume_paused_turn``'s own (there is no live stream here to
    carry ``session_status`` the way ``stop_stream`` does for a fresh run)."""
    _already_paused(langgraph, _ASK_USER_PAYLOAD)
    await runner.handle_message(**TURN)
    assert _statuses(slack_client) == ["processing", "processing", "active", "active"]


@pytest.mark.asyncio
async def test_resumed_reply_includes_sources_and_feedback_buttons(
    runner, langgraph, slack_client,
) -> None:
    """Regression: a form-less resume used to post the bare answer text
    only, dropping both citations and the thumbs up/down buttons that the
    normal (non-HITL) flow attaches — same bug class as the button-click
    and modal-submit resumes in ``SlackHitlHandler``."""
    langgraph.get_thread_state = AsyncMock(side_effect=[_paused_state(_ASK_USER_PAYLOAD), _UNPAUSED_STATE])
    langgraph.wait_run_streamed = AsyncMock(
        return_value=(
            {
                "messages": [
                    {
                        "type": "ai",
                        "id": "msg-resume-1",
                        "content": ANSWER,
                        "response_metadata": {"sources": [{"uri": "https://a", "title": "A"}]},
                    }
                ]
            },
            {},
        )
    )
    await runner.handle_message(**TURN)

    blocks = slack_client.post_message.await_args.kwargs["blocks"]
    sources_block = next(b for b in blocks if b.get("type") == "context")
    assert "https://a" in sources_block["elements"][0]["text"]
    actions_block = next(b for b in blocks if b.get("type") == "actions")
    assert any(el["value"] == "msg-resume-1" for el in actions_block["elements"])


@pytest.mark.asyncio
async def test_resumed_reply_with_no_message_metadata_has_no_sources_or_feedback(
    runner, langgraph, slack_client,
) -> None:
    """Baseline: the flat ``{"message": ...}`` shape (no AI message object)
    carries neither sources nor an id — must not error, must post plain
    text only, same as before this fix."""
    _already_paused(langgraph, _ASK_USER_PAYLOAD)
    await runner.handle_message(**TURN)

    blocks = slack_client.post_message.await_args.kwargs["blocks"]
    assert all(b.get("type") not in ("context", "actions") for b in blocks)


@pytest.mark.asyncio
async def test_resume_on_a_chained_pause_posts_only_the_next_card(
    runner, langgraph, slack_client,
) -> None:
    """A form-less resume that pauses again before producing a real answer
    must not post the resolved control prompt (hitl_kind-marked, the latest
    AI message in the resume response) as a reply — only the next pause's
    card should be posted."""
    langgraph.get_thread_state = AsyncMock(
        side_effect=[_paused_state(_ASK_USER_PAYLOAD), _paused_state(_APPROVAL_PAYLOAD)]
    )
    langgraph.wait_run_streamed = AsyncMock(
        return_value=(
            {
                "messages": [
                    {
                        "type": "ai",
                        "id": "msg-control-1",
                        "content": "I need one more thing before I continue.",
                        "response_metadata": {"hitl_kind": "ask_user"},
                    },
                    {"type": "human", "content": "more detail"},
                ]
            },
            {},
        )
    )
    await runner.handle_message(**TURN)

    slack_client.post_message.assert_awaited_once()
    actions_block = next(
        b for b in slack_client.post_message.await_args.kwargs["blocks"] if b.get("type") == "actions"
    )
    assert [b["value"] for b in actions_block["elements"]] == ["approve:call_1", "reject:call_1"]


@pytest.mark.asyncio
async def test_next_pause_card_fallback_text_is_escaped(runner, langgraph, slack_client) -> None:
    hostile = {**_APPROVAL_PAYLOAD, "prompt": "Approve <!channel> <@U0EVIL>?"}
    langgraph.get_thread_state = AsyncMock(
        side_effect=[_paused_state(_ASK_USER_PAYLOAD), _paused_state(hostile)]
    )
    langgraph.wait_run_streamed = AsyncMock(return_value=({"message": "ok"}, {}))
    await runner.handle_message(**TURN)

    kwargs = slack_client.post_message.await_args.kwargs
    assert kwargs["text"] == "Approve &lt;!channel&gt; &lt;@U0EVIL&gt;?"
    assert "<!channel>" not in str(kwargs["blocks"])


@pytest.mark.asyncio
async def test_resume_of_a_paused_thread_that_pauses_again_posts_the_next_card(
    runner, langgraph, slack_client,
) -> None:
    """Multi-HITL: the resume's own run can immediately hit another
    interrupt — the next card must still get posted, same as the fresh-run
    pause path does. Only the next card is posted — the resume response's
    stale answer (the just-resolved control prompt) must not also be
    posted as a reply."""
    langgraph.get_thread_state = AsyncMock(
        side_effect=[_paused_state(_ASK_USER_PAYLOAD), _paused_state(_APPROVAL_PAYLOAD)]
    )
    result = await runner.handle_message(**TURN)

    assert result is True
    slack_client.post_message.assert_awaited_once()
    actions_block = next(
        b for b in slack_client.post_message.await_args.kwargs["blocks"] if b.get("type") == "actions"
    )
    assert [b["value"] for b in actions_block["elements"]] == ["approve:call_1", "reject:call_1"]
    # Only one "active" reset is skipped — handle_message's own finally
    # leaves "suspended" standing because this turn returned paused=True.
    assert _statuses(slack_client) == ["processing", "processing", "suspended"]


@pytest.mark.asyncio
async def test_resume_of_a_paused_thread_that_finishes_still_counts_as_delivered(
    runner, langgraph,
) -> None:
    """``handle_message`` returns whether a reply reached the user (its
    own de-dupe-release signal), not whether the thread stayed paused —
    a resume that fully completes the turn is still a delivered reply."""
    _already_paused(langgraph, _ASK_USER_PAYLOAD)
    assert await runner.handle_message(**TURN) is True


@pytest.mark.asyncio
async def test_is_paused_check_failure_defaults_to_a_fresh_run(
    runner, langgraph,
) -> None:
    """Mirrors the web router: if the pre-run state read fails, default to a
    fresh run rather than blocking the message entirely."""
    langgraph.get_thread_state = AsyncMock(side_effect=LangGraphApiError(502, "lgp down"))
    await runner.handle_message(**TURN)

    langgraph.stream_thinking_steps.assert_called_once()
    langgraph.wait_run_streamed.assert_not_awaited()
