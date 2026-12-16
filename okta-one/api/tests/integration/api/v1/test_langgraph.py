"""Integration tests for /api/v1/langgraph/* endpoints (Phase 2 LGP proxy).

These tests mock ``app.state.langgraph`` (the ``LangGraphClient``) so we can
assert that:
  - Each endpoint forwards a fresh Okta access token it obtained via
    ``OktaTokenStore.ensure_fresh``.
  - The outbound ``context`` payload has the expected user_meta fields.
  - Upstream errors from LGP are mapped to the right HTTP status.
  - The SSE stream endpoint pipes bytes through correctly.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest

from app.services.langgraph_client import LangGraphApiError

if TYPE_CHECKING:
    from httpx import AsyncClient

PINNED_SKILL_IDS = [
    "11111111-1111-1111-1111-111111111111",
    "22222222-2222-2222-2222-222222222222",
]
PINNED_CATEGORY_IDS = ["33333333-3333-3333-3333-333333333333"]


# ---------------------------------------------------------------------------
# Auth gating — every endpoint still requires a session
# ---------------------------------------------------------------------------


async def test_create_thread_requires_auth(client: AsyncClient) -> None:
    r = await client.post("/api/v1/langgraph/threads", json={})
    assert r.status_code == 401


async def test_list_threads_requires_auth(client: AsyncClient) -> None:
    r = await client.get("/api/v1/langgraph/threads")
    assert r.status_code == 401


async def test_stream_requires_auth(client: AsyncClient) -> None:
    r = await client.post(
        f"/api/v1/langgraph/threads/{uuid.uuid4()}/runs/stream",
        json={"message": "hi"},
    )
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# POST /threads — create
# ---------------------------------------------------------------------------


async def test_create_thread_calls_client_with_fresh_access_token(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ref_id = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    app.state.langgraph.create_thread.return_value = {
        "thread_id": "lgp-thread-1",
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "metadata": {"user_sub": "00u1testuser", "channel": "web"},
    }

    r = await ac.post("/api/v1/langgraph/threads", json={})
    assert r.status_code == 200
    body = r.json()
    assert body["thread_id"] == "lgp-thread-1"
    assert body["metadata"]["user_sub"] == "00u1testuser"

    # Must have called ensure_fresh → got a token → passed it to the client with metadata
    app.state.okta_token_store.ensure_fresh.assert_awaited_once()
    app.state.langgraph.create_thread.assert_awaited_once_with(
        "stub-access-token",
        metadata={
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "New conversation",
            "title_status": "ready",
        },
    )


async def test_create_thread_persists_pinned_skill_ids(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Skills pinned on a fresh chat are persisted on the thread's metadata so
    a client can show which agents were selected after reloading, the same
    way a freshly-started chat does."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = {
        "thread_id": "lgp-thread-1",
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "metadata": {
            "user_sub": "00u1testuser",
            "channel": "web",
            "pinned_skill_ids": PINNED_SKILL_IDS,
            "pinned_category_ids": PINNED_CATEGORY_IDS,
        },
    }

    r = await ac.post(
        "/api/v1/langgraph/threads",
        json={
            "pinned_skill_ids": PINNED_SKILL_IDS,
            "pinned_category_ids": PINNED_CATEGORY_IDS,
        },
    )
    assert r.status_code == 200
    assert r.json()["metadata"]["pinned_skill_ids"] == PINNED_SKILL_IDS
    assert r.json()["metadata"]["pinned_category_ids"] == PINNED_CATEGORY_IDS

    app.state.langgraph.create_thread.assert_awaited_once_with(
        "stub-access-token",
        metadata={
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "New conversation",
            "title_status": "ready",
            "pinned_skill_ids": PINNED_SKILL_IDS,
            "pinned_category_ids": PINNED_CATEGORY_IDS,
        },
    )


async def test_create_thread_uses_generated_title_from_prompt(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """When only a prompt is supplied, the generated title is patched onto the
    thread by the background task spawned in the router."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = {
        "thread_id": "lgp-thread-2",
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "metadata": {"user_sub": "00u1testuser", "channel": "web", "title": "New conversation"},
    }
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "lgp-thread-2",
        "metadata": {"user_sub": "00u1testuser", "channel": "web", "title": "New conversation"},
    }

    from app.api.v1.routers import langgraph as langgraph_router

    with patch(
        "app.api.v1.routers.langgraph.generate_thread_title",
        return_value="Pip Install Error",
    ) as mock_gen:
        r = await ac.post(
            "/api/v1/langgraph/threads",
            json={"prompt": "I keep getting an error when installing packages with pip"},
        )
        # Title generation runs in a background task — wait for it before asserting.
        if langgraph_router._title_tasks:
            await asyncio.gather(*langgraph_router._title_tasks)

    assert r.status_code == 200
    mock_gen.assert_called_once_with("I keep getting an error when installing packages with pip")
    app.state.langgraph.create_thread.assert_awaited_once_with(
        "stub-access-token",
        metadata={
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "New conversation",
            "title_status": "pending",
        },
    )
    app.state.langgraph.patch_thread.assert_awaited_once_with(
        "lgp-thread-2",
        "stub-access-token",
        metadata={
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "Pip Install Error",
            "title_status": "ready",
        },
    )


async def test_create_thread_title_overrides_prompt(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """An explicit title takes precedence over prompt — generator is never called."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = {
        "thread_id": "lgp-thread-3",
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "metadata": {"user_sub": "00u1testuser", "channel": "web", "title": "My Custom Title"},
    }

    with patch(
        "app.api.v1.routers.langgraph.generate_thread_title",
    ) as mock_gen:
        r = await ac.post(
            "/api/v1/langgraph/threads",
            json={"title": "My Custom Title", "prompt": "some long user prompt here"},
        )

    assert r.status_code == 200
    mock_gen.assert_not_called()
    app.state.langgraph.create_thread.assert_awaited_once_with(
        "stub-access-token",
        metadata={
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "My Custom Title",
            "title_status": "ready",
        },
    )


async def test_create_thread_falls_back_to_deterministic_title_when_generator_raises(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """If generate_thread_title raises (e.g. model unavailable), the thread is
    still created (no 500) and the background task patches a deterministic
    fallback title with title_status="failed" so it never stays stuck on
    "New conversation"."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = {
        "thread_id": "lgp-thread-4",
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "metadata": {
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "New conversation",
            "title_status": "pending",
        },
    }
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "lgp-thread-4",
        "metadata": {
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "New conversation",
            "title_status": "pending",
        },
    }

    from app.api.v1.routers import langgraph as langgraph_router

    with patch(
        "app.api.v1.routers.langgraph.generate_thread_title",
        side_effect=RuntimeError("model weights missing"),
    ):
        r = await ac.post(
            "/api/v1/langgraph/threads",
            json={"prompt": "I keep getting an error when installing packages with pip"},
        )
        if langgraph_router._title_tasks:
            await asyncio.gather(*langgraph_router._title_tasks)

    assert r.status_code == 200
    app.state.langgraph.create_thread.assert_awaited_once_with(
        "stub-access-token",
        metadata={
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "New conversation",
            "title_status": "pending",
        },
    )
    # Background task patched a deterministic fallback derived from the prompt.
    app.state.langgraph.patch_thread.assert_awaited_once_with(
        "lgp-thread-4",
        "stub-access-token",
        metadata={
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "I keep getting an error when",
            "title_status": "failed",
        },
    )


async def test_create_thread_502s_on_upstream_5xx(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.side_effect = LangGraphApiError(503, "LGP down")

    r = await ac.post("/api/v1/langgraph/threads", json={})
    assert r.status_code == 502
    assert "LGP down" in r.json()["detail"]


async def test_create_thread_propagates_4xx_verbatim(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.side_effect = LangGraphApiError(401, "bad token")

    r = await ac.post("/api/v1/langgraph/threads", json={})
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# GET /threads — list (metadata filter)
# ---------------------------------------------------------------------------


async def test_list_threads_filters_by_user_sub(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.search_threads.return_value = [
        {"thread_id": "t1", "metadata": {"user_sub": "00u1testuser"}},
        {"thread_id": "t2", "metadata": {"user_sub": "00u1testuser"}},
    ]

    r = await ac.get("/api/v1/langgraph/threads")
    assert r.status_code == 200
    assert len(r.json()["threads"]) == 2

    call = app.state.langgraph.search_threads.await_args
    assert call.kwargs["metadata"] == {"user_sub": "00u1testuser"}


# ---------------------------------------------------------------------------
# GET /threads/{id}/history — message mapping
# ---------------------------------------------------------------------------


async def test_history_extracts_human_and_ai_messages(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "hi", "id": "m1"},
                {"type": "ai", "content": "hello", "id": "m2"},
                {"type": "system", "content": "ignored"},  # should drop
                {"type": "tool", "content": "also ignored"},  # should drop
            ],
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]
    assert [m["role"] for m in msgs] == ["human", "ai"]
    assert msgs[0]["content"] == "hi"
    assert msgs[1]["content"] == "hello"
    # No response_metadata was attached → thinking_steps is null on both
    assert msgs[0]["thinking_steps"] is None
    assert msgs[1]["thinking_steps"] is None


async def test_history_surfaces_sources_on_ai_messages(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """The web UI's Sources component renders this field — the only end-to-end
    guarantee that citations survive the agent → api → browser trip."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "what is the expense policy?", "id": "m1"},
                {
                    "type": "ai",
                    "content": "Here is the policy.",
                    "id": "m2",
                    "response_metadata": {
                        "sources": [
                            {"uri": "https://docs/expense", "title": "Expense Policy"},
                            {"uri": "https://docs/travel", "title": "Travel Guidelines"},
                        ]
                    },
                },
            ],
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]

    # Human turns never carry sources.
    assert msgs[0]["source_list"] is None
    assert msgs[1]["source_list"] == [
        {"uri": "https://docs/expense", "title": "Expense Policy"},
        {"uri": "https://docs/travel", "title": "Travel Guidelines"},
    ]


async def test_history_surfaces_a2ui_components_on_ai_messages(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A2UI components ride the same channel as sources: the turn completed
    (no interrupt) and the component the client renders is on the message."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    component = {
        "scope": "revai",
        "component": "pull_engagement_history",
        "parameters": {"entity_type": "account"},
        "skill_id": "sk-1",
    }
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "pull engagement history", "id": "m1"},
                {
                    "type": "ai",
                    "content": "Fill in the details below to continue.",
                    "id": "m2",
                    "response_metadata": {"sources": [], "a2ui": [component]},
                },
            ],
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]

    assert msgs[0]["a2ui"] is None
    assert msgs[1]["a2ui"] == [component]
    # Not a HITL pause: nothing marks it as one.
    assert msgs[1]["hitl"] is None


async def test_history_surfaces_hitl_kind_on_control_prompts(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A resolved HITL control prompt is persisted into `messages` as a plain AI
    message so the model remembers it. It must be flagged via hitl_kind so the
    client can skip answer-only affordances (feedback / copy) — otherwise an
    approval ask renders as a rateable assistant answer."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "create a ticket", "id": "m1"},
                {
                    "type": "ai",
                    "content": "Before I proceed, I need your approval:",
                    "id": "m2",
                    "response_metadata": {"hitl_kind": "tool_approval"},
                },
                {
                    "type": "human",
                    "content": "Cancel \u2014 I did not approve this action.",
                    "id": "m3",
                },
                {"type": "ai", "content": "Understood, I did not create it.", "id": "m4"},
            ],
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]
    by_id = {m["id"]: m for m in msgs}
    assert by_id["m2"]["hitl_kind"] == "tool_approval"
    # The user's reply and the real answer are not control turns.
    assert by_id["m3"]["hitl_kind"] is None
    assert by_id["m4"]["hitl_kind"] is None


async def test_history_merges_hitl_log_after_user_turn(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """HITL control turns live in the UI-only `hitl_log` channel (never in
    `messages`). The history endpoint splices them in after the active turn's
    user message and before that turn's final answer, for display only."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "create a ticket", "id": "m1"},
                {"type": "ai", "content": "Your case CS0042 is submitted.", "id": "m2"},
            ],
            "hitl_log": [
                {"role": "ai", "content": "I'd like to prepare this case."},
                {"role": "human", "content": "Approved"},
                {"role": "ai", "content": "I'd like to submit this case."},
                {"role": "human", "content": "Approved"},
            ],
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]
    # Control turns sit between the user's question and the final answer.
    assert [m["content"] for m in msgs] == [
        "create a ticket",
        "I'd like to prepare this case.",
        "Approved",
        "I'd like to submit this case.",
        "Approved",
        "Your case CS0042 is submitted.",
    ]
    assert [m["role"] for m in msgs] == [
        "human",
        "ai",
        "human",
        "ai",
        "human",
        "ai",
    ]


async def test_history_hitl_log_appended_while_turn_paused(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """While a turn is paused (no final answer yet) the HITL trail trails the
    user's question — there is no answer to sit before."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [{"type": "human", "content": "create a ticket", "id": "m1"}],
            "hitl_log": [
                {"role": "ai", "content": "I'd like to prepare this case."},
                {"role": "human", "content": "Approved"},
            ],
        },
    }
    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    assert [m["content"] for m in r.json()["messages"]] == [
        "create a ticket",
        "I'd like to prepare this case.",
        "Approved",
    ]


async def test_history_interleaves_hitl_log_by_anchor_across_turns(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Cumulative hitl_log: each entry's `anchor` pins it under its own turn's
    human message, so a prior turn's gate stays put when a later turn is added.
    """
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "turn one", "id": "m1"},
                {"type": "ai", "content": "answer one", "id": "m2"},
                {"type": "human", "content": "turn two", "id": "m3"},
                {"type": "ai", "content": "answer two", "id": "m4"},
            ],
            "hitl_log": [
                {"role": "ai", "content": "approve T1?", "anchor": "m1"},
                {"role": "human", "content": "Approved", "anchor": "m1"},
                {"role": "ai", "content": "approve T2?", "anchor": "m3"},
                {"role": "human", "content": "Rejected", "anchor": "m3"},
            ],
        },
    }
    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]
    assert [m["content"] for m in msgs] == [
        "turn one",
        "approve T1?",
        "Approved",
        "answer one",
        "turn two",
        "approve T2?",
        "Rejected",
        "answer two",
    ]
    # The internal positioning field is never surfaced on the response.
    assert all("anchor" not in m for m in msgs)


async def test_history_hitl_log_unknown_anchor_falls_back_to_last_human(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """An entry whose anchor matches no message (e.g. legacy/None) falls back to
    the last human message, preserving today's behavior."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "only turn", "id": "m1"},
                {"type": "ai", "content": "the answer", "id": "m2"},
            ],
            "hitl_log": [
                {"role": "ai", "content": "a question", "anchor": "does-not-exist"},
                {"role": "human", "content": "an answer"},  # no anchor at all
            ],
        },
    }
    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    assert [m["content"] for m in r.json()["messages"]] == [
        "only turn",
        "a question",
        "an answer",
        "the answer",
    ]


async def test_history_ignores_malformed_hitl_log(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A bad hitl_log shape must never break history rendering."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [{"type": "human", "content": "hi", "id": "m1"}],
            "hitl_log": "not-a-list",
        },
    }
    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    assert [m["content"] for m in r.json()["messages"]] == ["hi"]


async def test_history_hitl_cards_keyed_by_tool_call_id_multi_hitl(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Multi-HITL single turn: hitl_cards keyed by tool_call_id renders each
    card with its own distinct title/summary, not the first card for both."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "t1",
        "metadata": {
            "user_sub": "00u1testuser",
            "hitl_cards": {
                "call_vpn": {
                    "type": "tool_approval",
                    "title": "Resolve VPN issue",
                    "summary": "Raise a network incident for the VPN problem.",
                    "decisions": ["approve", "reject"],
                },
                "call_chair": {
                    "type": "tool_approval",
                    "title": "Submit HR case",
                    "summary": "Submit an ergonomic chair accommodation request.",
                    "decisions": ["approve", "reject"],
                },
            },
        },
    }
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "fix my VPN and get me a chair", "id": "m1"},
                {"type": "ai", "content": "Done — both submitted.", "id": "m2"},
            ],
            "hitl_log": [
                {
                    "role": "ai",
                    "content": "Approve VPN fix?",
                    "anchor": "m1",
                    "tool_call_id": "call_vpn",
                },
                {"role": "human", "content": "Approved", "anchor": "m1"},
                {
                    "role": "ai",
                    "content": "Approve chair request?",
                    "anchor": "m1",
                    "tool_call_id": "call_chair",
                },
                {"role": "human", "content": "Approved", "anchor": "m1"},
            ],
        },
    }
    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]
    ai_hitl = [m for m in msgs if m["role"] == "ai" and m.get("hitl") is not None]
    assert len(ai_hitl) == 2
    titles = [m["hitl"]["title"] for m in ai_hitl]
    summaries = [m["hitl"]["summary"] for m in ai_hitl]
    assert titles == ["Resolve VPN issue", "Submit HR case"]
    assert "VPN" in summaries[0]
    assert "ergonomic" in summaries[1]


async def test_history_hitl_cards_legacy_anchor_fallback(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Legacy threads: hitl_log AI entry has tool_call_id but hitl_cards is
    still keyed by anchor (persisted before the tool_call_id keying change).
    The card must still be found via the anchor fallback."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "t1",
        "metadata": {
            "user_sub": "00u1testuser",
            "hitl_cards": {
                # Old-style: keyed by anchor, not tool_call_id.
                "m1": {
                    "type": "tool_approval",
                    "title": "Create incident",
                    "summary": "File a network incident ticket.",
                    "decisions": ["approve", "reject"],
                },
            },
        },
    }
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "file a ticket", "id": "m1"},
                {"type": "ai", "content": "Ticket filed.", "id": "m2"},
            ],
            "hitl_log": [
                # New-style entry: has tool_call_id, but card is under anchor.
                {
                    "role": "ai",
                    "content": "Approve ticket creation?",
                    "anchor": "m1",
                    "tool_call_id": "call_new",
                },
                {"role": "human", "content": "Approved", "anchor": "m1"},
            ],
        },
    }
    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]
    ai_hitl = [m for m in msgs if m["role"] == "ai" and m.get("hitl") is not None]
    assert len(ai_hitl) == 1
    assert ai_hitl[0]["hitl"]["title"] == "Create incident"


async def test_history_surfaces_thinking_steps_from_response_metadata(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """``response_metadata.status_trail`` on AI messages comes through as ``thinking_steps``."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {"type": "human", "content": "what is the expense policy?", "id": "m1"},
                {
                    "type": "ai",
                    "content": "Here's the policy...",
                    "id": "m2",
                    "response_metadata": {
                        "skills": [
                            {"skill_name": "Expense Expert"},
                            {"skill_name": "Travel Expert"},
                        ],
                        "status_trail": [
                            {"node": "intent_check", "text": "Routing your question..."},
                            {"node": "retrieval_executor", "text": "Looking up expense docs..."},
                            {"node": "postprocess", "text": "Almost there, finalizing..."},
                        ],
                    },
                },
            ],
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]
    # Human message has no steps
    assert msgs[0]["thinking_steps"] is None
    # AI message carries the trail verbatim
    assert msgs[1]["thinking_steps"] == [
        {"node": "intent_check", "text": "Routing your question..."},
        {"node": "retrieval_executor", "text": "Looking up expense docs..."},
        {"node": "postprocess", "text": "Almost there, finalizing..."},
    ]
    assert msgs[1]["routed_skill"] == "Expense Expert"
    assert msgs[1]["routed_skills"] == ["Expense Expert", "Travel Expert"]


async def test_history_ignores_malformed_routed_skills(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Only named skills are returned, while preserving their routing order."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {
                    "type": "ai",
                    "content": "Here's the policy...",
                    "id": "m1",
                    "response_metadata": {
                        "skills": [
                            {"skill_name": "Primary Expert"},
                            "not-a-skill",
                            {"skill_name": ""},
                            {"skill_name": 42},
                            {"skill_name": "Secondary Expert"},
                        ],
                    },
                },
            ],
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/history")

    assert r.status_code == 200
    assert r.json()["messages"][0]["routed_skill"] == "Primary Expert"
    assert r.json()["messages"][0]["routed_skills"] == [
        "Primary Expert",
        "Secondary Expert",
    ]


def _ai(skills, **extra):
    meta = {} if skills is None else {"skills": skills}
    return {"type": "ai", "content": "answer", "id": extra.pop("id", "m2"), "response_metadata": meta, **extra}


async def _history_messages(ac, messages):
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {"values": {"messages": messages}}
    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    return r.json()["messages"]


async def test_history_returns_every_routed_skill_in_routing_order(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A response that drew on several skills lists all of them, primary first, and keeps the
    primary in ``routed_skill`` for clients (and feedback) that only know one."""
    ac, _ = authed_client
    skills = [{"skill_name": n} for n in ("Pops", "Expense", "Benefits")]

    msgs = await _history_messages(ac, [{"type": "human", "content": "q", "id": "m1"}, _ai(skills)])

    assert msgs[1]["routed_skills"] == ["Pops", "Expense", "Benefits"]
    assert msgs[1]["routed_skill"] == "Pops"


async def test_history_with_one_skill_returns_a_single_item_list(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client

    msgs = await _history_messages(ac, [_ai([{"skill_name": "Expense Expert"}])])

    assert msgs[0]["routed_skills"] == ["Expense Expert"]
    assert msgs[0]["routed_skill"] == "Expense Expert"


async def test_history_collapses_repeats_and_drops_nameless_entries(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    skills = [
        {"skill_name": "Pops"},
        {"skill_name": ""},
        {"skill_name": None},
        {"domain": "no name"},
        "not a dict",
        {"skill_name": "Pops"},
        {"skill_name": "Expense"},
    ]

    msgs = await _history_messages(ac, [_ai(skills)])

    assert msgs[0]["routed_skills"] == ["Pops", "Expense"]


async def test_history_trims_names_so_the_primary_is_the_one_shown(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A padded or whitespace-only name must not become the primary: the chip trims, and feedback
    looks the primary up by name, so the two have to agree."""
    ac, _ = authed_client
    skills = [
        {"skill_name": "   "},
        {"skill_name": "  Pops "},
        {"skill_name": "Pops"},
        {"skill_name": "\tExpense\n"},
    ]

    msgs = await _history_messages(ac, [_ai(skills)])

    assert msgs[0]["routed_skills"] == ["Pops", "Expense"]
    assert msgs[0]["routed_skill"] == "Pops"


@pytest.mark.parametrize("skills", [None, [], [{"skill_name": ""}], [{"skill_name": "   "}], "nope"])
async def test_history_without_a_routed_skill_returns_none_for_both_fields(
    authed_client: tuple[AsyncClient, str], skills
) -> None:
    ac, _ = authed_client

    msgs = await _history_messages(ac, [{"type": "human", "content": "q", "id": "m1"}, _ai(skills)])

    assert msgs[0]["routed_skills"] is None and msgs[0]["routed_skill"] is None
    assert msgs[1]["routed_skills"] is None and msgs[1]["routed_skill"] is None


async def test_history_ignores_malformed_status_trail_entries(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Non-dict entries or entries missing node/text are filtered, not fatal."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {
                    "type": "ai",
                    "content": "ok",
                    "id": "m1",
                    "response_metadata": {
                        "status_trail": [
                            {"node": "setup", "text": "starting"},
                            "not-a-dict",  # dropped
                            {"node": 42, "text": "bad node"},  # dropped (node not str)
                            {"node": "postprocess"},  # dropped (missing text)
                            {"node": "postprocess", "text": "done"},
                        ],
                    },
                },
            ],
        },
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/history")
    assert r.status_code == 200
    msgs = r.json()["messages"]
    assert msgs[0]["thinking_steps"] == [
        {"node": "setup", "text": "starting"},
        {"node": "postprocess", "text": "done"},
    ]


async def test_history_returns_empty_on_upstream_404(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A 404 from LGP (unknown thread) maps to an empty history, not an error."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.side_effect = LangGraphApiError(404, "nope")

    r = await ac.get(f"/api/v1/langgraph/threads/{uuid.uuid4()}/history")
    assert r.status_code == 200
    assert r.json()["messages"] == []


# ---------------------------------------------------------------------------
# DELETE /threads/{id}
# ---------------------------------------------------------------------------


async def test_delete_thread_calls_upstream(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    r = await ac.delete(f"/api/v1/langgraph/threads/{uuid.uuid4()}")
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    app.state.langgraph.delete_thread.assert_awaited_once()


# ---------------------------------------------------------------------------
# POST /threads/{id}/runs/stream — SSE passthrough + context shape
# ---------------------------------------------------------------------------


async def test_stream_passes_through_upstream_sse_bytes(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    async def _fake_stream(*_args, **_kwargs):
        yield b'event: custom\ndata: {"status":"Thinking"}\n\n'
        yield b'event: done\ndata: {"thread_id":"t1"}\n\n'

    app.state.langgraph.stream_run = _fake_stream

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "hello"},
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    body = r.text
    assert "event: custom" in body
    assert "event: done" in body


async def test_stream_builds_context_with_user_meta(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Confirm the context dict passed to langgraph_client has user_id, ref_id,
    and all the user_meta fields we promised the agent side."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    captured: dict = {}

    async def _capture(*_args, **kwargs):
        captured.update(kwargs)
        if False:
            yield b""  # pragma: no cover

    app.state.langgraph.stream_run = _capture

    await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "capture ctx"},
    )
    ctx = captured.get("context")
    assert ctx is not None, f"stream_run not called with context; got kwargs={captured}"
    assert ctx["user_id"] == "00u1testuser"
    user_meta = ctx["user_meta"]
    for key in (
        "email",
        "country",
        "state",
        "department",
        "direct_report",
        "location",
        "manager",
        "worker_type",
        "employee_number",
    ):
        assert key in user_meta, f"user_meta missing {key}"


async def test_stream_401_when_refresh_token_invalid(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    from app.services.auth_store import RefreshTokenInvalidError

    app.state.okta_token_store.ensure_fresh = AsyncMock(
        side_effect=RefreshTokenInvalidError("revoked"),
    )

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "hi"},
    )
    assert r.status_code == 401
    assert "re-login" in r.json()["detail"]


# ---------------------------------------------------------------------------
# Proactive ref_id refresh before streaming
# ---------------------------------------------------------------------------


async def test_stream_succeeds_with_empty_ref_id_when_no_connectors_linked() -> None:
    """Regression: a user with no connectors linked (empty token_ref_id,
    no connector marked connected) must be able to stream without a 401
    and without triggering an STS call. The agent receives ref_id="".
    """
    import json as _json
    import uuid as _uuid

    import pytest_asyncio  # noqa: F401  (import parity with conftest)
    from httpx import ASGITransport, AsyncClient as _AC

    from app.core.config import get_settings
    from app.core.crypto import sign_session_cookie
    from app.main import create_app
    from app.services.session import COOKIE_NAME, SESSION_PREFIX
    from tests.conftest import _stub_app_state  # type: ignore[attr-defined]

    settings = get_settings()
    session_id = str(_uuid.uuid4())
    session_data = {
        "user": {"sub": "00u1nopconn", "email": "noconn@example.com"},
        "token_ref_id": "",
        "connector_statuses": {
            "servicenow": {"connected": False, "error": "consent_required"},
            "google": {"connected": False, "error": "consent_required"},
        },
    }
    app = create_app()
    _stub_app_state(app)
    key = f"{SESSION_PREFIX}{session_id}"
    raw = _json.dumps({"user_sub": "00u1nopconn"}).encode()

    async def _mock_get(k: str) -> bytes | None:
        return raw if k == key else None

    app.state.async_redis.get = _mock_get
    app.state.auth_store.users.get = AsyncMock(return_value=session_data)

    captured: dict = {}

    async def _capture(*_args, **kwargs):
        captured.update(kwargs)
        yield b"event: done\ndata: {}\n\n"

    app.state.langgraph.stream_run = _capture

    # Make run_sts_exchange blow up if anyone calls it — the no-connectors
    # path must NOT trigger STS.
    import app.services.session as session_mod

    original = session_mod.run_sts_exchange
    session_mod.run_sts_exchange = AsyncMock(
        side_effect=AssertionError("run_sts_exchange must not be called"),
    )

    cookie_value = sign_session_cookie(session_id, settings.session_secret)
    try:
        async with _AC(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={COOKIE_NAME: cookie_value},
        ) as ac:
            r = await ac.post(
                "/api/v1/langgraph/threads/t1/runs/stream",
                json={"message": "hi"},
            )
    finally:
        session_mod.run_sts_exchange = original

    assert r.status_code == 200, r.text
    ctx = captured.get("context")
    assert ctx is not None
    assert ctx["ref_id"] == ""
    assert ctx["user_id"] == "00u1nopconn"


async def test_stream_proceeds_when_ref_id_refresh_fails(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A failed proactive ref_id refresh must NOT block the stream.

    The pre-stream refresh is best-effort: when STS is unreachable mid-refresh
    but the current ref_id is still alive, AuthHydrationMiddleware logs and
    proceeds with the existing (expiring) ref_id rather than 401-ing the user
    mid-conversation. Security is enforced downstream — if the ref_id is truly
    expired the agent's resolve-token call surfaces "connector not connected".
    """
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    # Force ttl below the buffer (but > 0) so refresh is attempted and the
    # existing ref_id remains a usable fallback.
    app.state.token_store.ttl.return_value = 60

    # Make run_sts_exchange raise — simulating Okta being unreachable mid-refresh
    import app.services.session as session_mod

    original = session_mod.run_sts_exchange
    session_mod.run_sts_exchange = AsyncMock(side_effect=RuntimeError("okta down"))
    try:
        r = await ac.post(
            "/api/v1/langgraph/threads/t1/runs/stream",
            json={"message": "hi"},
        )
    finally:
        session_mod.run_sts_exchange = original

    assert r.status_code == 200


# ---------------------------------------------------------------------------
# POST /threads/{id}/feedback
# ---------------------------------------------------------------------------


async def test_feedback_requires_auth(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/langgraph/threads/t1/feedback",
        json={"helpful": True},
    )
    assert r.status_code == 401


async def test_feedback_returns_ok(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    r = await ac.post(
        "/api/v1/langgraph/threads/t1/feedback",
        json={
            "message_id": "m1",
            "helpful": True,
            "question": "what is foo?",
            "answer": "foo is a bar",
            "text": "Very clear answer",
        },
    )
    assert r.status_code == 200
    assert r.json() == {"ok": True}


async def test_feedback_ok_without_text(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    r = await ac.post(
        "/api/v1/langgraph/threads/t1/feedback",
        json={
            "message_id": "m1",
            "helpful": False,
            "question": "what is foo?",
            "answer": "foo is a bar",
        },
    )
    assert r.status_code == 200
    assert r.json() == {"ok": True}


async def test_feedback_tolerates_non_dict_response_metadata(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A malformed (non-dict) response_metadata must degrade to empty, not 500."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.feedback_repo = AsyncMock()
    app.state.langgraph.get_thread_state.return_value = {
        "values": {"messages": [{"id": "m1", "response_metadata": ["not", "a", "dict"]}]}
    }

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/feedback",
        json={"message_id": "m1", "helpful": True, "question": "q", "answer": "a"},
    )

    assert r.status_code == 200
    app.state.feedback_repo.insert.assert_awaited_once()
    kwargs = app.state.feedback_repo.insert.await_args.kwargs
    assert kwargs["skills_used"] == []
    assert kwargs["source_docs"] == []


async def test_feedback_normalizes_metadata_element_types(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Non-list skills and non-str uris/skill_names are filtered so only text reaches TEXT[]."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.feedback_repo = AsyncMock()
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {
                    "id": "m1",
                    "response_metadata": {
                        "skills": "oops-not-a-list",  # non-list → normalized away
                        "sources": [
                            {"uri": 123},  # non-str uri → dropped
                            {"uri": "https://ok"},  # valid → kept
                            "not-a-dict",  # non-dict entry → dropped
                        ],
                    },
                }
            ]
        }
    }

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/feedback",
        json={"message_id": "m1", "helpful": False, "question": "q", "answer": "a"},
    )

    assert r.status_code == 200
    kwargs = app.state.feedback_repo.insert.await_args.kwargs
    assert kwargs["skills_used"] == []
    assert kwargs["source_docs"] == ["https://ok"]


# ---------------------------------------------------------------------------
# GET /langgraph/threads/{thread_id}/messages/{message_id}/run-id
# ---------------------------------------------------------------------------


async def test_run_id_lookup_requires_auth(client: AsyncClient) -> None:
    r = await client.get("/api/v1/langgraph/threads/t1/messages/m1/run-id")
    assert r.status_code == 401


async def test_run_id_lookup_returns_run_id(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {
            "messages": [
                {
                    "id": "m1",
                    "response_metadata": {"run_id": "run-123"},
                }
            ]
        }
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/messages/m1/run-id")

    assert r.status_code == 200
    assert r.json() == {"run_id": "run-123"}


async def test_run_id_lookup_returns_null_when_message_not_found(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """lookup_feedback_context fails soft — an unmatched message_id is a normal
    outcome for this endpoint, not an error."""
    ac, _ = authed_client

    r = await ac.get("/api/v1/langgraph/threads/t1/messages/does-not-exist/run-id")

    assert r.status_code == 200
    assert r.json() == {"run_id": None}


async def test_run_id_lookup_returns_null_when_run_id_absent(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread_state.return_value = {
        "values": {"messages": [{"id": "m1", "response_metadata": {}}]}
    }

    r = await ac.get("/api/v1/langgraph/threads/t1/messages/m1/run-id")

    assert r.status_code == 200
    assert r.json() == {"run_id": None}


async def test_run_id_lookup_rejects_other_users_thread(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = {"metadata": {"user_sub": "someone-else"}}

    r = await ac.get("/api/v1/langgraph/threads/t1/messages/m1/run-id")

    assert r.status_code == 403


# ---------------------------------------------------------------------------
# GET /langgraph/feedback
# ---------------------------------------------------------------------------


async def test_query_feedback_requires_auth(client: AsyncClient) -> None:
    r = await client.get(
        "/api/v1/langgraph/feedback",
        params={"start_date": "2026-01-01", "end_date": "2026-01-02"},
    )
    assert r.status_code == 401


async def test_query_feedback_returns_rows(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.feedback_repo = AsyncMock()
    app.state.feedback_repo.list_feedback.return_value = [
        {"message_id": "m1", "helpful": True, "skills_used": ["equity-compensation"]}
    ]

    r = await ac.get(
        "/api/v1/langgraph/feedback",
        params={
            "start_date": "2026-01-01",
            "end_date": "2026-01-02",
            "skills": "equity-compensation",
        },
    )

    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 1
    assert body["rows"][0]["message_id"] == "m1"
    assert body["columns"] == ["message_id", "helpful", "skills_used"]
    assert body["truncated"] is False

    kwargs = app.state.feedback_repo.list_feedback.await_args.kwargs
    assert kwargs["skill_names"] == ["equity-compensation"]


async def test_query_feedback_paginates_with_limit_and_offset(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.feedback_repo = AsyncMock()
    app.state.feedback_repo.list_feedback.return_value = [
        {"message_id": "m2", "helpful": True, "skills_used": []}
    ]

    r = await ac.get(
        "/api/v1/langgraph/feedback",
        params={
            "start_date": "2026-01-01",
            "end_date": "2026-01-02",
            "limit": "1",
            "offset": "1",
        },
    )

    assert r.status_code == 200
    kwargs = app.state.feedback_repo.list_feedback.await_args.kwargs
    assert kwargs["limit"] == 1
    assert kwargs["offset"] == 1
    # This page came back exactly as full as requested — a real next-page signal, not a
    # total-count check (see the router's own comment on this semantic).
    assert r.json()["truncated"] is True


async def test_query_feedback_rejects_a_limit_above_the_row_cap(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    r = await ac.get(
        "/api/v1/langgraph/feedback",
        params={"start_date": "2026-01-01", "end_date": "2026-01-02", "limit": "10000"},
    )
    assert r.status_code == 422


async def test_query_feedback_omitted_skills_means_all(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """No `skills` param means the caller has already decided every skill is visible."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.feedback_repo = AsyncMock()
    app.state.feedback_repo.list_feedback.return_value = []

    r = await ac.get(
        "/api/v1/langgraph/feedback",
        params={"start_date": "2026-01-01", "end_date": "2026-01-02"},
    )

    assert r.status_code == 200
    kwargs = app.state.feedback_repo.list_feedback.await_args.kwargs
    assert kwargs["skill_names"] is None


async def test_query_feedback_invalid_date(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    r = await ac.get(
        "/api/v1/langgraph/feedback",
        params={"start_date": "not-a-date", "end_date": "2026-01-02"},
    )
    assert r.status_code == 400


async def test_query_feedback_no_repo_returns_empty(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.feedback_repo = None

    r = await ac.get(
        "/api/v1/langgraph/feedback",
        params={"start_date": "2026-01-01", "end_date": "2026-01-02"},
    )

    assert r.status_code == 200
    assert r.json() == {"columns": [], "rows": [], "count": 0, "truncated": False}


# ---------------------------------------------------------------------------
# Thread ownership enforcement — cross-user access must return 403
# ---------------------------------------------------------------------------

# Thread owned by a different user (different user_sub in metadata)
_OTHER_USER_THREAD = {
    "thread_id": "t-other",
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-01T00:00:00Z",
    "metadata": {"user_sub": "00u-DIFFERENT-USER", "channel": "web"},
}

# Thread with no metadata (legacy — no ownership info stored)
_NO_METADATA_THREAD: dict = {
    "thread_id": "t-legacy",
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-01T00:00:00Z",
    "metadata": {},
}


async def test_get_thread_403_for_wrong_user(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """User cannot read another user's thread by guessing the thread_id."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OTHER_USER_THREAD

    r = await ac.get("/api/v1/langgraph/threads/t-other")
    assert r.status_code == 403
    assert "does not belong" in r.json()["detail"]


async def test_get_thread_history_403_for_wrong_user(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """User cannot read another user's thread history."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OTHER_USER_THREAD

    r = await ac.get("/api/v1/langgraph/threads/t-other/history")
    assert r.status_code == 403


async def test_delete_thread_403_for_wrong_user(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """User cannot delete another user's thread."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OTHER_USER_THREAD

    r = await ac.delete("/api/v1/langgraph/threads/t-other")
    assert r.status_code == 403
    app.state.langgraph.delete_thread.assert_not_awaited()


async def test_stream_run_403_for_wrong_user(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """User cannot stream a run on another user's thread."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OTHER_USER_THREAD

    r = await ac.post(
        "/api/v1/langgraph/threads/t-other/runs/stream",
        json={"message": "hi"},
    )
    assert r.status_code == 403


async def test_legacy_thread_without_metadata_still_accessible(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Threads created before ownership metadata was added are not locked out."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _NO_METADATA_THREAD

    r = await ac.get("/api/v1/langgraph/threads/t-legacy")
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# HITL — paused-run detection, resume routing, concurrency lock
# ---------------------------------------------------------------------------


_INTERRUPT_PAYLOAD = {
    "type": "tool_approval",
    "tool_call_id": "call_abc",
    "tool_name": "submit_hr_case",
    "tool_args": {"summary": "PTO request"},
}


def _state_with_interrupts(*payloads: dict) -> dict:
    """Build a thread-state dict shaped like LGP's /threads/{id}/state response,
    with the given interrupt payloads attached to a single task."""
    return {
        "values": {"messages": []},
        "next": ["execute_mcp_tool"] if payloads else [],
        "tasks": (
            [{"id": "t-1", "name": "hitl_gate", "interrupts": [{"value": p} for p in payloads]}]
            if payloads
            else []
        ),
    }


async def test_stream_uses_stream_run_when_thread_not_paused(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A fresh message on a non-paused thread goes through stream_run, not resume_run."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    fresh_called: dict = {}
    resume_called: dict = {}

    async def _fresh(*_args, **kwargs):
        fresh_called.update(kwargs)
        yield b"event: done\ndata: {}\n\n"

    async def _resume(*_args, **kwargs):
        resume_called.update(kwargs)
        yield b"event: done\ndata: {}\n\n"

    app.state.langgraph.stream_run = _fresh
    app.state.langgraph.resume_run = _resume
    # Pre-stream LGP state has no pending interrupts → fresh routing.
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts()

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "hello"},
    )
    assert r.status_code == 200
    assert fresh_called.get("user_message") == "hello"
    assert resume_called == {}  # resume path not taken


async def test_stream_forwards_pinned_skill_ids(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    fresh_called: dict = {}

    async def _fresh(*_args, **kwargs):
        fresh_called.update(kwargs)
        yield b"event: done\ndata: {}\n\n"

    app.state.langgraph.stream_run = _fresh
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts()

    response = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={
            "message": "hello",
            "pinned_skill_ids": PINNED_SKILL_IDS,
            "pinned_category_ids": PINNED_CATEGORY_IDS,
        },
    )

    assert response.status_code == 200
    assert fresh_called["pinned_skill_ids"] == PINNED_SKILL_IDS
    assert fresh_called["pinned_category_ids"] == PINNED_CATEGORY_IDS


async def test_stream_persists_changed_pins_without_dropping_thread_metadata(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Changing Play's selected skills survives a later thread refresh."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "t1",
        "metadata": {
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "Existing conversation",
            "pinned_skill_ids": ["00000000-0000-0000-0000-000000000000"],
        },
    }
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts()

    response = await ac.post(
        "/api/v2/langgraph/threads/t1/runs/stream",
        json={"message": "hello", "pinned_skill_ids": PINNED_SKILL_IDS},
    )

    assert response.status_code == 200
    app.state.langgraph.patch_thread.assert_awaited_once_with(
        "t1",
        "stub-access-token",
        metadata={
            "user_sub": "00u1testuser",
            "channel": "web",
            "title": "Existing conversation",
            "pinned_skill_ids": PINNED_SKILL_IDS,
        },
    )


async def test_stream_does_not_patch_unchanged_pins(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "t1",
        "metadata": {
            "user_sub": "00u1testuser",
            "channel": "web",
            "pinned_skill_ids": PINNED_SKILL_IDS,
        },
    }
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts()

    response = await ac.post(
        "/api/v2/langgraph/threads/t1/runs/stream",
        json={"message": "hello", "pinned_skill_ids": PINNED_SKILL_IDS},
    )

    assert response.status_code == 200
    app.state.langgraph.patch_thread.assert_not_awaited()


async def test_stream_uses_resume_run_when_thread_paused(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """When LGP state shows a pending interrupt, the message is sent as
    Command(resume={'message': '<text>'}) via resume_run, not as a fresh input."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    fresh_called: dict = {}
    resume_called: dict = {}

    async def _fresh(*_args, **kwargs):
        fresh_called.update(kwargs)
        yield b""

    async def _resume(*_args, **kwargs):
        resume_called.update(kwargs)
        yield b"event: done\ndata: {}\n\n"

    app.state.langgraph.stream_run = _fresh
    app.state.langgraph.resume_run = _resume
    # Pre-stream LGP state has a pending interrupt → resume routing.
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts(_INTERRUPT_PAYLOAD)

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "yes"},
    )
    assert r.status_code == 200
    assert fresh_called == {}  # fresh path NOT taken
    # Verify the resume contract: dict with the literal "message" key
    assert resume_called.get("resume_value") == {"message": "yes"}


async def test_stream_defaults_to_fresh_when_state_check_fails(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """If the pre-stream is_paused check fails (LGP transient blip), default
    to a fresh run rather than blocking the user. A fresh input against an
    actually-paused thread is recoverable (LGP errors, user retries);
    blocking the user on every transient state-check failure would be worse.
    """
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    fresh_called: dict = {}
    resume_called: dict = {}

    async def _fresh(*_args, **kwargs):
        fresh_called.update(kwargs)
        yield b"event: done\ndata: {}\n\n"

    async def _resume(*_args, **kwargs):
        resume_called.update(kwargs)
        yield b"event: done\ndata: {}\n\n"

    app.state.langgraph.stream_run = _fresh
    app.state.langgraph.resume_run = _resume
    app.state.langgraph.get_thread_state.side_effect = LangGraphApiError(503, "LGP wobble")

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "hello"},
    )
    assert r.status_code == 200
    assert fresh_called.get("user_message") == "hello"
    assert resume_called == {}
    # Lock still released with the fencing token from try_lock.
    app.state.hitl_thread_lock.unlock.assert_called_once_with("t1", "test-lock-token")


async def test_stream_returns_409_when_lock_already_held(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A second message arriving while the first is still in flight gets 409."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    app.state.hitl_thread_lock.try_lock.return_value = None

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "second-message"},
    )
    assert r.status_code == 409
    assert "already pending" in r.json()["detail"].lower()
    # Upstream must not have been touched at all.
    app.state.hitl_thread_lock.unlock.assert_not_called()


async def test_stream_releases_lock_after_successful_run(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """The iterator's finally block must always release the lock so the
    next user message can proceed. No Redis state to update — LGP owns
    the paused-thread truth and the next request reads it directly."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    async def _stream(*_args, **_kwargs):
        yield b"event: done\ndata: {}\n\n"

    app.state.langgraph.stream_run = _stream
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts()

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "hello"},
    )
    assert r.status_code == 200
    app.state.hitl_thread_lock.unlock.assert_called_once_with("t1", "test-lock-token")


async def test_stream_acquires_and_releases_lock_when_ref_id_refresh_fails(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A failed ref_id refresh no longer blocks the stream, so the route DOES
    run: AuthHydrationMiddleware logs and proceeds, the route acquires the
    per-thread HITL lock, and the lock is released when the stream finishes.
    """
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    # Force the proactive ref_id refresh to fail (same path as the
    # existing test_stream_proceeds_when_ref_id_refresh_fails case).
    app.state.token_store.ttl.return_value = 60

    import app.services.session as session_mod

    original = session_mod.run_sts_exchange
    session_mod.run_sts_exchange = AsyncMock(side_effect=RuntimeError("okta down"))
    try:
        r = await ac.post(
            "/api/v1/langgraph/threads/t1/runs/stream",
            json={"message": "hi"},
        )
    finally:
        session_mod.run_sts_exchange = original

    assert r.status_code == 200
    # Stream proceeded: the lock was acquired for the run and released after.
    app.state.hitl_thread_lock.try_lock.assert_called_once_with("t1")
    app.state.hitl_thread_lock.unlock.assert_called_once_with("t1", "test-lock-token")


async def test_stream_resume_forwards_fresh_access_token(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """The resume call MUST carry a fresh access_token as the API-auth token
    (Authorization header to LGP) — the agent then injects it into
    config.configurable.__access_token server-side via its auth hook so MCP
    tools can use it without it leaking into LangSmith traces. The token must
    NOT appear in ``context``; that path is captured by trace metadata.
    Token freshness itself is enforced by AuthHydrationMiddleware.
    """
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    captured: dict = {}

    async def _resume(*_args, **kwargs):
        captured.update(kwargs)
        yield b"event: done\ndata: {}\n\n"

    app.state.langgraph.resume_run = _resume
    # Pre-stream LGP state shows a pending interrupt → resume path.
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts(_INTERRUPT_PAYLOAD)

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "yes"},
    )
    assert r.status_code == 200
    assert captured.get("access_token") == "stub-access-token"
    ctx = captured.get("context") or {}
    assert "access_token" not in ctx


# ---------------------------------------------------------------------------
# GET /threads/{id}/interrupt — paused-thread prompt surface
# ---------------------------------------------------------------------------


_OWN_THREAD = {
    "thread_id": "t1",
    "metadata": {"user_sub": "00u1testuser", "channel": "web"},
}


async def test_get_interrupt_requires_auth(client: AsyncClient) -> None:
    r = await client.get("/api/v1/langgraph/threads/t1/interrupt")
    assert r.status_code == 401


async def test_get_interrupt_null_when_thread_not_paused(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OWN_THREAD
    # LGP state has no pending interrupts → 200 with a null body.
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts()

    r = await ac.get("/api/v1/langgraph/threads/t1/interrupt")
    assert r.status_code == 200
    assert r.json() is None


async def test_get_interrupt_404_when_thread_missing(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.side_effect = LangGraphApiError(404, "thread not found")

    r = await ac.get("/api/v1/langgraph/threads/t1/interrupt")
    assert r.status_code == 404


async def test_get_interrupt_200_for_tool_approval(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OWN_THREAD
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts(
        {
            "type": "tool_approval",
            "tool_name": "prepare_hr_case",
            "tool_args": {
                "user_message": "File HR case for 401K issue.",
                "user_context": {"name": "Reeshabh"},
            },
            "decisions": ["approve", "reject"],
        }
    )

    r = await ac.get("/api/v1/langgraph/threads/t1/interrupt")
    assert r.status_code == 200
    body = r.json()
    # The structured fields still carry the tool_name for diagnostics / future
    # UI hints, but the user-facing `prompt` string must not.
    assert body["type"] == "tool_approval"
    assert body["tool_name"] == "prepare_hr_case"
    assert body["decisions"] == ["approve", "reject"]
    assert "File HR case for 401K issue." in body["prompt"]
    assert "approve" in body["prompt"]
    assert "reject" in body["prompt"]
    # Internal details (tool name + user_context metadata) must not leak.
    assert "prepare_hr_case" not in body["prompt"]
    assert "Reeshabh" not in body["prompt"]


async def test_get_interrupt_v1_omits_form_even_when_agent_emits_one(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """v1 is frozen: the interrupt response never includes `form`, even when the
    agent's interrupt payload carries one. The structured form lives on v2."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OWN_THREAD
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts(
        {
            "type": "ask_user",
            "tool_call_id": "call_1",
            "question": "Which env?",
            "form": {
                "title": "A few more details",
                "fields": [{"id": "q1", "component_type": "input_text", "label": "Which env?"}],
            },
        }
    )

    r = await ac.get("/api/v1/langgraph/threads/t1/interrupt")
    assert r.status_code == 200
    body = r.json()
    assert body["type"] == "ask_user"
    assert "form" not in body  # v1 response model has no `form` field
    assert "Which env?" in body["prompt"]  # text fallback still carries it


async def test_stream_v1_ignores_form_values_and_resumes_with_message(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """v1 stream has no form_values field: an extra form_values in the body is
    dropped and the thread resumes via the plain {'message': ...} bridge."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    resume_called: dict = {}

    async def _resume(*_args, **kwargs):
        resume_called.update(kwargs)
        yield b"event: done\ndata: {}\n\n"

    app.state.langgraph.resume_run = _resume
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts(_INTERRUPT_PAYLOAD)

    r = await ac.post(
        "/api/v1/langgraph/threads/t1/runs/stream",
        json={"message": "approve", "form_values": {"q1": "prod"}},
    )
    assert r.status_code == 200
    assert resume_called.get("resume_value") == {"message": "approve"}


async def test_get_interrupt_403_for_wrong_user(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OTHER_USER_THREAD
    # Ownership check must fire BEFORE we read LGP state.
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts(
        {
            "type": "tool_approval",
            "tool_name": "x",
            "tool_args": {},
            "decisions": ["approve", "reject"],
        }
    )

    r = await ac.get("/api/v1/langgraph/threads/t-other/interrupt")
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# Unit-style: _format_interrupt_prompt — pure function, exercise edge cases
# ---------------------------------------------------------------------------


def test_format_interrupt_prompt_tool_approval_with_user_message() -> None:
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    out = _format_interrupt_prompt(
        {
            "type": "tool_approval",
            "tool_name": "prepare_hr_case",
            "tool_args": {"user_message": "File a case", "user_context": {"x": 1}},
            "decisions": ["approve", "reject"],
        }
    )
    assert "File a case" in out
    assert "approve" in out and "reject" in out
    # Internal details must not leak to the user.
    assert "prepare_hr_case" not in out
    # Blank line between the blockquote and the decision hint so the latter
    # doesn't get absorbed into the quote on render.
    assert "> File a case\n\n" in out


def test_format_interrupt_prompt_tool_approval_quotes_every_line_of_multiline_message() -> None:
    """A multi-line user_message must have `> ` on every line so the whole
    summary stays inside the blockquote (lazy continuation is renderer-
    dependent). Regression test for PR #260 review feedback.
    """
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    out = _format_interrupt_prompt(
        {
            "type": "tool_approval",
            "tool_name": "prepare_hr_case",
            "tool_args": {
                "user_message": (
                    "Summary of the action:\n"
                    "Filing an HR case for the May 2026 payslip.\n"
                    "Expected $100, actual $5000."
                ),
            },
            "decisions": ["approve", "reject"],
        }
    )
    assert "> Summary of the action:" in out
    assert "> Filing an HR case for the May 2026 payslip." in out
    assert "> Expected $100, actual $5000." in out
    # Decision hint must still live OUTSIDE the blockquote. GFM bold
    # (**approve**), not Slack mrkdwn — this string is also rendered on the
    # web UI via remark-gfm, and converted to Slack mrkdwn separately at the
    # Slack boundary (see slack_markdown.markdown_to_slack_blocks).
    assert "\n\nReply **approve**" in out


def test_format_interrupt_prompt_tool_approval_without_user_message() -> None:
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    out = _format_interrupt_prompt(
        {
            "type": "tool_approval",
            "tool_name": "prepare_hr_case",
            "tool_args": {},
            "decisions": ["approve", "reject"],
        }
    )
    assert "approve" in out
    assert "prepare_hr_case" not in out


def test_format_interrupt_prompt_ask_user_surfaces_question_verbatim() -> None:
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    out = _format_interrupt_prompt(
        {
            "type": "ask_user",
            "tool_call_id": "call_1",
            "question": "What date did the deduction error first appear?",
        }
    )
    assert out == "What date did the deduction error first appear?"


def test_format_interrupt_prompt_ask_user_falls_back_when_question_missing() -> None:
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    out = _format_interrupt_prompt(
        {"type": "ask_user", "tool_call_id": "call_1", "question": "   "}
    )
    assert "more details" in out.lower()


def test_format_interrupt_prompt_ask_user_derives_text_from_form_fields() -> None:
    """When no `question` string is carried, the prompt falls back to a numbered
    list of the form's field labels."""
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    out = _format_interrupt_prompt(
        {
            "type": "ask_user",
            "tool_call_id": "call_1",
            "form": {
                "fields": [
                    {"id": "q1", "label": "Which env?", "component_type": "input_text"},
                    {"id": "q2", "label": "Which region?", "component_type": "input_text"},
                ],
            },
        }
    )
    assert out == "1. Which env?\n2. Which region?"


def test_format_interrupt_prompt_prefers_embedded_prompt() -> None:
    """When the agent embeds a canonical `prompt`, the API surfaces it verbatim
    instead of re-deriving from tool_args — keeps the paused prompt identical to
    the persisted conversation turn."""
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    out = _format_interrupt_prompt(
        {
            "type": "tool_approval",
            "tool_name": "submit_hr_case",
            "tool_args": {"collected_data": {"u_category": "401(K)"}},
            "decisions": ["approve", "reject"],
            "prompt": "I'd like to submit this case.\n\nReply *approve* to continue.",
        }
    )
    assert out == "I'd like to submit this case.\n\nReply *approve* to continue."


def test_format_interrupt_prompt_ignores_blank_embedded_prompt() -> None:
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    out = _format_interrupt_prompt(
        {
            "type": "ask_user",
            "question": "What date did this start?",
            "prompt": "   ",
        }
    )
    assert out == "What date did this start?"


def test_format_interrupt_prompt_unknown_type_falls_back() -> None:
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    out = _format_interrupt_prompt({"type": "totally_new_type", "decisions": ["yes", "no"]})
    assert "waiting" in out.lower()
    assert "yes" in out and "no" in out


def test_format_interrupt_prompt_handles_odd_decisions() -> None:
    from app.api.v1.routers.langgraph import _format_interrupt_prompt

    # Wrong number of decisions → no decision hint, but prompt still renders.
    out = _format_interrupt_prompt(
        {
            "type": "tool_approval",
            "tool_name": "x",
            "tool_args": {"user_message": "do it"},
            "decisions": ["only_one"],
        }
    )
    assert "do it" in out
    assert "Reply" not in out  # no malformed decision_hint


# ---------------------------------------------------------------------------
# client / traffic_type tags on the Thread response
# ---------------------------------------------------------------------------


def _tagged_lgp_thread(thread_id: str = "t1", **tags: object) -> dict:
    return {
        "thread_id": thread_id,
        "created_at": "2026-04-23T10:00:00Z",
        "updated_at": "2026-04-23T10:00:00Z",
        "metadata": {"user_sub": "00u1testuser", "channel": "web", **tags},
    }


async def test_create_thread_response_reports_stored_client_tags(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.create_thread.return_value = _tagged_lgp_thread(
        client="studio-web", traffic_type="organic_testers"
    )

    r = await ac.post("/api/v1/langgraph/threads", json={})

    assert r.status_code == 200
    assert r.json()["metadata"]["client"] == "studio-web"
    assert r.json()["metadata"]["traffic_type"] == "organic_testers"


async def test_get_thread_response_reports_stored_client_tags(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _tagged_lgp_thread(
        client="studio-api", traffic_type="eval_runs"
    )

    r = await ac.get("/api/v1/langgraph/threads/t1")

    assert r.status_code == 200
    assert r.json()["metadata"]["client"] == "studio-api"
    assert r.json()["metadata"]["traffic_type"] == "eval_runs"


async def test_list_threads_reports_each_threads_client_tags(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.search_threads.return_value = [
        _tagged_lgp_thread("t1", client="studio-web", traffic_type="organic_testers"),
        _tagged_lgp_thread("t2"),  # created before tagging existed
    ]

    r = await ac.get("/api/v1/langgraph/threads")

    assert r.status_code == 200
    tags = {
        t["thread_id"]: (t["metadata"]["client"], t["metadata"]["traffic_type"])
        for t in r.json()["threads"]
    }
    assert tags == {
        "t1": ("studio-web", "organic_testers"),
        "t2": ("unknown", "organic"),
    }


async def test_thread_response_normalizes_unregistered_stored_tags(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A value outside the registry (or not a string) is reported as the default,
    never echoed back."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.search_threads.return_value = [
        _tagged_lgp_thread("t1", client="attacker\ninjected", traffic_type=["eval_runs"]),
    ]

    r = await ac.get("/api/v1/langgraph/threads")

    metadata = r.json()["threads"][0]["metadata"]
    assert (metadata["client"], metadata["traffic_type"]) == ("unknown", "organic")
    assert "injected" not in r.text
