"""okta_agent_delegated: the category token reaches the MCP request as a bearer."""
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, SystemMessage

from agent_core.services.tools.mcp_client import MCPClient
from agent_core.services.tools.tool_auth import (
    MCPNotConnectedError,
    ToolAuthResolver,
    with_category_token,
)

CATEGORY_TOKEN = "category-jwt-secret-value"
USER_TOKEN = "user-okta-jwt"
URL = "https://marketing.example/mcp"


def _resolver() -> ToolAuthResolver:
    return ToolAuthResolver(token_manager=MagicMock(), workload_manager=MagicMock())


# ── ToolAuthResolver ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_category_token_is_sent_as_bearer_without_app_token():
    headers, app_token = await _resolver().get_headers(
        tool_server_url=URL,
        auth_method="okta_agent_delegated",
        user_context={"category_access_token": CATEGORY_TOKEN, "skill_id": "sk-1"},
    )

    assert headers["Authorization"] == f"Bearer {CATEGORY_TOKEN}"
    assert headers["x-verified-agent-id"] == "sk-1"
    assert app_token is None


@pytest.mark.asyncio
async def test_bearer_prefix_is_stripped_once():
    headers, _ = await _resolver().get_headers(
        tool_server_url=URL,
        auth_method="okta_agent_delegated",
        user_context={"category_access_token": f"Bearer {CATEGORY_TOKEN}"},
    )

    assert headers["Authorization"] == f"Bearer {CATEGORY_TOKEN}"
    assert "x-verified-agent-id" not in headers


@pytest.mark.asyncio
async def test_user_access_token_is_never_the_bearer():
    headers, app_token = await _resolver().get_headers(
        tool_server_url=URL,
        auth_method="okta_agent_delegated",
        access_token=USER_TOKEN,
        user_context={
            "access_token": USER_TOKEN,
            "ref_id": "ref-1",
            "category_access_token": CATEGORY_TOKEN,
        },
        ref_id_name="marketing",
    )

    assert headers["Authorization"] == f"Bearer {CATEGORY_TOKEN}"
    assert USER_TOKEN not in str(headers)
    assert app_token is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "user_context",
    [
        None,
        {},
        {"category_access_token": ""},
        {"category_access_token": None},
        {"access_token": USER_TOKEN, "ref_id": "ref-1"},
    ],
)
async def test_missing_category_token_raises_not_connected(user_context):
    with pytest.raises(MCPNotConnectedError) as exc_info:
        await _resolver().get_headers(
            tool_server_url=URL,
            auth_method="okta_agent_delegated",
            access_token=USER_TOKEN,
            user_context=user_context,
            tool_server_name="marketing-os",
        )

    assert exc_info.value.connector_id == "marketing-os"
    assert exc_info.value.reason == "no category token for okta_agent_delegated"


@pytest.mark.asyncio
async def test_connector_id_prefers_ref_id_name_then_falls_back():
    with pytest.raises(MCPNotConnectedError) as exc_info:
        await _resolver().get_headers(
            tool_server_url=URL,
            auth_method="okta_agent_delegated",
            tool_server_name="marketing-os",
            ref_id_name="marketing",
        )
    assert exc_info.value.connector_id == "marketing"

    with pytest.raises(MCPNotConnectedError) as exc_info:
        await _resolver().get_headers(tool_server_url=URL, auth_method="okta_agent_delegated")
    assert exc_info.value.connector_id == "unknown_connector"


@pytest.mark.asyncio
async def test_token_is_not_written_to_logs(caplog):
    with caplog.at_level(logging.DEBUG):
        await _resolver().get_headers(
            tool_server_url=URL,
            auth_method="okta_agent_delegated",
            user_context={"category_access_token": CATEGORY_TOKEN},
        )
        with pytest.raises(MCPNotConnectedError):
            await _resolver().get_headers(
                tool_server_url=URL,
                auth_method="okta_agent_delegated",
                user_context={"access_token": USER_TOKEN},
            )

    assert CATEGORY_TOKEN not in caplog.text
    assert USER_TOKEN not in caplog.text


# ── MCPClient.get_tools ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_tools_uses_category_token_for_schema_fetch_and_connection():
    client = MCPClient(token_manager=MagicMock())
    client._exchange_idgw_token = AsyncMock()
    client._get_tool_schemas = AsyncMock(return_value=([], False))

    await client.get_tools(
        tool_server_url="https://marketing-api.example.com/mcp",
        injected_params={},
        auth_method="okta_agent_delegated",
        access_token=USER_TOKEN,
        user_context={"category_access_token": CATEGORY_TOKEN, "skill_id": "sk-1"},
        tool_server_name="marketing-os",
    )

    connection = client._get_tool_schemas.call_args[0][1]
    assert connection["headers"]["Authorization"] == f"Bearer {CATEGORY_TOKEN}"
    assert "X-App-Token" not in connection["headers"]
    client._exchange_idgw_token.assert_not_called()


@pytest.mark.asyncio
async def test_get_tools_without_category_token_raises_not_connected():
    client = MCPClient(token_manager=MagicMock())
    client._get_tool_schemas = AsyncMock(return_value=([], False))

    with pytest.raises(MCPNotConnectedError):
        await client.get_tools(
            tool_server_url="https://marketing-api.example.com/mcp",
            injected_params={},
            auth_method="okta_agent_delegated",
            user_context={"access_token": USER_TOKEN, "ref_id": "ref-1"},
            tool_server_name="marketing-os",
        )
    client._get_tool_schemas.assert_not_called()


# ── with_category_token ─────────────────────────────────────────────────────


def _cfg(**configurable):
    return {"configurable": configurable}


def test_helper_returns_context_unchanged_without_token():
    context = {"access_token": "t", "ref_id": "r", "skill_id": "s"}

    assert with_category_token(context, _cfg(), access_token="t", ref_id="r", skill_id="s") is context
    assert with_category_token(None, _cfg(), access_token="t", ref_id=None, skill_id="s") is None
    assert with_category_token(None, None, access_token=None, ref_id=None, skill_id="s") is None
    for empty in ("", None, 5):
        config = _cfg(__category_access_token=empty)
        assert with_category_token(None, config, access_token="t", ref_id="r", skill_id="s") is None


def test_helper_adds_token_to_existing_context_without_mutating_it():
    context = {"access_token": "t", "ref_id": "r", "skill_id": "s"}

    result = with_category_token(
        context, _cfg(__category_access_token=CATEGORY_TOKEN), access_token="t", ref_id="r", skill_id="s"
    )

    assert result == {**context, "category_access_token": CATEGORY_TOKEN}
    assert "category_access_token" not in context


def test_helper_builds_context_from_available_keys():
    config = _cfg(__category_access_token=CATEGORY_TOKEN)

    only_token = with_category_token(None, config, access_token=None, ref_id=None, skill_id="s")
    with_access = with_category_token(None, config, access_token="t", ref_id=None, skill_id="s")

    assert only_token == {"skill_id": "s", "category_access_token": CATEGORY_TOKEN}
    assert with_access == {"skill_id": "s", "access_token": "t", "category_access_token": CATEGORY_TOKEN}


# ── Nodes: user_context reaches the tool layer without ref_id ───────────────


def _runtime_without_ref_id():
    return SimpleNamespace(context={"user_id": "u@x.io"})


@pytest.fixture
def _quiet_exec_node(monkeypatch):
    base = "agent_core.graph.nodes.execute_mcp_tool"
    for fn in ("push_thinking_step", "emit_metric", "emit_counter", "ensure_request_context"):
        monkeypatch.setattr(f"{base}.{fn}", lambda *a, **k: None)


@pytest.mark.asyncio
@pytest.mark.parametrize("with_token", [True, False])
async def test_execute_node_passes_category_token_without_ref_id(_quiet_exec_node, with_token):
    from agent_core.graph.nodes.execute_mcp_tool import ExecuteMCPToolNode

    tool = MagicMock()
    tool.name = "get_email_performance"
    tool.metadata = {}
    tool.ainvoke = AsyncMock(return_value="ok")
    loader = MagicMock()
    loader.load_tools_with_server_map = AsyncMock(return_value=([tool], {}, []))
    state = {
        "skill_messages": [
            SystemMessage(content="sys"),
            AIMessage(
                content="",
                tool_calls=[{"name": "get_email_performance", "args": {}, "id": "call_1"}],
            ),
        ],
        "skill_tool_configs": [{"tool_server_name": "marketing-os", "tool_name": "get_email_performance"}],
        "active_skill": {"skill_name": "mo", "category_name": "marketing", "skill_id": "sk-1"},
        "router_result": {"admitted_skills": []},
        "consecutive_errors": 0,
    }
    configurable = {"__access_token": "tok"}
    if with_token:
        configurable["__category_access_token"] = CATEGORY_TOKEN

    await ExecuteMCPToolNode(loader=loader)(
        state, {"configurable": configurable}, _runtime_without_ref_id()
    )

    user_context = loader.load_tools_with_server_map.call_args.kwargs["user_context"]
    if with_token:
        assert user_context == {
            "skill_id": "sk-1",
            "access_token": "tok",
            "category_access_token": CATEGORY_TOKEN,
        }
    else:
        assert user_context is None


@pytest.mark.asyncio
async def test_execute_node_keeps_existing_keys_when_ref_id_exists(_quiet_exec_node):
    from agent_core.graph.nodes.execute_mcp_tool import ExecuteMCPToolNode

    tool = MagicMock()
    tool.name = "t"
    tool.metadata = {}
    tool.ainvoke = AsyncMock(return_value="ok")
    loader = MagicMock()
    loader.load_tools_with_server_map = AsyncMock(return_value=([tool], {}, []))
    state = {
        "skill_messages": [
            SystemMessage(content="sys"),
            AIMessage(content="", tool_calls=[{"name": "t", "args": {}, "id": "call_1"}]),
        ],
        "skill_tool_configs": [{"tool_server_name": "s", "tool_name": "t"}],
        "active_skill": {"skill_name": "mo", "category_name": "marketing", "skill_id": "sk-1"},
        "router_result": {"admitted_skills": []},
        "consecutive_errors": 0,
    }

    await ExecuteMCPToolNode(loader=loader)(
        state,
        {"configurable": {"__access_token": "tok", "__category_access_token": CATEGORY_TOKEN}},
        SimpleNamespace(context={"ref_id": "user-1", "user_id": "u@x.io"}),
    )

    assert loader.load_tools_with_server_map.call_args.kwargs["user_context"] == {
        "access_token": "tok",
        "ref_id": "user-1",
        "skill_id": "sk-1",
        "category_access_token": CATEGORY_TOKEN,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("with_token", [True, False])
async def test_model_node_passes_category_token_without_ref_id(monkeypatch, with_token):
    from agent_core.graph.nodes.model_node import ModelNode

    node = ModelNode(loader=MagicMock())
    node._get_llm_and_tools = AsyncMock(side_effect=RuntimeError("stop after context"))
    monkeypatch.setattr("agent_core.graph.nodes.model_node.ensure_request_context", lambda *a, **k: None)
    configurable = {"__access_token": "tok"}
    if with_token:
        configurable["__category_access_token"] = CATEGORY_TOKEN
    state = {"router_result": {"skill_id": "sk-1"}, "iteration_count": 0}

    with pytest.raises(RuntimeError, match="stop after context"):
        await node(state, {"configurable": configurable}, _runtime_without_ref_id())

    user_context = node._get_llm_and_tools.call_args.kwargs["user_context"]
    if with_token:
        assert user_context == {
            "skill_id": "sk-1",
            "access_token": "tok",
            "category_access_token": CATEGORY_TOKEN,
        }
    else:
        assert user_context is None


@pytest.mark.asyncio
@pytest.mark.parametrize("with_token", [True, False])
async def test_load_skill_node_passes_category_token_without_ref_id(with_token):
    from tests.unit.test_load_skill_node import _make_node, _skill_config, _state

    tool_configs = [
        {
            "tool_server_name": "marketing-os",
            "tool_server_url": URL,
            "tool_name": "get_email_performance",
        }
    ]
    node, _, loader, _ = _make_node(
        skill_config=_skill_config(skill_type="action", tool_configs=tool_configs)
    )
    configurable = {"__access_token": "tok"}
    if with_token:
        configurable["__category_access_token"] = CATEGORY_TOKEN

    await node(_state(), {"configurable": configurable}, _runtime_without_ref_id())

    user_context = loader.load_tools_with_server_map.call_args.kwargs["user_context"]
    if with_token:
        assert user_context == {
            "skill_id": "sk-1",
            "access_token": "tok",
            "category_access_token": CATEGORY_TOKEN,
        }
    else:
        assert user_context is None
