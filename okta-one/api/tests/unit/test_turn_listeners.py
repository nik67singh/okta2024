"""Unit tests for the completed-turn fan-out.

The point of this registry is that the streaming router announces a finished turn
without knowing which surfaces care. These tests hold that line: nothing here
imports Slack, and a failing listener must not affect the others.
"""

from __future__ import annotations

import asyncio
import dataclasses

import pytest

from app.services.turn_listeners import (
    ORIGIN_SLACK,
    ORIGIN_WEB,
    CompletedTurn,
    TurnListeners,
)

TURN = CompletedTurn(
    thread_id="t1",
    user_sub="00u-abc",
    question="how much PTO do I have?",
    answer="You have 12 days.",
    origin=ORIGIN_WEB,
)


async def _drain() -> None:
    """Let dispatch's detached tasks run — it deliberately does not await them."""
    await asyncio.sleep(0)
    await asyncio.sleep(0)


def test_starts_empty() -> None:
    assert len(TurnListeners()) == 0


def test_register_counts_each_surface() -> None:
    registry = TurnListeners()

    async def _a(_turn: CompletedTurn) -> None: ...

    async def _b(_turn: CompletedTurn) -> None: ...

    registry.register("surface-a", _a)
    registry.register("surface-b", _b)
    assert len(registry) == 2


@pytest.mark.asyncio
async def test_every_listener_receives_the_turn() -> None:
    """A second channel registers a listener and needs no change anywhere else."""
    registry = TurnListeners()
    seen: list[str] = []

    async def _first(turn: CompletedTurn) -> None:
        seen.append(f"first:{turn.thread_id}")

    async def _second(turn: CompletedTurn) -> None:
        seen.append(f"second:{turn.thread_id}")

    registry.register("first", _first)
    registry.register("second", _second)
    registry.dispatch(TURN)
    await _drain()

    assert sorted(seen) == ["first:t1", "second:t1"]


@pytest.mark.asyncio
async def test_a_failing_listener_does_not_stop_the_others() -> None:
    """One broken surface must not cost another surface its message."""
    registry = TurnListeners()
    delivered: list[str] = []

    async def _broken(_turn: CompletedTurn) -> None:
        raise RuntimeError("that surface is down")

    async def _healthy(_turn: CompletedTurn) -> None:
        delivered.append("ok")

    registry.register("broken", _broken)
    registry.register("healthy", _healthy)
    registry.dispatch(TURN)
    await _drain()

    assert delivered == ["ok"]


@pytest.mark.asyncio
async def test_dispatch_does_not_raise_when_a_listener_fails() -> None:
    """Dispatch runs in the request's finally block — raising would surface as an
    unhandled task error long after the response was sent."""
    registry = TurnListeners()

    async def _broken(_turn: CompletedTurn) -> None:
        raise RuntimeError("boom")

    registry.register("broken", _broken)
    registry.dispatch(TURN)  # must not raise
    await _drain()


@pytest.mark.asyncio
async def test_dispatch_with_no_listeners_is_a_no_op() -> None:
    TurnListeners().dispatch(TURN)
    await _drain()


@pytest.mark.asyncio
async def test_in_flight_work_is_referenced_until_it_finishes() -> None:
    """Without a strong reference the loop may collect a task before it runs — the
    same reason the router keeps its title-generation tasks."""
    registry = TurnListeners()
    started = asyncio.Event()

    async def _slow(_turn: CompletedTurn) -> None:
        started.set()
        await asyncio.sleep(0.01)

    registry.register("slow", _slow)
    registry.dispatch(TURN)
    await asyncio.wait_for(started.wait(), timeout=1)
    assert len(registry._tasks) == 1

    await asyncio.sleep(0.05)
    assert len(registry._tasks) == 0


def test_a_turn_cannot_be_mutated_between_listeners() -> None:
    """Frozen: one listener editing the turn would silently change what the next
    one receives."""
    with pytest.raises(dataclasses.FrozenInstanceError):
        TURN.answer = "tampered"  # type: ignore[misc]


def test_sources_default_to_none() -> None:
    """Most answers carry no citations, so surfaces need not special-case it."""
    assert TURN.sources is None


# ---------------------------------------------------------------------------
# Decoupling — the reason this module exists
# ---------------------------------------------------------------------------


def test_streaming_router_contains_no_surface_specific_code() -> None:
    """Review finding: Slack-specific code inside the LangGraph router is too tight
    a coupling. The router announces a finished turn; it must not know who listens.
    """
    from pathlib import Path

    from app.api.v1.routers import langgraph as router

    source = Path(router.__file__).read_text().lower()
    for surface in ("slack", "teams", "discord"):
        assert surface not in source, f"{surface!r} leaked back into the router"


def test_registry_imports_no_surface_module() -> None:
    """This module sits between generic and surface-specific code — it must stay on
    the generic side, or the indirection buys nothing. Prose may still name a surface
    as motivation; what matters is that no code depends on one."""
    from pathlib import Path

    from app.services import turn_listeners

    for line in Path(turn_listeners.__file__).read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith(("import ", "from ")):
            assert "slack" not in stripped.lower(), line


# ---------------------------------------------------------------------------
# Origin — every surface announces, nobody hears its own
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_surface_does_not_receive_its_own_turn() -> None:
    """Slack announces its turns so other surfaces stay in step. Handing one back to
    Slack would echo the user's own message at them."""
    registry = TurnListeners()
    heard: list[str] = []

    async def _slack(_turn: CompletedTurn) -> None:
        heard.append("slack")

    registry.register(ORIGIN_SLACK, _slack)
    registry.dispatch(
        CompletedTurn(
            thread_id="t1",
            user_sub="00u-abc",
            question="q",
            answer="a",
            origin=ORIGIN_SLACK,
        )
    )
    await _drain()

    assert heard == []


@pytest.mark.asyncio
async def test_other_surfaces_still_receive_it() -> None:
    registry = TurnListeners()
    heard: list[str] = []

    async def _slack(_turn: CompletedTurn) -> None:
        heard.append("slack")

    async def _elsewhere(_turn: CompletedTurn) -> None:
        heard.append("elsewhere")

    registry.register(ORIGIN_SLACK, _slack)
    registry.register("elsewhere", _elsewhere)
    registry.dispatch(
        CompletedTurn(
            thread_id="t1",
            user_sub="00u-abc",
            question="q",
            answer="a",
            origin=ORIGIN_SLACK,
        )
    )
    await _drain()

    assert heard == ["elsewhere"]


@pytest.mark.asyncio
async def test_slack_hears_a_web_turn() -> None:
    """The case that started this: a thread continued in the web UI must reach Slack."""
    registry = TurnListeners()
    heard: list[str] = []

    async def _slack(_turn: CompletedTurn) -> None:
        heard.append("slack")

    registry.register(ORIGIN_SLACK, _slack)
    registry.dispatch(TURN)  # origin=web
    await _drain()

    assert heard == ["slack"]
