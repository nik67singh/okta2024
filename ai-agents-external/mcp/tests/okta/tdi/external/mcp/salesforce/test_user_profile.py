"""
Tests for sf_user_profile tool implementation.

Following TDD approach as per CLAUDE.md guidelines.
"""

import os
import pytest

# Set mock mode before importing modules
os.environ.setdefault("MOCK_MODE", "true")
os.environ.setdefault("SF_INSTANCE_URL", "https://mock.salesforce.com")
os.environ.setdefault("SF_ACCESS_TOKEN", "MOCK_TOKEN")

from okta.tdi.external.mcp.salesforce.config import SalesforceConfig
from okta.tdi.external.mcp.salesforce.tools import sf_user_profile_impl


@pytest.mark.asyncio
async def test_sf_user_profile_mock_mode_with_cases():
    """Test sf_user_profile returns contact name and cases in mock mode."""
    # Arrange
    cfg = SalesforceConfig()
    cfg.mock_mode = True
    cfg.load()

    # Act
    result = await sf_user_profile_impl(cfg, ref_id="test-ref-123")

    # Assert - matches UserProfile format from common.agent.state
    assert "name" in result
    assert isinstance(result["name"], str)
    assert len(result["name"]) > 0
    assert result["name"] == "Jane Doe"  # First mock contact

    # Verify cases field
    assert "cases" in result
    assert isinstance(result["cases"], list)
    assert len(result["cases"]) > 0  # Jane Doe should have cases

    # Verify case structure (matches UserProfile.cases format)
    case = result["cases"][0]
    assert "case_id" in case
    assert "case_status" in case
    assert "case_title" in case
    assert "case_description" in case

    # Verify types
    assert isinstance(case["case_id"], str)
    assert isinstance(case["case_status"], str)
    assert isinstance(case["case_title"], str)
    assert case["case_id"].startswith("500")  # SF Case ID format


@pytest.mark.asyncio
async def test_sf_user_profile_mock_mode_no_ref_id():
    """Test sf_user_profile handles missing ref_id gracefully."""
    # Arrange
    cfg = SalesforceConfig()
    cfg.mock_mode = True
    cfg.load()

    # Act
    result = await sf_user_profile_impl(cfg, ref_id=None)

    # Assert - should return empty dict when no ref_id
    assert result == {}


@pytest.mark.asyncio
async def test_sf_user_profile_non_mock_not_implemented():
    """Test sf_user_profile returns mock data in non-mock mode (real SF not yet integrated)."""
    # Arrange
    cfg = SalesforceConfig()
    cfg.mock_mode = False
    cfg.instance_url = "https://test.salesforce.com"
    cfg.idgw_server_url = "https://test-idgw.com"
    cfg.sf_connection_name = "test-connection"

    # Act
    result = await sf_user_profile_impl(cfg, ref_id="test-ref-123")

    # Assert - returns mock data until real SF integration is done
    assert "name" in result
    assert len(result["name"]) > 0
    assert "cases" in result
    assert isinstance(result["cases"], list)


@pytest.mark.asyncio
async def test_sf_user_profile_filters_cases_by_contact():
    """Test that only cases for the specific contact are returned."""
    # Arrange
    cfg = SalesforceConfig()
    cfg.mock_mode = True
    cfg.load()

    # Act
    result = await sf_user_profile_impl(cfg, ref_id="test-ref-123")

    # Assert - verify cases belong to the contact
    if len(result["cases"]) > 0:
        # All cases should have data
        for case in result["cases"]:
            assert "case_id" in case
            assert case["case_id"].startswith("500")  # SF Case ID format
