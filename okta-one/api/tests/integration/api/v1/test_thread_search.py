"""Conversation search runs against LangGraph threads scoped to the caller."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.langgraph_client import LangGraphApiError

if TYPE_CHECKING:
    from httpx import AsyncClient

URL = "/api/v1/langgraph/threads/search"


def _thread(
    thread_id: str,
    title: str,
    *messages: tuple[str, str],
    skill_ids: list[str] | None = None,
) -> dict:
    return {
        "thread_id": thread_id,
        "updated_at": "2026-10-15T10:00:00Z",
        "metadata": {
            "user_sub": "00u1testuser",
            "title": title,
            "pinned_skill_ids": skill_ids or [],
        },
        "values": {"messages": [{"type": t, "content": c} for t, c in messages]},
    }


async def test_matches_title_and_message_text(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.search_threads.return_value = [
        _thread("t1", "VPN issues", ("human", "My laptop will not connect")),
        _thread(
            "t2",
            "Expenses",
            ("human", "What is the internet limit?"),
            ("ai", "The VPN stipend is $50"),
        ),
        _thread("t3", "Mid year review", ("human", "When is it?")),
    ]

    r = await ac.get(URL, params={"q": "vpn"})

    assert r.status_code == 200
    body = r.json()
    assert [x["thread_id"] for x in body["results"]] == ["t1", "t2"]
    assert body["total"] == 2
    assert "VPN stipend" in body["results"][1]["snippet"]


async def test_scopes_query_to_caller_and_sorts_recent_first(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.search_threads.return_value = []

    r = await ac.get(URL, params={"q": "vpn"})

    assert r.status_code == 200
    assert r.json() == {"results": [], "total": 0, "truncated": False}
    kwargs = app.state.langgraph.search_threads.await_args.kwargs
    assert kwargs["metadata"] == {"user_sub": "00u1testuser"}
    assert kwargs["sort_by"] == "updated_at"
    assert kwargs["sort_order"] == "desc"


async def test_all_terms_must_match_case_insensitively(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.search_threads.return_value = [
        _thread("t1", "Laptop", ("human", "VPN will not connect")),
        _thread("t2", "Phone", ("human", "vpn is fine")),
    ]

    r = await ac.get(URL, params={"q": "laptop VPN"})

    assert [x["thread_id"] for x in r.json()["results"]] == ["t1"]


async def test_pagination_slices_matches(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.search_threads.return_value = [
        _thread(f"t{i}", "VPN", ("human", "vpn")) for i in range(5)
    ]

    r = await ac.get(URL, params={"q": "vpn", "limit": 2, "offset": 2})

    body = r.json()
    assert [x["thread_id"] for x in body["results"]] == ["t2", "t3"]
    assert body["total"] == 5
    assert body["truncated"] is False


async def test_truncated_when_scan_cap_reached(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.search_threads.return_value = [
        _thread(f"t{i}", "Other", ("human", "hello")) for i in range(50)
    ]

    r = await ac.get(URL, params={"q": "vpn"})

    body = r.json()
    assert body["total"] == 0
    assert body["truncated"] is True


async def test_empty_query_is_rejected(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client

    assert (await ac.get(URL, params={"q": "   "})).status_code == 422
    assert (await ac.get(URL)).status_code == 422


async def test_filters_by_pinned_coworker_skill_without_a_text_query(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    selected = "10000000-0000-4000-8000-000000000001"
    app.state.langgraph.search_threads.return_value = [
        _thread("t1", "Benefits", skill_ids=[selected]),
        _thread(
            "t2",
            "IT support",
            skill_ids=["10000000-0000-4000-8000-000000000002"],
        ),
    ]

    r = await ac.get(URL, params={"skill_id": selected})

    assert r.status_code == 200
    assert [item["thread_id"] for item in r.json()["results"]] == ["t1"]
    assert r.json()["results"][0]["pinned_skill_ids"] == [selected]


async def test_combines_keyword_and_coworker_skill_filters(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    selected = "10000000-0000-4000-8000-000000000001"
    app.state.langgraph.search_threads.return_value = [
        _thread("t1", "Dental benefits", skill_ids=[selected]),
        _thread("t2", "Retirement benefits", skill_ids=[selected]),
        _thread(
            "t3",
            "Dental benefits",
            skill_ids=["10000000-0000-4000-8000-000000000002"],
        ),
    ]

    r = await ac.get(URL, params={"q": "dental", "skill_id": selected})

    assert [item["thread_id"] for item in r.json()["results"]] == ["t1"]


async def test_upstream_error_is_surfaced(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.search_threads.side_effect = LangGraphApiError(500, "boom")

    r = await ac.get(URL, params={"q": "vpn"})

    assert r.status_code == 502
