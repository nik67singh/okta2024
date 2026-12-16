"""Root conftest for agent_tests.

Framework fixtures (agent_config, agent_endpoint, test_env) are defined here
and provided by the tdi-ai-testing package.

call_agent is YOUR fixture to implement. The framework only calls it and
reads the AgentResponse it returns — it never dictates how you build the
request or how you authenticate.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

import pytest
from dotenv import load_dotenv
from tdi_ai_testing.config.loader import AgentConfig, AgentConfigLoader
from tdi_ai_testing.types import AgentResponse

load_dotenv()

# ---------------------------------------------------------------------------
# Framework fixtures — do not modify these
# ---------------------------------------------------------------------------

def pytest_addoption(parser: pytest.Parser) -> None:
    try:
        parser.addoption("--env", action="store", default="dev",
                         help="Target environment: dev | uat | prod")
    except ValueError:
        pass


@pytest.fixture(scope="session")
def test_env(request: pytest.FixtureRequest) -> str:
    return request.config.getoption("--env", default=None) or os.environ.get("TEST_ENV", "dev")


@pytest.fixture(scope="session")
def agent_config(test_env: str) -> AgentConfig:
    config_path = os.environ.get("AGENTS_CONFIG_PATH", "./agents_config.json")
    agent_key = os.environ.get("AGENT_KEY", "")
    if not agent_key:
        raise RuntimeError("AGENT_KEY environment variable is not set.")
    return AgentConfigLoader(config_path=Path(config_path)).load_agent_config(agent_key)


@pytest.fixture(scope="session")
def agent_id(agent_config: AgentConfig) -> str:
    return agent_config.agent_id


@pytest.fixture(scope="session")
def agent_endpoint(agent_config: AgentConfig, test_env: str) -> str:
    endpoint = agent_config.get_endpoint(test_env)
    if not endpoint:
        pytest.skip(f"No endpoint configured for env '{test_env}' in agents_config.json")
    return endpoint


# ---------------------------------------------------------------------------
# call_agent — YOUR implementation goes here
#
# Contract:
#   - Takes a question string
#   - Returns AgentResponse(text=..., status=..., raw=...)
#     .text   → the assistant's reply (used by LLM evaluators)
#     .status → HTTP status code (used by smoke tests)
#     .raw    → full parsed response body (for your own assertions)
#
# You own everything inside _call: URL, headers, auth, payload shape,
# and how you map the response back to AgentResponse.
#
# Example (replace with your real implementation):
#
#   import aiohttp
#
#   @pytest.fixture(scope="session")
#   def call_agent(agent_endpoint: str, agent_config: AgentConfig):
#       async def _call(question: str) -> AgentResponse:
#           url = f"{agent_endpoint}/v1/chat/wait"
#           headers = {
#               "Authorization": f"Bearer {os.environ['MY_API_KEY']}",
#               "X-Agent-Id": agent_config.agent_id,
#           }
#           payload = {
#               "message": question,
#               "conversation_id": str(uuid.uuid4()),
#           }
#           async with aiohttp.ClientSession() as session:
#               async with session.post(url, json=payload, headers=headers) as resp:
#                   data = await resp.json()
#                   return AgentResponse(
#                       text=data.get("response", ""),
#                       status=resp.status,
#                       raw=data,
#                   )
#       return _call
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def call_agent(
    agent_endpoint: str,
    agent_config: AgentConfig,
) -> Callable[[str], Coroutine[Any, Any, AgentResponse]]:
    raise NotImplementedError(
        "\n\n"
        "  You must implement the call_agent fixture in your conftest.py.\n"
        "  It receives (agent_endpoint, agent_config) and must return an\n"
        "  async callable that accepts a question string and returns AgentResponse.\n\n"
        "  See the commented example above.\n"
    )
