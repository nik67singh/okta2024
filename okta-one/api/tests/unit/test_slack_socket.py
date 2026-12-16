"""Unit tests for app.services.slack_socket.SlackSocketRunner.

Covers the production-hardening behaviours: ack-before-process, the per-pod
concurrency cap, and drain-on-shutdown. No real WebSocket is opened.
"""

from __future__ import annotations

import asyncio
from typing import ClassVar
from unittest.mock import AsyncMock, MagicMock

import fakeredis
import pytest
from observability import clear_context, get_context_value

from app.services import slack_socket as socket_module
from app.services.hitl_render import ASK_USER_OPEN_MODAL_ACTION_ID
from app.services.slack_home import HOME_PROMPT_ACTION_PREFIX
from app.services.slack_socket import (
    _DRAIN_TIMEOUT_SECONDS,
    _MAX_CONCURRENT_RUNS,
    SlackSocketRunner,
    _pod_identity,
)


@pytest.fixture
def runner() -> SlackSocketRunner:
    return SlackSocketRunner(
        app_token="xapp-test",
        slack_client=MagicMock(),
        redis_client=fakeredis.FakeRedis(),
        agent_runner=MagicMock(),
        feedback_handler=MagicMock(),
    )


def _request(envelope_id: str = "env-1", payload: dict | None = None) -> MagicMock:
    req = MagicMock()
    req.envelope_id = envelope_id
    req.type = "events_api"
    req.payload = payload if payload is not None else {"event": {"type": "message"}}
    return req


def _feedback_interactive_request(
    envelope_id: str = "env-1", payload_type: str = "block_actions",
) -> MagicMock:
    req = MagicMock()
    req.envelope_id = envelope_id
    req.type = "interactive"
    req.payload = {"type": payload_type}
    return req


# ---------------------------------------------------------------------------
# Ack ordering — Slack redelivers after 3s, runs take ~20s
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ack_sent_before_processing(runner, monkeypatch) -> None:
    order: list[str] = []

    client = MagicMock()

    async def _ack(_resp):
        order.append("ack")

    client.send_socket_mode_response = _ack

    async def _handle(**_kwargs):
        order.append("process")

    monkeypatch.setattr(socket_module, "handle_event", _handle)

    await runner._on_request(client, _request())
    await asyncio.gather(*runner._tasks)

    assert order == ["ack", "process"]


@pytest.mark.asyncio
async def test_on_request_returns_without_awaiting_the_run(runner, monkeypatch) -> None:
    """The handler must not block on the agent, or Slack will retry."""
    started = asyncio.Event()
    release = asyncio.Event()

    async def _slow(**_kwargs):
        started.set()
        await release.wait()

    monkeypatch.setattr(socket_module, "handle_event", _slow)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    await asyncio.wait_for(runner._on_request(client, _request()), timeout=1)
    await asyncio.wait_for(started.wait(), timeout=1)

    release.set()
    await asyncio.gather(*runner._tasks)


@pytest.mark.asyncio
async def test_non_events_payload_is_acked_and_skipped(runner, monkeypatch) -> None:
    calls: list[int] = []

    async def _handle(**_kwargs):
        calls.append(1)

    monkeypatch.setattr(socket_module, "handle_event", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    req = _request()
    req.type = "slash_commands"
    await runner._on_request(client, req)

    client.send_socket_mode_response.assert_awaited_once()
    assert calls == []


@pytest.mark.asyncio
async def test_interactive_block_actions_payload_is_processed(runner, monkeypatch) -> None:
    calls: list[dict] = []

    async def _handle(**kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    await runner._on_request(client, _feedback_interactive_request(payload_type="block_actions"))
    await asyncio.gather(*runner._tasks)

    client.send_socket_mode_response.assert_awaited_once()
    assert len(calls) == 1
    assert calls[0]["payload"] == {"type": "block_actions"}
    assert calls[0]["feedback_handler"] is runner._feedback_handler


@pytest.mark.asyncio
async def test_interactive_view_submission_payload_is_processed(runner, monkeypatch) -> None:
    calls: list[dict] = []

    async def _handle(**kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    await runner._on_request(client, _feedback_interactive_request(payload_type="view_submission"))
    await asyncio.gather(*runner._tasks)

    assert len(calls) == 1


@pytest.mark.asyncio
async def test_interactive_payload_of_unknown_type_is_ignored(runner, monkeypatch) -> None:
    calls: list[dict] = []

    async def _handle(**kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    req = _feedback_interactive_request(payload_type="shortcut")
    await runner._on_request(client, req)

    client.send_socket_mode_response.assert_awaited_once()
    assert calls == []
    assert len(runner._tasks) == 0


# ---------------------------------------------------------------------------
# Task tracking and concurrency cap
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_task_is_tracked_then_discarded(runner, monkeypatch) -> None:
    """Strong refs are required — asyncio only weakly references running tasks."""

    async def _handle(**_kwargs):
        await asyncio.sleep(0)

    monkeypatch.setattr(socket_module, "handle_event", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    await runner._on_request(client, _request())
    assert len(runner._tasks) == 1

    await asyncio.gather(*runner._tasks)
    await asyncio.sleep(0)
    assert len(runner._tasks) == 0


@pytest.mark.asyncio
async def test_concurrency_is_capped(runner, monkeypatch) -> None:
    in_flight = 0
    peak = 0
    release = asyncio.Event()

    async def _handle(**_kwargs):
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await release.wait()
        in_flight -= 1

    monkeypatch.setattr(socket_module, "handle_event", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    for i in range(_MAX_CONCURRENT_RUNS + 5):
        await runner._on_request(client, _request(envelope_id=f"env-{i}"))

    await asyncio.sleep(0.05)
    assert peak <= _MAX_CONCURRENT_RUNS

    release.set()
    await asyncio.gather(*runner._tasks)
    assert peak <= _MAX_CONCURRENT_RUNS


@pytest.mark.asyncio
async def test_queued_events_still_run(runner, monkeypatch) -> None:
    """Over the cap, events queue rather than being dropped."""
    seen: list[str] = []

    async def _handle(*, envelope, **_kwargs):
        seen.append(envelope["id"])

    monkeypatch.setattr(socket_module, "handle_event", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    total = _MAX_CONCURRENT_RUNS + 3
    for i in range(total):
        await runner._on_request(client, _request(envelope_id=f"e{i}", payload={"id": f"e{i}"}))

    await asyncio.gather(*runner._tasks)
    assert len(seen) == total


# ---------------------------------------------------------------------------
# Shutdown drain
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_close_drains_in_flight_runs(runner, monkeypatch) -> None:
    """Events are already acked, so abandoning them loses the user's reply."""
    finished = False

    async def _handle(**_kwargs):
        nonlocal finished
        await asyncio.sleep(0.01)
        finished = True

    monkeypatch.setattr(socket_module, "handle_event", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()
    await runner._on_request(client, _request())

    runner._client = MagicMock()
    runner._client.close = AsyncMock()

    await runner.close()
    assert finished is True


@pytest.mark.asyncio
async def test_close_cancels_past_drain_timeout(runner, monkeypatch) -> None:
    async def _hang(**_kwargs):
        await asyncio.sleep(3600)

    monkeypatch.setattr(socket_module, "handle_event", _hang)
    monkeypatch.setattr(socket_module, "_DRAIN_TIMEOUT_SECONDS", 0.01)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()
    await runner._on_request(client, _request())
    task = next(iter(runner._tasks))

    runner._client = MagicMock()
    runner._client.close = AsyncMock()

    await runner.close()
    # Await the cancellation so this cannot pass on a merely-pending task.
    with pytest.raises(asyncio.CancelledError):
        await task
    assert task.cancelled()


@pytest.mark.asyncio
async def test_intake_stops_once_closing(runner, monkeypatch) -> None:
    """Envelopes accepted after the drain snapshot would never be awaited."""
    calls: list[int] = []

    async def _handle(**_kwargs):
        calls.append(1)

    monkeypatch.setattr(socket_module, "handle_event", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()
    runner._closing = True

    await runner._on_request(client, _request())

    # Still acked — Slack must not be left waiting — but not processed here.
    client.send_socket_mode_response.assert_awaited_once()
    assert calls == []
    assert len(runner._tasks) == 0


@pytest.mark.asyncio
async def test_close_sets_closing_before_snapshotting(runner, monkeypatch) -> None:
    async def _handle(**_kwargs):
        await asyncio.sleep(0)

    monkeypatch.setattr(socket_module, "handle_event", _handle)
    runner._client = MagicMock()
    runner._client.close = AsyncMock()

    await runner.close()
    assert runner._closing is True


@pytest.mark.asyncio
async def test_close_is_safe_when_never_started(runner) -> None:
    await runner.close()


@pytest.mark.asyncio
async def test_close_survives_client_error(runner) -> None:
    runner._client = MagicMock()
    runner._client.close = AsyncMock(side_effect=RuntimeError("already closed"))
    await runner.close()
    assert runner._client is None


# ---------------------------------------------------------------------------
# Connection failure logging
# ---------------------------------------------------------------------------


def test_too_many_websockets_logged_distinctly(runner, caplog) -> None:
    """This pod serves web traffic fine but is blind to Slack — must be loud."""
    with caplog.at_level("ERROR"):
        runner._log_connect_failure(Exception("too_many_websockets"))
    assert "maxReplicas" in caplog.text


def test_other_failures_logged_plainly(runner, caplog) -> None:
    with caplog.at_level("ERROR"):
        runner._log_connect_failure(Exception("dns lookup failed"))
    assert "maxReplicas" not in caplog.text


def test_pod_identity_has_expected_keys() -> None:
    identity = _pod_identity()
    assert set(identity) == {"pod", "pod_ip"}
    assert identity["pod"]


def test_pod_identity_prefers_hostname_env(monkeypatch) -> None:
    monkeypatch.setenv("HOSTNAME", "okta-one-api-abc123")
    monkeypatch.setenv("POD_IP", "10.1.2.3")
    identity = _pod_identity()
    assert identity == {"pod": "okta-one-api-abc123", "pod_ip": "10.1.2.3"}


def test_drain_timeout_under_k8s_grace_period() -> None:
    """Must finish before the default terminationGracePeriodSeconds (30s)."""
    assert _DRAIN_TIMEOUT_SECONDS < 30


# ---------------------------------------------------------------------------
# Interactivity (block_actions) — HITL button clicks
# ---------------------------------------------------------------------------


def _interactive_request(payload: dict | None = None) -> MagicMock:
    req = MagicMock()
    req.envelope_id = "env-interactive-1"
    req.type = "interactive"
    req.payload = payload if payload is not None else {"type": "block_actions"}
    return req


@pytest.mark.asyncio
async def test_block_actions_is_forwarded_to_handle_interactive(runner, monkeypatch) -> None:
    calls: list[dict] = []

    async def _handle(*, payload, **_kwargs):
        calls.append(payload)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    payload = {"type": "block_actions", "actions": [{"action_id": "hitl_decision:approve"}]}
    await runner._on_request(client, _interactive_request(payload))
    await asyncio.gather(*runner._tasks)

    assert calls == [payload]


@pytest.mark.asyncio
async def test_unrecognized_interactive_type_is_ignored(runner, monkeypatch) -> None:
    """A shortcut/block_suggestion must not be routed to the HITL handler —
    only block_actions, view_submission, and view_closed are."""
    calls: list[dict] = []

    async def _handle(**_kwargs):
        calls.append(1)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    req = _interactive_request({"type": "shortcut"})
    await runner._on_request(client, req)

    client.send_socket_mode_response.assert_awaited_once()
    assert calls == []
    assert len(runner._tasks) == 0


@pytest.mark.asyncio
async def test_view_submission_is_forwarded_to_handle_interactive(runner, monkeypatch) -> None:
    """The ask_user/clarification form modal's submit — must reach the HITL
    handler the same as a block_actions click."""
    calls: list[dict] = []

    async def _handle(*, payload, **_kwargs):
        calls.append(payload)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    payload = {"type": "view_submission", "view": {}}
    await runner._on_request(client, _interactive_request(payload))
    await asyncio.gather(*runner._tasks)

    assert calls == [payload]


@pytest.mark.asyncio
async def test_view_closed_is_forwarded_to_handle_interactive(runner, monkeypatch) -> None:
    """Closing the form modal without submitting — must resume as a cancel,
    so it needs to reach the HITL handler too."""
    calls: list[dict] = []

    async def _handle(*, payload, **_kwargs):
        calls.append(payload)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    payload = {"type": "view_closed", "view": {}}
    await runner._on_request(client, _interactive_request(payload))
    await asyncio.gather(*runner._tasks)

    assert calls == [payload]


@pytest.mark.asyncio
async def test_interactive_shares_the_concurrency_semaphore(runner, monkeypatch) -> None:
    """A resume is an agent run too — it must count against the same cap as messages."""
    in_flight = 0
    peak = 0
    release = asyncio.Event()

    async def _handle(**_kwargs):
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await release.wait()
        in_flight -= 1

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    for _ in range(_MAX_CONCURRENT_RUNS + 5):
        await runner._on_request(client, _interactive_request())

    await asyncio.sleep(0.05)
    assert peak <= _MAX_CONCURRENT_RUNS

    release.set()
    await asyncio.gather(*runner._tasks)


@pytest.mark.asyncio
async def test_open_modal_click_bypasses_the_concurrency_semaphore(runner, monkeypatch) -> None:
    """The "Fill out form" button's trigger_id expires ~3s after Slack
    issues it — queuing behind up to _MAX_CONCURRENT_RUNS long agent runs
    would blow past that window before views.open ever runs, so this one
    action_id must not wait on the semaphore at all."""
    release = asyncio.Event()

    async def _slow_handle(**_kwargs):
        await release.wait()

    monkeypatch.setattr(socket_module, "handle_interactive", _slow_handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    # Saturate the semaphore with ordinary interactive clicks first.
    for _ in range(_MAX_CONCURRENT_RUNS):
        await runner._on_request(client, _interactive_request())
    await asyncio.sleep(0.01)

    open_modal_payload = {
        "type": "block_actions",
        "actions": [{"action_id": ASK_USER_OPEN_MODAL_ACTION_ID}],
    }
    completed = asyncio.Event()

    async def _fast_handle(**_kwargs):
        completed.set()

    monkeypatch.setattr(socket_module, "handle_interactive", _fast_handle)
    await runner._on_request(client, _interactive_request(open_modal_payload))

    await asyncio.wait_for(completed.wait(), timeout=1)

    release.set()
    await asyncio.gather(*runner._tasks)


@pytest.mark.asyncio
async def test_open_modal_click_still_dispatches_to_handle_interactive(runner, monkeypatch) -> None:
    calls: list[dict] = []

    async def _handle(*, payload, **_kwargs):
        calls.append(payload)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    payload = {
        "type": "block_actions",
        "actions": [{"action_id": ASK_USER_OPEN_MODAL_ACTION_ID}],
    }
    await runner._on_request(client, _interactive_request(payload))
    await asyncio.gather(*runner._tasks)

    assert calls == [payload]


@pytest.mark.asyncio
async def test_intake_stops_once_closing_for_interactive_too(runner, monkeypatch) -> None:
    """Same shutdown-drain guard the message path already has."""
    calls: list[int] = []

    async def _handle(**_kwargs):
        calls.append(1)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()
    runner._closing = True

    await runner._on_request(client, _interactive_request())

    client.send_socket_mode_response.assert_awaited_once()
    assert calls == []
    assert len(runner._tasks) == 0


@pytest.mark.asyncio
async def test_interactive_is_drained_on_close(runner, monkeypatch) -> None:
    finished = False

    async def _handle(**_kwargs):
        nonlocal finished
        await asyncio.sleep(0.01)
        finished = True

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()
    await runner._on_request(client, _interactive_request())

    runner._client = MagicMock()
    runner._client.close = AsyncMock()

    await runner.close()
    assert finished is True


@pytest.mark.asyncio
async def test_home_prompt_click_is_forwarded_to_handle_interactive(runner, monkeypatch) -> None:
    calls: list[dict] = []

    async def _handle(*, payload, **_kwargs):
        calls.append(payload)

    monkeypatch.setattr(socket_module, "handle_interactive", _handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    payload = {
        "type": "block_actions",
        "actions": [{"action_id": f"{HOME_PROMPT_ACTION_PREFIX}0", "value": "0"}],
        "user": {"id": "U456"},
    }
    await runner._on_request(client, _interactive_request(payload))
    await asyncio.gather(*runner._tasks)

    assert calls == [payload]


@pytest.mark.asyncio
async def test_home_prompt_click_stays_under_the_concurrency_cap(runner, monkeypatch) -> None:
    """A chicklet click starts a full agent run, so unlike the open-modal click
    it must NOT bypass the semaphore — it has no trigger_id to race."""
    release = asyncio.Event()
    started = asyncio.Event()

    async def _slow_handle(**_kwargs):
        started.set()
        await release.wait()

    monkeypatch.setattr(socket_module, "handle_interactive", _slow_handle)

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    # Saturate the semaphore, then confirm a home click does not jump the queue.
    for _ in range(_MAX_CONCURRENT_RUNS):
        await runner._on_request(client, _interactive_request())
    await asyncio.sleep(0.01)
    started.clear()

    payload = {
        "type": "block_actions",
        "actions": [{"action_id": f"{HOME_PROMPT_ACTION_PREFIX}0", "value": "0"}],
        "user": {"id": "U456"},
    }
    await runner._on_request(client, _interactive_request(payload))
    await asyncio.sleep(0.05)
    assert not started.is_set()

    release.set()
    await asyncio.gather(*runner._tasks)


# ---------------------------------------------------------------------------
# Dex tagging — Socket Mode bypasses RequestContextMiddleware, so the runner
# binds client/traffic_type itself, scoped to each envelope's task.
# ---------------------------------------------------------------------------


@pytest.fixture
def clean_context():
    clear_context()
    yield
    clear_context()


def _capture_tags(seen: list[tuple]):
    async def _handle(**_kwargs):
        seen.append((get_context_value("client"), get_context_value("traffic_type")))

    return _handle


@pytest.mark.asyncio
async def test_process_binds_slack_tags(runner, monkeypatch, clean_context) -> None:
    seen: list[tuple] = []
    monkeypatch.setattr(socket_module, "handle_event", _capture_tags(seen))

    await runner._process({"event": {"type": "message"}})

    assert seen == [("slack", "organic")]


@pytest.mark.asyncio
async def test_process_interactive_binds_slack_tags(runner, monkeypatch, clean_context) -> None:
    seen: list[tuple] = []
    monkeypatch.setattr(socket_module, "handle_interactive", _capture_tags(seen))

    await runner._process_interactive({"type": "block_actions"})

    assert seen == [("slack", "organic")]


@pytest.mark.asyncio
async def test_process_open_modal_binds_slack_tags(runner, monkeypatch, clean_context) -> None:
    seen: list[tuple] = []
    monkeypatch.setattr(socket_module, "handle_interactive", _capture_tags(seen))

    await runner._process_open_modal({"type": "block_actions"})

    assert seen == [("slack", "organic")]


@pytest.mark.asyncio
async def test_dispatched_envelope_tags_do_not_leak_into_caller(
    runner, monkeypatch, clean_context,
) -> None:
    seen: list[tuple] = []
    monkeypatch.setattr(socket_module, "handle_event", _capture_tags(seen))

    client = MagicMock()
    client.send_socket_mode_response = AsyncMock()

    await runner._on_request(client, _request())
    await asyncio.gather(*runner._tasks)

    assert seen == [("slack", "organic")]
    # create_task copies the context, so the binding stays inside the task.
    assert get_context_value("client") != "slack"


# ---------------------------------------------------------------------------
# Connect retry — a pod refused at startup must not stay off Slack until restart
# ---------------------------------------------------------------------------
# slack_sdk reconnects a session it already established, but nothing retries a
# FIRST connect. A canary overlapping the old pods can hit Slack's 10-connection
# cap, so without this the refused pods stay blind after the old ones go away.


class _FakeSocketClient:
    """Stands in for SocketModeClient; connect() replays a scripted outcome."""

    outcomes: ClassVar[list[Exception | None]] = []
    instances: ClassVar[list[_FakeSocketClient]] = []

    def __init__(self, app_token: str) -> None:
        self.socket_mode_request_listeners: list = []
        self.connected = False
        self.closed = False
        _FakeSocketClient.instances.append(self)

    async def connect(self) -> None:
        outcome = _FakeSocketClient.outcomes.pop(0) if _FakeSocketClient.outcomes else None
        if outcome is not None:
            raise outcome
        self.connected = True

    async def close(self) -> None:
        self.closed = True


@pytest.fixture
def fake_socket(monkeypatch):
    _FakeSocketClient.outcomes = []
    _FakeSocketClient.instances = []
    monkeypatch.setattr(socket_module, "SocketModeClient", _FakeSocketClient)
    # Collapse the backoff so tests do not sleep for real.
    monkeypatch.setattr(socket_module, "_CONNECT_RETRY_DELAYS_SECONDS", (0, 0, 0, 0))
    return _FakeSocketClient


async def _settle(runner: SlackSocketRunner) -> None:
    if runner._retry_task is not None:
        await asyncio.wait_for(runner._retry_task, timeout=1)


@pytest.mark.asyncio
async def test_first_connect_success_starts_no_retry(runner, fake_socket) -> None:
    await runner.start()
    assert runner._client is not None and runner._client.connected
    assert runner._retry_task is None


@pytest.mark.asyncio
async def test_start_does_not_raise_when_refused(runner, fake_socket) -> None:
    """App startup must not fail on Slack: the pod still serves web traffic."""
    fake_socket.outcomes = [Exception("too_many_websockets")] * 50
    await runner.start()  # must not raise
    assert runner._client is None
    await runner.close()


@pytest.mark.asyncio
async def test_refused_pod_connects_once_a_slot_frees(runner, fake_socket) -> None:
    """The rollout case: refused while old pods hold every slot, then connects."""
    fake_socket.outcomes = [
        Exception("too_many_websockets"),
        Exception("too_many_websockets"),
        None,
    ]
    await runner.start()
    await _settle(runner)

    assert runner._client is not None and runner._client.connected
    # Three attempts: the initial one plus two retries.
    assert len(fake_socket.instances) == 3


@pytest.mark.asyncio
async def test_any_startup_failure_is_retried(runner, fake_socket) -> None:
    """Not only the connection cap — a Slack outage or DNS blip at startup too."""
    fake_socket.outcomes = [Exception("dns lookup failed"), None]
    await runner.start()
    await _settle(runner)
    assert runner._client is not None and runner._client.connected


@pytest.mark.asyncio
async def test_failed_attempts_are_closed_not_leaked(runner, fake_socket) -> None:
    """Each attempt builds a client; a failed one must not keep its session open."""
    fake_socket.outcomes = [Exception("too_many_websockets"), None]
    await runner.start()
    await _settle(runner)

    failed, succeeded = fake_socket.instances
    assert failed.closed
    assert not succeeded.closed


@pytest.mark.asyncio
async def test_refusal_is_still_logged_distinctly(runner, fake_socket, caplog) -> None:
    """Retrying must not hide the cap — a refusal that persists after a rollout
    means replicas exceed it at steady state."""
    fake_socket.outcomes = [Exception("too_many_websockets"), None]
    with caplog.at_level("ERROR"):
        await runner.start()
        await _settle(runner)
    assert "REFUSED" in caplog.text


@pytest.mark.asyncio
async def test_close_stops_the_retry_promptly(runner, fake_socket, monkeypatch) -> None:
    """A draining pod must not reconnect — Slack would route new events to it —
    and must not hold shutdown for the length of a backoff sleep either, or a 60s
    wait would blow through Kubernetes' 30s termination grace period."""
    fake_socket.outcomes = [Exception("too_many_websockets")] * 50
    monkeypatch.setattr(socket_module, "_CONNECT_RETRY_DELAYS_SECONDS", (60,))
    await runner.start()
    assert runner._retry_task is not None
    # Let the retry reach its sleep. Cancelling a task that has not started yet
    # finishes instantly whether or not close() cancels it, so the test would pass
    # either way without this.
    await asyncio.sleep(0)
    assert not runner._retry_task.done()

    # Well under the 60s sleep: only cancellation can finish this in time.
    loop = asyncio.get_running_loop()
    started = loop.time()
    await asyncio.wait_for(runner.close(), timeout=2)
    assert loop.time() - started < 1

    assert runner._retry_task is None
    assert runner._client is None
    # Only the initial attempt ran — the retry never got past its sleep.
    assert len(fake_socket.instances) == 1


@pytest.mark.asyncio
async def test_no_reconnect_when_shutdown_begins_mid_sleep(
    runner, fake_socket, monkeypatch
) -> None:
    """The race the post-sleep check exists for: shutdown starts WHILE the retry is
    asleep. Without the check it would wake and open a connection on a draining pod."""
    real_sleep = asyncio.sleep

    async def _sleep_then_begin_shutdown(_delay: float) -> None:
        await real_sleep(0)
        runner._closing = True

    monkeypatch.setattr(socket_module.asyncio, "sleep", _sleep_then_begin_shutdown)

    await runner._retry_connect()

    assert runner._client is None
    assert fake_socket.instances == []


def test_backoff_grows_then_repeats_its_last_step() -> None:
    """Fast first retries cover a rollout's brief overlap; capping at 60s keeps a
    persistently refused pod from hammering Slack."""
    delays = socket_module._CONNECT_RETRY_DELAYS_SECONDS
    assert list(delays) == sorted(delays)
    assert delays[-1] == 60


@pytest.mark.asyncio
async def test_shutdown_during_connect_closes_the_pending_client(runner, monkeypatch) -> None:
    """Shutdown can land while connect() is still in flight, not only during the
    backoff sleep. CancelledError is not an Exception, and self._client is unset
    until connect succeeds — so without explicit handling that client would leak."""
    connect_started = asyncio.Event()
    clients: list = []

    class _HangingClient:
        def __init__(self, app_token: str) -> None:
            self.socket_mode_request_listeners: list = []
            self.closed = False
            clients.append(self)

        async def connect(self) -> None:
            connect_started.set()
            await asyncio.Event().wait()  # never completes on its own

        async def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(socket_module, "SocketModeClient", _HangingClient)

    attempt = asyncio.create_task(runner._try_connect())
    await asyncio.wait_for(connect_started.wait(), timeout=1)
    attempt.cancel()

    with pytest.raises(asyncio.CancelledError):
        await attempt

    assert clients[0].closed
    assert runner._client is None


@pytest.mark.asyncio
async def test_close_cancels_a_retry_that_is_mid_connect(runner, monkeypatch) -> None:
    """End to end through close(): the pod shuts down while a retry is connecting."""
    connect_started = asyncio.Event()
    clients: list = []

    class _RefuseThenHang:
        def __init__(self, app_token: str) -> None:
            self.socket_mode_request_listeners: list = []
            self.closed = False
            clients.append(self)

        async def connect(self) -> None:
            if len(clients) == 1:
                raise Exception("too_many_websockets")
            connect_started.set()
            await asyncio.Event().wait()

        async def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(socket_module, "SocketModeClient", _RefuseThenHang)
    monkeypatch.setattr(socket_module, "_CONNECT_RETRY_DELAYS_SECONDS", (0,))

    await runner.start()
    await asyncio.wait_for(connect_started.wait(), timeout=1)

    await asyncio.wait_for(runner.close(), timeout=2)

    refused, in_flight = clients
    assert refused.closed
    assert in_flight.closed
    assert runner._client is None
    assert runner._retry_task is None


@pytest.mark.asyncio
async def test_a_second_cancel_cannot_interrupt_the_cleanup_close() -> None:
    """A real close() awaits network I/O, and shutdown can cancel again while it
    runs. The close is shielded so that second cancel cannot abandon it half-done."""
    closed = asyncio.Event()

    class _SlowClose:
        async def close(self) -> None:
            await asyncio.sleep(0.05)
            closed.set()

    async def _attempt() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            await SlackSocketRunner._discard(_SlowClose())  # type: ignore[arg-type]
            raise

    task = asyncio.create_task(_attempt())
    await asyncio.sleep(0)
    task.cancel()  # lands in connect
    await asyncio.sleep(0.01)
    task.cancel()  # lands during the close
    with pytest.raises(asyncio.CancelledError):
        await task

    await asyncio.wait_for(closed.wait(), timeout=1)
