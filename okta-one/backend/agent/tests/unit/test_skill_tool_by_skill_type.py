"""Reasoner tool shape follows the skill's ``skill_type``.

``v_skill_router`` derives ``skill_type = 'a2a'`` for a skill with an
``a2a_config``. reasoner_think builds an A2A skill's tool with
build_a2a_skill_tools (one ``query`` arg) and every other skill's with
build_local_skill_tools (query / queries / context).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage

from agent_core.graph.nodes.intent_check import _shortlist, _slim_skills
from agent_core.graph.nodes.reasoner import ReasonerThinkNode
from agent_core.services.skills.skill_query_tool import (
    build_a2a_skill_tools,
    build_local_skill_tools,
    compose_skill_query,
)


def _skill(name, skill_type="action"):
    skill = {
        "skill_id": f"id-{name}",
        "skill_name": name,
        "skill_description": f"{name} description",
        "category_name": "cat",
    }
    if skill_type is not None:
        skill["skill_type"] = skill_type
    return skill


def _args(tool):
    return set(tool.args_schema.model_json_schema()["properties"])


def test_a2a_tool_takes_only_a_query():
    [tool] = build_a2a_skill_tools([_skill("Travel", "a2a")])

    assert tool.name == "travel"
    assert tool.description.endswith("\n\nTravel description")
    assert "A2A Agent" in tool.description
    assert _args(tool) == {"query"}
    assert tool.args_schema.model_json_schema()["required"] == ["query"]


def test_local_tool_keeps_query_queries_context():
    [tool] = build_local_skill_tools([_skill("Policies", "hybrid")])

    assert _args(tool) == {"query", "queries", "context"}


def test_a2a_tool_call_args_compose_into_the_skill_query():
    assert compose_skill_query({"query": "Book PTO for Friday"}) == "Book PTO for Friday"


def _runtime():
    return SimpleNamespace(context={"user_info": "", "ref_id": "user-1", "user_id": "u@x.io"})


def _stream_one(response):
    async def _gen(*_args, **_kwargs):
        yield response
    return _gen


@pytest.fixture
def bound_tools(monkeypatch):
    """Run one reasoner step over ``admitted`` and return the tools bound to the LLM."""
    for fn in ("push_thinking_step", "emit_metric", "ensure_request_context"):
        monkeypatch.setattr(f"agent_core.graph.nodes.reasoner.{fn}", lambda *a, **k: None)
    monkeypatch.setattr("agent_core.graph.nodes.reasoner._get_max_reasoner_steps", lambda: 10)

    async def _run(admitted, call=None):
        response = AIMessage(
            content="reasoning",
            tool_calls=[{"name": call, "args": {"query": "q"}, "id": "c1"}] if call else [],
        )
        bound = MagicMock()
        bound.astream = _stream_one(response)
        llm = MagicMock()
        llm.bind_tools = MagicMock(return_value=bound)
        monkeypatch.setattr(
            "agent_core.graph.nodes.reasoner.get_reasoner_llm", AsyncMock(return_value=llm)
        )
        state = {
            "question": "do it",
            "router_result": {"admitted_skills": admitted},
            "reasoning_steps": [],
            "pending_skill_queue": [],
            "agent_name": "agent",
        }
        result = await ReasonerThinkNode()(state, _runtime())
        return {t.name: t for t in llm.bind_tools.call_args.args[0]}, result

    return _run


@pytest.mark.asyncio
async def test_reasoner_binds_tool_by_skill_type(bound_tools):
    admitted = [
        _skill("Travel", "a2a"),
        _skill("Policies", "hybrid"),
        _skill("Docs", "rag"),
        _skill("Legacy", None),  # no skill_type on the row -> local
    ]

    tools, _ = await bound_tools(admitted)

    assert set(tools) == {"travel", "policies", "docs", "legacy"}
    assert _args(tools["travel"]) == {"query"}
    for local in ("policies", "docs", "legacy"):
        assert _args(tools[local]) == {"query", "queries", "context"}


@pytest.mark.asyncio
async def test_reasoner_dispatches_an_a2a_tool_call(bound_tools):
    admitted = [_skill("Travel", "a2a"), _skill("Policies", "hybrid")]

    _, result = await bound_tools(admitted, call="travel")

    [head] = result["_reasoner_dispatch_head"]
    assert head["router_result"]["skill_id"] == "id-Travel"
    assert head["query"] == "q"
    assert head["tool_call_info"]["args"] == {"query": "q"}


def test_admitted_skills_carry_a2a_skill_type():
    skills = [_skill("Travel", "a2a"), _skill("Legacy", None)]

    assert [s["skill_type"] for s in _slim_skills(skills)] == ["a2a", ""]

    live = _shortlist([_skill("Travel", None)], available_skills=[_skill("Travel", "a2a")])
    assert live[0]["skill_type"] == "a2a"
