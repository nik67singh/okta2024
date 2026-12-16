"""Integration coverage for GET /api/v1/connectors/servicenow/tickets."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from httpx import ASGITransport, AsyncClient

from app.connectors.base import ConnectorTokenRejectedError, ConnectorUpstreamError
from app.core.config import get_settings
from app.core.crypto import encrypt_token, sign_session_cookie
from app.main import create_app
from app.services.session import COOKIE_NAME
from tests.conftest import _stub_app_state
from tests.integration.api.v1.conftest import _make_app_with_session

_URL = "/api/v1/connectors/servicenow/tickets"
_REEXCHANGE = "app.api.v1.routers.servicenow._reexchange_tokens"

_SAMPLE_ROWS = [
    {
        "number": "INC0010001",
        "short_description": "Laptop won't boot",
        "description": "Full incident detail.",
        "status": "In Progress",
        "created_at": "2026-06-01 10:00:00",
        "url": "https://inst.service-now.com/lighthouse?id=ticket&table=incident&sys_id=abc123",
        "domain": "IT",
    },
]


def _build_app(*, ref_id: str = "", interaction_uris: dict[str, str] | None = None) -> Any:
    """Return a stubbed app with an authenticated session and a mock connector."""
    session_id = str(uuid.uuid4())
    settings = get_settings()
    session_data = {
        "user": {"sub": "00u1testuser", "email": "test@example.com"},
        "id_token": encrypt_token("id-token", settings.token_secret),
        "refresh_token": encrypt_token("refresh-token", settings.token_secret),
        "token_ref_id": ref_id,
        "connector_statuses": {},
        "interaction_uris": interaction_uris or {},
    }
    app = _make_app_with_session(session_data, session_id)
    cookie = sign_session_cookie(session_id, settings.session_secret)
    return app, cookie


def _mock_client(app: Any, cookie: str) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies={COOKIE_NAME: cookie},
    )


async def test_tickets_cheap_path_success() -> None:
    """A live ref_id resolves the token directly and returns tickets."""
    app, cookie = _build_app(ref_id="ref-live")
    connector = MagicMock()
    connector.get_tickets = AsyncMock(return_value=_SAMPLE_ROWS)
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_token.return_value = "snow-token"

    async with _mock_client(app, cookie) as client:
        resp = await client.get(_URL)

    assert resp.status_code == 200
    assert resp.json() == {"tickets": _SAMPLE_ROWS}
    connector.get_tickets.assert_awaited_once_with("snow-token")


async def test_tickets_not_linked_returns_409() -> None:
    """No cached token and STS yields nothing → 409 with the consent URI."""
    app, cookie = _build_app(
        ref_id="",
        interaction_uris={"servicenow": "https://consent.example/servicenow"},
    )
    connector = MagicMock()
    connector.get_tickets = AsyncMock(return_value=_SAMPLE_ROWS)
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_token.return_value = None

    with patch(_REEXCHANGE, new=AsyncMock(return_value=({}, ""))):
        async with _mock_client(app, cookie) as client:
            resp = await client.get(_URL)

    assert resp.status_code == 409
    detail = resp.json()["detail"]
    assert detail["error"] == "connector_not_linked"
    assert detail["interaction_uri"] == "https://consent.example/servicenow"
    connector.get_tickets.assert_not_awaited()


async def test_tickets_reexchange_on_cache_miss() -> None:
    """No cached token, but STS re-exchange yields one → tickets returned."""
    app, cookie = _build_app(ref_id="ref-stale")
    connector = MagicMock()
    connector.get_tickets = AsyncMock(return_value=_SAMPLE_ROWS)
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_token.return_value = None

    reexchange = AsyncMock(return_value=({"servicenow": "fresh-token"}, "ref-new"))
    with patch(_REEXCHANGE, new=reexchange):
        async with _mock_client(app, cookie) as client:
            resp = await client.get(_URL)

    assert resp.status_code == 200
    assert resp.json() == {"tickets": _SAMPLE_ROWS}
    connector.get_tickets.assert_awaited_once_with("fresh-token")


async def test_tickets_auth_error_triggers_refresh_and_retry() -> None:
    """A rejected token forces one re-exchange, then the retry succeeds."""
    app, cookie = _build_app(ref_id="ref-live")
    connector = MagicMock()
    connector.get_tickets = AsyncMock(side_effect=[ConnectorTokenRejectedError("401"), _SAMPLE_ROWS])
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_token.return_value = "stale-token"

    reexchange = AsyncMock(return_value=({"servicenow": "fresh-token"}, "ref-new"))
    with patch(_REEXCHANGE, new=reexchange):
        async with _mock_client(app, cookie) as client:
            resp = await client.get(_URL)

    assert resp.status_code == 200
    assert resp.json() == {"tickets": _SAMPLE_ROWS}
    assert connector.get_tickets.await_count == 2
    # Retry used the freshly-exchanged token.
    assert connector.get_tickets.await_args_list[1].args[0] == "fresh-token"
    reexchange.assert_awaited_once()


async def test_tickets_upstream_error_returns_502() -> None:
    """A non-auth ServiceNow failure surfaces as 502."""
    app, cookie = _build_app(ref_id="ref-live")
    connector = MagicMock()
    connector.get_tickets = AsyncMock(side_effect=ConnectorUpstreamError("ServiceNow API returned 500"))
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_token.return_value = "snow-token"

    async with _mock_client(app, cookie) as client:
        resp = await client.get(_URL)

    assert resp.status_code == 502


async def test_tickets_unknown_connector_returns_404() -> None:
    """If the ServiceNow connector isn't registered, the route 404s."""
    app, cookie = _build_app(ref_id="ref-live")
    app.state.registry.get.return_value = None

    async with _mock_client(app, cookie) as client:
        resp = await client.get(_URL)

    assert resp.status_code == 404


async def test_tickets_requires_auth() -> None:
    """Unauthenticated callers are rejected before any connector work."""
    app = create_app()
    _stub_app_state(app)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get(_URL)

    assert resp.status_code == 401
