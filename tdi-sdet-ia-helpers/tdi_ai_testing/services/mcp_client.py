"""Generic MCP tool-call test client — no product-specific wrappers here.

Not re-exported from ``tdi_ai_testing.services.__init__`` on purpose, so that
merely importing the ``services`` package never forces the ``mcp`` extra to
be installed. Import this module directly when MCP is actually needed:

    from tdi_ai_testing.services.mcp_client import McpTestClient

Connection-level failures (bad URL, network down, handshake failure) are left
to propagate from the ``mcp``/``anyio``/``httpx`` stack unwrapped — there is
no value in re-wrapping them. Tool-level failure is reported via
``CallToolResult.isError``, which ``assertions.py`` checks directly.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Optional

from tdi_ai_testing.services.target import ServiceTarget


@asynccontextmanager
async def _connect(target: ServiceTarget):
    """Open the transport + session as nested ``async with`` blocks in one
    coroutine/task.

    This must stay a single generator with genuinely nested ``async with``
    statements — NOT an ``AsyncExitStack`` built up across separate
    ``__aenter__``/``__aexit__`` calls. anyio's cancel scopes (used inside
    ``streamable_http_client``) are tied to the task that entered them; when
    ``AsyncExitStack.aclose()`` unwinds them from ``__aexit__``, it can run in
    a different task context than ``__aenter__`` ran in, which anyio detects
    and raises as ``RuntimeError: Attempted to exit cancel scope in a
    different task than it was entered in``. That RuntimeError then masks
    whatever the real failure was (e.g. ``httpx.ConnectError`` for an
    unreachable target) — the caller's ``except Exception`` never sees the
    real cause, and in the reproduction that motivated this fix, the failure
    didn't reach the caller's except block at all (an uncaught
    ``CancelledError`` propagated out of ``asyncio.run()`` instead). Keeping
    everything nested in one generator, entered and exited by the same task
    (the caller's ``async with McpTestClient(...)``), avoids the cross-task
    unwind entirely.
    """
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    async with httpx.AsyncClient(
        headers=target.headers,
        timeout=target.timeout_s,
        verify=target.verify_tls,
    ) as http_client:
        async with streamable_http_client(target.mcp_url, http_client=http_client) as (
            read_stream,
            write_stream,
            _get_session_id,
        ):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session


class McpTestClient:
    """Async context manager wrapping the ``mcp`` SDK's streamable-HTTP transport.

    Usage
    -----
        async with McpTestClient(target) as client:
            tools = await client.list_tools()
            result = await client.call_tool("some_tool", {"arg": "value"})
    """

    def __init__(self, target: ServiceTarget):
        if not target.mcp_url:
            raise ValueError(f"Service target '{target.name}' has no mcp_url configured.")
        self.target = target
        self._ctx = None
        self._session = None

    async def __aenter__(self) -> "McpTestClient":
        self._ctx = _connect(self.target)
        self._session = await self._ctx.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._ctx is not None:
            await self._ctx.__aexit__(exc_type, exc_val, exc_tb)
        self._ctx = None
        self._session = None

    async def call_tool(self, name: str, arguments: Optional[dict[str, Any]] = None):
        """Call an MCP tool, returning the SDK's ``CallToolResult``."""
        return await self._session.call_tool(name, arguments)

    async def list_tools(self):
        """List available MCP tools, returning the SDK's ``ListToolsResult``."""
        return await self._session.list_tools()

    @staticmethod
    def structured_payload(call_tool_result) -> Optional[dict[str, Any]]:
        """Return ``CallToolResult.structuredContent`` — the JSON payload FastMCP
        tools return when they return a plain dict.

        Note for server authors this client talks to: FastMCP only populates
        this field when the tool's return annotation is a parameterized
        ``dict[str, Any]`` (or a ``BaseModel``/``TypedDict``) — a bare ``dict``
        annotation produces unstructured content only, and this will return
        ``None`` even though the tool "returned a dict" at the Python level.
        """
        return call_tool_result.structuredContent
