"""The web api serves Dex's MCP endpoint when MCP_ENABLED is set."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.services.session import COOKIE_NAME
from tests.conftest import _stub_app_state

if TYPE_CHECKING:
    from collections.abc import Iterator

    from fastapi import FastAPI

ISSUER = "https://test.oktapreview.com/oauth2/ausTEST"
BASE_URL = "http://localhost:8000"
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
INITIALIZE: dict[str, Any] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}

MCP_SETTINGS = {
    "mcp_enabled": True,
    "mcp_public_base_url": BASE_URL,
    "mcp_oauth_issuer": ISSUER,
    "mcp_oauth_audience": "api://okta-one-mcp",
    "mcp_oauth_scope": "dex:ask",
    "mcp_oauth_client_ids": ["0oaTEST"],
    "mcp_xaa_enabled": False,
}


@pytest.fixture()
def mcp_settings() -> Iterator[None]:
    from app.core.config import settings

    with patch.multiple(settings, **MCP_SETTINGS):
        yield


def _app() -> FastAPI:
    app = create_app()
    _stub_app_state(app)
    return app


@pytest.mark.usefixtures("mcp_settings")
async def test_mcp_request_without_token_gets_oauth_challenge() -> None:
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url=BASE_URL) as client:
        resp = await client.post("/mcp", json=INITIALIZE, headers=HEADERS)

    assert resp.status_code == 401
    assert (
        f'resource_metadata="{BASE_URL}/.well-known/oauth-protected-resource/mcp"'
        in resp.headers["www-authenticate"]
    )


@pytest.mark.usefixtures("mcp_settings")
async def test_web_session_cookie_does_not_authenticate_mcp() -> None:
    app = _app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
        resp = await client.post(
            "/mcp",
            json=INITIALIZE,
            headers={**HEADERS, "Cookie": f"{COOKIE_NAME}=any-session-id"},
        )

    # The MCP OAuth check refuses it; the api's session guard never runs.
    assert resp.status_code == 401
    assert "resource_metadata" in resp.headers["www-authenticate"]
    app.state.async_redis.get.assert_not_called()


@pytest.mark.usefixtures("mcp_settings")
async def test_protected_resource_metadata_is_served() -> None:
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url=BASE_URL) as client:
        resp = await client.get("/.well-known/oauth-protected-resource/mcp")

    assert resp.status_code == 200
    body = resp.json()
    assert body["resource"] == f"{BASE_URL}/mcp"
    assert body["authorization_servers"] == [ISSUER]


@pytest.mark.usefixtures("mcp_settings")
async def test_api_routes_still_need_a_session_with_mcp_enabled() -> None:
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url=BASE_URL) as client:
        resp = await client.get("/api/v1/langgraph/threads")

    assert resp.status_code == 401
    assert resp.json()["error"] == "not_authenticated"


async def test_mcp_routes_absent_when_disabled() -> None:
    from app.core.config import settings

    with patch.object(settings, "mcp_enabled", False):
        app = _app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
        resp = await client.post("/mcp", json=INITIALIZE, headers=HEADERS)

    # Not an MCP response: the api's session guard answers, with no OAuth challenge.
    assert "www-authenticate" not in resp.headers
    assert resp.status_code in (401, 404)


async def test_half_configured_mcp_turns_mcp_off_and_the_api_still_starts() -> None:
    from app.core.config import settings

    with patch.multiple(settings, **{**MCP_SETTINGS, "mcp_oauth_client_ids": []}):
        app = _app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url=BASE_URL) as client:
        mcp = await client.post("/mcp", json=INITIALIZE, headers=HEADERS)
        health = await client.get("/api/v1/health")

    assert getattr(app.state, "mcp_mount", None) is None
    assert "www-authenticate" not in mcp.headers
    assert health.status_code == 200
