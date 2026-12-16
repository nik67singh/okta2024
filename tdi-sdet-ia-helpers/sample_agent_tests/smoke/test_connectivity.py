"""Smoke tests — verify agent config and basic endpoint connectivity."""

from __future__ import annotations

import pytest

from tdi_ai_testing.config.loader import AgentConfig
from tdi_ai_testing.types import AgentResponse

pytestmark = pytest.mark.smoke


def test_agent_config_loaded(agent_config: AgentConfig) -> None:
    assert agent_config.agent_id, "agent_id is empty"
    assert agent_config.name, "name is empty"
    assert agent_config.slug, "slug is empty"


def test_agent_endpoint_configured(agent_endpoint: str) -> None:
    assert agent_endpoint.startswith("http"), f"Unexpected endpoint: {agent_endpoint}"


async def test_agent_endpoint_reachable(call_agent) -> None:
    """Send a minimal ping and expect a 2xx/4xx response (not 5xx)."""
    response: AgentResponse = await call_agent("ping")
    assert response.status < 500, (
        f"Agent returned server error {response.status}. Body: {response.raw}"
    )
