"""Tests for category-agent authorization before skill subgraph entry."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agent_core.graph.graph_builder import GraphBuilder, after_skill_execution
from agent_core.graph.nodes.postprocess import PostprocessNode
from agent_core.graph.state import _keep_latest, default_per_turn_state
from agent_core.services.category_agent_token_client import (
    CategoryAgentTokenClient,
    CategoryAgentUnavailableError,
)


@pytest.mark.asyncio
async def test_broker_client_uses_existing_user_bearer() -> None:
    client = CategoryAgentTokenClient(
        base_url="http://api.internal:8000",
        timeout_seconds=7,
        enabled=True,
    )
    response = MagicMock()
    response.status = 200
    response.json = AsyncMock(return_value={"access_token": "people-token"})
    response_context = AsyncMock()
    response_context.__aenter__ = AsyncMock(return_value=response)
    response_context.__aexit__ = AsyncMock(return_value=False)
    session = MagicMock()
    session.post.return_value = response_context
    session_context = AsyncMock()
    session_context.__aenter__ = AsyncMock(return_value=session)
    session_context.__aexit__ = AsyncMock(return_value=False)

    with patch("aiohttp.ClientSession", return_value=session_context):
        token = await client.get_category_token(
            category_name="People",
            user_access_token="Bearer user-token",
        )

    assert token == "people-token"
    session.post.assert_called_once()
    call = session.post.call_args
    assert call.args[0] == "http://api.internal:8000/api/v1/auth/resolve-agent-token"
    assert call.kwargs["headers"] == {
        "Authorization": "Bearer user-token",
        "Content-Type": "application/json",
    }
    assert call.kwargs["json"] == {"category_name": "People"}
    assert call.kwargs["timeout"].total == 7


@pytest.mark.asyncio
async def test_broker_client_fails_closed_on_denial() -> None:
    client = CategoryAgentTokenClient(
        base_url="http://api.internal:8000",
        timeout_seconds=7,
        enabled=True,
    )
    response = MagicMock()
    response.status = 403
    response.text = AsyncMock(return_value='{"detail":"resource connection denied"}')
    response_context = AsyncMock()
    response_context.__aenter__ = AsyncMock(return_value=response)
    response_context.__aexit__ = AsyncMock(return_value=False)
    session = MagicMock()
    session.post.return_value = response_context
    session_context = AsyncMock()
    session_context.__aenter__ = AsyncMock(return_value=session)
    session_context.__aexit__ = AsyncMock(return_value=False)

    with patch("aiohttp.ClientSession", return_value=session_context):
        with pytest.raises(CategoryAgentUnavailableError, match="status=403"):
            await client.get_category_token(
                category_name="People",
                user_access_token="user-token",
            )


def _builder(token_client: MagicMock) -> GraphBuilder:
    builder = GraphBuilder.__new__(GraphBuilder)
    builder.category_token_client = token_client
    builder.skill_subgraph = MagicMock()
    builder.skill_subgraph.ainvoke = AsyncMock(return_value={"ok": True})
    builder._skill_subgraph_config = MagicMock(
        side_effect=lambda config, _state: {
            **(config or {}),
            "configurable": dict((config or {}).get("configurable", {})),
        }
    )
    return builder


@pytest.mark.asyncio
async def test_skill_execution_injects_branch_local_category_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token_client = MagicMock()
    token_client.enabled = True
    token_client.get_category_token = AsyncMock(return_value="people-token")
    builder = _builder(token_client)
    original_config = {
        "configurable": {
            "__access_token": "Bearer user-token",
            "thread_id": "thread-1",
        }
    }
    state = {
        "router_result": {
            "skill_id": "skill-1",
            "skill_name": "people-skill",
            "category_name": "People",
        }
    }

    monkeypatch.setenv("DISABLE_SELF_MANAGED_TRACING", "true")
    result = await builder._skill_execution(state, original_config)

    assert result == {"ok": True}
    token_client.get_category_token.assert_awaited_once_with(
        category_name="People",
        user_access_token="Bearer user-token",
    )
    invoked_config = builder.skill_subgraph.ainvoke.await_args.args[1]
    assert invoked_config["configurable"]["__access_token"] == "Bearer user-token"
    assert invoked_config["configurable"]["__category_access_token"] == "people-token"
    assert "__category_access_token" not in original_config["configurable"]
    assert "category_access_token" not in state


@pytest.mark.asyncio
async def test_skill_execution_returns_graceful_error_when_category_denied() -> None:
    token_client = MagicMock()
    token_client.enabled = True
    token_client.get_category_token = AsyncMock(
        side_effect=CategoryAgentUnavailableError("People", "status=403"),
    )
    builder = _builder(token_client)
    state = {
        "router_result": {
            "skill_id": "skill-1",
            "skill_name": "people-skill",
            "category_name": "People",
        }
    }

    result = await builder._skill_execution(
        state,
        {"configurable": {"__access_token": "user-token"}},
    )

    builder.skill_subgraph.ainvoke.assert_not_awaited()
    assert result == {
        "category_agent_unavailable": True,
        "final_answer": (
            "I seem to be facing a temporary access issue with the People agent. "
            "Please check back after some time!"
        ),
    }
    assert after_skill_execution({**state, **result}) == "postprocess"


@pytest.mark.asyncio
async def test_skill_execution_uses_requested_agent_when_category_is_missing() -> None:
    token_client = MagicMock()
    token_client.enabled = True
    token_client.get_category_token = AsyncMock()
    builder = _builder(token_client)
    state = {
        "router_result": {
            "skill_id": "skill-1",
            "skill_name": "misconfigured-skill",
        }
    }

    result = await builder._skill_execution(
        state,
        {"configurable": {"__access_token": "user-token"}},
    )

    token_client.get_category_token.assert_not_awaited()
    assert result == {
        "category_agent_unavailable": True,
        "final_answer": (
            "I seem to be facing a temporary access issue with the requested agent. "
            "Please check back after some time!"
        ),
    }


@pytest.mark.asyncio
async def test_postprocess_preserves_category_access_error() -> None:
    message = (
        "I seem to be facing a temporary access issue with the People agent. "
        "Please check back after some time!"
    )
    guardrails = MagicMock()
    guardrails.check_output = AsyncMock(
        return_value=MagicMock(passed=True, modified_content=None),
    )
    node = PostprocessNode(guardrails=guardrails, prompts=MagicMock())
    node._apply_tone_wrapper = AsyncMock(return_value="rewritten")

    result = await node(
        {
            "category_agent_unavailable": True,
            "final_answer": message,
            "messages": [],
            "reasoning_steps": [],
            "router_result": {
                "skill_id": "skill-1",
                "skill_name": "people-skill",
                "category_name": "People",
            },
            "is_fast_path": True,
        },
    )

    assert result["final_answer"] == message
    assert result["messages"][0].content == message
    assert result["_resolution_type"] == "escalated"
    node._apply_tone_wrapper.assert_not_awaited()


def test_category_access_error_clears_on_next_turn() -> None:
    reset = default_per_turn_state()["category_agent_unavailable"]

    assert _keep_latest(True, reset) is None


def test_stale_category_access_sentinel_does_not_end_reasoner_path() -> None:
    state = {
        "category_agent_unavailable": object(),
        "is_fast_path": False,
        "pending_skill_queue": [{"router_result": {"skill_name": "People Team Knowledge"}}],
    }

    assert after_skill_execution(state) == "reasoner_think"


def test_stale_category_access_sentinel_is_not_an_escalation() -> None:
    state = {
        "category_agent_unavailable": object(),
        "guardrail_status": "passed",
        "pending_hitl": None,
        "router_result": {"skill_id": "skill-1"},
        "skill_status": "success",
        "is_fast_path": True,
    }

    assert PostprocessNode._derive_resolution_type(state) == "resolved"