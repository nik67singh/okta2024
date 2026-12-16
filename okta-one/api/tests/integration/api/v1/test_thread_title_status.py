"""Guard tests for asynchronous thread-title generation + ``title_status``.

These pin the behaviour that stops the sidebar from getting stuck on
"Loading…"/"New conversation":

* Thread creation persists ``title_status`` (``pending`` when a title will be
  generated, ``ready`` otherwise) so the loading state is durable rather than
  inferred from ephemeral client state or a magic title string.
* The background task patches ``title_status="ready"`` on success.
* On a generation failure it writes a deterministic fallback title AND
  ``title_status="failed"`` — never leaving the thread on "New conversation".
* The metadata PATCH is retried on a transient upstream error.
* ``GET`` surfaces ``title_status`` (defaulting to ``ready`` for legacy
  threads that predate the field).

Written before the fix (TDD): against the un-patched code these fail because
no ``title_status`` is set, generation failures don't patch a fallback, and
the PATCH isn't retried.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING
from unittest.mock import patch

from app.services.langgraph_client import LangGraphApiError

if TYPE_CHECKING:
    from httpx import AsyncClient

PROMPT = "I keep getting an error when installing packages with pip"
# Deterministic fallback derived from the first words of PROMPT.
FALLBACK_TITLE = "I keep getting an error when"


async def _drain_title_tasks() -> None:
    """Await any background title-generation tasks spawned by the router."""
    from app.api.v1.routers import langgraph as langgraph_router

    if langgraph_router._title_tasks:
        await asyncio.gather(*list(langgraph_router._title_tasks))


def _created(thread_id: str, status: str) -> dict:
    return {
        "thread_id": thread_id,
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "metadata": {
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "New conversation",
            "title_status": status,
        },
    }


def _existing(thread_id: str) -> dict:
    return {
        "thread_id": thread_id,
        "metadata": {
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "New conversation",
            "title_status": "pending",
        },
    }


# ---------------------------------------------------------------------------
# Create — title_status is persisted up-front
# ---------------------------------------------------------------------------


async def test_create_with_prompt_marks_status_pending(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = _created("t-pending", "pending")
    app.state.langgraph.get_thread.return_value = _existing("t-pending")

    with patch(
        "app.api.v1.routers.langgraph.generate_thread_title",
        return_value="Pip Install Error",
    ):
        r = await ac.post("/api/v1/langgraph/threads", json={"prompt": PROMPT})
        await _drain_title_tasks()

    assert r.status_code == 200
    meta = app.state.langgraph.create_thread.await_args.kwargs["metadata"]
    assert meta["title_status"] == "pending"


async def test_create_with_explicit_title_marks_status_ready(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = _created("t-ready", "ready")

    with patch("app.api.v1.routers.langgraph.generate_thread_title") as mock_gen:
        r = await ac.post(
            "/api/v1/langgraph/threads",
            json={"title": "My Custom Title", "prompt": PROMPT},
        )

    assert r.status_code == 200
    mock_gen.assert_not_called()
    meta = app.state.langgraph.create_thread.await_args.kwargs["metadata"]
    assert meta["title_status"] == "ready"


async def test_create_without_prompt_or_title_marks_status_ready(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = _created("t-empty", "ready")

    r = await ac.post("/api/v1/langgraph/threads", json={})

    assert r.status_code == 200
    meta = app.state.langgraph.create_thread.await_args.kwargs["metadata"]
    assert meta["title_status"] == "ready"


# ---------------------------------------------------------------------------
# Background task — success / failure / retry
# ---------------------------------------------------------------------------


async def test_background_success_patches_ready_status(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = _created("t-ok", "pending")
    app.state.langgraph.get_thread.return_value = _existing("t-ok")

    with patch(
        "app.api.v1.routers.langgraph.generate_thread_title",
        return_value="Pip Install Error",
    ):
        r = await ac.post("/api/v1/langgraph/threads", json={"prompt": PROMPT})
        await _drain_title_tasks()

    assert r.status_code == 200
    app.state.langgraph.patch_thread.assert_awaited_once()
    meta = app.state.langgraph.patch_thread.await_args.kwargs["metadata"]
    assert meta["title"] == "Pip Install Error"
    assert meta["title_status"] == "ready"


async def test_background_generation_failure_patches_fallback_and_failed(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = _created("t-fail", "pending")
    app.state.langgraph.get_thread.return_value = _existing("t-fail")

    with patch(
        "app.api.v1.routers.langgraph.generate_thread_title",
        side_effect=RuntimeError("model weights missing"),
    ):
        r = await ac.post("/api/v1/langgraph/threads", json={"prompt": PROMPT})
        await _drain_title_tasks()

    assert r.status_code == 200
    # The thread must NOT be left stuck on "New conversation": a deterministic
    # fallback title is written and the status is marked failed.
    app.state.langgraph.patch_thread.assert_awaited_once()
    meta = app.state.langgraph.patch_thread.await_args.kwargs["metadata"]
    assert meta["title"] == FALLBACK_TITLE
    assert meta["title"] != "New conversation"
    assert meta["title_status"] == "failed"


async def test_patch_is_retried_on_transient_error(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = _created("t-retry", "pending")
    app.state.langgraph.get_thread.return_value = _existing("t-retry")
    # First PATCH blips, second succeeds.
    app.state.langgraph.patch_thread.side_effect = [
        LangGraphApiError(503, "transient blip"),
        {"thread_id": "t-retry", "metadata": {}},
    ]

    with patch(
        "app.api.v1.routers.langgraph.generate_thread_title",
        return_value="Pip Install Error",
    ):
        r = await ac.post("/api/v1/langgraph/threads", json={"prompt": PROMPT})
        await _drain_title_tasks()

    assert r.status_code == 200
    assert app.state.langgraph.patch_thread.await_count == 2
    meta = app.state.langgraph.patch_thread.await_args.kwargs["metadata"]
    assert meta["title"] == "Pip Install Error"
    assert meta["title_status"] == "ready"


# ---------------------------------------------------------------------------
# GET — title_status is surfaced to the client
# ---------------------------------------------------------------------------


async def test_get_thread_exposes_title_status(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "t-get",
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "metadata": {
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "Pip Install Error",
            "title_status": "pending",
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t-get")
    assert r.status_code == 200
    assert r.json()["title_status"] == "pending"


async def test_get_thread_defaults_status_ready_for_legacy_thread(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Threads created before title_status existed must report ``ready`` so the
    sidebar never shimmers forever for old conversations."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "t-legacy",
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "metadata": {
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "Old Thread",
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t-legacy")
    assert r.status_code == 200
    assert r.json()["title_status"] == "ready"
