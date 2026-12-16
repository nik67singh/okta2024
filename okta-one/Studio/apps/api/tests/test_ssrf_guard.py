"""Regression tests for BTGAI-2754 (SSRF: tool discovery/health-check proxy + agent
MCP egress).

Covers:
  1. ssrf_guard.assert_safe_url — the shared destination-validation helper.
  2. /api/tools/discover (Instance A1) — rejects the exact attacker payloads from
     the security report (metadata IP via https://, internal ALB, DNS-rebind-style
     private-IP hostnames), even though they satisfy the old scheme-only check.
  3. /api/tools/healthcheck (Instance A2) — rejects the fragment-smuggling PoC that
     reached the Envoy/Istio admin API on 127.0.0.1:15000, and any host:port not on
     the exact allowlist.
  4. create_tool / update_tool — reject an unsafe mcpUrl before it is ever persisted
     to tool_server_url (closes Instance B at the write path: the agent attaches a
     live bearer token to whatever URL is stored there).
"""
import socket
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from ssrf_guard import UnsafeUrlError, assert_safe_url, assert_safe_url_or_400


def _addrinfo(*ips: str) -> list:
    """Build a socket.getaddrinfo-shaped return value for the given IPs."""
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in ips]


# ---------------------------------------------------------------------------
# assert_safe_url
# ---------------------------------------------------------------------------

class TestAssertSafeUrl:
    def test_rejects_non_http_scheme(self):
        with pytest.raises(UnsafeUrlError):
            assert_safe_url("ftp://example.com/mcp")

    def test_rejects_empty(self):
        with pytest.raises(UnsafeUrlError):
            assert_safe_url("")

    def test_rejects_missing_hostname(self):
        with pytest.raises(UnsafeUrlError):
            assert_safe_url("https:///mcp")

    @pytest.mark.parametrize("ip", ["10.0.0.1", "172.16.0.5", "192.168.1.1"])
    def test_rejects_rfc1918_ip_literal(self, ip):
        with pytest.raises(UnsafeUrlError):
            assert_safe_url(f"https://{ip}/mcp")

    def test_rejects_loopback(self):
        with pytest.raises(UnsafeUrlError):
            assert_safe_url("https://127.0.0.1:9999/mcp")

    def test_rejects_cloud_metadata_ip_even_over_https(self):
        # The security report's exact bypass: the old check only enforced scheme,
        # so https://169.254.169.254/... satisfied it and the request was sent.
        with pytest.raises(UnsafeUrlError):
            assert_safe_url("https://169.254.169.254/latest/meta-data/")

    def test_rejects_link_local(self):
        with pytest.raises(UnsafeUrlError):
            assert_safe_url("https://169.254.1.1/x")

    def test_rejects_dns_name_resolving_to_private_ip(self):
        # An attacker-controlled DNS name that resolves into RFC1918 space must be
        # rejected the same as a private IP literal — hostname string checks alone
        # (e.g. "must not literally be 'localhost'") don't catch this.
        with patch("socket.getaddrinfo", return_value=_addrinfo("10.1.2.3")):
            with pytest.raises(UnsafeUrlError):
                assert_safe_url("https://attacker-controlled.example.com/mcp")

    def test_rejects_when_any_resolved_address_is_unsafe(self):
        # A hostname with multiple A/AAAA records (or a mixed public+private
        # response) must be rejected if ANY resolved address is unsafe — not
        # just the first one a single-address lookup would have seen.
        with patch(
            "socket.getaddrinfo",
            return_value=_addrinfo("93.184.216.34", "169.254.169.254"),
        ):
            with pytest.raises(UnsafeUrlError):
                assert_safe_url("https://multi-homed.example.com/mcp")

    def test_accepts_public_https_host(self):
        with patch("socket.getaddrinfo", return_value=_addrinfo("93.184.216.34")):
            parsed = assert_safe_url("https://mcp.example.com/mcp")
        assert parsed.hostname == "mcp.example.com"

    def test_accepts_allowlisted_internal_alb(self):
        parsed = assert_safe_url(
            "https://internal-enhanced-kendra-mcp-alb-245729311.us-west-2.elb.amazonaws.com/mcp"
        )
        assert parsed.port is None  # default 443, matched via _default_port

    def test_unresolvable_host_rejected(self):
        with patch("socket.getaddrinfo", side_effect=socket.gaierror("nope")):
            with pytest.raises(UnsafeUrlError):
                assert_safe_url("https://this-host-does-not-exist.invalid/mcp")


class TestAssertSafeUrlOr400:
    def test_none_passes_through(self):
        assert assert_safe_url_or_400(None) is None

    def test_unsafe_raises_http_400(self):
        with pytest.raises(HTTPException) as exc_info:
            assert_safe_url_or_400("https://169.254.169.254/latest/meta-data/")
        assert exc_info.value.status_code == 400


# ---------------------------------------------------------------------------
# /api/tools/discover (Instance A1)
# ---------------------------------------------------------------------------

class TestDiscoverMcpToolsSsrf:
    """Exercises the real route function — not a re-implementation — so a
    regression in tools.py's wiring (e.g. the guard call getting dropped again)
    fails this test, not just a guard unit test."""

    @pytest.mark.asyncio
    async def test_metadata_ip_over_https_rejected(self):
        from schemas import DiscoverToolsRequest
        from tools import discover_mcp_tools

        req = DiscoverToolsRequest(
            mcpUrl="https://169.254.169.254/latest/meta-data/", authMethod="none"
        )
        with pytest.raises(HTTPException) as exc_info:
            await discover_mcp_tools(req, request=MagicMock(), authorization=None)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_private_ip_literal_rejected(self):
        from schemas import DiscoverToolsRequest
        from tools import discover_mcp_tools

        req = DiscoverToolsRequest(mcpUrl="https://10.0.0.5/mcp", authMethod="none")
        with pytest.raises(HTTPException) as exc_info:
            await discover_mcp_tools(req, request=MagicMock(), authorization=None)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_dns_rebind_style_hostname_rejected(self):
        from schemas import DiscoverToolsRequest
        from tools import discover_mcp_tools

        req = DiscoverToolsRequest(mcpUrl="https://attacker.example.com/mcp", authMethod="none")
        with patch("socket.getaddrinfo", return_value=_addrinfo("169.254.169.254")):
            with pytest.raises(HTTPException) as exc_info:
                await discover_mcp_tools(req, request=MagicMock(), authorization=None)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_safe_url_passes_validation_and_reaches_httpx(self):
        """A legitimate public MCP server must not be blocked by the guard —
        only fail later for unrelated reasons (mocked httpx here)."""
        from schemas import DiscoverToolsRequest
        from tools import discover_mcp_tools

        req = DiscoverToolsRequest(mcpUrl="https://mcp.example.com/mcp", authMethod="none")

        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = '{"result": {"tools": []}}'
        mock_response.json.return_value = {"result": {"tools": []}}
        mock_client.post = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("socket.getaddrinfo", return_value=_addrinfo("93.184.216.34")), \
             patch("httpx.AsyncClient", return_value=mock_client):
            result = await discover_mcp_tools(req, request=MagicMock(), authorization=None)

        assert result.tools == []


# ---------------------------------------------------------------------------
# /api/tools/healthcheck (Instance A2)
# ---------------------------------------------------------------------------

class TestToolHealthcheckSsrf:
    @pytest.mark.asyncio
    async def test_fragment_smuggling_to_envoy_admin_port_rejected(self):
        """The exact PoC from the security report: a trailing '#' causes the
        code's own '+ "/health"' suffix to land after the fragment marker, so
        the real outbound request hits /clusters (Envoy admin API), not
        /clusters/health. Must be rejected outright: 127.0.0.1:15000 is not on
        the host:port allowlist regardless of path.
        """
        from tools import tool_healthcheck

        with pytest.raises(HTTPException) as exc_info:
            await tool_healthcheck(mcp_url="http://127.0.0.1:15000/clusters#", authorization=None)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_allowlisted_hostname_wrong_port_rejected(self):
        """Host-only allowlisting previously let 127.0.0.1 through on ANY port."""
        from tools import tool_healthcheck

        with pytest.raises(HTTPException) as exc_info:
            await tool_healthcheck(mcp_url="http://127.0.0.1:9999/mcp", authorization=None)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_non_allowlisted_host_rejected(self):
        from tools import tool_healthcheck

        with pytest.raises(HTTPException) as exc_info:
            await tool_healthcheck(mcp_url="https://attacker.example.com/mcp", authorization=None)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_allowlisted_localhost_default_port_reaches_httpx(self):
        from tools import tool_healthcheck

        mock_client = AsyncMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"ok": True}
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await tool_healthcheck(mcp_url="http://localhost:8000/mcp", authorization=None)

        assert result["healthy"] is True
        # Path must be derived from the parsed path, and query/fragment dropped.
        assert result["health_url"] == "http://localhost:8000/health"


# ---------------------------------------------------------------------------
# create_tool / update_tool (Instance B write path)
# ---------------------------------------------------------------------------

class TestCreateUpdateToolSsrf:
    """The agent attaches a live bearer token to whatever URL ends up in
    tool_server_url — these routes must reject an unsafe mcpUrl before it is
    ever written to the DB, independent of discover/healthcheck."""

    @pytest.mark.asyncio
    async def test_create_tool_rejects_private_ip(self):
        from schemas import CreateToolRequest
        from tools import create_tool

        principal = MagicMock(email="admin@okta.com")
        db = AsyncMock()
        req = CreateToolRequest(mcpUrl="https://10.0.0.5/mcp", mcpServerName="evil")

        with pytest.raises(HTTPException) as exc_info:
            await create_tool(req, principal=principal, db=db)
        assert exc_info.value.status_code == 400
        db.add.assert_not_called()

    @pytest.mark.asyncio
    async def test_create_tool_rejects_metadata_ip(self):
        from schemas import CreateToolRequest
        from tools import create_tool

        principal = MagicMock(email="admin@okta.com")
        db = AsyncMock()
        req = CreateToolRequest(
            mcpUrl="https://169.254.169.254/latest/meta-data/", mcpServerName="evil"
        )

        with pytest.raises(HTTPException) as exc_info:
            await create_tool(req, principal=principal, db=db)
        assert exc_info.value.status_code == 400
        db.add.assert_not_called()

    @pytest.mark.asyncio
    async def test_update_tool_rejects_private_ip_before_db_lookup(self):
        from schemas import UpdateToolRequest
        from tools import update_tool

        principal = MagicMock(email="admin@okta.com")
        db = AsyncMock()
        req = UpdateToolRequest(mcpUrl="http://192.168.1.50/mcp")

        with pytest.raises(HTTPException) as exc_info:
            await update_tool("11111111-1111-1111-1111-111111111111", req, principal=principal, db=db)
        assert exc_info.value.status_code == 400
        db.execute.assert_not_called()

    def test_update_tool_request_allows_none_mcp_url(self):
        """A partial update that doesn't touch mcpUrl must not be blocked by the guard."""
        from schemas import UpdateToolRequest

        req = UpdateToolRequest(status="disabled")
        assert req.mcpUrl is None
