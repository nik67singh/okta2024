"""Unit tests for MCPSessionPool's SSRF validation checkpoint.

No dedicated test file existed for mcp_session_pool.py before this — these
tests cover only the SSRF-rejection behavior added for the Instance B
follow-up to BTGAI-2754 (retrieval_executor.py's parallel exposure to
client.py's MCPClient).
"""
import os
from unittest.mock import AsyncMock, patch

import pytest

os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")


class TestGetToolsSsrfValidation:
    @pytest.mark.asyncio
    async def test_get_tools_rejects_unsafe_url_before_pool_entry_create(self):
        from agent_core.services.mcp_session_pool import MCPSessionPool
        from agent_core.utils.ssrf_guard import UnsafeUrlError

        pool = MCPSessionPool()

        with patch(
            "agent_core.services.mcp_session_pool.assert_safe_url",
            side_effect=UnsafeUrlError("rejected"),
        ), patch(
            "agent_core.services.mcp_session_pool._PoolEntry.create"
        ) as mock_create:
            with pytest.raises(UnsafeUrlError):
                await pool.get_tools("http://169.254.169.254/mcp", {"Authorization": "Bearer x"})

        mock_create.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_tools_safe_url_reaches_pool_entry_create(self):
        from agent_core.services.mcp_session_pool import MCPSessionPool, _PoolEntry

        pool = MCPSessionPool()
        fake_entry = _PoolEntry(tools=["tool-a"], stack=AsyncMock())
        fake_entry.is_closed = False

        with patch(
            "agent_core.services.mcp_session_pool.assert_safe_url", new=AsyncMock(return_value=None)
        ) as mock_assert, patch(
            "agent_core.services.mcp_session_pool._PoolEntry.create",
            AsyncMock(return_value=fake_entry),
        ) as mock_create:
            tools = await pool.get_tools("https://mcp.example.com/mcp", {"Authorization": "Bearer x"})

        mock_assert.assert_awaited_once()
        mock_create.assert_called_once()
        assert tools == ["tool-a"]

    @pytest.mark.asyncio
    async def test_cached_session_hit_does_not_revalidate(self):
        """Pooled-session reuse (the hot path) must not pay a DNS-check cost
        on every call — the guard is placed only in the slow path."""
        from agent_core.services.mcp_session_pool import MCPSessionPool, _PoolEntry

        pool = MCPSessionPool()
        fake_entry = _PoolEntry(tools=["tool-a"], stack=AsyncMock())
        fake_entry.is_closed = False

        with patch(
            "agent_core.services.mcp_session_pool.assert_safe_url", new=AsyncMock(return_value=None)
        ) as mock_assert, patch(
            "agent_core.services.mcp_session_pool._PoolEntry.create",
            AsyncMock(return_value=fake_entry),
        ):
            headers = {"Authorization": "Bearer x"}
            await pool.get_tools("https://mcp.example.com/mcp", headers)
            mock_assert.reset_mock()
            await pool.get_tools("https://mcp.example.com/mcp", headers)

        mock_assert.assert_not_awaited()
