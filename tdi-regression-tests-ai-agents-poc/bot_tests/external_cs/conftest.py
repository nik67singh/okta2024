"""
Pytest configuration for external_cs bot tests.

This conftest provides agent-specific fixtures that load configuration
and make it available to all test files within this agent's test suite.
"""

import os
import sys
from pathlib import Path

import pytest

project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from tdi_ai_testing.config.loader import load_agent_config
from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper


def resolve_env() -> str:
    """Resolve the target environment from the TEST_ENV env var (default 'dev').

    external_cs originally took env via a `--env` pytest CLI option (registered by
    the source monorepo's root conftest). This repo standardizes on TEST_ENV — the
    same single knob okta_one uses — so no custom pytest option needs registering,
    and `TEST_ENV=uat` drives every suite and the ArgoCD gate identically.
    """
    return os.environ.get("TEST_ENV", "dev").lower()


def pytest_configure(config):
    """Register markers this suite applies, so runs stay warning-free."""
    config.addinivalue_line("markers", "agent(name): mark test with agent slug")
    config.addinivalue_line("markers", "bot(name): mark test with bot name (shared openevals)")


@pytest.fixture(scope="session")
def agent_config():
    """Load and provide the agent configuration for external_cs."""
    return load_agent_config("external_cs")


@pytest.fixture(scope="session")
def agent_id(agent_config):
    """Provide agent ID from config."""
    return agent_config.agent_id


@pytest.fixture(scope="session")
def agent_endpoint():
    """Provide the external_cs API endpoint from AWS Secrets Manager.

    Sourced from SMOKE_TEST_BASE_URL first — the field every smoke/openevals/argo
    suite for this bot already uses — falling back to DEPLOYMENT_API_URL, then the
    known dev URL for local runs.
    """
    SecretManagerHelper.load_secrets_to_env()
    return os.getenv("SMOKE_TEST_BASE_URL") or os.getenv(
        "DEPLOYMENT_API_URL", "https://ai-agents.dev.agents.okta.com/api"
    )


@pytest.fixture(scope="session")
def agent_graph_id(agent_config):
    """Provide agent graph ID for current environment."""
    return agent_config.get_graph_id(resolve_env())


@pytest.fixture(scope="session")
def agent_name(agent_config):
    """Provide agent name."""
    return agent_config.name


@pytest.fixture(scope="session")
def agent_testdata_dir(agent_config, request):
    """Provide env-specific testdata directory: <bot>/<test_type>/testdata/<env>/"""
    test_file = Path(request.node.fspath)
    agent_dir = Path(__file__).parent
    env = resolve_env()

    test_type = next(
        (p for p in test_file.parts if p in ("smoke", "integration", "performance", "openevals")),
        "openevals",
    )
    return agent_dir / test_type / "testdata" / env


@pytest.fixture(scope="session")
def agent_dataset_path(agent_config, request):
    """
    Resolve the CSV dataset path for the current env + test_type.
    Returns None when no CSV is configured — caller should fall back to LangSmith.
    """
    test_file = Path(request.node.fspath)
    env = resolve_env()
    test_type = next(
        (p for p in test_file.parts if p in ("smoke", "performance", "openevals")),
        "openevals",
    )
    return agent_config.get_dataset_path(env, test_type)


def pytest_collection_modifyitems(config, items):
    """Add agent marker to all collected tests."""
    agent_marker = pytest.mark.agent("external_cs")
    for item in items:
        item.add_marker(agent_marker)
