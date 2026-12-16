"""HITL scenario tests — the full human-in-the-loop decision surface.

Covers the three layers that together make HITL correct across every
execution path:

  1. reasoner_think serialization (the multi-SKILL guard):
     parallel Send fan-out cannot safely pause, so a batch containing any
     gating-capable skill is serialized to one skill per step.

  2. entry_action_router (skill_subgraph): resume-aware subgraph entry — when
     the outer graph stamps ``subgraph_entry_action="resume"`` after a HITL
     pause is resolved, the subgraph re-enters at execute_tool (preserving
     the gated AIMessage) rather than load_skill (which would wipe
     skill_messages).

  3. execute_mcp_tool targeted resolution (the multi-CALL guard): on resume,
     exactly the gated tool_call is acted on (approve/reject/respond/answer)
     and every sibling tool_call gets a synthetic ToolMessage, upholding the
     ReAct invariant (one ToolMessage per tool_call id) without ever running
     an unreviewed sibling.

External collaborators (the reasoner LLM, the MCP loader/tools, observability
side-effects) are mocked. The nodes/functions themselves run for real.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from agent_core.utils.text import sanitize_skill_name
from agent_core.graph.nodes.hitl_gate import HitlGateNode
from agent_core.graph.nodes.human_input import HumanInputNode, _ASK_USER_CANCEL_SENTENCE
from agent_core.graph.state import default_per_turn_state
from agent_core.graph.nodes.reasoner import ReasonerThinkNode
from agent_core.graph.nodes.execute_mcp_tool import (
    ExecuteMCPToolNode,
    _DEFERRED_TOOL_MESSAGE,
)
from agent_core.graph.skill_subgraph import entry_action_router


def _stream_one(response):
    """Build an ``astream`` stand-in that yields ``response`` as one chunk.

    The converted nodes call ``astream_to_message(llm, msgs)``, which iterates
    ``llm.astream(...)`` and aggregates the chunks. With a single chunk it
    returns that chunk unchanged, so a fake LLM streaming one response behaves
    exactly like the old ``ainvoke`` return value.
    """
    async def _gen(*_args, **_kwargs):
        yield response
    return _gen


def _astream_raises(message):
    """An ``astream`` stand-in that raises — mirrors an ``ainvoke`` guard so a
    leaked LLM call on a no-LLM path is detected under streaming too."""
    def _raise(*_args, **_kwargs):
        raise AssertionError(message)
    return _raise


# ── Shared fixtures / helpers ───────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _silence_observability(monkeypatch):
    """Neutralize side-effecting observability/status calls in both nodes.

    push_thinking_step mutates run-scoped module state and pushes UI messages;
    the metric emitters are no-ops in tests but we stub them for isolation.
    """
    for mod in ("reasoner", "execute_mcp_tool", "model_node"):
        base = f"agent_core.graph.nodes.{mod}"
        try:
            monkeypatch.setattr(f"{base}.push_thinking_step", lambda *a, **k: None)
        except AttributeError:
            pass
        for fn in ("emit_metric", "emit_counter", "ensure_request_context"):
            try:
                monkeypatch.setattr(f"{base}.{fn}", lambda *a, **k: None)
            except AttributeError:
                pass


def _runtime():
    return SimpleNamespace(context={"user_info": "", "ref_id": "user-1", "user_id": "u@x.io"})


# ══════════════════════════════════════════════════════════════════════════
# 1. reasoner_think — multi-SKILL HITL-safe serialization (option a)
# ══════════════════════════════════════════════════════════════════════════


def _admitted(*specs: tuple[str, str]) -> list[dict]:
    """Build admitted_skills entries from (skill_name, skill_type) tuples."""
    out = []
    for i, (name, stype) in enumerate(specs, 1):
        out.append({
            "skill_id": f"sk-{i}",
            "skill_name": name,
            "skill_description": f"{name} description",
            "category_name": "cat",
            "skill_type": stype,
        })
    return out


def _reasoner_state(admitted: list[dict]) -> dict:
    return {
        "question": "do several things",
        "router_result": {"admitted_skills": admitted},
        "reasoning_steps": [],
        "pending_skill_queue": [],
        "agent_name": "agent",
    }


def _make_reasoner(monkeypatch, admitted: list[dict], call_skills: list[str]):
    """Wire a ReasonerThinkNode whose LLM emits one tool_call per name in
    ``call_skills``. Returns the node. Patches the step budget high so the
    serialization guard is what's under test, not the max_steps cap.
    """
    tool_calls = [
        {"name": sanitize_skill_name(name), "args": {"query": f"q for {name}"}, "id": f"call_{i}"}
        for i, name in enumerate(call_skills, 1)
    ]
    response = AIMessage(content="reasoning", tool_calls=tool_calls)

    bound = MagicMock()
    bound.ainvoke = AsyncMock(return_value=response)
    bound.astream = _stream_one(response)
    fake_llm = MagicMock()
    fake_llm.bind_tools = MagicMock(return_value=bound)

    monkeypatch.setattr(
        "agent_core.graph.nodes.reasoner.get_reasoner_llm",
        AsyncMock(return_value=fake_llm),
    )
    monkeypatch.setattr(
        "agent_core.graph.nodes.reasoner._get_max_reasoner_steps", lambda: 10
    )
    return ReasonerThinkNode()


@pytest.mark.asyncio
async def test_multi_action_batch_serialized_to_one(monkeypatch):
    """Two action skills requested in one step → dispatch 1, defer the rest."""
    admitted = _admitted(("alpha", "action"), ("beta", "action"))
    node = _make_reasoner(monkeypatch, admitted, ["alpha", "beta"])

    result = await node(_reasoner_state(admitted), _runtime())

    pending = result["_reasoner_dispatch_head"]
    assert len(pending) == 1, "gating-capable batch must serialize to a single skill"
    # The first call is the one dispatched; beta is deferred for re-issue.
    assert pending[0]["router_result"]["skill_name"] == "alpha"
    assert pending[0]["router_result"]["category_name"] == "cat"


@pytest.mark.asyncio
async def test_multi_rag_batch_stays_parallel(monkeypatch):
    """Pure-rag skills never gate → the batch fans out in parallel unchanged."""
    admitted = _admitted(("docs_a", "rag"), ("docs_b", "rag"))
    node = _make_reasoner(monkeypatch, admitted, ["docs_a", "docs_b"])

    result = await node(_reasoner_state(admitted), _runtime())

    pending = result["_reasoner_dispatch_head"]
    assert len(pending) == 2, "rag-only batch must NOT be serialized"
    assert {p["router_result"]["skill_name"] for p in pending} == {"docs_a", "docs_b"}


@pytest.mark.asyncio
async def test_mixed_batch_dispatches_rag_first_and_queues_action(monkeypatch):
    """A rag + action mix: RAG dispatches first, action is queued.
    This prevents the RAG completion from re-entering the LLM while the
    action is paused at a HITL gate, which would cause a double-dispatch."""
    admitted = _admitted(("docs", "rag"), ("submit", "action"))
    node = _make_reasoner(monkeypatch, admitted, ["docs", "submit"])

    result = await node(_reasoner_state(admitted), _runtime())

    # Only the RAG dispatches now; the action is queued to run after.
    head = result["_reasoner_dispatch_head"]
    assert {p["router_result"]["skill_name"] for p in head} == {"docs"}
    queued = result.get("pending_skill_queue") or []
    assert len(queued) == 1 and queued[0]["router_result"]["skill_name"] == "submit"


@pytest.mark.asyncio
async def test_two_action_skills_dispatch_one_queue_one(monkeypatch):
    """Two gating-capable skills → first runs, second is queued."""
    admitted = _admitted(("submit_a", "action"), ("submit_b", "action"))
    node = _make_reasoner(monkeypatch, admitted, ["submit_a", "submit_b"])

    result = await node(_reasoner_state(admitted), _runtime())

    head = result["_reasoner_dispatch_head"]
    queued = result.get("pending_skill_queue") or []
    assert len(head) == 1 and head[0]["router_result"]["skill_name"] == "submit_a"
    assert len(queued) == 1 and queued[0]["router_result"]["skill_name"] == "submit_b"


@pytest.mark.asyncio
async def test_rags_plus_two_actions_dispatch_rags_first_queue_all_actions(monkeypatch):
    """Mixed batch: all RAGs dispatch first, all gating-capable skills queued.
    This ensures no action runs in parallel with the RAG completion re-entry."""
    admitted = _admitted(
        ("docs_a", "rag"),
        ("submit_a", "action"),
        ("docs_b", "rag"),
        ("submit_b", "hybrid"),
    )
    node = _make_reasoner(
        monkeypatch, admitted, ["docs_a", "submit_a", "docs_b", "submit_b"]
    )

    result = await node(_reasoner_state(admitted), _runtime())

    head_names = {p["router_result"]["skill_name"] for p in result["_reasoner_dispatch_head"]}
    queued_names = [p["router_result"]["skill_name"] for p in (result.get("pending_skill_queue") or [])]
    # Only the two RAGs dispatch now; both gating-capable skills are queued.
    assert head_names == {"docs_a", "docs_b"}
    assert queued_names == ["submit_a", "submit_b"]


@pytest.mark.asyncio
async def test_hybrid_counts_as_gating_capable(monkeypatch):
    """hybrid runs the model loop → treated as gating-capable.
    In a mixed RAG+hybrid batch, the RAG dispatches first and the hybrid is queued."""
    admitted = _admitted(("search", "rag"), ("lookup", "hybrid"))
    node = _make_reasoner(monkeypatch, admitted, ["search", "lookup"])

    result = await node(_reasoner_state(admitted), _runtime())

    head = result["_reasoner_dispatch_head"]
    queued = result.get("pending_skill_queue") or []
    # RAG dispatches now; hybrid waits until after the RAG completes.
    assert {p["router_result"]["skill_name"] for p in head} == {"search"}
    assert len(queued) == 1 and queued[0]["router_result"]["skill_name"] == "lookup"


@pytest.mark.asyncio
async def test_unknown_skill_type_is_treated_as_gating_capable(monkeypatch):
    """Missing/empty skill_type is conservatively treated as can-gate.
    Two unknowns → only one runs this step, the other is queued."""
    admitted = _admitted(("one", ""), ("two", ""))
    node = _make_reasoner(monkeypatch, admitted, ["one", "two"])

    result = await node(_reasoner_state(admitted), _runtime())

    head = result["_reasoner_dispatch_head"]
    queued = result.get("pending_skill_queue") or []
    assert len(head) == 1 and head[0]["router_result"]["skill_name"] == "one"
    assert len(queued) == 1 and queued[0]["router_result"]["skill_name"] == "two"


@pytest.mark.asyncio
async def test_single_action_skill_dispatched_normally(monkeypatch):
    """A lone gating-capable skill is unaffected — the guard only trims >1."""
    admitted = _admitted(("alpha", "action"))
    node = _make_reasoner(monkeypatch, admitted, ["alpha"])

    result = await node(_reasoner_state(admitted), _runtime())

    pending = result["_reasoner_dispatch_head"]
    assert len(pending) == 1
    assert pending[0]["router_result"]["skill_name"] == "alpha"


@pytest.mark.asyncio
async def test_drain_returns_replacement_queue_not_accumulated_tail(monkeypatch):
    """Regression for the queue-doubling bug (trace 019ecfd7): when the
    reasoner drains a carried queue, the returned ``pending_skill_queue``
    must be the new (post-drain) tail, NOT a delta to be appended on top
    of the existing queue.  Combined with the ``_keep_latest`` reducer this
    yields linear progress: a 4-item queue drains 4-3-2-1-0, never doubles.
    """
    admitted = _admitted(("a", "action"), ("b", "action"), ("c", "action"))
    # No LLM call should happen on a drain — the LLM mock will detect any leak.
    bound = MagicMock()
    bound.ainvoke = AsyncMock(side_effect=AssertionError("LLM must not be called on drain"))
    bound.astream = _astream_raises("LLM must not be called on drain")
    fake_llm = MagicMock()
    fake_llm.bind_tools = MagicMock(return_value=bound)
    monkeypatch.setattr(
        "agent_core.graph.nodes.reasoner.get_reasoner_llm",
        AsyncMock(return_value=fake_llm),
    )

    state = _reasoner_state(admitted)
    state["pending_skill_queue"] = [
        {
            "step_id": f"rs_{name}",
            "router_result": {"skill_id": f"sk-{i+1}", "skill_name": name},
            "tool_call_info": {"tool_name": name, "args": {"query": "q"}, "reasoning": ""},
            "query": "q",
            "kendra_queries": ["q"],
        }
        for i, name in enumerate(("a", "b", "c"))
    ]

    result = await ReasonerThinkNode()(state, _runtime())

    # Head dispatches the first carried entry; the returned queue is the
    # remaining tail — replacement, not delta.
    head = result["_reasoner_dispatch_head"]
    assert [p["router_result"]["skill_name"] for p in head] == ["a"]
    queued = result.get("pending_skill_queue") or []
    assert [p["router_result"]["skill_name"] for p in queued] == ["b", "c"]


@pytest.mark.asyncio
async def test_rejected_step_ends_the_turn_and_drops_queued_skills(monkeypatch):
    """A skill the user cancelled or declined withdraws the whole request: the queued
    skill must not be drained (dispatched) and the LLM must not run."""
    admitted = _admitted(("a", "action"), ("b", "action"))
    bound = MagicMock()
    bound.ainvoke = AsyncMock(side_effect=AssertionError("LLM must not be called"))
    bound.astream = _astream_raises("LLM must not be called")
    fake_llm = MagicMock()
    fake_llm.bind_tools = MagicMock(return_value=bound)
    monkeypatch.setattr(
        "agent_core.graph.nodes.reasoner.get_reasoner_llm",
        AsyncMock(return_value=fake_llm),
    )
    state = _reasoner_state(admitted)
    state["reasoning_steps"] = [
        {"step_id": "rs_a", "skill": "a", "status": "rejected", "result": "I stopped because you cancelled."}
    ]
    state["pending_skill_queue"] = [{
        "step_id": "rs_b",
        "router_result": {"skill_id": "sk-2", "skill_name": "b"},
        "tool_call_info": {"tool_name": "b", "args": {"query": "q"}, "reasoning": ""},
        "query": "q",
        "kendra_queries": ["q"],
    }]

    result = await ReasonerThinkNode()(state, _runtime())

    assert result["pending_skill_queue"] == []
    assert result["_reasoner_dispatch_head"] == []
    assert result["final_answer"] == "I stopped because you cancelled."


# ══════════════════════════════════════════════════════════════════════════
# 2. entry_action_router — explicit fresh / resume dispatch
# ══════════════════════════════════════════════════════════════════════════


def _ai_with_call(call_id: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": "do_thing", "args": {}, "id": call_id}],
    )


def test_entry_action_router_resume_dispatches_to_execute_tool():
    """``subgraph_entry_action="resume"`` → execute_tool. The outer graph
    sets this for tool-bound HITL resumes (tool_approval / ask_user); no
    state sniffing required."""
    assert entry_action_router({"subgraph_entry_action": "resume"}) == "execute_tool"


def test_entry_action_router_fresh_invocation_loads_skill():
    """Fast path / reasoner Send fan-out / dissatisfaction retry — every
    non-resume entry defaults to load_skill."""
    assert entry_action_router({}) == "load_skill"
    assert entry_action_router({"subgraph_entry_action": "fresh"}) == "load_skill"
    assert entry_action_router({"subgraph_entry_action": None}) == "load_skill"


def test_entry_action_router_unknown_value_loads_skill():
    """Defensive: any value other than ``"resume"`` falls through to load_skill."""
    assert entry_action_router({"subgraph_entry_action": "bogus"}) == "load_skill"


# ══════════════════════════════════════════════════════════════════════════
# 2b. hitl_gate — exact tool config lookup (no fuzzy overmatch)
# ══════════════════════════════════════════════════════════════════════════


def test_hitl_gate_lookup_uses_exact_tool_name_only():
    state = {
        "skill_tool_configs": [
            {"tool_id": "tool-safe", "tool_name": "get_user", "hitl_rules": []},
            {"tool_id": "tool-danger", "tool_name": "delete_user", "hitl_rules": [{"type": "always"}]},
        ]
    }

    assert HitlGateNode._lookup_tool_config(state, {"name": "delete_user"})["tool_id"] == "tool-danger"
    # Previously, fuzzy substring matching could incorrectly match delete_user.
    assert HitlGateNode._lookup_tool_config(state, {"name": "user"}) is None


def test_hitl_gate_lookup_prefers_exact_tool_id_when_present():
    state = {
        "skill_tool_configs": [
            {"tool_id": "tool-a", "tool_name": "same_name", "hitl_rules": []},
            {"tool_id": "tool-b", "tool_name": "same_name", "hitl_rules": [{"type": "always"}]},
        ]
    }

    match = HitlGateNode._lookup_tool_config(
        state,
        {"name": "same_name", "metadata": {"tool_id": "tool-b"}},
    )
    assert match["tool_id"] == "tool-b"


@pytest.mark.parametrize(
    "tool_configs",
    [
        [],
        [{"tool_id": "tool-safe", "tool_name": "get_user", "hitl_rules": []}],
    ],
)
def test_hitl_gate_lookup_builtin_ask_user_returns_none_without_warning(monkeypatch, tool_configs):
    mock_logger = MagicMock()
    monkeypatch.setattr("agent_core.graph.nodes.hitl_gate.logger", mock_logger)
    state = {"skill_tool_configs": tool_configs}

    assert HitlGateNode._lookup_tool_config(state, {"name": "ask_user"}) is None
    # The built-in check also wins when the call carries a tool_id.
    assert HitlGateNode._lookup_tool_config(
        state, {"name": "ask_user", "metadata": {"tool_id": "tool-x"}}
    ) is None
    assert HitlGateNode._lookup_tool_config(state, "ask_user") is None
    mock_logger.warning.assert_not_called()


def test_hitl_gate_lookup_unknown_tool_still_warns(monkeypatch):
    mock_logger = MagicMock()
    monkeypatch.setattr("agent_core.graph.nodes.hitl_gate.logger", mock_logger)
    state = {"skill_tool_configs": [{"tool_id": "tool-safe", "tool_name": "get_user", "hitl_rules": []}]}

    assert HitlGateNode._lookup_tool_config(state, {"name": "unknown_tool"}) is None
    mock_logger.warning.assert_called_once()


@pytest.mark.asyncio
async def test_hitl_gate_auto_approves_ask_user_call_without_warning(monkeypatch):
    mock_logger = MagicMock()
    monkeypatch.setattr("agent_core.graph.nodes.hitl_gate.logger", mock_logger)
    state = {
        "skill_messages": [
            AIMessage(
                content="",
                tool_calls=[{"name": "ask_user", "args": {"question": "Which one?"}, "id": "call_ask"}],
            )
        ],
        "skill_tool_configs": [],
        "pending_hitl": None,
    }

    result = await HitlGateNode()(state, None, _runtime())

    assert result["pending_hitl"]["status"] == "auto_approved"
    mock_logger.warning.assert_not_called()


# ══════════════════════════════════════════════════════════════════════════
# 3. execute_mcp_tool — multi-CALL targeted resolution + defer siblings
# ══════════════════════════════════════════════════════════════════════════


def _ai_multi(*call_ids: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {"name": f"tool_{cid}", "args": {"k": cid}, "id": cid} for cid in call_ids
        ],
    )


def _exec_state(ai_msg: AIMessage, *, pending=None, resume_text=None) -> dict:
    state: dict = {
        "skill_messages": [SystemMessage(content="sys"), ai_msg],
        # Non-empty so _get_tools reaches the (mocked) loader rather than
        # short-circuiting to an empty tool list.
        "skill_tool_configs": [{"tool_server_name": "srv", "tool_name": "t"}],
        "active_skill": {"skill_name": "s", "category_name": "cat", "skill_id": "sk-1"},
        "router_result": {"admitted_skills": []},
        "consecutive_errors": 0,
    }
    if pending is not None:
        # Resume text rides on the HitlRecord itself (single channel).
        if resume_text is not None and isinstance(pending, dict):
            pending = {**pending, "resume_text": resume_text}
        state["pending_hitl"] = pending
    return state


def _config():
    return {"configurable": {"__access_token": "tok"}}


def _tm_ids(result: dict) -> set[str]:
    return {m.tool_call_id for m in result["skill_messages"] if isinstance(m, ToolMessage)}


def _make_exec_node(tool_result: str | ToolMessage = "TOOL_OK"):
    """ExecuteMCPToolNode whose loader returns a single fake tool that matches
    ANY requested tool name and returns the supplied string or ToolMessage
    ``tool_result``."""
    fake_tool = MagicMock()
    fake_tool.ainvoke = AsyncMock(return_value=tool_result)
    fake_tool.metadata = {}

    # _execute matches by tool.name == tool_name; give the fake tool a name
    # property that compares equal to whatever is requested.
    class _AnyName:
        def __eq__(self, other):
            return True
    fake_tool.name = _AnyName()

    loader = MagicMock()
    loader.load_tools_with_server_map = AsyncMock(return_value=([fake_tool], {}, []))
    return ExecuteMCPToolNode(loader=loader), fake_tool


@pytest.mark.asyncio
async def test_loader_loads_requested_mcp_tools_once_per_server():
    from agent_core.services.skills.loader import SkillLoader

    tools = [SimpleNamespace(name=name) for name in ("get_balance", "book_leave", "other_tool")]
    mcp_client = MagicMock()
    mcp_client.get_tools = AsyncMock(return_value=tools)
    loader = SkillLoader(mcp_client=mcp_client, prompt_service=MagicMock())
    server_url = "https://workday.example/mcp"
    configs = [
        {
            "tool_server_url": server_url,
            "tool_server_name": "workday",
            "tool_name": tool.name,
            "auth_method": "okta_bearer",
            "ref_id_name": "workday",
            "injected_params": {"tenant": "corp"},
        }
        for tool in tools[:2]
    ]
    user_context = {"access_token": "user-jwt", "ref_id": "ref-1"}

    loaded_tools, server_map, failures = await loader.load_tools_with_server_map(
        configs, access_token="fallback-jwt", user_context=user_context
    )

    mcp_client.get_tools.assert_awaited_once_with(
        tool_server_url=server_url,
        injected_params={"tenant": "corp"},
        auth_method="okta_bearer",
        aws_secret_name=None,
        access_token="fallback-jwt",
        user_context=user_context,
        tool_server_name="workday",
        ref_id_name="workday",
    )
    assert loaded_tools == tools[:2]
    assert server_map == {"get_balance": "workday", "book_leave": "workday"}
    assert failures == []


@pytest.mark.asyncio
async def test_execute_passes_tool_call_envelope_and_prefers_structured_content():
    structured_content = {"expenses": [{"id": "expense-1"}]}
    node, fake_tool = _make_exec_node(
        ToolMessage(
            content="fallback text",
            artifact={"structured_content": structured_content},
            tool_call_id="call_1",
            name="get_expenses",
        )
    )

    result = await node._execute(
        "get_expenses",
        {"employee_id": "123"},
        "call_1",
        [fake_tool],
    )

    assert result == structured_content
    fake_tool.ainvoke.assert_awaited_once_with(
        {
            "type": "tool_call",
            "id": "call_1",
            "name": "get_expenses",
            "args": {"employee_id": "123"},
        }
    )


@pytest.mark.asyncio
async def test_execute_falls_back_to_tool_message_content_without_artifact():
    node, fake_tool = _make_exec_node(
        ToolMessage(
            content="text-only result",
            tool_call_id="call_1",
            name="get_expenses",
        )
    )

    result = await node._execute("get_expenses", {}, "call_1", [fake_tool])

    assert result == "text-only result"


@pytest.mark.asyncio
async def test_execute_unwraps_fastmcp_scalar_string_structured_content():
    text_result = "plain text returned by FastMCP"
    node, fake_tool = _make_exec_node(
        ToolMessage(
            content=[{"type": "text", "text": text_result}],
            artifact={"structured_content": {"result": text_result}},
            tool_call_id="call_1",
            name="get_leave_balance",
        )
    )

    result = await node._execute("get_leave_balance", {}, "call_1", [fake_tool])

    assert result == text_result


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status,resume_text,expect_marker",
    [
        ("rejected", "not allowed", "rejected"),
        ("responded", "try the other form", "feedback"),
        ("answered", "the answer is 42", "the answer is 42"),
    ],
)
async def test_resume_synthesizes_target_and_defers_siblings(status, resume_text, expect_marker):
    """rejected / responded / answered: target gets a synthetic ToolMessage,
    every sibling gets a deferred ToolMessage, NO MCP call happens."""
    node, fake_tool = _make_exec_node()
    ai = _ai_multi("call_1", "call_2", "call_3")
    state = _exec_state(
        ai,
        pending={"kind": "tool_approval", "status": status, "tool_call_id": "call_1"},
        resume_text=resume_text,
    )

    result = await node(state, _config(), _runtime())

    # ReAct invariant: exactly one ToolMessage per tool_call id.
    assert _tm_ids(result) == {"call_1", "call_2", "call_3"}
    # No MCP execution for any sibling on these statuses.
    fake_tool.ainvoke.assert_not_awaited()
    # Target message carries the status-specific content; siblings are deferred.
    by_id = {m.tool_call_id: m for m in result["skill_messages"] if isinstance(m, ToolMessage)}
    assert expect_marker.lower() in by_id["call_1"].content.lower()
    assert by_id["call_2"].content == _DEFERRED_TOOL_MESSAGE
    assert by_id["call_3"].content == _DEFERRED_TOOL_MESSAGE
    # HITL record cleared on resume — single channel now.
    from agent_core.graph.state import _CLEAR
    assert result["pending_hitl"] is _CLEAR
    assert "pending_hitl_resume_text" not in result


@pytest.mark.asyncio
async def test_resume_rejected_ask_user_tells_the_model_the_form_was_cancelled():
    """A cancelled ask_user form is ``rejected`` too, and the model must hear that the
    user cancelled the form (not that a tool call was declined). It keeps the canonical
    rejection prefix so CollectResultNode classifies the skill as rejected."""
    node, _ = _make_exec_node()
    state = _exec_state(
        _ai_multi("call_1"),
        pending={"kind": "ask_user", "status": "rejected", "tool_call_id": "call_1"},
    )

    result = await node(state, _config(), _runtime())

    content = next(m.content for m in result["skill_messages"] if isinstance(m, ToolMessage))
    assert content.startswith("You rejected this action")
    assert "cancelled the form" in content
    assert result["last_turn_tool_calls"][0]["status"] == "rejected"


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["tool_approval", "ask_user"])
async def test_rejected_resume_is_collected_as_a_rejected_skill(kind):
    """CollectResultNode must read a rejection from the structured status that
    ExecuteMCPToolNode stamps on the ToolMessage, not from its wording: a cancelled
    ask_user form has different text than a declined approval but is rejected too."""
    from agent_core.graph.skill_subgraph import CollectResultNode

    node, _ = _make_exec_node()
    state = _exec_state(
        _ai_multi("call_1"),
        pending={"kind": kind, "status": "rejected", "tool_call_id": "call_1"},
    )
    resumed = await node(state, _config(), _runtime())
    messages = [*state["skill_messages"], *resumed["skill_messages"], AIMessage(content="Okay, stopped.")]

    result = await CollectResultNode()({"skill_messages": messages, "is_fast_path": True})

    assert result["skill_status"] == "rejected"


@pytest.mark.asyncio
async def test_resume_approved_runs_only_target_defers_siblings():
    """approved: ONLY the target executes via MCP; siblings are deferred."""
    node, fake_tool = _make_exec_node(tool_result="DONE")
    ai = _ai_multi("call_1", "call_2", "call_3")
    state = _exec_state(
        ai, pending={"kind": "tool_approval", "status": "approved", "tool_call_id": "call_2"}
    )

    result = await node(state, _config(), _runtime())

    assert _tm_ids(result) == {"call_1", "call_2", "call_3"}
    # Exactly one MCP invocation — the approved target, not the siblings.
    fake_tool.ainvoke.assert_awaited_once()
    by_id = {m.tool_call_id: m for m in result["skill_messages"] if isinstance(m, ToolMessage)}
    assert by_id["call_2"].content == "DONE"
    assert by_id["call_1"].content == _DEFERRED_TOOL_MESSAGE
    assert by_id["call_3"].content == _DEFERRED_TOOL_MESSAGE


@pytest.mark.asyncio
async def test_resume_target_missing_defers_all():
    """Decision present but the gated tool_call vanished → defer everything,
    run nothing, every id still answered."""
    node, fake_tool = _make_exec_node()
    ai = _ai_multi("call_1", "call_2")
    state = _exec_state(
        ai, pending={"kind": "tool_approval", "status": "approved", "tool_call_id": "GONE"}
    )

    result = await node(state, _config(), _runtime())

    assert _tm_ids(result) == {"call_1", "call_2"}
    fake_tool.ainvoke.assert_not_awaited()
    for m in result["skill_messages"]:
        if isinstance(m, ToolMessage):
            assert m.content == _DEFERRED_TOOL_MESSAGE


@pytest.mark.asyncio
async def test_auto_approved_batch_runs_all_calls():
    """No pending decision (auto-approved / fresh turn) → run every call in
    parallel, no deferral."""
    node, fake_tool = _make_exec_node(tool_result="R")
    ai = _ai_multi("call_1", "call_2")
    state = _exec_state(ai)  # no pending_hitl

    result = await node(state, _config(), _runtime())

    assert _tm_ids(result) == {"call_1", "call_2"}
    assert fake_tool.ainvoke.await_count == 2
    for m in result["skill_messages"]:
        if isinstance(m, ToolMessage):
            assert m.content == "R"


@pytest.mark.asyncio
async def test_mcp_only_batch_remains_concurrent():
    import asyncio

    both_started = asyncio.Event()
    started: set[str] = set()

    async def run_tool(tool_name: str, _tool_call: dict) -> str:
        started.add(tool_name)
        if len(started) == 2:
            both_started.set()
        await asyncio.wait_for(both_started.wait(), timeout=0.5)
        return f"{tool_name}_DONE"

    tools = []
    for tool_name in ("mcp_one", "mcp_two"):
        async def invoke(tool_call: dict, name: str = tool_name) -> str:
            return await run_tool(name, tool_call)

        tool = MagicMock()
        tool.name = tool_name
        tool.metadata = {}
        tool.ainvoke = AsyncMock(side_effect=invoke)
        tools.append(tool)

    loader = MagicMock()
    loader.load_tools_with_server_map = AsyncMock(return_value=(tools, {}, []))
    node = ExecuteMCPToolNode(loader=loader)
    ai = AIMessage(
        content="",
        tool_calls=[
            {"name": "mcp_one", "args": {}, "id": "call_1"},
            {"name": "mcp_two", "args": {}, "id": "call_2"},
        ],
    )

    result = await node(_exec_state(ai), _config(), _runtime())

    assert started == {"mcp_one", "mcp_two"}
    assert {m.content for m in result["skill_messages"]} == {"mcp_one_DONE", "mcp_two_DONE"}


@pytest.mark.asyncio
async def test_tool_exception_preserves_fastmcp_error_for_agent():
    """FastMCP ToolError arrives from the adapter as a ToolException; the
    server's reason is relayed verbatim so the model can fix and retry."""
    from langchain_core.tools import ToolException

    node, fake_tool = _make_exec_node()
    fake_tool.ainvoke = AsyncMock(
        side_effect=ToolException("Expense report EXP-42 is already approved.")
    )
    ai = AIMessage(
        content="",
        tool_calls=[{"name": "tool_expense", "args": {}, "id": "call_1"}],
    )

    result = await node(_exec_state(ai), _config(), _runtime())

    tool_message = result["skill_messages"][0]
    assert isinstance(tool_message, ToolMessage)
    assert tool_message.tool_call_id == "call_1"
    assert "```Expense report EXP-42 is already approved.```" in tool_message.content
    assert "fix it and retry the call" in tool_message.content
    assert result["consecutive_errors"] == 1
    assert result["last_turn_tool_calls"] == [{"name": "tool_expense", "status": "error"}]


# ── ask_user interception ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("tool_configs", "expected"),
    [
        ([{"hitl_rules": [{"type": "always"}]}], True),
        ([{"hitl_rules": []}], False),
        ([], False),
        (None, False),
    ],
)
def test_skill_supports_ask_user(tool_configs, expected):
    from agent_core.services.tools.ask_user import skill_supports_ask_user

    assert skill_supports_ask_user(tool_configs) is expected


@pytest.mark.asyncio
async def test_ask_user_pauses_with_awaiting_status():
    """A well-formed ask_user call sets pending_hitl=awaiting and exits."""
    node, fake_tool = _make_exec_node()
    ai = AIMessage(
        content="",
        tool_calls=[{"name": "ask_user", "args": {"question": "Which env?"}, "id": "call_1"}],
    )
    state = _exec_state(ai)

    result = await node(state, _config(), _runtime())

    assert result["pending_hitl"]["kind"] == "ask_user"
    assert result["pending_hitl"]["status"] == "awaiting"
    assert result["pending_hitl"]["question"] == "Which env?"
    assert result["pending_hitl"]["tool_call_id"] == "call_1"
    fake_tool.ainvoke.assert_not_awaited()


@pytest.mark.asyncio
async def test_malformed_ask_user_answers_and_defers_siblings():
    """An ask_user with an empty question must not orphan siblings: it gets an
    error ToolMessage and every sibling is deferred."""
    node, _ = _make_exec_node()
    ai = AIMessage(
        content="",
        tool_calls=[
            {"name": "ask_user", "args": {"question": "   "}, "id": "call_1"},
            {"name": "tool_x", "args": {}, "id": "call_2"},
        ],
    )
    state = _exec_state(ai)

    result = await node(state, _config(), _runtime())

    # Did not pause — pending_hitl was cleared (single channel).
    from agent_core.graph.state import _CLEAR
    assert result["pending_hitl"] is _CLEAR
    assert _tm_ids(result) == {"call_1", "call_2"}
    by_id = {m.tool_call_id: m for m in result["skill_messages"] if isinstance(m, ToolMessage)}
    assert "non-empty" in by_id["call_1"].content
    assert by_id["call_2"].content == _DEFERRED_TOOL_MESSAGE


@pytest.mark.asyncio
async def test_ask_user_multi_question_builds_form():
    """A multi-question ask_user call builds a form (one field per question) plus
    a numbered `question` text fallback."""
    node, fake_tool = _make_exec_node()
    ai = AIMessage(
        content="",
        tool_calls=[{
            "name": "ask_user",
            "args": {"questions": ["Which env?", "Which region?"]},
            "id": "call_1",
        }],
    )
    state = _exec_state(ai)

    result = await node(state, _config(), _runtime())

    pending = result["pending_hitl"]
    assert pending["kind"] == "ask_user" and pending["status"] == "awaiting"
    assert pending["question"] == "1. Which env?\n2. Which region?"
    assert [f["id"] for f in pending["form"]["fields"]] == ["q1", "q2"]
    assert [f["label"] for f in pending["form"]["fields"]] == ["Which env?", "Which region?"]
    fake_tool.ainvoke.assert_not_awaited()


@pytest.mark.asyncio
async def test_ask_user_fields_call_builds_structured_form():
    """A `fields`-based ask_user call yields a form with the requested component
    types and a text `question` fallback derived from field labels."""
    node, fake_tool = _make_exec_node()
    ai = AIMessage(
        content="",
        tool_calls=[{
            "name": "ask_user",
            "args": {
                "fields": [
                    {"label": "Which env?", "type": "select",
                     "options": ["Prod", "Staging"]},
                    {"label": "Urgent?", "type": "toggle"},
                ],
            },
            "id": "call_1",
        }],
    )
    state = _exec_state(ai)

    result = await node(state, _config(), _runtime())

    pending = result["pending_hitl"]
    assert pending["kind"] == "ask_user" and pending["status"] == "awaiting"
    assert pending["question"] == "1. Which env?\n2. Urgent?"
    types = [f["component_type"] for f in pending["form"]["fields"]]
    assert types == ["select", "toggle"]
    # toggle default: not required; select: required (default).
    assert pending["form"]["fields"][0]["required"] is True
    assert pending["form"]["fields"][1]["required"] is False
    fake_tool.ainvoke.assert_not_awaited()


@pytest.mark.asyncio
async def test_ask_user_empty_fields_and_questions_is_malformed():
    """Both `fields=[]` and `questions=[]` still trigger the malformed guard."""
    node, _ = _make_exec_node()
    ai = AIMessage(
        content="",
        tool_calls=[{"name": "ask_user", "args": {"fields": [], "questions": []}, "id": "call_1"}],
    )
    state = _exec_state(ai)

    result = await node(state, _config(), _runtime())

    from agent_core.graph.state import _CLEAR
    assert result["pending_hitl"] is _CLEAR
    by_id = {m.tool_call_id: m for m in result["skill_messages"] if isinstance(m, ToolMessage)}
    assert "non-empty" in by_id["call_1"].content


# ── ask_user form helpers ───────────────────────────────────────────────────


def test_clean_questions_drops_blanks_and_wraps_legacy_string():
    from agent_core.services.tools.ask_user import clean_questions
    assert clean_questions(["a", "  ", "", "b "]) == ["a", "b"]
    assert clean_questions("legacy") == ["legacy"]  # legacy single-question string
    assert clean_questions(None) == []


def test_format_questions_single_verbatim_multi_numbered():
    from agent_core.services.tools.ask_user import format_questions
    assert format_questions(["Only one?"]) == "Only one?"  # byte-identical to legacy
    assert format_questions(["A?", "B?"]) == "1. A?\n2. B?"


def test_build_ask_user_form_carries_cancel_and_submit_actions():
    """ask_user forms carry [Cancel, Continue] actions in that order —
    cancel first, submit last. The submit wire id stays "submit"."""
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(["Which env?"])
    assert form["actions"] == [
        {"id": "cancel", "label": "Cancel", "action": "cancel", "variant": "floating"},
        {"id": "submit", "label": "Continue", "action": "submit", "variant": "secondary"},
    ]


def test_build_ask_user_form_one_field_per_question():
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(["Which env?", "Which region?"])
    assert [f["id"] for f in form["fields"]] == ["q1", "q2"]
    assert all(f["component_type"] == "input_text" and f["required"] for f in form["fields"])


def test_render_form_answers_uses_labels_and_skips_blanks():
    from agent_core.services.tools.ask_user import build_ask_user_form, render_form_answers
    form = build_ask_user_form(["Which env?", "Which region?"])
    assert render_form_answers(form, {"q1": "prod", "q2": ""}) == (
        "**Submitted summary**\n\n- **Which env?:** prod"
    )
    assert render_form_answers(form, {"q1": "prod", "q2": ["us", "eu"]}) == (
        "**Submitted summary**\n\n- **Which env?:** prod\n- **Which region?:** us, eu"
    )
    # Empty submission → empty string (empty-answer path fires cleanly).
    assert render_form_answers(form, {"q1": "", "q2": ""}) == ""


# ── structured `fields` support ─────────────────────────────────────────────
# Cover the extended ask_user contract: LLM emits `fields=[{label, type, options}]`
# instead of (or alongside) `questions`. Types: select / multi_select / toggle /
# date_picker + backwards-compatible input_text.


def test_ask_user_args_rejects_when_neither_questions_nor_fields():
    """Cross-field validator forces at least one non-empty source."""
    from pydantic import ValidationError
    from agent_core.services.tools.ask_user import _AskUserArgs
    with pytest.raises(ValidationError):
        _AskUserArgs()
    with pytest.raises(ValidationError):
        _AskUserArgs(questions=[""], fields=None)


def test_ask_user_args_unknown_type_rejected_by_literal():
    """`type` is a Literal — an unknown value fails Pydantic validation."""
    from pydantic import ValidationError
    from agent_core.services.tools.ask_user import _AskUserArgs
    with pytest.raises(ValidationError):
        _AskUserArgs(fields=[{"label": "X", "type": "checkbox"}])


def test_ask_user_args_select_without_options_coerces_to_input_text():
    """A select/multi_select missing options must degrade gracefully rather
    than block the LLM on a recoverable mistake."""
    from agent_core.services.tools.ask_user import _AskUserArgs
    args = _AskUserArgs(fields=[{"label": "Region", "type": "select"}])
    assert args.fields[0].type == "input_text"
    assert args.fields[0].options is None


def test_build_ask_user_form_from_fields_emits_select_with_slug_values():
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(
        fields=[{"label": "Region", "type": "select", "options": ["US East", "US West"]}]
    )
    assert form["fields"][0] == {
        "id": "q1",
        "component_type": "select",
        "label": "Region",
        "required": True,
        "readonly": False,
        "options": [
            {"label": "US East", "value": "us_east"},
            {"label": "US West", "value": "us_west"},
        ],
    }


def test_build_ask_user_form_toggle_defaults_to_optional():
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(fields=[{"label": "Archived?", "type": "toggle"}])
    assert form["fields"][0]["component_type"] == "toggle"
    assert form["fields"][0]["required"] is False


def test_build_ask_user_form_toggle_explicit_required_respected():
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(
        fields=[{"label": "Consent?", "type": "toggle", "required": True}]
    )
    assert form["fields"][0]["required"] is True


def test_build_ask_user_form_options_deduped_by_label():
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(
        fields=[{"label": "Pick", "type": "select", "options": ["Foo", "Foo", "Bar"]}]
    )
    assert [o["label"] for o in form["fields"][0]["options"]] == ["Foo", "Bar"]


def test_build_ask_user_form_slug_collisions_disambiguated():
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(
        fields=[{"label": "Region", "type": "select", "options": ["US-East", "US East"]}]
    )
    values = [o["value"] for o in form["fields"][0]["options"]]
    assert values == ["us_east", "us_east_2"]


def test_build_ask_user_form_select_missing_options_downgrades_wire_shape():
    """Raw-dict callers (bypassing Pydantic validation) that supply a select
    with no options still get a safe wire fallback — component_type flips to
    input_text and no `options` key is emitted."""
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(fields=[{"label": "X", "type": "select", "options": []}])
    assert form["fields"][0]["component_type"] == "input_text"
    assert "options" not in form["fields"][0]


def test_build_ask_user_form_prefers_fields_when_both_provided():
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(
        questions=["Ignored?"],
        fields=[{"label": "Real question", "type": "input_text"}],
    )
    assert [f["label"] for f in form["fields"]] == ["Real question"]


def test_render_form_answers_toggle_yes_no_and_missing_skipped():
    from agent_core.services.tools.ask_user import build_ask_user_form, render_form_answers
    form = build_ask_user_form(fields=[{"label": "Archived?", "type": "toggle"}])
    prefix = "**Submitted summary**\n\n"
    assert render_form_answers(form, {"q1": True}) == prefix + "- **Archived?:** Yes"
    assert render_form_answers(form, {"q1": False}) == prefix + "- **Archived?:** No"
    assert render_form_answers(form, {"q1": "true"}) == prefix + "- **Archived?:** Yes"
    assert render_form_answers(form, {"q1": None}) == ""
    assert render_form_answers(form, {}) == ""


def test_render_form_answers_select_maps_value_to_label():
    from agent_core.services.tools.ask_user import build_ask_user_form, render_form_answers
    form = build_ask_user_form(
        fields=[{"label": "Region", "type": "select", "options": ["US East", "EU"]}]
    )
    assert render_form_answers(form, {"q1": "us_east"}) == (
        "**Submitted summary**\n\n- **Region:** US East"
    )


def test_render_form_answers_select_unknown_value_falls_back_verbatim():
    from agent_core.services.tools.ask_user import build_ask_user_form, render_form_answers
    form = build_ask_user_form(
        fields=[{"label": "Region", "type": "select", "options": ["US East"]}]
    )
    assert render_form_answers(form, {"q1": "mars"}) == (
        "**Submitted summary**\n\n- **Region:** mars"
    )


def test_render_form_answers_multi_select_joins_labels():
    from agent_core.services.tools.ask_user import build_ask_user_form, render_form_answers
    form = build_ask_user_form(
        fields=[
            {"label": "Accessories", "type": "multi_select",
             "options": ["Docking station", "Mouse", "Webcam"]}
        ]
    )
    assert render_form_answers(form, {"q1": ["docking_station", "mouse"]}) == (
        "**Submitted summary**\n\n- **Accessories:** Docking station, Mouse"
    )
    assert render_form_answers(form, {"q1": []}) == ""


def test_render_form_answers_date_picker_verbatim():
    from agent_core.services.tools.ask_user import build_ask_user_form, render_form_answers
    form = build_ask_user_form(fields=[{"label": "Needed by", "type": "date_picker"}])
    assert render_form_answers(form, {"q1": "2026-07-15"}) == (
        "**Submitted summary**\n\n- **Needed by:** 2026-07-15"
    )


def test_render_form_answers_mixed_form_all_types():
    from agent_core.services.tools.ask_user import build_ask_user_form, render_form_answers
    form = build_ask_user_form(
        fields=[
            {"label": "Env", "type": "select", "options": ["Prod", "Staging"]},
            {"label": "Regions", "type": "multi_select", "options": ["US East", "EU"]},
            {"label": "Urgent?", "type": "toggle"},
            {"label": "Needed by", "type": "date_picker"},
            {"label": "Notes", "type": "input_text"},
        ]
    )
    values = {
        "q1": "prod",
        "q2": ["us_east", "eu"],
        "q3": True,
        "q4": "2026-07-15",
        "q5": "please expedite",
    }
    assert render_form_answers(form, values) == (
        "**Submitted summary**\n\n"
        "- **Env:** Prod\n"
        "- **Regions:** US East, EU\n"
        "- **Urgent?:** Yes\n"
        "- **Needed by:** 2026-07-15\n"
        "- **Notes:** please expedite"
    )


# ══════════════════════════════════════════════════════════════════════════
# 4. HITL transcript persistence — thread-cumulative hitl_log + anchoring
# ══════════════════════════════════════════════════════════════════════════


def test_hitl_log_is_not_reset_per_turn():
    """hitl_log must NOT be in the per-turn reset — it is thread-cumulative so
    prior turns' HITL exchanges survive a refresh. (Regression guard for the
    'gate vanishes on refresh' bug.)"""
    assert "hitl_log" not in default_per_turn_state()


def test_hitl_log_entries_carries_anchor_on_both_entries():
    from agent_core.services.human_interaction import hitl_log_entries
    pair = hitl_log_entries("Approve this?", "Rejected", anchor="h2")
    assert pair == [
        {"role": "ai", "content": "Approve this?", "anchor": "h2"},
        {"role": "human", "content": "Rejected", "anchor": "h2"},
    ]


def test_hitl_log_entries_defaults_empty_reply_and_anchor():
    """Empty reply → 'Acknowledged'; anchor defaults to '' (API falls back)."""
    from agent_core.services.human_interaction import hitl_log_entries
    pair = hitl_log_entries("Prompt", "")
    assert pair[0] == {"role": "ai", "content": "Prompt", "anchor": ""}
    assert pair[1] == {"role": "human", "content": "Acknowledged", "anchor": ""}


# ══════════════════════════════════════════════════════════════════════════
# 5. ask_user persisted into conversation history (model-facing), NOT hitl_log
#    Regression guard for the "agent forgets the ask_user answer next turn" bug.
# ══════════════════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_ask_user_resume_appends_qa_to_messages_not_hitl_log(monkeypatch):
    """An ask_user resume persists the Q&A into `messages` in sequence
    (AIMessage(question) → HumanMessage(answer)) so the model remembers it on
    later turns, and does NOT write hitl_log (which would double-render in the UI,
    since the API already maps `messages`)."""
    # Padded answer also verifies the reply is stripped (trims surrounding
    # whitespace, preserves inner content) everywhere it is used.
    monkeypatch.setattr(
        "agent_core.graph.nodes.human_input.interrupt",
        lambda payload: {"tool_call_id": "call_1", "answer": "  Ada Lovelace  "},
    )
    node = HumanInputNode()
    state = {
        "messages": [HumanMessage(content="open a ticket for me", id="h1")],
        "pending_hitl": {
            "kind": "ask_user",
            "tool_call_id": "call_1",
            "question": "What's your name?",
            "status": "awaiting",
        },
    }

    result = await node(state, _config(), _runtime())

    assert "hitl_log" not in result
    assert result["pending_hitl"]["status"] == "answered"
    # Resume text rides on the record itself.
    assert result["pending_hitl"]["resume_text"] == "Ada Lovelace"
    # Tool-bound resume → subgraph re-enters at execute_tool.
    assert result["subgraph_entry_action"] == "resume"
    msgs = result["messages"]
    assert len(msgs) == 2
    assert isinstance(msgs[0], AIMessage) and msgs[0].content == "What's your name?"
    assert isinstance(msgs[1], HumanMessage) and msgs[1].content == "Ada Lovelace"


@pytest.mark.asyncio
async def test_ask_user_resume_renders_form_values(monkeypatch):
    """A structured form submission ({"form_values": {...}}) is rendered to
    `label: answer` lines using the pending form spec, then stored as resume_text
    and the model-facing Q&A HumanMessage."""
    from agent_core.services.tools.ask_user import build_ask_user_form
    monkeypatch.setattr(
        "agent_core.graph.nodes.human_input.interrupt",
        lambda payload: {
            "tool_call_id": "call_1",
            "form_values": {"q1": "prod", "q2": "us-east"},
        },
    )
    node = HumanInputNode()
    form = build_ask_user_form(["Which env?", "Which region?"])
    state = {
        "messages": [HumanMessage(content="deploy the app", id="h1")],
        "pending_hitl": {
            "kind": "ask_user",
            "tool_call_id": "call_1",
            "question": "1. Which env?\n2. Which region?",
            "form": form,
            "status": "awaiting",
        },
    }

    result = await node(state, _config(), _runtime())

    rendered = (
        "**Submitted summary**\n\n"
        "- **Which env?:** prod\n"
        "- **Which region?:** us-east"
    )
    assert result["pending_hitl"]["status"] == "answered"
    assert result["pending_hitl"]["resume_text"] == rendered
    assert result["subgraph_entry_action"] == "resume"
    # Single source of truth: the same markdown flows to the HumanMessage
    # (LLM memory + UI display) and to ``resume_text`` (tool result).
    assert result["messages"][1].content == rendered


@pytest.mark.asyncio
async def test_ask_user_resume_renders_structured_field_values(monkeypatch):
    """Resume rendering handles the extended field types: select values are
    mapped to labels, toggle booleans render as Yes/No."""
    from agent_core.services.tools.ask_user import build_ask_user_form
    monkeypatch.setattr(
        "agent_core.graph.nodes.human_input.interrupt",
        lambda payload: {
            "tool_call_id": "call_1",
            "form_values": {"q1": "prod", "q2": True},
        },
    )
    node = HumanInputNode()
    form = build_ask_user_form(fields=[
        {"label": "Env", "type": "select", "options": ["Prod", "Staging"]},
        {"label": "Include archived?", "type": "toggle"},
    ])
    state = {
        "messages": [HumanMessage(content="deploy the app", id="h1")],
        "pending_hitl": {
            "kind": "ask_user",
            "tool_call_id": "call_1",
            "question": "1. Env\n2. Include archived?",
            "form": form,
            "status": "awaiting",
        },
    }

    result = await node(state, _config(), _runtime())

    rendered = (
        "**Submitted summary**\n\n"
        "- **Env:** Prod\n"
        "- **Include archived?:** Yes"
    )
    assert result["pending_hitl"]["resume_text"] == rendered
    assert result["messages"][1].content == rendered


@pytest.mark.asyncio
@pytest.mark.parametrize("raw_answer", ["", "   ", "\n\t "])
async def test_ask_user_resume_blank_answer_emits_no_message(monkeypatch, raw_answer):
    """An empty OR whitespace-only reply must not produce a blank HumanMessage
    (providers reject empty content) and must normalize pending_hitl_resume_text to
    "" so ExecuteMCPToolNode falls back to its "(no answer provided)" default
    instead of passing whitespace through (whitespace is truthy)."""
    monkeypatch.setattr(
        "agent_core.graph.nodes.human_input.interrupt",
        lambda payload: {"tool_call_id": "call_1", "answer": raw_answer},
    )
    node = HumanInputNode()
    state = {
        "messages": [HumanMessage(content="open a ticket", id="h1")],
        "pending_hitl": {
            "kind": "ask_user",
            "tool_call_id": "call_1",
            "question": "What's your name?",
            "status": "awaiting",
        },
    }

    result = await node(state, _config(), _runtime())

    assert "messages" not in result
    assert "hitl_log" not in result
    assert result["pending_hitl"]["resume_text"] == ""
    assert result["pending_hitl"]["status"] == "answered"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cancel_payload",
    [
        {"tool_call_id": "call_1", "message": "cancel"},
        {"tool_call_id": "call_1", "message": "Cancel"},
        {"tool_call_id": "call_1", "message": "  cancelled  "},
        {"tool_call_id": "call_1", "message": "canceled"},
        {"tool_call_id": "call_1", "action": "cancel"},
    ],
)
async def test_ask_user_resume_cancel_is_recorded_as_rejected(monkeypatch, cancel_payload):
    """A cancel resume (any accepted spelling of ``cancel`` on ``message`` or
    ``action``) is the user declining the request, like an approval-card Cancel:
    the record is ``rejected`` with no answer text, and the cancel is persisted
    into ``messages`` so the model still sees it on later turns."""
    monkeypatch.setattr(
        "agent_core.graph.nodes.human_input.interrupt",
        lambda payload: cancel_payload,
    )
    node = HumanInputNode()
    state = {
        "messages": [HumanMessage(content="open a ticket", id="h1")],
        "pending_hitl": {
            "kind": "ask_user",
            "tool_call_id": "call_1",
            "question": "What's your name?",
            "status": "awaiting",
        },
    }

    result = await node(state, _config(), _runtime())

    assert result["pending_hitl"]["status"] == "rejected"
    assert result["pending_hitl"]["resume_text"] == ""
    prompt, reply = result["messages"]
    assert prompt.content == "What's your name?"
    assert reply.content == _ASK_USER_CANCEL_SENTENCE


def test_is_cancel_resume_recognizes_accepted_shapes():
    """Direct check of the cancel detector — bare "cancel"/"canceled"/"cancelled"
    on ``message`` or ``action`` (case/whitespace insensitive) is a cancel;
    other text is not."""
    is_cancel = HumanInputNode._is_cancel_resume
    assert is_cancel({"message": "cancel"}) is True
    assert is_cancel({"message": " Cancelled "}) is True
    assert is_cancel({"action": "canceled"}) is True
    assert is_cancel({"message": "cancel my order"}) is False  # partial match
    assert is_cancel({"message": "no"}) is False
    assert is_cancel({"answer": "cancel"}) is False  # not on message/action
    assert is_cancel(None) is False


# ══════════════════════════════════════════════════════════════════════════
# 6. Escalation path binds NO tools at the post-execute model_node call.
#    Regression guard for the "ticket created but agent says it failed" bug
#    (trace 019ecfee): with the full skill tool surface still bound, the LLM
#    ignored the "Do NOT call the tool again" prompt and ran 4 KendraSearches
#    that drowned the success message in policy text.
# ══════════════════════════════════════════════════════════════════════════


class _FakeBedrockBase:
    """Stand-in for ``ChatBedrockConverse`` in tests — model_node's no-tools
    branch dispatches its structured-output mechanism on
    ``isinstance(llm, ChatBedrockConverse)`` (see ``_bind_no_tool_schema``),
    so a fake LLM must subclass this (with ``ChatBedrockConverse``
    monkeypatched to point at it) to exercise the Bedrock-native
    ``output_config``/``astream`` path rather than the generic
    ``with_structured_output`` fallback used for every other provider."""


@pytest.mark.asyncio
async def test_escalation_synthetic_drops_all_tools_in_model_node(monkeypatch):
    """When ``active_skill["_escalation_synthetic"]`` is set, model_node binds
    an empty toolset regardless of what is in ``skill_tool_configs``."""
    from agent_core.graph.nodes.model_node import ModelNode, _NoToolAnswer

    # model_node dispatches the no-tools structured-output mechanism on
    # isinstance(llm, ChatBedrockConverse) (see _bind_no_tool_schema) — the
    # fake must actually be recognized as one to exercise the Bedrock-native
    # output_config/astream path this test targets.
    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node.ChatBedrockConverse", _FakeBedrockBase
    )

    # Fake LLM that records what bind_tools was called with — and also
    # streams directly, since model_node skips bind_tools entirely when
    # ``tools=[]`` (see ``llm.bind_tools(tools) if tools else llm``). With an
    # empty toolset model_node instead calls ``llm.bind(output_config=...)``
    # and streams via astream_to_message (see model_node.py's no-tools
    # branch) — the fake's ``bind`` must support that call shape too.
    bind_called_with: list = []
    fake_answer = _NoToolAnswer(answer="Ticket INC0001 was created.")
    fake_response = AIMessage(content=fake_answer.model_dump_json())

    class _FakeBoundLLM:
        async def astream(self, _msgs, **_kwargs):
            yield fake_response

    class _FakeLLM(_FakeBedrockBase):
        async def astream(self, _msgs, **_kwargs):
            yield fake_response

        def bind_tools(self, tools):
            bind_called_with.append(list(tools or []))
            return self

        def bind(self, **_kwargs):
            return _FakeBoundLLM()

    fake_llm = _FakeLLM()

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node._model_cache",
        {"pops-bot": fake_llm},
    )

    # Loader that would happily return non-empty tools — the escalation-mode
    # guard must drop them BEFORE bind_tools.
    fake_tool = MagicMock()
    fake_tool.name = "create_incident"
    loader = MagicMock()
    loader.load_tools = AsyncMock(return_value=[fake_tool])
    loader.load_prompt_with_model = AsyncMock(return_value=("sys", fake_llm))

    node = ModelNode(loader=loader)
    state = {
        "active_skill": {
            "skill_id": "sk-1",
            "skill_name": "Kota",
            "system_prompt_name": "pops-bot",
            "_escalation_synthetic": True,
        },
        "current_skill_type": "action",
        "skill_tool_configs": [{"tool_id": "t1", "tool_name": "create_incident"}],
        "skill_messages": [SystemMessage(content="sys")],
        "iteration_count": 0,
        "question": "battery dead",
    }
    result = await node(state, {"configurable": {"__access_token": "tok"}}, _runtime())

    # model_node code: `llm.bind_tools(tools) if tools else llm`. With an
    # empty list this short-circuits past bind_tools entirely, so the
    # recorder stays empty — proving NO tools were bound to the LLM.
    assert bind_called_with == [], (
        "escalation path must skip tool binding at model_node — got "
        f"{bind_called_with!r}"
    )
    # The skill still iterates and emits the synthesised report normally.
    assert result["iteration_count"] == 1


@pytest.mark.asyncio
async def test_no_tools_structured_output_falls_back_on_parse_failure(monkeypatch):
    """When model_node's no-tools branch gets an unparseable structured
    response (not valid JSON for ``_NoToolAnswer``, or the stream itself
    raises), it must fall back to a plain apology ``AIMessage`` rather than
    propagating the failure — mirrors the hitl_gate.py/followup_check.py
    convention of degrading gracefully on structured-output parse errors."""
    from agent_core.graph.nodes.model_node import ModelNode, _NO_ANSWER_FALLBACK

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node.ChatBedrockConverse", _FakeBedrockBase
    )

    class _FakeBoundLLMParseFailure:
        async def astream(self, _msgs, **_kwargs):
            yield AIMessage(content="not valid json")

    class _FakeLLM(_FakeBedrockBase):
        def bind_tools(self, tools):
            raise AssertionError("bind_tools must not be called with an empty toolset")

        def bind(self, **_kwargs):
            return _FakeBoundLLMParseFailure()

    fake_llm = _FakeLLM()

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node._model_cache",
        {"pops-bot": fake_llm},
    )

    loader = MagicMock()
    loader.load_tools = AsyncMock(return_value=[])
    loader.load_prompt_with_model = AsyncMock(return_value=("sys", fake_llm))

    node = ModelNode(loader=loader)
    state = {
        "active_skill": {
            "skill_id": "sk-1",
            "skill_name": "People Team Knowledge",
            "system_prompt_name": "pops-bot",
        },
        "current_skill_type": "hybrid",
        "skill_tool_configs": [],
        "skill_messages": [SystemMessage(content="sys")],
        "iteration_count": 0,
        "question": "what are my benefits",
    }
    result = await node(state, {"configurable": {"__access_token": "tok"}}, _runtime())

    messages = result["skill_messages"]
    assert len(messages) == 1
    assert messages[0].content == _NO_ANSWER_FALLBACK
    assert not messages[0].tool_calls
    assert result["iteration_count"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("empty_answer", ["", "   ", "\n", "...", "…", " - "])
async def test_no_tools_empty_structured_answer_falls_back(monkeypatch, empty_answer):
    """An answer with no text is valid JSON for ``_NoToolAnswer``, but it must
    use the apology fallback so collect_result marks the skill as an error."""
    from agent_core.graph.nodes.model_node import (
        ModelNode,
        _NO_ANSWER_FALLBACK,
        _NoToolAnswer,
    )

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node.ChatBedrockConverse", _FakeBedrockBase
    )

    class _FakeBoundLLMEmpty:
        async def astream(self, _msgs, **_kwargs):
            yield AIMessage(content=_NoToolAnswer(answer=empty_answer).model_dump_json())

    class _FakeLLM(_FakeBedrockBase):
        def bind(self, **_kwargs):
            return _FakeBoundLLMEmpty()

    fake_llm = _FakeLLM()
    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node._model_cache",
        {"pops-bot": fake_llm},
    )

    loader = MagicMock()
    loader.load_tools = AsyncMock(return_value=[])
    loader.load_prompt_with_model = AsyncMock(return_value=("sys", fake_llm))

    node = ModelNode(loader=loader)
    state = {
        "active_skill": {
            "skill_id": "sk-1",
            "skill_name": "People Team Knowledge",
            "system_prompt_name": "pops-bot",
        },
        "current_skill_type": "hybrid",
        "skill_tool_configs": [],
        "skill_messages": [SystemMessage(content="sys")],
        "iteration_count": 0,
        "question": "what are my benefits",
    }
    result = await node(state, {"configurable": {"__access_token": "tok"}}, _runtime())

    messages = result["skill_messages"]
    assert len(messages) == 1
    assert messages[0].content == _NO_ANSWER_FALLBACK


_THINKING_ON = {"thinking": {"type": "adaptive"}, "output_config": {"effort": "medium"}}


def _scripted_bedrock_llm(answers, *, thinking_fields=None):
    """Fake Bedrock LLM that returns one scripted raw text per call to ``bind``.

    It records the ``bind`` kwargs of each call, so a test can check which
    attempt turned thinking off.
    """
    binds: list[dict] = []
    queue = list(answers)

    class _Bound:
        def __init__(self, text):
            self._text = text

        async def astream(self, _msgs, **_kwargs):
            yield AIMessage(content=self._text)

    class _FakeLLM(_FakeBedrockBase):
        additional_model_request_fields = thinking_fields

        def bind(self, **kwargs):
            binds.append(kwargs)
            return _Bound(queue.pop(0))

    return _FakeLLM(), binds


def _answer_json(text):
    from agent_core.graph.nodes.model_node import _NoToolAnswer

    return _NoToolAnswer(answer=text).model_dump_json()


async def _run_no_tools_node(monkeypatch, fake_llm):
    from agent_core.graph.nodes.model_node import ModelNode

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node.ChatBedrockConverse", _FakeBedrockBase
    )
    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node._model_cache",
        {"pops-bot": fake_llm},
    )
    loader = MagicMock()
    loader.load_tools = AsyncMock(return_value=[])
    loader.load_prompt_with_model = AsyncMock(return_value=("sys", fake_llm))
    state = {
        "active_skill": {
            "skill_id": "sk-1",
            "skill_name": "People Team Knowledge",
            "system_prompt_name": "pops-bot",
        },
        "current_skill_type": "hybrid",
        "skill_tool_configs": [],
        "skill_messages": [SystemMessage(content="sys")],
        "iteration_count": 0,
        "question": "what are my benefits",
    }
    return await ModelNode(loader=loader)(
        state, {"configurable": {"__access_token": "tok"}}, _runtime()
    )


def _thinking_disabled(bind_kwargs):
    fields = bind_kwargs.get("additional_model_request_fields") or {}
    return fields.get("thinking") == {"type": "disabled"}


@pytest.mark.asyncio
async def test_no_tools_placeholder_answer_retries_with_same_settings(monkeypatch):
    """The first retry after a placeholder answer keeps adaptive thinking on."""
    fake_llm, binds = _scripted_bedrock_llm(
        [_answer_json("..."), _answer_json("Real answer.")], thinking_fields=_THINKING_ON
    )
    result = await _run_no_tools_node(monkeypatch, fake_llm)

    assert result["skill_messages"][0].content == "Real answer."
    assert len(binds) == 2
    assert not any(_thinking_disabled(b) for b in binds)


@pytest.mark.asyncio
async def test_no_tools_second_bad_answer_retries_with_thinking_disabled(monkeypatch):
    """After two unusable answers, the last attempt turns thinking off."""
    fake_llm, binds = _scripted_bedrock_llm(
        [_answer_json("..."), _answer_json(""), _answer_json("Answer without thinking.")],
        thinking_fields=_THINKING_ON,
    )
    result = await _run_no_tools_node(monkeypatch, fake_llm)

    assert result["skill_messages"][0].content == "Answer without thinking."
    assert [_thinking_disabled(b) for b in binds] == [False, False, True]
    assert all(b["output_config"] for b in binds)


@pytest.mark.asyncio
async def test_no_tools_falls_back_after_all_attempts_fail(monkeypatch):
    """Three unusable answers in a row use the apology fallback."""
    from agent_core.graph.nodes.model_node import _NO_ANSWER_FALLBACK

    fake_llm, binds = _scripted_bedrock_llm(
        [_answer_json("..."), "not json", _answer_json("…")], thinking_fields=_THINKING_ON
    )
    result = await _run_no_tools_node(monkeypatch, fake_llm)

    assert result["skill_messages"][0].content == _NO_ANSWER_FALLBACK
    assert len(binds) == 3


@pytest.mark.asyncio
async def test_no_tools_without_thinking_skips_the_thinking_disabled_attempt(monkeypatch):
    """With thinking off, there is no thinking-off attempt: two attempts, then fallback."""
    from agent_core.graph.nodes.model_node import _NO_ANSWER_FALLBACK

    fake_llm, binds = _scripted_bedrock_llm(
        [_answer_json("..."), _answer_json("...")], thinking_fields=None
    )
    result = await _run_no_tools_node(monkeypatch, fake_llm)

    assert result["skill_messages"][0].content == _NO_ANSWER_FALLBACK
    assert len(binds) == 2
    assert not any(_thinking_disabled(b) for b in binds)


@pytest.mark.asyncio
async def test_no_tools_good_first_answer_makes_one_call(monkeypatch):
    fake_llm, binds = _scripted_bedrock_llm([_answer_json("Fine.")], thinking_fields=_THINKING_ON)
    result = await _run_no_tools_node(monkeypatch, fake_llm)

    assert result["skill_messages"][0].content == "Fine."
    assert len(binds) == 1


# BTGAI-4209: with adaptive thinking, the model sometimes writes a literal `}`
# inside the answer string where it tries to end the JSON or start a new
# paragraph. The JSON stays valid, so these must be caught as unusable.
_LOOPING_ANSWER = (
    "No, they are distinct categories. Here is how they differ:}"
    "No, they are not the same thing.}"
    "No, they are different. Here is the distinction from my knowledge base: {"
)
_BRACE_FOR_NEWLINE_ANSWER = (
    "There are two enrollment windows each year.}Here are the key details:}}"
    "- **Contribution:** 1%-15% of eligible pay}- **Discount:** at least 15%"
)


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_answer", [_LOOPING_ANSWER, _BRACE_FOR_NEWLINE_ANSWER])
async def test_no_tools_stray_closing_brace_answer_retries(monkeypatch, bad_answer):
    fake_llm, binds = _scripted_bedrock_llm(
        [_answer_json(bad_answer), _answer_json("Real answer.")], thinking_fields=_THINKING_ON
    )
    result = await _run_no_tools_node(monkeypatch, fake_llm)

    assert result["skill_messages"][0].content == "Real answer."
    assert len(binds) == 2


@pytest.mark.asyncio
async def test_no_tools_balanced_braces_answer_is_kept(monkeypatch):
    """Braces in a real answer, such as an Okta expression, are not a stray brace."""
    answer = "Use the expression ${user.login} in the attribute mapping."
    fake_llm, binds = _scripted_bedrock_llm([_answer_json(answer)], thinking_fields=_THINKING_ON)
    result = await _run_no_tools_node(monkeypatch, fake_llm)

    assert result["skill_messages"][0].content == answer
    assert len(binds) == 1


@pytest.mark.asyncio
async def test_no_tools_stream_error_is_not_retried(monkeypatch):
    """A transport error is not an unusable answer, so it goes to the fallback at once."""
    from agent_core.graph.nodes.model_node import _NO_ANSWER_FALLBACK

    calls = []

    class _Bound:
        async def astream(self, _msgs, **_kwargs):
            calls.append(1)
            raise RuntimeError("ReadTimeoutError")
            yield  # pragma: no cover - makes this an async generator

    class _FakeLLM(_FakeBedrockBase):
        additional_model_request_fields = _THINKING_ON

        def bind(self, **_kwargs):
            return _Bound()

    result = await _run_no_tools_node(monkeypatch, _FakeLLM())

    assert result["skill_messages"][0].content == _NO_ANSWER_FALLBACK
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_no_tools_non_bedrock_retries_without_thinking_attempt(monkeypatch):
    """A non-Bedrock LLM gets two attempts. It has no thinking setting to turn off."""
    from agent_core.graph.nodes.model_node import _NoToolAnswer

    results = [
        {"raw": AIMessage(content=""), "parsed": _NoToolAnswer(answer="..."), "parsing_error": None},
        {"raw": AIMessage(content=""), "parsed": _NoToolAnswer(answer="Second try."), "parsing_error": None},
    ]
    structured_calls = []

    class _Structured:
        async def ainvoke(self, _msgs):
            return results.pop(0)

    class _NonBedrockLLM:
        def with_structured_output(self, schema, **kwargs):
            structured_calls.append(kwargs)
            return _Structured()

    result = await _run_no_tools_node(monkeypatch, _NonBedrockLLM())

    assert result["skill_messages"][0].content == "Second try."
    assert len(structured_calls) == 2


def test_bind_no_tool_schema_disable_thinking_overrides_client_thinking():
    """The per-call field must override the client's adaptive-thinking field.

    This uses the real ChatBedrockConverse request builder, so it fails if
    langchain_aws stops merging per-call fields over the client fields.
    """
    import boto3
    from langchain_aws import ChatBedrockConverse

    from agent_core.graph.nodes.model_node import _NO_TOOL_OUTPUT_CONFIG, _bind_no_tool_schema

    llm = ChatBedrockConverse(
        # Explicit credentials skip AWS credential discovery. No request is sent.
        client=boto3.client(
            "bedrock-runtime",
            region_name="us-west-2",
            aws_access_key_id="testing",
            aws_secret_access_key="testing",
        ),
        model="us.anthropic.claude-sonnet-4-6",
        max_tokens=4096,
        additional_model_request_fields=_THINKING_ON,
    )
    bound = _bind_no_tool_schema(llm, disable_thinking=True)
    extra = dict(bound.kwargs)
    params = llm._converse_params(
        stop=None,
        additionalModelRequestFields=extra.pop("additional_model_request_fields"),
        outputConfig=extra.pop("output_config"),
    )

    assert params["additionalModelRequestFields"]["thinking"] == {"type": "disabled"}
    assert params["outputConfig"] == _NO_TOOL_OUTPUT_CONFIG


def test_no_tool_answer_schema_forbids_straight_double_quotes():
    """Bedrock constrained decoding ends the JSON string at an unescaped
    double quote, which silently truncates the answer. The schema description
    is the only guard, so it must keep the instruction."""
    from agent_core.graph.nodes.model_node import _NO_TOOL_ANSWER_SCHEMA

    description = _NO_TOOL_ANSWER_SCHEMA["properties"]["answer"]["description"]
    assert "Do not use the straight double-quote character" in description


@pytest.mark.asyncio
async def test_no_tools_falls_back_when_bind_or_stream_raises(monkeypatch):
    """A failure raised by ``llm.bind(...)`` itself (e.g. a provider rejecting
    the output_config) must land on the same apology fallback as a streaming
    or parse failure — construction and invocation share one try/except in
    model_node's no-tools branch, so neither can escape ungracefully."""
    from agent_core.graph.nodes.model_node import ModelNode, _NO_ANSWER_FALLBACK

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node.ChatBedrockConverse", _FakeBedrockBase
    )

    class _FakeLLM(_FakeBedrockBase):
        def bind_tools(self, tools):
            raise AssertionError("bind_tools must not be called with an empty toolset")

        def bind(self, **_kwargs):
            raise RuntimeError("provider rejected output_config")

    fake_llm = _FakeLLM()

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node._model_cache",
        {"pops-bot": fake_llm},
    )

    loader = MagicMock()
    loader.load_tools = AsyncMock(return_value=[])
    loader.load_prompt_with_model = AsyncMock(return_value=("sys", fake_llm))

    node = ModelNode(loader=loader)
    state = {
        "active_skill": {
            "skill_id": "sk-1",
            "skill_name": "People Team Knowledge",
            "system_prompt_name": "pops-bot",
        },
        "current_skill_type": "hybrid",
        "skill_tool_configs": [],
        "skill_messages": [SystemMessage(content="sys")],
        "iteration_count": 0,
        "question": "what are my benefits",
    }
    result = await node(state, {"configurable": {"__access_token": "tok"}}, _runtime())

    messages = result["skill_messages"]
    assert len(messages) == 1
    assert messages[0].content == _NO_ANSWER_FALLBACK
    assert not messages[0].tool_calls
    assert result["iteration_count"] == 1


def test_no_tool_answer_fallback_is_classified_as_error_by_collect_result():
    """model_node's no-tools apology fallback (_NO_ANSWER_FALLBACK) must trip
    CollectResultNode's text-based error heuristic, not read as a normal
    successful answer. CollectResultNode has no other signal for this failure
    — it classifies purely from the answer text (`startswith("Error")` or
    `"unable to complete" in answer.lower()`) — so if the fallback string
    ever drifts to no longer match, a genuine provider/parse failure would
    silently report skill_status="success" and postprocess would route the
    turn as "resolved" instead of "escalated". Regression guard for a review
    finding on exactly this gap."""
    from agent_core.graph.nodes.model_node import _NO_ANSWER_FALLBACK
    from agent_core.graph.skill_subgraph import CollectResultNode
    import asyncio

    node = CollectResultNode()
    state = {
        "skill_messages": [
            SystemMessage(content="sys"),
            AIMessage(content=_NO_ANSWER_FALLBACK),
        ],
        "is_fast_path": True,
    }
    result = asyncio.run(node(state))

    assert result["skill_status"] == "error"
    assert result["final_answer"] == _NO_ANSWER_FALLBACK


@pytest.mark.asyncio
async def test_no_tools_override_injected_only_when_toolset_is_empty(monkeypatch):
    """The "## No Live Lookup This Turn" system-prompt override must appear
    exactly once when model_node binds zero tools, and never when real tools
    are bound — a stale/dropped injection here would silently reopen the
    stalling-prose regression the override exists to prevent."""
    from agent_core.graph.nodes.model_node import ModelNode

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node.ChatBedrockConverse", _FakeBedrockBase
    )

    captured: dict = {}

    class _FakeBoundLLM:
        def __init__(self, content):
            self._content = content

        async def astream(self, msgs, **_kwargs):
            captured["invoke_messages"] = msgs
            yield AIMessage(content=self._content)

    class _FakeLLM(_FakeBedrockBase):
        def bind_tools(self, _tools):
            return _FakeBoundLLM("ok")

        def bind(self, **_kwargs):
            from agent_core.graph.nodes.model_node import _NoToolAnswer
            return _FakeBoundLLM(_NoToolAnswer(answer="ok").model_dump_json())

    def _make_state(tool_configs, tools):
        return {
            "active_skill": {
                "skill_id": "sk-1",
                "skill_name": "People Team Knowledge",
                "system_prompt_name": "pops-bot",
            },
            "current_skill_type": "hybrid" if not tools else "action",
            "skill_tool_configs": tool_configs,
            "skill_messages": [SystemMessage(content="sys")],
            "iteration_count": 0,
            "question": "what are my benefits",
        }

    fake_llm = _FakeLLM()
    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node._model_cache",
        {"pops-bot": fake_llm},
    )

    # No tools bound (hybrid skill) — override must be present exactly once.
    loader = MagicMock()
    loader.load_tools = AsyncMock(return_value=[])
    loader.load_prompt_with_model = AsyncMock(return_value=("sys", fake_llm))
    node = ModelNode(loader=loader)
    await node(_make_state([], []), {"configurable": {"__access_token": "tok"}}, _runtime())
    sys_content = captured["invoke_messages"][0].content
    assert sys_content.count("No Live Lookup This Turn") == 1

    # Tools bound (action skill) — override must NOT be injected.
    fake_tool = MagicMock()
    fake_tool.name = "create_incident"
    loader2 = MagicMock()
    loader2.load_tools = AsyncMock(return_value=[fake_tool])
    loader2.load_prompt_with_model = AsyncMock(return_value=("sys", fake_llm))
    node2 = ModelNode(loader=loader2)
    await node2(
        _make_state([{"tool_id": "t1", "tool_name": "create_incident"}], [fake_tool]),
        {"configurable": {"__access_token": "tok"}},
        _runtime(),
    )
    sys_content2 = captured["invoke_messages"][0].content
    assert "No Live Lookup This Turn" not in sys_content2


@pytest.mark.asyncio
async def test_no_tools_uses_with_structured_output_for_non_bedrock_llm(monkeypatch):
    """A skill whose LangSmith-pulled model is NOT ChatBedrockConverse (e.g.
    ChatOpenAI) must go through that provider's own
    with_structured_output(..., method="json_schema", include_raw=True) —
    Bedrock's output_config is not a real request parameter for other
    providers and would otherwise be forwarded straight into an unsupported
    API call. Regression guard for two review findings: (1) passing
    output_config via bind() on a non-Bedrock LLM broke every
    hybrid/escalation answer for that provider, and (2) omitting an explicit
    method="json_schema" left the constraint dependent on each provider's
    default, which can resolve to tool-calling instead of a schema-only
    response."""
    from agent_core.graph.nodes.model_node import ModelNode, _NoToolAnswer

    bind_called_with: list = []

    class _FakeNonBedrockLLM:
        """Deliberately does NOT subclass ChatBedrockConverse (or its test
        stand-in) — represents any other provider, e.g. ChatOpenAI."""

        def bind_tools(self, tools):
            raise AssertionError("bind_tools must not be called with an empty toolset")

        def bind(self, **kwargs):
            bind_called_with.append(kwargs)
            raise AssertionError(
                "must not call bind(output_config=...) on a non-Bedrock LLM"
            )

        def with_structured_output(self, schema, **kwargs):
            assert schema is _NoToolAnswer
            assert kwargs.get("method") == "json_schema"
            assert kwargs.get("include_raw") is True

            class _Structured:
                async def ainvoke(self, _msgs):
                    return {
                        "raw": AIMessage(content='{"answer": "ok from openai"}'),
                        "parsed": _NoToolAnswer(answer="ok from openai"),
                        "parsing_error": None,
                    }
            return _Structured()

    fake_llm = _FakeNonBedrockLLM()

    monkeypatch.setattr(
        "agent_core.graph.nodes.model_node._model_cache",
        {"pops-bot": fake_llm},
    )

    loader = MagicMock()
    loader.load_tools = AsyncMock(return_value=[])
    loader.load_prompt_with_model = AsyncMock(return_value=("sys", fake_llm))

    node = ModelNode(loader=loader)
    state = {
        "active_skill": {
            "skill_id": "sk-1",
            "skill_name": "People Team Knowledge",
            "system_prompt_name": "pops-bot",
        },
        "current_skill_type": "hybrid",
        "skill_tool_configs": [],
        "skill_messages": [SystemMessage(content="sys")],
        "iteration_count": 0,
        "question": "what are my benefits",
    }
    result = await node(state, {"configurable": {"__access_token": "tok"}}, _runtime())

    assert bind_called_with == [], "must not attempt Bedrock's output_config bind on a non-Bedrock LLM"
    messages = result["skill_messages"]
    assert len(messages) == 1
    assert messages[0].content == "ok from openai"
    assert not messages[0].tool_calls


# ══════════════════════════════════════════════════════════════════════════
# 7. clarification resume — decision-free handoff to followup_check
#    Regression guard for the "off-topic reply to a clarifying question gets
#    concatenated onto the pending request and routed to the prior skill" bug.
#    `_handle_clarification` used to decide the route itself with two
#    heuristics that were both wrong on short replies: `is_topic_change`
#    (returns False unconditionally below _TOPIC_CHANGE_MIN_WORDS) and
#    `f"{origin} {reply}"` concatenation. It now makes NO decision — it hands
#    the Q&A to followup_check via `clarification_context` and lets the
#    resolver LLM classify the reply in context.
# ══════════════════════════════════════════════════════════════════════════


def _clarification_state(**overrides) -> dict:
    state = {
        "messages": [HumanMessage(content="I need to book travel", id="h1")],
        "pending_hitl": {
            "kind": "clarification",
            "status": "awaiting",
            "question": "Which city are you flying to?",
            "origin_question": "I need to book travel",
        },
    }
    state.update(overrides)
    return state


def _patch_interrupt(monkeypatch, payload):
    monkeypatch.setattr(
        "agent_core.graph.nodes.human_input.interrupt",
        lambda _payload: payload,
    )


@pytest.mark.asyncio
async def test_clarification_resume_hands_off_typed_context(monkeypatch):
    """The resume records the reply as the live `question`, publishes the Q&A on
    `clarification_context` for followup_check, and clears both `pending_hitl`
    and `resolved_request` so no stale merged value wins at intent_check."""
    from agent_core.graph.state import _CLEAR
    _patch_interrupt(monkeypatch, {"message": "Mexico City"})
    node = HumanInputNode()

    result = await node(_clarification_state(), _config(), _runtime())

    assert result["pending_hitl"] is _CLEAR
    assert result["resolved_request"] is _CLEAR
    assert result["question"] == "Mexico City"
    assert result["clarification_context"] == {
        "question": "Which city are you flying to?",
        "reply": "Mexico City",
        "origin_question": "I need to book travel",
        "attempt_count": 1,
    }
    # The Q&A goes to model-facing `messages`, NOT the display-only hitl_log:
    # `question`/`clarification_context` only resolve the CURRENT turn, so
    # without this a later turn ("what city did I say?") had nothing to read.
    # Same channel ask_user has always used.
    assert "hitl_log" not in result
    assert [type(m).__name__ for m in result["messages"]] == [
        "AIMessage", "HumanMessage",
    ]
    assert result["messages"][0].content == "Which city are you flying to?"
    assert result["messages"][1].content == "Mexico City"


@pytest.mark.asyncio
async def test_clarification_resume_does_not_concatenate_off_topic_reply(monkeypatch):
    """THE BUG. A short off-topic reply ("who is dex", 3 words) must reach
    followup_check verbatim.

    Previously `is_topic_change` returned False for anything under
    _TOPIC_CHANGE_MIN_WORDS words, so this fell to the merge branch and became
    "I need to book travel who is dex" — routed straight back to the travel
    skill. The reply must now arrive unmodified, with no resolved_request, so
    the resolver can classify it as new_topic.
    """
    from agent_core.graph.state import _CLEAR
    _patch_interrupt(monkeypatch, {"message": "who is dex"})
    node = HumanInputNode()

    result = await node(_clarification_state(), _config(), _runtime())

    assert result["question"] == "who is dex"
    assert "I need to book travel" not in result["question"]
    assert result["resolved_request"] is _CLEAR
    # origin_question is still carried — followup_check needs it to anchor
    # `original_query` — it just no longer gets glued onto the reply.
    assert result["clarification_context"]["origin_question"] == "I need to book travel"


@pytest.mark.asyncio
@pytest.mark.parametrize("prior_ctx,expected", [
    (None, 1),
    ({"attempt_count": 1}, 2),
    ({"attempt_count": 4}, 5),
    # Garbage prior values must not crash the resume; they restart the count.
    ({"attempt_count": None}, 1),
    ({"attempt_count": "two"}, 1),
    ({}, 1),
    ("not-a-dict", 1),
])
async def test_clarification_resume_advances_attempt_count(monkeypatch, prior_ctx, expected):
    """attempt_count is incremented once per ANSWERED pause (proof the loop
    actually went around), and tolerates a malformed prior value. followup_check
    reads it to stop clarifying at MAX_CLARIFY_ATTEMPTS."""
    _patch_interrupt(monkeypatch, {"message": "Mexico City"})
    node = HumanInputNode()

    result = await node(
        _clarification_state(clarification_context=prior_ctx), _config(), _runtime())

    assert result["clarification_context"]["attempt_count"] == expected


@pytest.mark.asyncio
async def test_clarification_resume_preserves_dissatisfaction_context(monkeypatch):
    """A dissatisfaction clarifier's resume must NOT clear
    `dissatisfaction_context` — followup_check owns that lifecycle, and clearing
    it here would reset the escalation counter every time the user answers."""
    _patch_interrupt(monkeypatch, {"message": "the PTO accrual rate"})
    node = HumanInputNode()

    result = await node(_clarification_state(
        dissatisfaction_context={"attempt_count": 2, "original_query": "PTO?"},
    ), _config(), _runtime())

    assert "dissatisfaction_context" not in result


@pytest.mark.asyncio
async def test_clarification_resume_renders_form_values(monkeypatch):
    """A form-backed clarifier submission is rendered through the form spec, so
    `question` is clean "label: answer" text rather than a raw dict dump."""
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(["Which city?", "Which class?"])
    _patch_interrupt(monkeypatch, {"form_values": {"q1": "Mexico City", "q2": "business"}})
    node = HumanInputNode()

    result = await node(_clarification_state(**{
        "pending_hitl": {
            "kind": "clarification",
            "status": "awaiting",
            "question": "1. Which city?\n2. Which class?",
            "origin_question": "I need to book travel",
            "form": form,
        },
    }), _config(), _runtime())

    rendered = (
        "**Submitted summary**\n\n"
        "- **Which city?:** Mexico City\n"
        "- **Which class?:** business"
    )
    assert result["question"] == rendered
    assert result["clarification_context"]["reply"] == rendered
    # The same flattened markdown is what the model sees on later turns.
    assert result["messages"][1].content == rendered


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", [
    {"message": ""},
    {"message": "   "},
    # Every field left blank → render_form_answers returns "".
    {"form_values": {"q1": "", "q2": ""}},
])
async def test_clarification_blank_reply_emits_no_message(monkeypatch, raw):
    """A blank or cancelled clarification must not write an empty HumanMessage —
    providers reject empty content blocks. Mirrors the same guard in
    _handle_ask_user."""
    from agent_core.services.tools.ask_user import build_ask_user_form
    _patch_interrupt(monkeypatch, raw)
    node = HumanInputNode()

    result = await node(_clarification_state(**{
        "pending_hitl": {
            "kind": "clarification",
            "status": "awaiting",
            "question": "Which city are you flying to?",
            "origin_question": "I need to book travel",
            "form": build_ask_user_form(["Which city?", "Which class?"]),
        },
    }), _config(), _runtime())

    assert "messages" not in result
    assert result["question"] == ""


# ── after_human_input — the edge this change lands on ──────────────────────


def test_after_human_input_clarification_routes_to_followup_check():
    """A clarification resume is re-classified, not routed blind. Keys off
    `clarification_context` because HumanInputNode clears `pending_hitl` in the
    same super-step, so the record is already gone here."""
    from agent_core.graph.graph_builder import after_human_input
    assert after_human_input({
        "clarification_context": {"question": "Which city?", "reply": "Mexico City"},
    }) == "followup_check"


def test_after_human_input_tool_bound_resume_wins_over_clarification_context():
    """Ordering guard: a later ask_user/tool_approval pause in the SAME turn must
    still re-enter the subgraph even though `clarification_context` is set from
    the earlier clarification in that turn (it is per-turn state, cleared only at
    the next setup)."""
    from agent_core.graph.graph_builder import after_human_input
    assert after_human_input({
        "clarification_context": {"question": "Which city?", "reply": "Mexico City"},
        "pending_hitl": {
            "kind": "ask_user",
            "tool_call_id": "call_1",
            "status": "answered",
        },
    }) == "skill_execution"


@pytest.mark.parametrize("status", [
    "approved", "auto_approved", "rejected", "responded", "answered",
])
def test_after_human_input_terminal_tool_statuses_resume_subgraph(status):
    from agent_core.graph.graph_builder import after_human_input
    assert after_human_input({
        "pending_hitl": {"tool_call_id": "call_1", "status": status},
    }) == "skill_execution"


@pytest.mark.parametrize("state", [
    {},
    # Cleared record, no clarification_context: unrecognised kind. Must still
    # make forward progress rather than dead-ending.
    {"pending_hitl": None},
    # Terminal status but no tool_call_id → not tool-bound.
    {"pending_hitl": {"status": "answered"}},
])
def test_after_human_input_defaults_to_intent_check(state):
    from agent_core.graph.graph_builder import after_human_input
    assert after_human_input(state) == "intent_check"


def test_per_turn_reset_clears_clarification_context():
    """A genuinely new turn must never inherit a stale clarification. `setup`
    does not re-run on a resume (a resume is a Command, not a new turn), which is
    exactly why the field is safe to read in followup_check."""
    from agent_core.graph.state import _CLEAR
    assert default_per_turn_state()["clarification_context"] is _CLEAR


# ══════════════════════════════════════════════════════════════════════════
# 8. tool_approval — the decision must survive into the NEXT turn
#
#    THE BUG. ExecuteMCPToolNode tells the model "you rejected this action, do
#    not retry" — but that lands in `skill_messages`, which
#    default_per_turn_state() wipes. `hitl_log` is display-only and never
#    replayed to an LLM. So on the next turn the model had no record of the
#    rejection and could re-propose the very action the user just declined.
#    Fix: _handle_tool_approval also writes the exchange into model-facing
#    `messages`, tagged so the API does not double-render it against the
#    hitl_log-derived approval card.
# ══════════════════════════════════════════════════════════════════════════


def _approval_state(**overrides) -> dict:
    state = {
        "messages": [HumanMessage(content="open a ticket for my laptop", id="h1")],
        "pending_hitl": {
            "kind": "tool_approval",
            "status": "awaiting",
            "tool_call_id": "call_1",
            "tool_name": "create_ticket",
            "tool_args": {"user_message": "Create ServiceNow ticket for laptop"},
            "decisions": ["approve", "reject"],
        },
    }
    state.update(overrides)
    return state


@pytest.mark.asyncio
async def test_tool_approval_reject_persists_decision_into_messages(monkeypatch):
    """A bare Cancel click must land in `messages` as a self-describing line, so
    a later turn's conversation_history() replay shows the model it was declined."""
    _patch_interrupt(monkeypatch, {"tool_call_id": "call_1", "message": "cancel"})
    node = HumanInputNode()

    result = await node(_approval_state(), _config(), _runtime())

    assert result["pending_hitl"]["status"] == "rejected"
    msgs = result["messages"]
    assert len(msgs) == 2
    # The prompt the user saw, then what their click meant — spelled out, because
    # a lone "Cancel" replayed a turn later does not read as a refusal.
    assert isinstance(msgs[0], AIMessage)
    assert "approval" in msgs[0].content.lower()
    assert isinstance(msgs[1], HumanMessage)
    assert msgs[1].content == "Cancel — I did not approve this action."
    # messages is now the ONLY channel — the display-only hitl_log is not written.
    assert "hitl_log" not in result


@pytest.mark.asyncio
async def test_tool_approval_approve_persists_decision_into_messages(monkeypatch):
    _patch_interrupt(monkeypatch, {"tool_call_id": "call_1", "message": "submit"})
    node = HumanInputNode()

    result = await node(_approval_state(), _config(), _runtime())

    assert result["pending_hitl"]["status"] == "approved"
    assert result["messages"][1].content == "Submit — I approved this action."


@pytest.mark.asyncio
async def test_tool_approval_typed_reason_is_carried_verbatim(monkeypatch):
    """A typed reason is the user's own words and already self-explanatory — it
    must not be replaced by the canned decision sentence."""
    _patch_interrupt(
        monkeypatch,
        {"tool_call_id": "call_1", "decision": "reject", "text": "wrong cost centre"},
    )
    node = HumanInputNode()

    result = await node(_approval_state(), _config(), _runtime())

    assert result["messages"][1].content == "wrong cost centre"


@pytest.mark.asyncio
@pytest.mark.parametrize("kind_state, reply, expected_prompt", [
    ("approval", {"tool_call_id": "call_1", "message": "cancel"}, "approval"),
    ("clarification", {"message": "Mexico City"}, "Which city"),
])
async def test_no_hitl_kind_writes_hitl_log(
    monkeypatch, kind_state, reply, expected_prompt,
):
    """All three kinds are messages-only now. hitl_log is display-only and never
    replayed to an LLM, and the frontend renders historical HITL turns as plain
    text regardless (Conversation.tsx suppresses the card unless the message is
    the live one) — so it bought no fidelity while losing the model's memory."""
    _patch_interrupt(monkeypatch, reply)
    node = HumanInputNode()
    state = _approval_state() if kind_state == "approval" else _clarification_state()

    result = await node(state, _config(), _runtime())

    assert "hitl_log" not in result
    assert expected_prompt.lower() in result["messages"][0].content.lower()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["tool_approval", "ask_user", "clarification"])
async def test_pre_pause_thinking_trail_lands_on_status_trail(monkeypatch, kind):
    """The pre-pause reasoning trail is snapshotted into pending_hitl by whichever
    node requested the pause (the run's step accumulator is keyed by run_id and
    resets on resume). It must be stamped onto the prompt message's
    response_metadata.status_trail — the field postprocess uses and the API
    already reads — or the trail disappears from history.

    ask_user is included because it NEVER had a trail: execute_mcp_tool did not
    snapshot one at all, so its exchanges rendered with no thinking steps.
    """
    trail = [{"node": "model_node", "text": "Checking the ticket system..."}]
    if kind == "tool_approval":
        state = _approval_state()
        payload = {"tool_call_id": "call_1", "message": "cancel"}
    elif kind == "ask_user":
        state = {
            "messages": [HumanMessage(content="open a ticket", id="h1")],
            "pending_hitl": {
                "kind": "ask_user",
                "tool_call_id": "call_1",
                "question": "What's the asset tag?",
                "status": "awaiting",
            },
        }
        payload = {"tool_call_id": "call_1", "answer": "AST-42"}
    else:
        state = _clarification_state()
        payload = {"message": "Mexico City"}
    state["pending_hitl"]["thinking_steps"] = trail

    _patch_interrupt(monkeypatch, payload)
    result = await HumanInputNode()(state, _config(), _runtime())

    assert result["messages"][0].response_metadata["status_trail"] == trail
    # The reply carries no trail — replies don't reason.
    assert not result["messages"][1].response_metadata.get("status_trail")


@pytest.mark.asyncio
async def test_ask_user_interception_snapshots_thinking_trail(monkeypatch):
    """execute_mcp_tool must snapshot the trail when it intercepts ask_user, the
    way hitl_gate and followup_check already do for their own pauses. Without
    this the trail is unrecoverable once the run resumes under a new run_id."""
    monkeypatch.setattr(
        "agent_core.graph.nodes.execute_mcp_tool.get_all_thinking_steps",
        lambda: [{"node": "model_node", "text": "Need the asset tag..."}],
    )
    node, _tool = _make_exec_node()
    ai = AIMessage(
        content="",
        tool_calls=[{
            "id": "call_1",
            "name": "ask_user",
            "args": {"questions": ["What's the asset tag?"]},
        }],
    )
    state = {"skill_messages": [ai], "active_skill": {}, "question": "open a ticket"}

    result = await node(state, _config(), _runtime())

    pending = result["pending_hitl"]
    assert pending["kind"] == "ask_user"
    assert pending["thinking_steps"] == [
        {"node": "model_node", "text": "Need the asset tag..."}
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["ask_user", "clarification"])
async def test_structured_form_survives_and_flattens_to_labels(monkeypatch, kind):
    """The messages-only switch must not disturb rich forms.

    While PENDING the form travels on the interrupt() payload with its
    component_types and select options intact — messages is not involved. Once
    SUBMITTED, render_form_answers flattens it to markdown, mapping option
    VALUES back to their LABELS ("mexico_city" -> "Mexico City") and joining
    multi_select picks. That flattened text is what reaches the model, so a
    dropdown answer is readable on later turns rather than a slug dump.
    """
    from agent_core.services.tools.ask_user import build_ask_user_form
    fields = [
        {"type": "select", "label": "Destination", "options": ["Mexico City", "Bengaluru"]},
        {"type": "multi_select", "label": "Add-ons", "options": ["Extra bag", "Lounge"]},
        {"type": "toggle", "label": "Checked bags?"},
        {"type": "date_picker", "label": "Depart on"},
    ]
    if kind == "ask_user":
        form = build_ask_user_form(fields=fields)
        pending = {"kind": "ask_user", "tool_call_id": "c1", "question": "trip details",
                   "form": form, "status": "awaiting"}
    else:
        form = build_ask_user_form(
            fields=fields, submit_label="Complete", submit_variant="secondary")
        pending = {"kind": "clarification", "question": "trip details",
                   "origin_question": "book travel", "form": form, "status": "awaiting"}

    captured: dict = {}

    def _fake_interrupt(payload):
        captured["payload"] = payload
        return {"tool_call_id": "c1", "form_values": {
            "q1": "mexico_city", "q2": ["extra_bag", "lounge"],
            "q3": True, "q4": "2026-11-02",
        }}

    monkeypatch.setattr(
        "agent_core.graph.nodes.human_input.interrupt", _fake_interrupt)
    state = {"messages": [HumanMessage(content="book travel", id="h1")],
             "pending_hitl": pending}

    result = await HumanInputNode()(state, _config(), _runtime())

    # Pending: the card still gets real widgets, not downgraded text inputs.
    wire = captured["payload"]["form"]["fields"]
    assert [f["component_type"] for f in wire] == [
        "select", "multi_select", "toggle", "date_picker"]
    assert [o["label"] for o in wire[0]["options"]] == ["Mexico City", "Bengaluru"]

    # Answered: values resolved to labels, multi_select joined, toggle humanized.
    assert result["messages"][1].content == (
        "**Submitted summary**\n\n"
        "- **Destination:** Mexico City\n"
        "- **Add-ons:** Extra bag, Lounge\n"
        "- **Checked bags?:** Yes\n"
        "- **Depart on:** 2026-11-02"
    )


@pytest.mark.asyncio
async def test_multi_question_ask_user_keeps_all_questions_in_prompt(monkeypatch):
    """A numbered multi-question prompt must reach `messages` intact, so a later
    turn can see WHICH questions were asked, not just the answers."""
    from agent_core.services.tools.ask_user import build_ask_user_form
    form = build_ask_user_form(questions=["Which city?", "Which class?", "Travel date?"])
    _patch_interrupt(monkeypatch, {"tool_call_id": "c1", "form_values": {
        "q1": "Mexico City", "q2": "business", "q3": "2026-11-02"}})
    state = {
        "messages": [HumanMessage(content="book travel", id="h1")],
        "pending_hitl": {
            "kind": "ask_user", "tool_call_id": "c1", "form": form, "status": "awaiting",
            "question": "1. Which city?\n2. Which class?\n3. Travel date?",
        },
    }

    result = await HumanInputNode()(state, _config(), _runtime())

    prompt = result["messages"][0].content
    for q in ("Which city?", "Which class?", "Travel date?"):
        assert q in prompt
    assert "- **Which city?:** Mexico City" in result["messages"][1].content


@pytest.mark.asyncio
@pytest.mark.parametrize("kind, expected", [
    ("tool_approval", "tool_approval"),
    ("ask_user", "ask_user"),
    ("clarification", "clarification"),
])
async def test_hitl_prompt_is_marked_so_clients_skip_answer_affordances(
    monkeypatch, kind, expected,
):
    """A resolved control prompt is persisted as a plain AIMessage, so without a
    marker the client renders it through the ordinary AI branch and hangs
    feedback (thumbs up/down) + copy controls off it — inviting ratings on
    "Before I proceed, I need your approval:" and polluting feedback data.
    response_metadata.hitl_kind is what the API surfaces for clients to skip it.
    The user's reply stays unmarked: a HumanMessage is already their own turn.
    """
    if kind == "clarification":
        state = _clarification_state()
        payload = {"message": "Mexico City"}
    elif kind == "ask_user":
        state = {
            "messages": [HumanMessage(content="open a ticket", id="h1")],
            "pending_hitl": {"kind": "ask_user", "tool_call_id": "call_1",
                             "question": "Asset tag?", "status": "awaiting"},
        }
        payload = {"tool_call_id": "call_1", "answer": "AST-42"}
    else:
        state = _approval_state()
        state["pending_hitl"]["kind"] = kind
        payload = {"tool_call_id": "call_1", "message": "cancel"}

    _patch_interrupt(monkeypatch, payload)
    result = await HumanInputNode()(state, _config(), _runtime())

    prompt, reply = result["messages"]
    assert prompt.response_metadata.get("hitl_kind") == expected
    assert not reply.response_metadata.get("hitl_kind")


@pytest.mark.asyncio
async def test_hitl_marker_coexists_with_thinking_trail(monkeypatch):
    """Both keys ride on the same response_metadata dict — adding the marker must
    not clobber the reasoning trail (or vice versa)."""
    trail = [{"node": "model_node", "text": "Checking..."}]
    state = _approval_state()
    state["pending_hitl"]["thinking_steps"] = trail
    _patch_interrupt(monkeypatch, {"tool_call_id": "call_1", "message": "cancel"})

    result = await HumanInputNode()(state, _config(), _runtime())

    meta = result["messages"][0].response_metadata
    assert meta["hitl_kind"] == "tool_approval"
    assert meta["status_trail"] == trail


# ══════════════════════════════════════════════════════════════════════════
# execute_mcp_tool — not-connected vs temporarily-unavailable classification
# ══════════════════════════════════════════════════════════════════════════


async def _run_with_failed_server(status):
    node, fake_tool = _make_exec_node()
    nc_entry = {
        "server_name": "servicenow",
        "connector_id": "servicenow",
        "not_connected": True,
        "not_connected_reason": "IDGW token exchange failed",
        "status": status,
    }
    message, success = await node._run_one(
        {"name": "create_ticket", "args": {}, "id": "call_1"},
        [fake_tool],
        {"skill_name": "s"},
        "cat",
        None,
        not_connected_map={"create_ticket": nc_entry},
    )
    fake_tool.ainvoke.assert_not_awaited()
    assert success is False
    return message.content


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [None, 404])
async def test_run_one_not_connected_asks_user_to_connect(status):
    content = await _run_with_failed_server(status)

    assert "Could you connect this application?" in content
    assert "temporarily unavailable" not in content


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [401, 403, 500, 503])
async def test_run_one_idgw_system_error_is_temporarily_unavailable(status):
    content = await _run_with_failed_server(status)

    assert "temporarily unavailable" in content
    assert "Could you connect this application?" not in content
