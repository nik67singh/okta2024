"""Client / traffic-type tagging in the agent (advisory log labels).

Covers: the run-create auth hook copying tags from thread metadata into
``configurable``; SetupNode binding them to the log context and returning them
in state; and ``ensure_request_context`` restoring them in a parallel branch.
"""
import os
from dataclasses import dataclass, field
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock

os.environ.setdefault("AUDIENCE", "test-audience")
os.environ.setdefault("ISSUER", "test-issuer")
os.environ.setdefault("JWKS_URI", "https://example.com/jwks")

import pytest
import structlog
from structlog.testing import capture_logs

import auth as auth_module
from observability import clear_context, ensure_request_context, get_logger


USER = {"identity": "user-abc", "permissions": ["read"]}


@dataclass
class FakeAuthContext:
    user: Optional[Any]
    resource: str = "threads"
    action: str = "read"
    permissions: Any = field(default_factory=list)


class FakeHTTPError(Exception):
    def __init__(self, status_code: int):
        self.status_code = status_code
        super().__init__(f"{status_code} error")


class _FakeThreadsClient:
    def __init__(self, thread=None, error=None):
        self._thread = thread
        self._error = error

    async def get(self, thread_id):
        if self._error:
            raise self._error
        return self._thread


class _FakeClient:
    def __init__(self, thread=None, error=None):
        self.threads = _FakeThreadsClient(thread, error)


class _ThreadObj:
    """Object-form thread (attribute access instead of dict)."""

    def __init__(self, metadata):
        self.metadata = metadata


async def _run_hook(monkeypatch, thread=None, error=None, value=None, user=USER):
    monkeypatch.setattr(auth_module, "get_client", lambda: _FakeClient(thread=thread, error=error))
    value = value if value is not None else {"thread_id": "t-1", "kwargs": {"context": {}}}
    result = await auth_module.validate_thread_ownership_and_inject_token(FakeAuthContext(user=user), value)
    assert result is True
    return value["kwargs"]["config"]["configurable"]


# ── (a) hook copies normalized tags from thread metadata ────────────────────


@pytest.mark.asyncio
async def test_hook_copies_tags_from_dict_thread(monkeypatch):
    thread = {"metadata": {"user_sub": "user-abc", "client": "studio-web", "traffic_type": "organic_testers"}}
    cfg = await _run_hook(monkeypatch, thread=thread)
    assert cfg["client"] == "studio-web"
    assert cfg["traffic_type"] == "organic_testers"


def test_read_client_tags_accepts_slack():
    assert auth_module._read_client_tags({"client": "slack", "traffic_type": "organic"}) == ("slack", "organic")


@pytest.mark.asyncio
async def test_hook_copies_slack_tags_from_existing_thread(monkeypatch):
    thread = {"metadata": {"user_sub": "user-abc", "client": "slack", "traffic_type": "organic"}}
    cfg = await _run_hook(monkeypatch, thread=thread)
    assert (cfg["client"], cfg["traffic_type"]) == ("slack", "organic")


@pytest.mark.asyncio
async def test_hook_keeps_slack_tags_on_auto_created_thread(monkeypatch):
    value = {
        "kwargs": {"context": {}},
        "metadata": {"client": "slack", "traffic_type": "organic"},
    }
    cfg = await _run_hook(monkeypatch, value=value)
    assert value["metadata"]["client"] == "slack"
    assert value["metadata"]["traffic_type"] == "organic"
    assert (cfg["client"], cfg["traffic_type"]) == ("slack", "organic")


@pytest.mark.asyncio
async def test_hook_copies_tags_from_object_thread(monkeypatch):
    thread = _ThreadObj({"user_sub": "user-abc", "client": "okta-one-cli", "traffic_type": "eval_runs"})
    cfg = await _run_hook(monkeypatch, thread=thread)
    assert (cfg["client"], cfg["traffic_type"]) == ("okta-one-cli", "eval_runs")


@pytest.mark.asyncio
async def test_hook_reads_tags_on_legacy_thread_without_user_sub(monkeypatch):
    cfg = await _run_hook(monkeypatch, thread={"metadata": {"client": "studio-api"}})
    assert (cfg["client"], cfg["traffic_type"]) == ("studio-api", "organic")


@pytest.mark.asyncio
async def test_hook_preserves_other_configurable_keys(monkeypatch):
    value = {
        "thread_id": "t-1",
        "kwargs": {"context": {}, "config": {"configurable": {"agent_id": "a1"}}},
    }
    thread = {"metadata": {"client": "studio-web"}}
    cfg = await _run_hook(monkeypatch, thread=thread, value=value)
    assert cfg["agent_id"] == "a1"
    assert cfg["client"] == "studio-web"


# ── (b) defaults ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_hook_defaults_when_thread_missing(monkeypatch):
    cfg = await _run_hook(monkeypatch, error=FakeHTTPError(404))
    assert (cfg["client"], cfg["traffic_type"]) == ("unknown", "organic")


@pytest.mark.asyncio
async def test_hook_defaults_when_no_thread_id(monkeypatch):
    value = {"kwargs": {"context": {}}}
    cfg = await _run_hook(monkeypatch, value=value)
    assert (cfg["client"], cfg["traffic_type"]) == ("unknown", "organic")
    # The auto-created thread is stamped with the registry defaults, so no
    # thread is left without tags.
    assert value["metadata"]["client"] == "unknown"
    assert value["metadata"]["traffic_type"] == "organic"
    assert value["metadata"]["user_sub"] == "user-abc"


@pytest.mark.asyncio
async def test_hook_keeps_registered_tags_on_auto_created_thread(monkeypatch):
    value = {
        "kwargs": {"context": {}},
        "metadata": {"client": "studio-web", "traffic_type": "organic_testers"},
    }
    cfg = await _run_hook(monkeypatch, value=value)
    assert value["metadata"]["client"] == "studio-web"
    assert value["metadata"]["traffic_type"] == "organic_testers"
    assert (cfg["client"], cfg["traffic_type"]) == ("studio-web", "organic_testers")


@pytest.mark.asyncio
async def test_hook_normalizes_unregistered_tags_on_auto_created_thread(monkeypatch):
    value = {
        "kwargs": {"context": {}},
        "metadata": {"client": "bogus", "traffic_type": 7},
    }
    cfg = await _run_hook(monkeypatch, value=value)
    assert value["metadata"]["client"] == "unknown"
    assert value["metadata"]["traffic_type"] == "organic"
    assert (cfg["client"], cfg["traffic_type"]) == ("unknown", "organic")


@pytest.mark.asyncio
async def test_hook_does_not_rewrite_metadata_of_existing_thread(monkeypatch):
    value = {"thread_id": "t-1", "kwargs": {"context": {}}}
    await _run_hook(monkeypatch, thread={"metadata": {"user_sub": "user-abc"}}, value=value)
    assert "metadata" not in value


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "metadata",
    [
        {"user_sub": "user-abc"},
        {"user_sub": "user-abc", "client": "bogus", "traffic_type": "nope"},
        {"user_sub": "user-abc", "client": 7, "traffic_type": ["eval_runs"]},
        {"user_sub": "user-abc", "client": None, "traffic_type": None},
    ],
)
async def test_hook_defaults_for_missing_or_invalid_tags(monkeypatch, metadata):
    cfg = await _run_hook(monkeypatch, thread={"metadata": metadata})
    assert (cfg["client"], cfg["traffic_type"]) == ("unknown", "organic")


@pytest.mark.asyncio
async def test_hook_defaults_when_metadata_is_none(monkeypatch):
    cfg = await _run_hook(monkeypatch, thread={"metadata": None})
    assert (cfg["client"], cfg["traffic_type"]) == ("unknown", "organic")


@pytest.mark.asyncio
async def test_hook_thread_tags_override_caller_supplied_configurable(monkeypatch):
    """Tags come only from the thread's stored metadata. A per-request
    configurable value is overwritten, so a caller can't pick its own tag."""
    value = {
        "thread_id": "t-1",
        "kwargs": {"context": {}, "config": {"configurable": {"client": "okta-one-web", "traffic_type": "eval_runs"}}},
    }
    cfg = await _run_hook(monkeypatch, thread={"metadata": {"client": "studio-web"}}, value=value)
    assert cfg["client"] == "studio-web"
    assert cfg["traffic_type"] == "organic"


@pytest.mark.asyncio
async def test_hook_ignores_caller_supplied_configurable_when_thread_untagged(monkeypatch):
    value = {
        "thread_id": "t-1",
        "kwargs": {"context": {}, "config": {"configurable": {"client": "studio-web", "traffic_type": "eval_runs"}}},
    }
    cfg = await _run_hook(monkeypatch, thread={"metadata": {"user_sub": "user-abc"}}, value=value)
    assert (cfg["client"], cfg["traffic_type"]) == ("unknown", "organic")


@pytest.mark.asyncio
async def test_hook_still_denies_mismatched_owner_and_503s_on_errors(monkeypatch):
    from langgraph_sdk.auth import Auth

    monkeypatch.setattr(
        auth_module, "get_client", lambda: _FakeClient(thread={"metadata": {"user_sub": "other", "client": "studio-web"}})
    )
    with pytest.raises(Auth.exceptions.HTTPException) as ei:
        await auth_module.validate_thread_ownership_and_inject_token(
            FakeAuthContext(user=USER), {"thread_id": "t", "kwargs": {}}
        )
    assert ei.value.status_code == 403

    monkeypatch.setattr(auth_module, "get_client", lambda: _FakeClient(error=FakeHTTPError(500)))
    with pytest.raises(Auth.exceptions.HTTPException) as ei:
        await auth_module.validate_thread_ownership_and_inject_token(
            FakeAuthContext(user=USER), {"thread_id": "t", "kwargs": {}}
        )
    assert ei.value.status_code == 503


# ── (c) SetupNode ───────────────────────────────────────────────────────────


def _make_setup_node(passed=True):
    from agent_core.graph.nodes.setup import SetupNode

    guardrails = AsyncMock()
    guardrails.check_input = AsyncMock(
        return_value=MagicMock(passed=passed, modified_content=None, reason="r", category="c")
    )
    db = MagicMock()
    db.get_agent_name = MagicMock(return_value="Test Agent")
    return SetupNode(guardrails=guardrails, db=db)


def _runtime():
    rt = MagicMock()
    rt.context = {"user_id": "user123", "ref_id": "ref456", "user_meta": {}}
    return rt


@pytest.mark.asyncio
@pytest.mark.parametrize("passed", [True, False])
async def test_setup_node_binds_and_returns_tags(passed):
    from langchain_core.messages import HumanMessage

    clear_context()
    node = _make_setup_node(passed=passed)
    state = {"messages": [HumanMessage(content="hi")], "session_id": "s1"}
    config = {"configurable": {"agent_id": "a1", "thread_id": "t1", "client": "studio-web", "traffic_type": "eval_runs"}}

    try:
        with capture_logs() as logs:
            result = await node(state, config, runtime=_runtime())
        bound = structlog.contextvars.get_contextvars()
    finally:
        clear_context()

    assert result["client"] == "studio-web"
    assert result["traffic_type"] == "eval_runs"
    assert bound["client"] == "studio-web"
    assert bound["traffic_type"] == "eval_runs"
    assert [e for e in logs if e.get("event_type") == "session_start"]


@pytest.mark.asyncio
async def test_setup_node_keeps_slack_client():
    from langchain_core.messages import HumanMessage

    clear_context()
    node = _make_setup_node()
    state = {"messages": [HumanMessage(content="hi")], "session_id": "s1"}
    config = {"configurable": {"agent_id": "a1", "thread_id": "t1", "client": "slack", "traffic_type": "organic"}}

    try:
        result = await node(state, config, runtime=_runtime())
        bound = structlog.contextvars.get_contextvars()
    finally:
        clear_context()

    assert (result["client"], result["traffic_type"]) == ("slack", "organic")
    assert (bound["client"], bound["traffic_type"]) == ("slack", "organic")


@pytest.mark.asyncio
async def test_setup_node_defaults_and_rejects_invalid_values():
    from langchain_core.messages import HumanMessage

    clear_context()
    node = _make_setup_node()
    state = {"messages": [HumanMessage(content="hi")], "session_id": "s1"}

    try:
        # Missing (thread created before rollout) and invalid both collapse to defaults.
        r1 = await node(state, {"configurable": {"agent_id": "a1"}}, runtime=_runtime())
        r2 = await node(
            state,
            {"configurable": {"agent_id": "a1", "client": "evil\nvalue", "traffic_type": "x"}},
            runtime=_runtime(),
        )
        bound = structlog.contextvars.get_contextvars()
    finally:
        clear_context()

    for r in (r1, r2):
        assert (r["client"], r["traffic_type"]) == ("unknown", "organic")
    assert (bound["client"], bound["traffic_type"]) == ("unknown", "organic")


# ── (d) parallel branch / subgraph restore ──────────────────────────────────


def test_ensure_request_context_restores_tags_from_state():
    clear_context()  # simulate a Send branch that did not inherit contextvars
    state = {"session_id": "s1", "thread_id": "t1", "client": "okta-one-cli", "traffic_type": "organic_testers"}
    try:
        ensure_request_context(state)
        with capture_logs():
            bound = structlog.contextvars.get_contextvars()
    finally:
        clear_context()
    assert bound["client"] == "okta-one-cli"
    assert bound["traffic_type"] == "organic_testers"


def test_state_schemas_declare_tags():
    """LangGraph drops undeclared keys at the subgraph boundary, so both tag
    keys must be declared on AgentState and on the subgraph state/input schemas."""
    from typing import get_type_hints

    from agent_core.graph.skill_subgraph import SkillExecutionState, SkillSubgraphInput
    from agent_core.graph.state import AgentState

    for schema in (AgentState, SkillExecutionState, SkillSubgraphInput):
        hints = get_type_hints(schema, include_extras=True)
        assert "client" in hints, schema
        assert "traffic_type" in hints, schema


@pytest.mark.asyncio
async def test_tags_flow_through_real_skill_subgraph_boundary():
    """A node inside a compiled subgraph (same schema shape as the skill
    subgraph) sees client/traffic_type passed through the input schema."""
    from typing import Annotated, Optional, TypedDict

    from langgraph.graph import END, START, StateGraph

    from agent_core.graph.skill_subgraph import SkillExecutionState, SkillSubgraphInput, SkillSubgraphOutput

    seen = {}

    async def probe(state):
        clear_context()
        ensure_request_context(state)
        seen.update(structlog.contextvars.get_contextvars())
        return {}

    sg = StateGraph(SkillExecutionState, input_schema=SkillSubgraphInput, output_schema=SkillSubgraphOutput)
    sg.add_node("probe", probe)
    sg.add_edge(START, "probe")
    sg.add_edge("probe", END)
    compiled = sg.compile()

    try:
        await compiled.ainvoke(
            {"session_id": "s1", "thread_id": "t1", "client": "studio-api", "traffic_type": "eval_runs"}
        )
    finally:
        clear_context()

    assert seen["client"] == "studio-api"
    assert seen["traffic_type"] == "eval_runs"


# ── per-run traffic type (BFF sends the current request's value as run metadata) ──


@pytest.mark.asyncio
async def test_hook_run_metadata_traffic_beats_organic_thread_tag(monkeypatch):
    """/eval on a thread created as organic: the run is eval_runs, not organic."""
    thread = {"metadata": {"user_sub": "user-abc", "client": "studio-api", "traffic_type": "organic"}}
    value = {"thread_id": "t-1", "kwargs": {"context": {}}, "metadata": {"traffic_type": "eval_runs"}}
    cfg = await _run_hook(monkeypatch, thread=thread, value=value)
    assert cfg["traffic_type"] == "eval_runs"
    assert cfg["client"] == "studio-api"  # no per-run client sent, thread value kept


@pytest.mark.asyncio
async def test_hook_organic_run_cannot_downgrade_a_non_organic_thread(monkeypatch):
    thread = {"metadata": {"user_sub": "user-abc", "traffic_type": "eval_runs"}}
    value = {"thread_id": "t-1", "kwargs": {"context": {}}, "metadata": {"traffic_type": "organic"}}
    cfg = await _run_hook(monkeypatch, thread=thread, value=value)
    assert cfg["traffic_type"] == "eval_runs"


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", ["bogus", 7, None, ["eval_runs"]])
async def test_hook_ignores_unregistered_run_metadata_traffic(monkeypatch, bad):
    thread = {"metadata": {"user_sub": "user-abc", "traffic_type": "organic_testers"}}
    value = {"thread_id": "t-1", "kwargs": {"context": {}}, "metadata": {"traffic_type": bad}}
    cfg = await _run_hook(monkeypatch, thread=thread, value=value)
    assert cfg["traffic_type"] == "organic_testers"


@pytest.mark.asyncio
async def test_hook_run_metadata_client_beats_thread_client(monkeypatch):
    """Web follow-up on a thread started in Slack: the run is okta-one-web."""
    thread = {"metadata": {"user_sub": "user-abc", "client": "slack", "traffic_type": "organic"}}
    value = {
        "thread_id": "t-1",
        "kwargs": {"context": {}},
        "metadata": {"client": "okta-one-web", "traffic_type": "organic"},
    }
    cfg = await _run_hook(monkeypatch, thread=thread, value=value)
    assert cfg["client"] == "okta-one-web"
    assert cfg["traffic_type"] == "organic"


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", ["unknown", "bogus", 7, None, ["slack"]])
async def test_hook_unregistered_run_client_keeps_thread_client(monkeypatch, bad):
    """An unknown/absent per-run client (e.g. an older BFF) keeps the thread's."""
    thread = {"metadata": {"user_sub": "user-abc", "client": "slack", "traffic_type": "organic"}}
    value = {"thread_id": "t-1", "kwargs": {"context": {}}, "metadata": {"client": bad}}
    cfg = await _run_hook(monkeypatch, thread=thread, value=value)
    assert cfg["client"] == "slack"


@pytest.mark.asyncio
async def test_hook_run_metadata_traffic_applies_to_resumed_run(monkeypatch):
    """A resume is a run-create too, so it gets the same per-run value."""
    thread = {"metadata": {"user_sub": "user-abc", "traffic_type": "organic"}}
    value = {
        "thread_id": "t-1",
        "kwargs": {"context": {}, "command": {"resume": {"message": "yes"}}},
        "metadata": {"traffic_type": "eval_runs"},
    }
    cfg = await _run_hook(monkeypatch, thread=thread, value=value)
    assert cfg["traffic_type"] == "eval_runs"


def test_trace_routing_uses_run_config_over_stale_state():
    from agent_core.graph.graph_builder import GraphBuilder

    cfg = {"configurable": {"traffic_type": "eval_runs"}}
    # State still holds an earlier run's organic value (resumed runs skip SetupNode).
    assert GraphBuilder._turn_traffic_type({"traffic_type": "organic"}, cfg) == "eval_runs"
    assert GraphBuilder._turn_traffic_type({"traffic_type": "eval_runs"}, None) == "eval_runs"
    assert GraphBuilder._turn_traffic_type({}, {"configurable": {"traffic_type": "bogus"}}) == "organic"
    assert GraphBuilder._turn_traffic_type({}, None) == "organic"
