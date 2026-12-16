"""
Performance Testing Examples for external_cs.

This module demonstrates how to use the performance testing framework
with this agent using agent-specific fixtures and LangSmith integration.
"""

import pytest
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def test_agent_config_loaded(agent_config, agent_id):
    """Test that agent configuration is properly loaded."""
    assert agent_config is not None
    assert agent_config.name == "external_cs"
    assert agent_config.slug == "external_cs"
    logger.info(f"✓ Agent configured: {agent_config.name} (ID: {agent_id})")


def test_agent_endpoint_available(agent_endpoint):
    """Test that agent endpoint is configured."""
    assert agent_endpoint is not None
    logger.info(f"✓ Endpoint available: {agent_endpoint}")


def test_agent_name(agent_name):
    """Test that agent name is accessible."""
    assert agent_name == "external_cs"
    logger.info(f"✓ Agent name: {agent_name}")


@pytest.mark.performance
def test_langsmith_agent_factory(langsmith_testing_agent):
    """Test that LangSmith agent factory is available."""
    assert langsmith_testing_agent is not None
    assert callable(langsmith_testing_agent)
    logger.info("✓ LangSmith agent factory available")
