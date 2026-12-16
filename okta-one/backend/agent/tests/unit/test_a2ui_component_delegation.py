"""A2UI components (Revenue AI micro-frontend contract) — render and complete.

A domain MCP tool returning ``{"type": "a2ui", "content": {...}}`` is content
for the turn's answer, not a pause: the skill ends without another model call,
postprocess attaches the component to the turn's AIMessage
(``response_metadata.a2ui``) and the run completes. No HITL anywhere.
"""
import json
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Annotated, TypedDict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from agent_core.graph.graph_builder import after_reasoner_think
from agent_core.graph.nodes.execute_mcp_tool import ExecuteMCPToolNode
from agent_core.graph.nodes.postprocess import PostprocessNode
from agent_core.graph.nodes.reasoner import ReasonerThinkNode
from agent_core.graph.skill_subgraph import CollectResultNode, after_execute_tool
from agent_core.graph.state import _CLEAR, _accumulate_or_reset, default_per_turn_state
from agent_core.services.tools.a2ui import DEFAULT_A2UI_PROMPT, a2ui_prompt, extract_a2ui_payload

ENVELOPE = {
    "type": "a2ui",
    "content": {
        "scope": "revai",
        "component": "pull_engagement_history",
        "parameters": {"entity_type": "account"},
    },
}
EXPECTED_PAYLOAD = {
    "scope": "revai",
    "component": "pull_engagement_history",
    "parameters": {"entity_type": "account"},
}
SKILL_ID = "sk-1"


@pytest.fixture(autouse=True)
def _silence_observability(monkeypatch):
    base = "agent_core.graph.nodes.execute_mcp_tool"
    for fn in ("push_thinking_step", "emit_metric", "emit_counter", "ensure_request_context"):
        monkeypatch.setattr(f"{base}.{fn}", lambda *a, **k: None)


def _runtime():
    return SimpleNamespace(context={"user_info": "", "ref_id": "user-1", "user_id": "u@x.io"})


def _config():
    return {"configurable": {"__access_token": "tok"}}


def _exec_node(*tool_results):
    """ExecuteMCPToolNode whose tools return ``tool_results`` by tool name."""
    tools = []
    for name, result in tool_results:
        tool = MagicMock()
        tool.name = name
        tool.metadata = {}
        tool.ainvoke = AsyncMock(return_value=result)
        tools.append(tool)
    loader = MagicMock()
    loader.load_tools_with_server_map = AsyncMock(return_value=(tools, {}, []))
    return ExecuteMCPToolNode(loader=loader), tools


def _state(ai: AIMessage) -> dict:
    return {
        "skill_messages": [SystemMessage(content="sys"), ai],
        "skill_tool_configs": [{"tool_server_name": "revai", "tool_name": "a2ui_component"}],
        "active_skill": {"skill_name": "revai", "category_name": "sales", "skill_id": SKILL_ID},
        "router_result": {"admitted_skills": []},
        "consecutive_errors": 0,
    }


def _a2ui_call(call_id="call_1"):
    return {
        "name": "a2ui_component",
        "args": {"component": "pull_engagement_history"},
        "id": call_id,
    }


# ── envelope detection ──────────────────────────────────────────────────────


@pytest.mark.parametrize("result", [ENVELOPE, json.dumps(ENVELOPE)])
def test_extract_accepts_structured_and_json_text(result):
    assert extract_a2ui_payload(result) == EXPECTED_PAYLOAD


@pytest.mark.parametrize("result", [
    "plain text",
    "{not json",
    {"type": "other", "content": ENVELOPE["content"]},
    {"type": "a2ui", "content": {"scope": "revai"}},
    {"type": "a2ui", "content": "nope"},
    {"results": []},
])
def test_extract_ignores_ordinary_results(result):
    assert extract_a2ui_payload(result) is None


def test_a2ui_prompt_prefers_domain_prompt():
    assert a2ui_prompt([{"parameters": {"prompt": " Pick an account "}}]) == "Pick an account"
    assert a2ui_prompt([{"parameters": {}}]) == DEFAULT_A2UI_PROMPT


# ── execute_mcp_tool: collect, don't pause ──────────────────────────────────


@pytest.mark.asyncio
async def test_a2ui_tool_result_is_collected_not_paused():
    node, (tool,) = _exec_node(("a2ui_component", ToolMessage(
        content=json.dumps(ENVELOPE),
        artifact={"structured_content": ENVELOPE},
        tool_call_id="call_1",
        name="a2ui_component",
    )))
    ai = AIMessage(content="", tool_calls=[_a2ui_call()])

    result = await node(_state(ai), _config(), _runtime())

    tool.ainvoke.assert_awaited_once()
    assert result["a2ui_components"] == [{**EXPECTED_PAYLOAD, "skill_id": SKILL_ID}]
    # No pause: the tool call is answered and HITL is cleared as usual.
    assert result["pending_hitl"] is _CLEAR
    (tool_msg,) = result["skill_messages"]
    assert tool_msg.tool_call_id == "call_1"
    # The skill ends without another model turn to narrate the JSON.
    assert after_execute_tool(result) == "collect_result"


@pytest.mark.asyncio
async def test_ordinary_tool_result_is_unaffected():
    node, _ = _exec_node(("get_account", '{"customer": "Allianz"}'))
    ai = AIMessage(content="", tool_calls=[{"name": "get_account", "args": {}, "id": "c1"}])

    result = await node(_state(ai), _config(), _runtime())

    assert result["skill_messages"][0].content == '{"customer": "Allianz"}'
    assert "a2ui_components" not in result
    assert after_execute_tool(result) == "model_node"


# ── collect_result: the component is the answer ────────────────────────────


@pytest.mark.asyncio
async def test_collect_result_answers_with_lead_in(monkeypatch):
    monkeypatch.setattr("agent_core.graph.skill_subgraph.ensure_request_context", lambda *a, **k: None)
    state = {
        "skill_messages": [SystemMessage(content="sys")],
        "a2ui_components": [{**EXPECTED_PAYLOAD, "skill_id": SKILL_ID}],
        "active_skill": {"skill_name": "revai"},
        "is_fast_path": True,
    }

    result = await CollectResultNode()(state)

    assert result == {"final_answer": DEFAULT_A2UI_PROMPT, "skill_status": "success"}


# ── per-turn lifecycle ──────────────────────────────────────────────────────


def test_components_reset_each_turn_and_accumulate_across_branches():
    # Per-turn reset is the _CLEAR sentinel, not [] — [] means "no update".
    assert default_per_turn_state()["a2ui_components"] is _CLEAR
    a = [{"component": "a"}]
    b = [{"component": "b"}]
    assert _accumulate_or_reset(_accumulate_or_reset([], a), b) == a + b
    # A branch that produced no component writes [] on subgraph exit — it must
    # not erase what another branch contributed.
    assert _accumulate_or_reset(a, []) == a
    assert _accumulate_or_reset(a, None) == a
    assert _accumulate_or_reset(a + b, _CLEAR) == []


# ── graph-level: real subgraph writeback (Copilot review on PR #1000) ───────


class _FanInParent(TypedDict, total=False):
    a2ui_components: Annotated[list, _accumulate_or_reset]
    branch: str


class _FanInSubIn(TypedDict, total=False):
    branch: str


class _FanInSubOut(TypedDict, total=False):
    a2ui_components: Annotated[list, _accumulate_or_reset]


class _FanInSubState(TypedDict, total=False):
    branch: str
    a2ui_components: Annotated[list, _accumulate_or_reset]


def _fan_in_skill():
    """Minimal subgraph with the real channel declaration: a2ui_components is
    output-only, so every exit writes it back — [] for a branch with none."""
    def work(s: _FanInSubState) -> dict:
        return {"a2ui_components": [EXPECTED_PAYLOAD]} if s.get("branch") == "a2ui" else {}

    sub = StateGraph(_FanInSubState, input_schema=_FanInSubIn, output_schema=_FanInSubOut)
    sub.add_node("work", work)
    sub.add_edge(START, "work")
    sub.add_edge("work", END)
    return sub.compile()


def test_mixed_parallel_fan_in_keeps_a2ui_component():
    skill = _fan_in_skill()
    parent = StateGraph(_FanInParent)
    parent.add_node("start", lambda s: {})
    parent.add_node("skill", skill)
    parent.add_edge(START, "start")
    parent.add_conditional_edges(
        "start",
        lambda s: [Send("skill", {"branch": "a2ui"}), Send("skill", {"branch": "plain"})],
        ["skill"],
    )
    parent.add_edge("skill", END)

    result = parent.compile().invoke({"a2ui_components": _CLEAR})

    assert result["a2ui_components"] == [EXPECTED_PAYLOAD]


def test_later_plain_skill_does_not_erase_earlier_a2ui_component():
    skill = _fan_in_skill()
    parent = StateGraph(_FanInParent)
    parent.add_node("first", skill)
    parent.add_node("set_plain", lambda s: {"branch": "plain"})
    parent.add_node("second", skill)
    parent.add_edge(START, "first")
    parent.add_edge("first", "set_plain")
    parent.add_edge("set_plain", "second")
    parent.add_edge("second", END)

    result = parent.compile().invoke({"a2ui_components": _CLEAR, "branch": "a2ui"})

    assert result["a2ui_components"] == [EXPECTED_PAYLOAD]


# ── reasoner path: a component ends the turn without another LLM call ──────


@pytest.mark.asyncio
async def test_reasoner_ends_turn_on_a2ui_component_without_llm(monkeypatch):
    llm = AsyncMock(side_effect=AssertionError("reasoner must not call the LLM after an A2UI component"))
    monkeypatch.setattr("agent_core.graph.nodes.reasoner.get_reasoner_llm", llm)
    monkeypatch.setattr("agent_core.graph.nodes.reasoner.ensure_request_context", lambda *a, **k: None)
    state = {
        "question": "pull engagement history",
        "messages": [HumanMessage(content="pull engagement history", id="h-1")],
        "reasoning_steps": [{"step_id": "rs_1", "skill": "revai", "status": "success",
                             "result": DEFAULT_A2UI_PROMPT}],
        "a2ui_components": [{**EXPECTED_PAYLOAD, "skill_id": SKILL_ID}],
        "pending_skill_queue": [{"step_id": "rs_2", "router_result": {"skill_name": "other"}}],
        "router_result": {"admitted_skills": []},
    }

    result = await ReasonerThinkNode()(state, SimpleNamespace(context={}))

    llm.assert_not_awaited()
    assert result["final_answer"] == DEFAULT_A2UI_PROMPT
    assert result["messages"][0].content == DEFAULT_A2UI_PROMPT
    # Queued skills wait for the submission turn; nothing is dispatched now.
    assert result["pending_skill_queue"] == []
    assert result["_reasoner_dispatch_head"] == []
    # after_reasoner_think routes a set final_answer straight to postprocess.
    assert after_reasoner_think({**state, **result}) == "postprocess"


# ── postprocess: attach to the turn's AIMessage, like sources ───────────────


@dataclass
class _Guard:
    passed: bool = True
    reason: str | None = None
    modified_content: str | None = None


def _postprocess_node() -> PostprocessNode:
    guardrails = MagicMock()
    guardrails.check_output = AsyncMock(return_value=_Guard())
    prompts = MagicMock()
    prompts.get_prompt_optional = AsyncMock(return_value=None)
    return PostprocessNode(guardrails=guardrails, prompts=prompts)


def _postprocess_state(**overrides) -> dict:
    state = {
        "messages": [HumanMessage(content="pull engagement history", id="h-1")],
        "final_answer": DEFAULT_A2UI_PROMPT,
        "reasoning_steps": [],
        "router_result": None,
        "active_skill": {"skill_name": "revai", "skill_id": SKILL_ID},
        "is_fast_path": True,
        "skill_guardrail_config": None,
        "guardrail_status": None,
        "_session_start_ms": None,
        "_domains_routed": [],
        "_channel": "web",
        "agent_name": "okta-one-orchestrator",
        "session_id": "s",
        "ui": [],
    }
    state.update(overrides)
    return state


@pytest.mark.asyncio
async def test_postprocess_attaches_a2ui_and_skips_tone():
    node = _postprocess_node()
    component = {**EXPECTED_PAYLOAD, "skill_id": SKILL_ID}
    tone = AsyncMock(side_effect=AssertionError("tone must not rewrite a component turn"))

    with patch.object(node, "_apply_tone_wrapper", new=tone):
        result = await node(_postprocess_state(a2ui_components=[component]), config=None, runtime=None)

    (msg,) = result["messages"]
    assert msg.content == DEFAULT_A2UI_PROMPT
    assert msg.response_metadata["a2ui"] == [component]
    assert msg.response_metadata["sources"] == []


@pytest.mark.asyncio
async def test_postprocess_without_components_has_no_a2ui_key():
    node = _postprocess_node()
    with patch.object(node, "_apply_tone_wrapper", new=AsyncMock(side_effect=lambda t: t)):
        result = await node(_postprocess_state(final_answer="Here you go."), config=None, runtime=None)

    assert "a2ui" not in result["messages"][0].response_metadata
