"""
Pytest configuration for [AGENT-NAME] Performance Tests.

Provides agent-specific fixtures for load and performance testing.
These fixtures load agent configuration and provide convenient access to
LangSmith Testing Agent and Load Performance Tester for this agent.

INSTRUCTIONS FOR NEW AGENTS:
Replace [AGENT-NAME] and [AGENT-SLUG] with your agent's name and slug.
"""

import pytest
import sys
from pathlib import Path

# Add project root to path for framework imports
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from tdi_ai_testing.config.loader import load_agent_config
from tdi_ai_testing.performance import LoadPerformanceTester
from langsmith_config import create_agent_langsmith_agent, AGENT_ID


@pytest.fixture(scope="session")
def agent_config():
    """Load and provide the agent configuration."""
    return load_agent_config("[AGENT-SLUG]")


@pytest.fixture(scope="session")
def agent_id(agent_config):
    """Provide agent ID from config."""
    return agent_config.agent_id


@pytest.fixture(scope="session")
def agent_endpoint(agent_config, request):
    """Provide agent endpoint for current environment."""
    env = request.config.getoption("--env", default="dev")
    return agent_config.get_endpoint(env)


@pytest.fixture(scope="session")
def agent_name(agent_config):
    """Provide agent name."""
    return agent_config.name


@pytest.fixture(scope="session")
def langsmith_testing_agent():
    """
    Provide a LangSmith Testing Agent configured for this agent.
    
    Note: This fixture requires a compiled graph to be available.
    In practice, this would come from the agent's deployment or local import.
    """
    # Placeholder: In actual usage, this would load the agent's compiled graph
    # from the deployment endpoint or local import
    # For now, we provide the factory function that consumers can use
    
    # Example usage in tests:
    # def test_load_with_langsmith(langsmith_testing_agent):
    #     result = await langsmith_testing_agent.test_query(
    #         question="Your question?",
    #         agent_id=AGENT_ID,
    #         test_mode="concurrent"
    #     )
    
    # Return the factory function so tests can create agents with their own graphs
    return create_agent_langsmith_agent


@pytest.fixture(scope="session")
def agent_load_tester(agent_config):
    """
    Provide a LoadPerformanceTester configured for this agent.
    
    This fixture requires a compiled graph to be available.
    """
    # Placeholder: In actual usage, this would load the agent's compiled graph
    # return LoadPerformanceTester(
    #     agent_graph=compiled_graph,
    #     agent_id=agent_config.agent_id,
    #     use_langsmith=True
    # )
    
    return None  # Placeholder
