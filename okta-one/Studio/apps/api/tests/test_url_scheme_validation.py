"""Unit tests for URL-scheme validation on Studio API input models.

Security fix (BTGAI-2252): stored URL fields (mcpUrl, auth0TokenUrl,
workloadTokenEndpoint) are later rendered as clickable links in
Studio. Persisting a ``javascript:``/``data:`` URL is a stored-XSS vector, so the
input models must reject any non-http(s) scheme at the API layer (→ 422).
"""
import pytest
from pydantic import ValidationError

from schemas import (
    CreateToolRequest,
    UpdateToolRequest,
    DiscoverToolsRequest,
)
from validation import _reject_unsafe_url

UNSAFE = [
    "javascript:alert(1)",
    "JavaScript:alert(1)",  # scheme is case-insensitive
    "data:text/html,<script>alert(1)</script>",
    "vbscript:msgbox(1)",
    "file:///etc/passwd",
]
SAFE = [
    "https://mcp.example.com/mcp",
    "http://internal-alb/mcp",
    "HTTPS://Example.com",  # scheme case-insensitive
]


# ── helper ────────────────────────────────────────────────────────────────────

class TestRejectUnsafeUrl:
    @pytest.mark.parametrize("url", UNSAFE)
    def test_rejects_unsafe(self, url):
        with pytest.raises(ValueError):
            _reject_unsafe_url(url)

    @pytest.mark.parametrize("url", SAFE)
    def test_accepts_safe(self, url):
        assert _reject_unsafe_url(url) == url

    @pytest.mark.parametrize("value", [None, "", "   "])
    def test_passes_through_empty(self, value):
        # None/empty means "not provided" — validators must not reject it.
        assert _reject_unsafe_url(value) == value


# ── models ──────────────────────────────────────────────────────────────────

class TestCreateToolRequest:
    @pytest.mark.parametrize("url", UNSAFE)
    def test_unsafe_mcp_url_rejected(self, url):
        with pytest.raises(ValidationError):
            CreateToolRequest(mcpUrl=url, mcpServerName="srv")

    def test_unsafe_auth0_token_url_rejected(self):
        with pytest.raises(ValidationError):
            CreateToolRequest(
                mcpUrl="https://mcp.example.com/mcp",
                mcpServerName="srv",
                auth0TokenUrl="javascript:alert(1)",
            )

    def test_unsafe_workload_endpoint_rejected(self):
        with pytest.raises(ValidationError):
            CreateToolRequest(
                mcpUrl="https://mcp.example.com/mcp",
                mcpServerName="srv",
                workloadTokenEndpoint="javascript:alert(1)",
            )

    def test_safe_urls_accepted(self):
        req = CreateToolRequest(
            mcpUrl="https://mcp.example.com/mcp",
            mcpServerName="srv",
            auth0TokenUrl="https://issuer.example.com/oauth/token",
        )
        assert req.mcpUrl == "https://mcp.example.com/mcp"


class TestUpdateToolRequest:
    @pytest.mark.parametrize("url", UNSAFE)
    def test_unsafe_mcp_url_rejected(self, url):
        with pytest.raises(ValidationError):
            UpdateToolRequest(mcpUrl=url)

    def test_none_allowed(self):
        # All fields optional — no URL provided must validate.
        assert UpdateToolRequest().mcpUrl is None


class TestDiscoverToolsRequest:
    @pytest.mark.parametrize("url", UNSAFE)
    def test_unsafe_mcp_url_rejected(self, url):
        with pytest.raises(ValidationError):
            DiscoverToolsRequest(mcpUrl=url)

