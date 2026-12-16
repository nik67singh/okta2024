"""
Unit tests for the unified MCP server module.

Tests cover:
  - All KB tools are registered (retrieve, retrieve_multi)
  - All SF tools are registered (user_profile, sf_get_case, etc.)
  - Unified system_health reports both KB and SF status
  - Resources and prompts from SF are present
  - Mock mode works for both domains
  - Graceful degradation when one domain config fails
"""

import asyncio
import os
from unittest import skip

import pytest

# Set mock mode before importing server
os.environ.setdefault("MOCK_MODE", "true")
os.environ.setdefault("KNOWLEDGE_BASE_ID", "test-kb-id")
os.environ.setdefault("AWS_REGION", "local")
os.environ.setdefault("SF_INSTANCE_URL", "https://mock.salesforce.com")
os.environ.setdefault("SF_ACCESS_TOKEN", "MOCK_TOKEN")


from okta.tdi.external.mcp.server import mcp, cfg

# Load config in mock mode for tests
cfg.load()


# ---------------------------------------------------------------------------
# Tool registration
# ---------------------------------------------------------------------------

class TestUnifiedToolRegistration:
    """Verify all expected tools are registered on the unified server."""

    def _tool_names(self):
        """Get list of registered tool names from the FastMCP instance."""
        tools = asyncio.run(mcp.list_tools())
        return {t.name for t in tools}

    def test_kb_retrieve_registered(self):
        assert "retrieve" in self._tool_names()

    def test_kb_retrieve_multi_registered(self):
        assert "retrieve_multi" in self._tool_names()

    def test_sf_user_profile_registered(self):
        assert "user_profile" in self._tool_names()

    def test_sf_get_case_registered(self):
        assert "sf_get_case" in self._tool_names()

    def test_sf_query_cases_registered(self):
        assert "sf_query_cases" in self._tool_names()

    def test_sf_describe_case_registered(self):
        assert "sf_describe_case" in self._tool_names()

    def test_sf_get_contact_registered(self):
        assert "sf_get_contact" in self._tool_names()

    def test_sf_system_health_registered(self):
        assert "sf_system_health" in self._tool_names()

    def test_system_health_registered(self):
        assert "system_health" in self._tool_names()

    def test_total_tool_count(self):
        """Should have exactly 9 tools: 2 KB + 6 SF + 1 unified health."""
        assert len(self._tool_names()) == 9


# ---------------------------------------------------------------------------
# KB tools in mock mode
# ---------------------------------------------------------------------------

class TestUnifiedKbTools:
    @pytest.mark.asyncio
    @skip("MOCK flag is deprecated and tests must focus on non-mocked functionality")
    async def test_retrieve_returns_success_in_mock(self):
        from okta.tdi.external.mcp.knowledge_search.tools import query_support_kb_impl
        result = await query_support_kb_impl("How to configure SSO?", threshold=0, top_k=3, cfg=cfg.kb)
        assert result["status"] == "success"
        assert result.get("mock") is True

    @pytest.mark.asyncio
    async def test_retrieve_empty_query_error(self):
        from okta.tdi.external.mcp.knowledge_search.tools import query_support_kb_impl
        result = await query_support_kb_impl("  ", threshold=0, top_k=3, cfg=cfg.kb)
        assert result["status"] == "error"
        assert result["error_code"] == "INVALID_INPUT"


# ---------------------------------------------------------------------------
# SF tools in mock mode
# ---------------------------------------------------------------------------

class TestUnifiedSfTools:
    @pytest.mark.asyncio
    async def test_sf_get_case_not_found(self):
        from okta.tdi.external.mcp.salesforce.tools import sf_get_case_impl
        result = await sf_get_case_impl("NONEXISTENT", cfg.sf)
        assert result["status"] == "error"
        assert result["error_code"] == "NOT_FOUND"

    @pytest.mark.asyncio
    async def test_sf_query_cases_returns_results(self):
        from okta.tdi.external.mcp.salesforce.tools import sf_query_cases_impl
        result = await sf_query_cases_impl(None, None, None, None, 10, cfg.sf)
        assert result["status"] == "success"
        assert "cases" in result

    @pytest.mark.asyncio
    async def test_sf_system_health_in_mock(self):
        from okta.tdi.external.mcp.salesforce.tools import sf_system_health_impl
        result = await sf_system_health_impl(cfg.sf)
        assert result.get("healthy") is True


# ---------------------------------------------------------------------------
# Unified system health
# ---------------------------------------------------------------------------

class TestUnifiedSystemHealth:
    @pytest.mark.asyncio
    @skip("MOCK flag is deprecated and tests must focus on non-mocked functionality")
    async def test_system_health_reports_both_domains(self):
        from okta.tdi.external.mcp.knowledge_search.tools import system_health_impl as kb_health
        from okta.tdi.external.mcp.salesforce.tools import sf_system_health_impl as sf_health
        kb_result = await kb_health(cfg.kb)
        sf_result = await sf_health(cfg.sf)
        # Verify both subsystems respond
        assert kb_result is not None
        assert sf_result is not None
        # KB returns status, SF returns healthy
        assert kb_result.get("status") == "success" or kb_result.get("mock") is True
        assert sf_result.get("healthy") is True


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

class TestUnifiedConfig:
    @skip("MOCK flag is deprecated and tests must focus on non-mocked functionality")
    def test_kb_config_loaded(self):
        assert cfg.kb is not None
        assert cfg.kb.mock_mode is True

    def test_sf_config_loaded(self):
        assert cfg.sf is not None
        assert cfg.sf.mock_mode is True
