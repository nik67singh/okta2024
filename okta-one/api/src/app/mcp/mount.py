"""Serve Dex's MCP endpoint from the web api, when ``MCP_ENABLED`` is set.

The MCP routes join the api's own routes, so one service and one image serve
both. The MCP routes keep their own OAuth check: the api's session guard skips
them (``app.middleware.auth.MCP_PATHS``), so a web cookie never authenticates
an MCP call.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from observability import bind_context, get_logger
from starlette.routing import BaseRoute, Match, NoMatchFound

from app.mcp.auth import missing_mcp_auth_settings, trusted_issuers
from app.mcp.server import build_mcp_app, build_mcp_server
from app.mcp.services import McpServices, ServicesHolder

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from fastapi import FastAPI
    from mcp.server.mcpserver import MCPServer
    from starlette.datastructures import URLPath
    from starlette.types import ASGIApp, Receive, Scope, Send

    from app.core.config import Settings

logger = get_logger(__name__)


class _McpClientTag:
    """Tag MCP requests as the MCP client, whatever header the host sends."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            bind_context(client="okta-one-mcp")
        await self.app(scope, receive, send)


class _ExactPathRoute(BaseRoute):
    """Send requests for a fixed set of paths to an ASGI app, path unchanged.

    ``Mount`` would strip the prefix, and the MCP app's own routes need the
    full path to match.
    """

    def __init__(self, paths: frozenset[str], app: ASGIApp) -> None:
        self.paths = paths
        self.app = app

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        if scope["type"] == "http" and scope["path"] in self.paths:
            return Match.FULL, {}
        return Match.NONE, {}

    def url_path_for(self, name: str, /, **path_params: Any) -> URLPath:
        raise NoMatchFound(name, path_params)

    async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.app(scope, receive, send)


class McpMount:
    """The MCP server and its routes, added to the api at build time."""

    def __init__(self, settings: Settings) -> None:
        missing = missing_mcp_auth_settings(settings)
        if missing:
            raise RuntimeError(f"Missing configuration for MCP: {', '.join(missing)}")
        self.settings = settings
        self.holder = ServicesHolder(settings)
        self.server: MCPServer = build_mcp_server(self.holder)
        self._app = build_mcp_app(self.server, settings)

    @property
    def paths(self) -> frozenset[str]:
        return frozenset(
            path for route in self._app.router.routes if (path := getattr(route, "path", ""))
        )

    def add_routes(self, app: FastAPI) -> None:
        app.router.routes.append(_ExactPathRoute(self.paths, _McpClientTag(self._app)))

    @asynccontextmanager
    async def run(self, services: McpServices) -> AsyncIterator[None]:
        """Start the MCP session manager with the api's services."""
        self.holder.set(services)
        async with self.server.session_manager.run():
            logger.info(
                "MCP endpoint enabled",
                public_url=self.settings.mcp_public_base_url,
                issuers=[entry.issuer for entry in trusted_issuers(self.settings)],
                xaa_enabled=self.settings.mcp_xaa_enabled,
            )
            yield
