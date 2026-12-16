"""Shared smoke checks for any configured agent."""

import pytest


pytestmark = [
    pytest.mark.smoke,
    pytest.mark.test_type("smoke"),
]


def test_agent_config_loaded(agent_config):
    """Agent config fixture should resolve a valid agent."""
    assert agent_config is not None
    assert agent_config.name
    assert agent_config.slug
    # agent_id is a LangGraph-platform identifier. REST agents (e.g. external_cs,
    # which talks to /v1/chat/*) legitimately have none, so only require it when
    # the agent is platform-based (i.e. a graph_id is configured).
    if agent_config.get_graph_id():
        assert agent_config.agent_id


def test_agent_id_fixture(agent_id, agent_config):
    """`agent_id` fixture should match loaded config."""
    assert agent_id == agent_config.agent_id


def test_agent_name_fixture(agent_name, agent_config):
    """`agent_name` fixture should match loaded config."""
    assert agent_name == agent_config.name


def test_agent_endpoint_fixture(agent_endpoint):
    """Agent endpoint should be configured for current env."""
    if not agent_endpoint:
        pytest.skip("Agent endpoint not configured for selected agent/environment")
    assert agent_endpoint is not None
    assert len(agent_endpoint) > 0


def test_agent_graph_id_fixture(agent_graph_id):
    """Graph ID should be configured for LangGraph-platform agents (REST agents skip)."""
    if not agent_graph_id:
        pytest.skip("Agent graph_id not configured (REST agent, e.g. external_cs uses /v1/chat/*)")
    assert len(agent_graph_id) > 0


def test_testdata_directory_exists(agent_testdata_dir):
    """Smoke testdata directory should exist for selected agent."""
    assert agent_testdata_dir.exists()
    assert agent_testdata_dir.is_dir()


def test_testdocs_directory_exists(agent_testdocs_dir):
    """Smoke testdocs directory should exist if the agent uses one (optional).

    `testdocs/` is an optional per-agent convention — nothing in the framework
    consumes it, and REST agents like external_cs ship only `testdata/`. Skip
    rather than fail when an agent has none.
    """
    if not agent_testdocs_dir.exists():
        pytest.skip(f"No testdocs directory for selected agent ({agent_testdocs_dir})")
    assert agent_testdocs_dir.is_dir()


@pytest.mark.skip(reason="Requires actual agent endpoint connectivity")
def test_agent_health_check(agent_endpoint):
    """Placeholder for active endpoint health-check."""
    assert agent_endpoint
