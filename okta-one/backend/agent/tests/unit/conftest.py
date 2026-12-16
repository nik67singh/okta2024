"""Shared test fixtures for backend/agent/tests/unit.

Autouse fixture: default socket.getaddrinfo to resolve any hostname to a
public IP. Without this, every pre-existing test that passes a placeholder
MCP hostname (e.g. "http://mcp-server:5000/mcp", "http://rag/mcp") would
fail real DNS resolution once assert_safe_url (backend/agent/agent_core/
utils/ssrf_guard.py) is called unconditionally in get_tools()/_call_kendra_mcp/
_call_udp_rag_mcp/MCPSessionPool.get_tools — those tests aren't testing SSRF
behavior and shouldn't need to know about it.

Tests that ARE about SSRF behavior (test_ssrf_guard.py, TestGetToolsSsrf
Validation classes, etc.) patch socket.getaddrinfo or assert_safe_url
themselves inside their own `with patch(...)` blocks, which nest on top of
this fixture and take precedence for their duration — no conflict. IP
literals (e.g. 127.0.0.1, 169.254.169.254) never call getaddrinfo at all
(short-circuited by ipaddress.ip_address()), so this fixture has no effect
on tests asserting rejection of private/loopback/metadata IP literals.
"""
import socket

import pytest


@pytest.fixture(autouse=True)
def _default_safe_dns_resolution(monkeypatch):
    def _fake_getaddrinfo(hostname, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)


# Settings the app gets from its deployment env / graph.py startup. Unit tests
# never run graph.py, so provide them here (setdefault keeps a real .env value).
import os  # noqa: E402

os.environ.setdefault("IDGW_BASE_URL", "http://idgw.test")

from observability.metrics import _set_namespace  # noqa: E402

_set_namespace("OktaOne/Agent/Test")
