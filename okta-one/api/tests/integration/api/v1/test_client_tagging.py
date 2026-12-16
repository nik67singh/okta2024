"""End-to-end (ASGI) checks for client / traffic tagging on BFF requests."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
import structlog

from app.services.langgraph_client import LangGraphApiError

if TYPE_CHECKING:
    from httpx import AsyncClient


async def test_rejected_401_request_is_still_tagged(client: AsyncClient) -> None:
    """RequestContextMiddleware runs before auth, so a 401 path sees the tags."""
    seen: dict[str, Any] = {}

    def _capture(*_args: Any, **_kwargs: Any) -> None:
        seen.update(structlog.contextvars.get_contextvars())

    with patch("app.middleware.auth.logger.info", side_effect=_capture):
        r = await client.get(
            "/api/v1/langgraph/threads",
            headers={
                "X-Okta-One-Client": "okta-one-cli",
                "X-Okta-One-Traffic": "organic_testers",
            },
        )

    assert r.status_code == 401
    assert seen["client"] == "okta-one-cli"
    assert seen["traffic_type"] == "organic_testers"


async def test_eval_run_forces_eval_runs_traffic_type(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """/runs/eval implies eval_runs, even when the header says organic."""
    ac, _ref_id = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    seen: dict[str, Any] = {}

    async def _create_thread(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        seen.update(structlog.contextvars.get_contextvars())
        raise LangGraphApiError(503, "stop here")

    app.state.langgraph.create_thread.side_effect = _create_thread

    r = await ac.post(
        "/api/v1/langgraph/threads/runs/eval",
        json={"message": "hello"},
        headers={"X-Okta-One-Client": "studio-api", "X-Okta-One-Traffic": "organic"},
    )

    assert r.status_code == 502
    assert seen["traffic_type"] == "eval_runs"
    assert seen["client"] == "studio-api"  # only traffic_type is forced


async def test_unauthenticated_eval_request_is_still_tagged_eval_runs(client: AsyncClient) -> None:
    """The override sits in RequestContextMiddleware, so it holds before auth runs."""
    seen: dict[str, Any] = {}

    def _capture(*_args: Any, **_kwargs: Any) -> None:
        seen.update(structlog.contextvars.get_contextvars())

    with patch("app.middleware.auth.logger.info", side_effect=_capture):
        r = await client.post(
            "/api/v1/langgraph/threads/runs/eval",
            json={"message": "hello"},
            headers={"X-Okta-One-Client": "studio-api", "X-Okta-One-Traffic": "organic"},
        )

    assert r.status_code == 401
    assert seen["traffic_type"] == "eval_runs"


async def test_non_eval_route_keeps_header_traffic_type(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ref_id = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    seen: dict[str, Any] = {}

    async def _create_thread(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        seen.update(structlog.contextvars.get_contextvars())
        raise LangGraphApiError(503, "stop here")

    app.state.langgraph.create_thread.side_effect = _create_thread

    r = await ac.post(
        "/api/v1/langgraph/threads",
        json={},
        headers={"X-Okta-One-Client": "studio-web", "X-Okta-One-Traffic": "organic_testers"},
    )

    assert r.status_code == 502
    assert seen["client"] == "studio-web"
    assert seen["traffic_type"] == "organic_testers"


def _use_real_langgraph_client(app: Any) -> list[dict[str, Any]]:
    """Swap the stubbed LangGraph client for a real one over a mock transport.

    Returns the list that collects the JSON body of every ``POST /threads``.
    Any other upstream call answers 503 so the route stops right after the
    thread is created.
    """
    import json

    import httpx

    from app.core.config import get_settings
    from app.services.langgraph_client import LangGraphClient

    created: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path.endswith("/threads"):
            body = json.loads(request.content)
            created.append(body)
            return httpx.Response(200, json={"thread_id": "t-1", "metadata": body["metadata"]})
        return httpx.Response(503, json={"detail": "stop here"})

    real_client = httpx.AsyncClient

    def fake_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        return real_client(*args, **{**kwargs, "transport": httpx.MockTransport(handler)})

    app.state.langgraph = LangGraphClient(get_settings())
    app.state._restore_httpx = (httpx, real_client)
    httpx.AsyncClient = fake_client  # type: ignore[misc]
    return created


@pytest.mark.parametrize(
    ("path", "body", "headers", "expected"),
    [
        (
            "/api/v1/langgraph/threads",
            {},
            {"X-Okta-One-Client": "studio-web", "X-Okta-One-Traffic": "organic_testers"},
            ("studio-web", "organic_testers"),
        ),
        (
            "/api/v1/langgraph/threads/runs/chat",
            {"message": "hello"},
            {"X-Okta-One-Client": "okta-one-web"},
            ("okta-one-web", "organic"),
        ),
        (
            "/api/v1/langgraph/threads/runs/eval",
            {"message": "hello"},
            {"X-Okta-One-Client": "studio-api", "X-Okta-One-Traffic": "organic"},
            ("studio-api", "eval_runs"),
        ),
        # No headers at all, and an unregistered value: both collapse to defaults.
        ("/api/v1/langgraph/threads", {}, {}, ("unknown", "organic")),
        (
            "/api/v1/langgraph/threads/runs/chat",
            {"message": "hello"},
            {"X-Okta-One-Client": "attacker", "X-Okta-One-Traffic": "nope"},
            ("unknown", "organic"),
        ),
    ],
)
async def test_every_bff_thread_create_route_stores_the_tags(
    authed_client: tuple[AsyncClient, str],
    path: str,
    body: dict[str, Any],
    headers: dict[str, str],
    expected: tuple[str, str],
) -> None:
    """The metadata POSTed to LangGraph carries both tags on all three create routes."""
    ac, _ref_id = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    created = _use_real_langgraph_client(app)
    try:
        await ac.post(path, json=body, headers=headers)
    finally:
        httpx_module, real_client = app.state._restore_httpx
        httpx_module.AsyncClient = real_client

    assert len(created) == 1
    metadata = created[0]["metadata"]
    assert (metadata["client"], metadata["traffic_type"]) == expected


def _use_real_client_with_thread(app: Any, thread_metadata: dict[str, Any]) -> list[dict[str, Any]]:
    """Real LangGraphClient over a mock transport serving one existing thread.

    Returns the JSON bodies of every ``/runs/*`` POST. The thread GET returns
    ``thread_metadata``; the thread state has no pending interrupt.
    """
    import json

    import httpx

    from app.core.config import get_settings
    from app.services.langgraph_client import LangGraphClient

    run_bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and "/runs/" in path:
            run_bodies.append(json.loads(request.content))
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                stream=httpx.ByteStream(b"event: end\ndata: {}\n\n"),
            )
        if path.endswith("/state"):
            return httpx.Response(200, json={"values": {}, "tasks": []})
        return httpx.Response(200, json={"thread_id": "t-1", "metadata": thread_metadata})

    real_client = httpx.AsyncClient

    def fake_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        return real_client(*args, **{**kwargs, "transport": httpx.MockTransport(handler)})

    app.state.langgraph = LangGraphClient(get_settings())
    app.state._restore_httpx = (httpx, real_client)
    httpx.AsyncClient = fake_client  # type: ignore[misc]
    return run_bodies


async def test_eval_on_existing_organic_thread_sends_eval_runs_with_the_run(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Regression: the thread was created organic, but /eval forces eval_runs.

    The run request must carry eval_runs so the agent routes the trace by the
    current request, not by the thread's creation-time tag.
    """
    ac, _ref_id = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    run_bodies = _use_real_client_with_thread(
        app, {"user_sub": "00u1testuser", "client": "okta-one-web", "traffic_type": "organic"}
    )
    try:
        await ac.post(
            "/api/v1/langgraph/threads/runs/eval",
            json={"message": "hello", "thread_id": "t-1"},
            headers={"X-Okta-One-Client": "studio-api"},
        )
    finally:
        httpx_module, real_client = app.state._restore_httpx
        httpx_module.AsyncClient = real_client

    assert len(run_bodies) == 1
    assert run_bodies[0]["metadata"] == {"client": "studio-api", "traffic_type": "eval_runs"}


async def test_chat_on_existing_thread_sends_organic_with_the_run(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ref_id = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    run_bodies = _use_real_client_with_thread(
        app, {"user_sub": "00u1testuser", "traffic_type": "organic"}
    )
    try:
        await ac.post(
            "/api/v1/langgraph/threads/t-1/runs/stream",
            json={"message": "hello"},
            headers={"X-Okta-One-Client": "okta-one-web"},
        )
    finally:
        httpx_module, real_client = app.state._restore_httpx
        httpx_module.AsyncClient = real_client

    assert len(run_bodies) == 1
    assert run_bodies[0]["metadata"] == {"client": "okta-one-web", "traffic_type": "organic"}


async def test_web_follow_up_on_slack_thread_sends_web_client_with_the_run(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A thread started in Slack keeps client=slack, but a web follow-up's run
    is tagged with the client that sent it."""
    ac, _ref_id = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    run_bodies = _use_real_client_with_thread(
        app,
        {"user_sub": "00u1testuser", "channel": "slack", "client": "slack", "traffic_type": "organic"},
    )
    try:
        await ac.post(
            "/api/v1/langgraph/threads/t-1/runs/stream",
            json={"message": "hello"},
            headers={"X-Okta-One-Client": "okta-one-web"},
        )
    finally:
        httpx_module, real_client = app.state._restore_httpx
        httpx_module.AsyncClient = real_client

    assert len(run_bodies) == 1
    assert run_bodies[0]["metadata"] == {"client": "okta-one-web", "traffic_type": "organic"}
