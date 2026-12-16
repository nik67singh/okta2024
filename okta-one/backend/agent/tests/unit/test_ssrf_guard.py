"""Regression tests for the agent's SSRF egress guard (Instance B follow-up to
BTGAI-2754). Ported from Studio/apps/api/tests/test_ssrf_guard.py's
TestAssertSafeUrl, adapted to this module's async assert_safe_url.
"""
import os
import socket
from unittest.mock import patch

import pytest

os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")

from agent_core.utils.ssrf_guard import UnsafeUrlError, assert_safe_url


def _addrinfo(*ips: str) -> list:
    """Build a socket.getaddrinfo-shaped return value for the given IPs."""
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in ips]


class TestAssertSafeUrl:
    @pytest.mark.asyncio
    async def test_rejects_non_http_scheme(self):
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url("ftp://example.com/mcp")

    @pytest.mark.asyncio
    async def test_rejects_empty(self):
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url("")

    @pytest.mark.asyncio
    async def test_rejects_missing_hostname(self):
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url("https:///mcp")

    @pytest.mark.asyncio
    @pytest.mark.parametrize("ip", ["10.0.0.1", "172.16.0.5", "192.168.1.1"])
    async def test_rejects_rfc1918_ip_literal(self, ip):
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url(f"https://{ip}/mcp")

    @pytest.mark.asyncio
    async def test_rejects_loopback(self):
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url("https://127.0.0.1:9999/mcp")

    @pytest.mark.asyncio
    async def test_rejects_cloud_metadata_ip_even_over_https(self):
        # The security report's exact bypass: a scheme-only check is satisfied
        # by https://169.254.169.254/... and the request would be sent.
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url("https://169.254.169.254/latest/meta-data/")

    @pytest.mark.asyncio
    async def test_rejects_link_local(self):
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url("https://169.254.1.1/x")

    @pytest.mark.asyncio
    async def test_rejects_ipv6_loopback(self):
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url("https://[::1]/mcp")

    @pytest.mark.asyncio
    async def test_rejects_ipv6_link_local(self):
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url("https://[fe80::1]/mcp")

    @pytest.mark.asyncio
    async def test_rejects_ipv6_metadata_literal(self):
        with pytest.raises(UnsafeUrlError):
            await assert_safe_url("https://[fd00:ec2::254]/latest/meta-data/")

    @pytest.mark.asyncio
    async def test_rejects_dns_name_resolving_to_private_ip(self):
        # An attacker-controlled DNS name that resolves into RFC1918 space must
        # be rejected the same as a private IP literal.
        with patch("socket.getaddrinfo", return_value=_addrinfo("10.1.2.3")):
            with pytest.raises(UnsafeUrlError):
                await assert_safe_url("https://attacker-controlled.example.com/mcp")

    @pytest.mark.asyncio
    async def test_rejects_when_any_resolved_address_is_unsafe(self):
        # A hostname with multiple A/AAAA records, or a mixed public+private
        # response, must be rejected if ANY resolved address is unsafe.
        with patch(
            "socket.getaddrinfo",
            return_value=_addrinfo("93.184.216.34", "169.254.169.254"),
        ):
            with pytest.raises(UnsafeUrlError):
                await assert_safe_url("https://multi-homed.example.com/mcp")

    @pytest.mark.asyncio
    async def test_accepts_public_https_host(self):
        with patch("socket.getaddrinfo", return_value=_addrinfo("93.184.216.34")):
            parsed = await assert_safe_url("https://mcp.example.com/mcp")
        assert parsed.hostname == "mcp.example.com"

    @pytest.mark.asyncio
    async def test_accepts_allowlisted_internal_host(self, monkeypatch):
        # Unlike Studio (which bakes in a default ALB allowlist), the agent's
        # default allowlist is empty — opt-in per environment via
        # SSRF_ALLOWLISTED_HOST_PORTS. Confirm the bypass works and that it
        # short-circuits before any DNS resolution happens.
        from agent_core.utils import ssrf_guard

        monkeypatch.setattr(
            ssrf_guard, "ALLOWLISTED_HOST_PORTS", {("example-internal.test", 443)}
        )
        with patch("socket.getaddrinfo", side_effect=AssertionError("should not resolve")):
            parsed = await assert_safe_url("https://example-internal.test/mcp")
        assert parsed.port is None  # default 443, matched via _default_port

    @pytest.mark.asyncio
    async def test_allowlist_bypass_disabled_still_enforces_ip_validation(self, monkeypatch):
        from agent_core.utils import ssrf_guard

        monkeypatch.setattr(
            ssrf_guard, "ALLOWLISTED_HOST_PORTS", {("example-internal.test", 443)}
        )
        with patch("socket.getaddrinfo", return_value=_addrinfo("10.0.0.5")):
            with pytest.raises(UnsafeUrlError):
                await assert_safe_url(
                    "https://example-internal.test/mcp", allow_allowlisted_internal=False
                )

    @pytest.mark.asyncio
    async def test_unresolvable_host_rejected(self):
        with patch("socket.getaddrinfo", side_effect=socket.gaierror("nope")):
            with pytest.raises(UnsafeUrlError):
                await assert_safe_url("https://this-host-does-not-exist.invalid/mcp")


class TestHostPort:
    def test_default_port_used_when_url_has_none(self):
        from urllib.parse import urlparse

        from agent_core.utils.ssrf_guard import host_port

        assert host_port(urlparse("https://example.com/mcp")) == ("example.com", 443)
        assert host_port(urlparse("http://example.com/mcp")) == ("example.com", 80)
        assert host_port(urlparse("https://example.com:8443/mcp")) == ("example.com", 8443)
