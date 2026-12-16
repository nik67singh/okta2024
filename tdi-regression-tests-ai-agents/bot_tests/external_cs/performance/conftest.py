"""
Pytest configuration for external_cs Performance Tests.

Provides agent-specific fixtures for load and performance testing.
These fixtures load agent configuration and provide convenient access to
LangSmith Testing Agent and Load Performance Tester for this agent.
"""

import os
import pytest
import sys
from pathlib import Path

# Add project root to path for framework imports
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# Also add this dir so sibling modules (e.g. langsmith_config) resolve regardless
# of pytest's import mode.
_here = str(Path(__file__).parent)
if _here not in sys.path:
    sys.path.insert(0, _here)

from tdi_ai_testing.config.loader import load_agent_config
from langsmith_config import create_agent_langsmith_agent, AGENT_ID

# load_worker.py is a Locust worker (matched by pytest.ini's `load_*.py` pattern),
# not a pytest test — it reads os.environ["ENDPOINT"] at import. Don't collect it.
collect_ignore = ["load_worker.py"]


@pytest.fixture(scope="session")
def agent_config():
    """Load and provide the agent configuration."""
    return load_agent_config("external_cs")


@pytest.fixture(scope="session")
def agent_id(agent_config):
    """Provide agent ID from config."""
    return agent_config.agent_id


@pytest.fixture(scope="session")
def agent_endpoint(agent_config):
    """Provide agent endpoint for current environment."""
    env = os.environ.get("TEST_ENV", "dev").lower()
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
    return create_agent_langsmith_agent


@pytest.fixture(scope="session")
def agent_load_tester(agent_config):
    """
    Provide a LoadPerformanceTester configured for this agent.

    This fixture requires a compiled graph to be available.
    """
    return None  # Placeholder
