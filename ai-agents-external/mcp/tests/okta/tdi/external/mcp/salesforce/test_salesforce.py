"""
Unit tests for Salesforce MCP server module.

Tests cover:
  - Configuration loading and validation
  - Case management operations (get, query)
  - Contact retrieval
  - Case schema/metadata
  - Input validation
  - System health response structure
  - Structured error responses
"""

import os
import pytest
from unittest.mock import patch

# Set mock mode before importing server
os.environ.setdefault("MOCK_MODE", "true")
os.environ.setdefault("SF_INSTANCE_URL", "https://mock.salesforce.com")
os.environ.setdefault("SF_ACCESS_TOKEN", "MOCK_TOKEN")

from okta.tdi.external.mcp.salesforce.config import SalesforceConfig
from okta.tdi.external.mcp.salesforce.tools import (
    sf_describe_case_impl,
    sf_get_case_impl,
    sf_get_contact_impl,
    sf_query_cases_impl,
    sf_system_health_impl,
)
from okta.tdi.external.mcp.salesforce.mock_data import MOCK_RECORDS

MOCK_CASES = MOCK_RECORDS.get("Case", [])


# ---------------------------------------------------------------------------
# SalesforceConfig
# ---------------------------------------------------------------------------

class TestSalesforceConfig:
    def test_load_requires_instance_url_without_mock(self):
        with patch.dict(os.environ, {"MOCK_MODE": "false", "SF_INSTANCE_URL": "", "SF_ACCESS_TOKEN": "tok", "AWS_REGION": "us-west-2"}, clear=False):
            with pytest.raises(ValueError, match="SF_INSTANCE_URL"):
                SalesforceConfig().load()

    def test_load_requires_idgw_server_url_without_mock(self):
        with patch.dict(os.environ, {"MOCK_MODE": "false", "SF_INSTANCE_URL": "https://test.sf.com", "IDGW_SERVER_URL": "", "AWS_REGION": "us-west-2"}, clear=False):
            with pytest.raises(ValueError, match="IDGW_SERVER_URL"):
                SalesforceConfig().load()

    def test_auto_mock_when_aws_region_local(self):
        with patch.dict(os.environ, {"MOCK_MODE": "false", "AWS_REGION": "local"}):
            cfg = SalesforceConfig().load()
        assert cfg.mock_mode is True


# ---------------------------------------------------------------------------
# MCP Tool: sf_get_case
# ---------------------------------------------------------------------------

class TestSfGetCase:
    def _mock_cfg(self):
        cfg = SalesforceConfig()
        with patch.dict(os.environ, {"MOCK_MODE": "true"}):
            cfg.load()
        return cfg

    @pytest.mark.asyncio
    async def test_get_existing_case(self):
        cfg = self._mock_cfg()
        result = await sf_get_case_impl("500MOCK000001", cfg)
        assert result["status"] == "success"
        assert result["mock"] is True
        assert result["case"]["Subject"] == "SSO Login Failure — SAML Assertion Mismatch"
        assert result["case"]["Status"] == "Open"

    @pytest.mark.asyncio
    async def test_get_nonexistent_case(self):
        cfg = self._mock_cfg()
        result = await sf_get_case_impl("DOESNOTEXIST", cfg)
        assert result["status"] == "error"
        assert result["error_code"] == "NOT_FOUND"

    @pytest.mark.asyncio
    async def test_get_empty_case_id(self):
        cfg = self._mock_cfg()
        result = await sf_get_case_impl("", cfg)
        assert result["status"] == "error"
        assert result["error_code"] == "INVALID_INPUT"


# ---------------------------------------------------------------------------
# MCP Tool: sf_query_cases
# ---------------------------------------------------------------------------

class TestSfQueryCases:
    def _mock_cfg(self):
        cfg = SalesforceConfig()
        with patch.dict(os.environ, {"MOCK_MODE": "true"}):
            cfg.load()
        return cfg

    @pytest.mark.asyncio
    async def test_query_all_cases(self):
        cfg = self._mock_cfg()
        result = await sf_query_cases_impl(None, None, None, None, 50, cfg)
        assert result["status"] == "success"
        assert result["mock"] is True
        assert result["total_size"] > 0
        assert len(result["cases"]) == len(MOCK_CASES)

    @pytest.mark.asyncio
    async def test_query_by_account(self):
        cfg = self._mock_cfg()
        result = await sf_query_cases_impl("001MOCK000001", None, None, None, 50, cfg)
        assert result["status"] == "success"
        assert all(case["AccountId"] == "001MOCK000001" for case in result["cases"])
        assert len(result["cases"]) > 0

    @pytest.mark.asyncio
    async def test_query_with_limit(self):
        cfg = self._mock_cfg()
        result = await sf_query_cases_impl(None, None, None, None, 2, cfg)
        assert result["status"] == "success"
        assert len(result["cases"]) <= 2

    @pytest.mark.asyncio
    async def test_query_respects_max_limit(self):
        cfg = self._mock_cfg()
        result = await sf_query_cases_impl(None, None, None, None, 500, cfg)
        # Should cap at 200
        assert len(result["cases"]) <= 200


# ---------------------------------------------------------------------------
# MCP Tool: sf_describe_case
# ---------------------------------------------------------------------------

class TestSfDescribeCase:
    def _mock_cfg(self):
        cfg = SalesforceConfig()
        with patch.dict(os.environ, {"MOCK_MODE": "true"}):
            cfg.load()
        return cfg

    @pytest.mark.asyncio
    async def test_describe_case(self):
        cfg = self._mock_cfg()
        result = await sf_describe_case_impl(cfg)
        assert result["status"] == "success"
        assert result["sobject_name"] == "Case"
        assert result["field_count"] > 0
        assert any(f["name"] == "Subject" for f in result["fields"])
        assert any(f["name"] == "Status" for f in result["fields"])
        assert any(f["name"] == "Priority" for f in result["fields"])


# ---------------------------------------------------------------------------
# MCP Tool: sf_get_contact
# ---------------------------------------------------------------------------

class TestSfGetContact:
    def _mock_cfg(self):
        cfg = SalesforceConfig()
        with patch.dict(os.environ, {"MOCK_MODE": "true"}):
            cfg.load()
        return cfg

    @pytest.mark.asyncio
    async def test_get_contact_returns_first_mock(self):
        cfg = self._mock_cfg()
        result = await sf_get_contact_impl(cfg, ref_id=None)
        assert result["status"] == "success"
        assert result["mock"] is True
        assert result["contact"]["FirstName"] == "Jane"
        assert result["contact"]["LastName"] == "Doe"
        assert result["contact"]["Email"] == "jane.doe@acme.example.com"


# ---------------------------------------------------------------------------
# MCP Tool: sf_system_health
# ---------------------------------------------------------------------------

class TestSfSystemHealth:
    @pytest.mark.asyncio
    async def test_mock_health(self):
        cfg = SalesforceConfig()
        with patch.dict(os.environ, {"MOCK_MODE": "true"}):
            cfg.load()
        result = await sf_system_health_impl(cfg)
        assert result["healthy"] is True
        assert result["mock"] is True
        assert "limits" in result
        assert "connectivity" in result



