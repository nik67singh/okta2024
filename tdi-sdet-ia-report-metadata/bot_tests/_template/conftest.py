"""
Pytest configuration for [AGENT-SLUG] bot tests.

INSTRUCTIONS FOR NEW AGENTS:
Replace [AGENT-SLUG] with your agent's slug (must match bot_name in agents_config.json).
"""

import pytest
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from tdi_ai_testing.config.loader import load_agent_config


@pytest.fixture(scope="session")
def agent_config():
    """Load and provide the agent configuration for [AGENT-SLUG]."""
    return load_agent_config("[AGENT-SLUG]")


@pytest.fixture(scope="session")
def agent_id(agent_config):
    return agent_config.agent_id


@pytest.fixture(scope="session")
def agent_endpoint(agent_config, request):
    env = request.config.getoption("--env", default="dev")
    return agent_config.get_endpoint(env)


@pytest.fixture(scope="session")
def agent_graph_id(agent_config, request):
    env = request.config.getoption("--env", default="dev")
    return agent_config.get_graph_id(env)


@pytest.fixture(scope="session")
def agent_name(agent_config):
    return agent_config.name


@pytest.fixture(scope="session")
def agent_dataset_path(agent_config, request):
    """Resolve CSV dataset path for current env and test type, or None (use LangSmith)."""
    env = request.config.getoption("--env", default="dev")
    test_file = Path(request.node.fspath)
    test_type = next(
        (p for p in test_file.parts if p in ("smoke", "performance", "openevals")),
        "openevals",
    )
    return agent_config.get_dataset_path(env, test_type)


def pytest_collection_modifyitems(config, items):
    agent_marker = pytest.mark.agent("[AGENT-SLUG]")
    for item in items:
        item.add_marker(agent_marker)
