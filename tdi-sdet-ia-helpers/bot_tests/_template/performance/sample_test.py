"""
Performance Testing Examples for [AGENT-NAME].

This module demonstrates how to use the performance testing framework
with this agent using agent-specific fixtures and LangSmith integration.

INSTRUCTIONS FOR NEW AGENTS:
Replace [AGENT-NAME] with your agent name.
"""

import pytest
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def test_agent_config_loaded(agent_config, agent_id):
    """Test that agent configuration is properly loaded."""
    assert agent_config is not None
    assert agent_id == "[AGENT-ID]"
    assert agent_config.name == "[AGENT-NAME]"
    assert agent_config.slug == "[AGENT-SLUG]"
    logger.info(f"✓ Agent configured: {agent_config.name} (ID: {agent_id})")


def test_agent_endpoint_available(agent_endpoint):
    """Test that agent endpoint is configured."""
    assert agent_endpoint is not None
    logger.info(f"✓ Endpoint available: {agent_endpoint}")


def test_agent_name(agent_name):
    """Test that agent name is accessible."""
    assert agent_name == "[AGENT-NAME]"
    logger.info(f"✓ Agent name: {agent_name}")


@pytest.mark.performance
def test_langsmith_agent_factory(langsmith_testing_agent):
    """Test that LangSmith agent factory is available."""
    assert langsmith_testing_agent is not None
    assert callable(langsmith_testing_agent)
    logger.info("✓ LangSmith agent factory available")


# Example of how to use the load tester in actual performance tests:
# (These are commented out as they require a compiled graph)
#
# @pytest.mark.slow
# @pytest.mark.performance
# async def test_concurrent_load(agent_config, agent_id, langsmith_testing_agent):
#     """
#     Example: Run concurrent load test against this agent.
#     """
#     from tdi_ai_testing.performance.load_performance import LoadPerformanceTester
#
#     # In practice, compiled_graph would come from the deployed agent
#     # langsmith_agent = langsmith_testing_agent(compiled_graph)
#
#     # runner = LoadPerformanceTester(
#     #     agent_graph=compiled_graph,
#     #     agent_id=agent_id,
#     #     use_langsmith=True
#     # )
#
#     # results = await runner.run_load_test(
#     #     mode="concurrent",
#     #     num_queries=50,
#     #     workers=10
#     # )
#
#     # assert results.success_count > 0
#     # logger.info(f"Concurrent test complete: {results.success_count}/{results.total_queries} passed")
