"""
MCP Session Pool - Reusable persistent MCP sessions to eliminate per-call handshake.

Sessions are keyed by (url, auth-fingerprint).
  - m2m_auth0: token cached ~55 min by Auth0TokenManager → session lives same duration
  - okta_bearer (per-user): NOT suitable for pooling — use MCPClient directly

On session drop the caller calls invalidate(); next get_tools() creates a fresh session.
"""
import asyncio
from observability import get_logger
from contextlib import AsyncExitStack
from langchain_core.tools import BaseTool

from agent_core.utils.ssrf_guard import assert_safe_url

logger = get_logger(__name__)


class MCPSessionPool:
    def __init__(self):
        self._entries: dict[tuple[str, str], "_PoolEntry"] = {}
        self._lock = asyncio.Lock()
        # Per-key locks serialise creation for the same URL without blocking
        # other URLs.  Held only during _PoolEntry.create() (network I/O).
        self._key_locks: dict[tuple[str, str], asyncio.Lock] = {}

    async def get_tools(self, url: str, headers: dict, timeout_s: float = 60.0) -> list[BaseTool]:
        """Return tools bound to a live session, creating one if needed.

        The global lock is held only for dict operations.  Network I/O
        (MCP initialize + tools/list) runs outside the global lock,
        serialised per-key so concurrent callers for the same URL don't
        race to create duplicate sessions.
        """
        key = (url, _auth_fingerprint(headers))

        # Fast path: no I/O, just a dict look-up.
        async with self._lock:
            entry = self._entries.get(key)
            if entry and not entry.is_closed:
                logger.debug("MCPSessionPool: reusing existing session", url=url)
                return entry.tools
            if entry:
                self._entries.pop(key, None)
                asyncio.ensure_future(entry.close_safe())
            if key not in self._key_locks:
                self._key_locks[key] = asyncio.Lock()
            key_lock = self._key_locks[key]

        # Slow path: create outside the global lock, serialised per URL.
        async with key_lock:
            # Double-check: another waiter may have stored the entry already.
            async with self._lock:
                entry = self._entries.get(key)
                if entry and not entry.is_closed:
                    return entry.tools

            logger.info("MCPSessionPool: creating new session", url=url)
            try:
                # Re-validate right before opening the real connection — closes
                # the DNS-rebind/TOCTOU window, and skips the DNS-check cost on
                # the far more frequent pooled-session-reuse fast path above.
                await assert_safe_url(url)
                entry = await _PoolEntry.create(url, headers, timeout_s)
            except Exception:
                # Clean up the per-key lock on failure so it doesn't accumulate.
                async with self._lock:
                    self._key_locks.pop(key, None)
                raise

            async with self._lock:
                self._entries[key] = entry
                self._key_locks.pop(key, None)

        return entry.tools

    def invalidate(self, url: str, headers: dict) -> None:
        """Mark session dead so next get_tools() opens a fresh one."""
        key = (url, _auth_fingerprint(headers))
        entry = self._entries.pop(key, None)
        if entry:
            try:
                asyncio.ensure_future(entry.close_safe())
            except RuntimeError:
                pass
            logger.info("MCPSessionPool: session invalidated", url=url)

    def close(self) -> None:
        """Release all sessions (best-effort, call at shutdown)."""
        entries = list(self._entries.values())
        self._entries.clear()
        for entry in entries:
            try:
                asyncio.ensure_future(entry.close_safe())
            except RuntimeError:
                pass
        logger.info("MCPSessionPool: all sessions closed")


class _PoolEntry:
    def __init__(self, tools: list[BaseTool], stack: AsyncExitStack):
        self.tools = tools
        self._stack = stack
        self.is_closed = False
        self._stack_closed = False  # owned exclusively by close_safe()

    @classmethod
    async def create(cls, url: str, headers: dict, timeout_s: float) -> "_PoolEntry":
        import httpx
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client
        from langchain_mcp_adapters.tools import load_mcp_tools

        stack = AsyncExitStack()
        await stack.__aenter__()
        try:
            _http_client = httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(min(timeout_s, 30.0)))
            stack.push_async_callback(_http_client.aclose)
            read, write, _ = await stack.enter_async_context(
                streamable_http_client(url, http_client=_http_client)
            )
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            tools = await load_mcp_tools(session)
            logger.info("MCPSessionPool: session established", url=url, tool_count=len(tools))
            return cls(tools=tools, stack=stack)
        except Exception:
            logger.debug("MCPSessionPool: handshake failed", url=url)  # ← add
            await stack.aclose()
            raise

    async def close_safe(self) -> None:
        """Idempotently close the stack.

        Uses an internal _stack_closed flag (not is_closed) so callers can
        set is_closed as a hint without suppressing the actual cleanup.
        Safe to call multiple times; the stack is closed exactly once.
        No await between the check and the set, so safe in a single-threaded
        asyncio event loop.
        """
        if self._stack_closed:
            return
        self._stack_closed = True
        self.is_closed = True
        try:
            await self._stack.aclose()
        except Exception:
            pass


def _auth_fingerprint(headers: dict) -> str:
    auth = headers.get("Authorization") or headers.get("authorization") or ""
    return auth[-16:] if len(auth) >= 16 else auth
