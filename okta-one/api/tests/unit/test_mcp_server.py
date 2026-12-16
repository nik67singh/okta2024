"""HTTP-level tests for the MCP service: auth challenge, metadata and tool wiring."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from mcp.server.auth.provider import AccessToken
from mcp.types import CallToolResult, TextContent

from app.mcp.server import build_mcp_app, build_mcp_server
from app.mcp.services import ServicesHolder

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

ISSUER = "https://test.oktapreview.com/oauth2/ausTEST"
XAA_ISSUER = "https://test.okta.com/oauth2/ausXAA"
BASE_URL = "http://localhost:8090"
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
VALID = "valid-token"


def _settings(*, xaa: bool = False) -> MagicMock:
    settings = MagicMock()
    settings.mcp_oauth_issuer = ISSUER
    settings.mcp_oauth_audience = "api://okta-one-mcp"
    settings.mcp_oauth_scope = "dex:ask"
    settings.mcp_oauth_client_ids = ["0oaTEST"]
    settings.mcp_public_base_url = BASE_URL
    settings.mcp_xaa_enabled = xaa
    settings.mcp_xaa_issuer = XAA_ISSUER if xaa else ""
    settings.mcp_xaa_audience = "api://okta-one-mcp-xaa" if xaa else ""
    settings.mcp_xaa_client_ids = ["0oaXAA"] if xaa else []
    settings.mcp_xaa_jwks_uri = ""
    return settings


async def _verify(token: str) -> AccessToken | None:
    if token != VALID:
        return None
    return AccessToken(token=token, client_id="0oaTEST", scopes=["dex:ask"], subject="00uTEST")


@asynccontextmanager
async def _client(*, xaa: bool = False) -> AsyncIterator[httpx.AsyncClient]:
    # Entered inside each test: the SDK task group must open and close in the same task.
    settings = _settings(xaa=xaa)
    holder = ServicesHolder(settings)
    holder.set(MagicMock())
    with patch("app.mcp.server.OktaJwtVerifier") as verifier_cls:
        verifier_cls.return_value.verify_token = AsyncMock(side_effect=_verify)
        server = build_mcp_server(holder)
    app = build_mcp_app(server, settings)
    async with server.session_manager.run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=BASE_URL) as c:
            yield c


def _rpc(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


def _initialize() -> dict[str, Any]:
    return _rpc(
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    )


async def test_request_without_token_gets_resource_metadata_challenge() -> None:
    async with _client() as client:
        resp = await client.post("/mcp", json=_initialize(), headers=HEADERS)

        assert resp.status_code == 401
        challenge = resp.headers["www-authenticate"]
        assert challenge.startswith("Bearer ")
        assert (
            f'resource_metadata="{BASE_URL}/.well-known/oauth-protected-resource/mcp"' in challenge
        )


async def test_invalid_token_is_refused() -> None:
    async with _client() as client:
        resp = await client.post(
            "/mcp", json=_initialize(), headers={**HEADERS, "Authorization": "Bearer wrong"}
        )

        assert resp.status_code == 401


async def test_protected_resource_metadata_points_at_okta() -> None:
    async with _client() as client:
        resp = await client.get("/.well-known/oauth-protected-resource/mcp")

        assert resp.status_code == 200
        body = resp.json()
        assert body["resource"] == f"{BASE_URL}/mcp"
        assert body["authorization_servers"] == [ISSUER]
        assert body["scopes_supported"] == ["dex:ask"]


async def test_metadata_lists_xaa_authorization_server_first() -> None:
    async with _client(xaa=True) as client:
        resp = await client.get("/.well-known/oauth-protected-resource/mcp")

        assert resp.status_code == 200
        body = resp.json()
        assert body["authorization_servers"] == [XAA_ISSUER, ISSUER]
        assert body["resource"] == f"{BASE_URL}/mcp"


async def test_challenge_still_points_at_metadata_with_xaa() -> None:
    async with _client(xaa=True) as client:
        resp = await client.post("/mcp", json=_initialize(), headers=HEADERS)

        assert resp.status_code == 401
        assert "oauth-protected-resource/mcp" in resp.headers["www-authenticate"]


async def test_authorization_server_discovery_paths_are_not_served() -> None:
    # Dex is a resource server only. These must be 404, never a page or JSON.
    async with _client(xaa=True) as client:
        for path in (
            "/.well-known/oauth-authorization-server",
            "/.well-known/openid-configuration",
        ):
            resp = await client.get(path)
            assert resp.status_code == 404, path


async def test_unknown_host_header_is_refused() -> None:
    async with _client() as client:
        resp = await client.post(
            "/mcp",
            json=_initialize(),
            headers={**HEADERS, "Authorization": f"Bearer {VALID}", "Host": "attacker.example"},
        )

        assert resp.status_code in (400, 421)


async def test_browser_origin_on_an_allowed_host_is_accepted() -> None:
    async with _client() as client:
        resp = await client.post(
            "/mcp",
            json=_initialize(),
            headers={**HEADERS, "Authorization": f"Bearer {VALID}", "Origin": BASE_URL},
        )

        assert resp.status_code == 200


async def test_unknown_origin_is_refused() -> None:
    async with _client() as client:
        resp = await client.post(
            "/mcp",
            json=_initialize(),
            headers={**HEADERS, "Authorization": f"Bearer {VALID}", "Origin": "https://attacker.example"},
        )

        assert resp.status_code == 403


async def test_tools_list_exposes_dex_tools_with_annotations() -> None:
    async with _client() as client:
        resp = await client.post(
            "/mcp", json=_rpc("tools/list"), headers={**HEADERS, "Authorization": f"Bearer {VALID}"}
        )

        assert resp.status_code == 200
        tools = {tool["name"]: tool for tool in resp.json()["result"]["tools"]}
        assert set(tools) == {"ask_dex", "ask_dex_status", "dex_respond"}
        assert tools["ask_dex"]["inputSchema"]["required"] == ["question"]
        assert tools["ask_dex"]["annotations"]["readOnlyHint"] is False
        assert tools["ask_dex_status"]["annotations"]["readOnlyHint"] is True


async def test_tool_call_reaches_handler() -> None:
    async with _client() as client:
        result = CallToolResult(content=[TextContent(type="text", text="answer")])
        with patch("app.mcp.tools.ask_dex", AsyncMock(return_value=result)) as handler:
            resp = await client.post(
                "/mcp",
                json=_rpc("tools/call", {"name": "ask_dex", "arguments": {"question": "hi"}}),
                headers={**HEADERS, "Authorization": f"Bearer {VALID}"},
            )

        assert resp.status_code == 200
        assert resp.json()["result"]["content"][0]["text"] == "answer"
        assert handler.call_args.args[1:] == ("hi", "")
