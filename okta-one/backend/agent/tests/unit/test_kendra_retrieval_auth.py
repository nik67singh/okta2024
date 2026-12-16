"""Credential selection tests for the dedicated Kendra retrieval path."""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")


def _make_node():
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode

    node = RetrievalExecutorNode.__new__(RetrievalExecutorNode)
    node._token_manager = MagicMock()
    node._token_manager.get_token = AsyncMock(return_value="tool-specific-token")
    node._session_pool = MagicMock()

    tool = MagicMock()
    tool.name = "KendraAdvancedRAGQuery"
    tool.ainvoke = AsyncMock(return_value={"results": []})
    node._session_pool.get_tools = AsyncMock(return_value=[tool])
    return node, tool


async def _call(node, **overrides):
    args = {
        "tool_server_url": "https://kendra.example/mcp",
        "aws_secret_name": "db-configured-secret",
        "source_name": "PeopleOps",
        "query": "leave policy",
        "auth_method": "m2m_auth0",
        "tool_name": "KendraAdvancedRAGQuery",
    }
    args.update(overrides)
    with patch(
        "agent_core.graph.nodes.retrieval_executor._pick_retrieval_tool",
        return_value=node._session_pool.get_tools.return_value[0],
    ):
        return await node._call_kendra_mcp(**args)


@pytest.mark.asyncio
async def test_m2m_uses_secret_name_from_tool_config():
    node, _ = _make_node()

    await _call(node)

    node._token_manager.get_token.assert_awaited_once_with(
        secret_name="db-configured-secret"
    )
    headers = node._session_pool.get_tools.call_args.args[1]
    assert headers["Authorization"] == "Bearer tool-specific-token"


@pytest.mark.asyncio
async def test_none_does_not_resolve_any_credentials():
    node, _ = _make_node()

    await _call(node, auth_method="none", aws_secret_name=None)

    node._token_manager.get_token.assert_not_awaited()
    headers = node._session_pool.get_tools.call_args.args[1]
    assert "Authorization" not in headers


@pytest.mark.asyncio
async def test_api_key_uses_db_secret_without_requesting_auth0_token():
    node, _ = _make_node()
    secret_manager = MagicMock()
    secret_manager.get_secret_async = AsyncMock(
        return_value={"X-API-Key": "per-tool-key", "ignored": "value"}
    )

    with patch(
        "agent_core.core.secrets.SecretsManager", return_value=secret_manager
    ):
        await _call(node, auth_method="api_key")

    secret_manager.get_secret_async.assert_awaited_once_with("db-configured-secret")
    node._token_manager.get_token.assert_not_awaited()
    headers = node._session_pool.get_tools.call_args.args[1]
    assert headers["X-API-Key"] == "per-tool-key"
    assert "Authorization" not in headers
    assert "ignored" not in headers


@pytest.mark.asyncio
async def test_m2m_requires_db_secret_name():
    node, _ = _make_node()

    with pytest.raises(ValueError, match="requires aws_secret_name"):
        await _call(node, aws_secret_name=None)

    node._token_manager.get_token.assert_not_awaited()
    node._session_pool.get_tools.assert_not_awaited()


@pytest.mark.asyncio
async def test_unsupported_auth_does_not_fall_back_to_environment_credentials():
    node, _ = _make_node()

    with pytest.raises(ValueError, match="Unsupported Kendra auth_method"):
        await _call(node, auth_method="okta_bearer")

    node._token_manager.get_token.assert_not_awaited()
    node._session_pool.get_tools.assert_not_awaited()


@pytest.mark.asyncio
async def test_unsafe_url_short_circuits_call_with_fixed_message():
    """RetrievalExecutorNode.__call__ must hard-stop with a fixed message when
    _call_kendra_mcp raises UnsafeUrlError (SSRF guard rejection) — not fall
    through to the normal "no results" handling, which would let the LLM
    answer freely with no indication the tool server was rejected."""
    from agent_core.core.prompt_config import PromptConfig
    from agent_core.graph.nodes.retrieval_executor import RetrievalExecutorNode
    from agent_core.utils.ssrf_guard import UnsafeUrlError

    node, _ = _make_node()
    node._fast_path_query_composer = MagicMock()
    node._fast_path_query_composer.compose = AsyncMock(return_value="leave policy")
    node._call_kendra_mcp = AsyncMock(
        side_effect=UnsafeUrlError("Could not resolve hostname: mcp-kendra-v2-test")
    )

    state = {
        "current_skill_type": "hybrid",
        "active_skill": {"skill_name": "PeopleOps", "category_name": "People"},
        "question": "leave policy",
        "skill_tool_configs": [
            {
                "tool_name": "KendraAdvancedRAGQuery",
                "tool_server_name": "kendra-mcp-v2",
                "tool_server_url": "http://mcp-kendra-v2-test:8080/kendra/v2/mcp",
            }
        ],
    }

    result = await RetrievalExecutorNode.__call__(node, state, config=None, runtime=None)

    assert result["skill_blocked"] is True
    assert result["final_answer"] == PromptConfig.UNSAFE_TOOL_URL_MESSAGE
