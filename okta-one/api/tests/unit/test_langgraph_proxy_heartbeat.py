"""Tests for the SSE keepalive heartbeat in langgraph_client.with_heartbeat.

The API proxies LangGraph's SSE stream straight to the browser. While the agent
is "thinking" the upstream goes quiet, and the ALB in front of the API hits its
idle timeout and tears the connection down. ``with_heartbeat`` injects a
periodic SSE comment during those quiet gaps to keep the socket warm.

These drive the generator directly with a fake upstream and a shrunk interval,
so they run in milliseconds without a real LangGraph deployment.
"""

from __future__ import annotations

import asyncio

import pytest

from app.services.langgraph_client import (
    SSE_HEARTBEAT,
    LangGraphApiError,
    with_heartbeat,
)

# Short interval so a deliberate gap trips the heartbeat without slowing tests.
FAST = 0.05


async def _gen(items):
    """Async generator stand-in for an upstream SSE byte stream.

    ``items`` is a list of (delay_before_seconds, payload) tuples. ``payload``
    may be an Exception instance, which is raised instead of yielded — used to
    simulate an upstream error mid-stream.
    """
    for delay, payload in items:
        if delay:
            await asyncio.sleep(delay)
        if isinstance(payload, Exception):
            raise payload
        yield payload


async def _collect(items, **kwargs):
    return [chunk async for chunk in with_heartbeat(_gen(items), **kwargs)]


async def test_heartbeat_injected_during_quiet_gap():
    # 0.20s of silence between two real chunks, interval 0.05s → at least one
    # keepalive must appear, and the real chunks survive in order intact.
    out = await _collect(
        [(0, b"data: a\n\n"), (0.20, b"data: b\n\n")],
        interval=FAST,
    )

    assert out[0] == b"data: a\n\n"
    assert out[-1] == b"data: b\n\n"
    assert SSE_HEARTBEAT in out
    # Exactly the two real chunks survive; everything else is a heartbeat.
    assert [c for c in out if c != SSE_HEARTBEAT] == [b"data: a\n\n", b"data: b\n\n"]


async def test_no_heartbeat_when_data_flows_steadily():
    # Chunks arrive faster than the interval → no keepalive emitted.
    out = await _collect(
        [(0, b"data: 1\n\n"), (0.01, b"data: 2\n\n"), (0.01, b"data: 3\n\n")],
        interval=FAST,
    )

    assert out == [b"data: 1\n\n", b"data: 2\n\n", b"data: 3\n\n"]
    assert SSE_HEARTBEAT not in out


async def test_empty_stream_yields_nothing():
    assert await _collect([], interval=FAST) == []


async def test_multiple_heartbeats_across_a_long_gap():
    # A gap of ~3x the interval should produce more than one heartbeat.
    out = await _collect(
        [(0, b"data: start\n\n"), (0.18, b"data: end\n\n")],
        interval=FAST,
    )

    assert out.count(SSE_HEARTBEAT) >= 2
    assert [c for c in out if c != SSE_HEARTBEAT] == [b"data: start\n\n", b"data: end\n\n"]


async def test_upstream_error_propagates():
    # An upstream failure mid-stream must surface to the caller (the router
    # turns LangGraphApiError into a synthetic SSE error frame), not be
    # swallowed by the heartbeat wrapper.
    with pytest.raises(LangGraphApiError):
        await _collect(
            [(0, b"data: a\n\n"), (0, LangGraphApiError(502, "upstream blew up"))],
            interval=FAST,
        )


async def test_source_is_closed_when_consumer_stops_early():
    # If the consumer breaks out early, with_heartbeat must close the source so
    # the upstream httpx client is released. Track close via a custom generator.
    closed = {"v": False}

    async def source():
        try:
            yield b"data: a\n\n"
            yield b"data: b\n\n"
        finally:
            closed["v"] = True

    agen = with_heartbeat(source(), interval=FAST)
    first = await agen.__anext__()
    assert first == b"data: a\n\n"
    # Stop early — aclose() should propagate into the source's finally.
    await agen.aclose()

    assert closed["v"] is True
