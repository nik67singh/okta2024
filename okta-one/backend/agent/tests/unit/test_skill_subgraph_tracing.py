"""The skill subgraph is detached from the turn's trace into its own root trace."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.callbacks.base import BaseCallbackHandler
from langchain_core.callbacks.manager import AsyncCallbackManager
from langchain_core.runnables.config import var_child_runnable_config
from langchain_core.tracers.langchain import LangChainTracer

from agent_core.core.tracing import TracingDecision
from agent_core.graph.graph_builder import GraphBuilder, _isolate_trace


class _Other(BaseCallbackHandler):
    """A non-tracer handler (e.g. streaming) that must survive isolation."""


def _parent_config() -> tuple[dict, LangChainTracer, _Other]:
    parent_tracer = LangChainTracer(project_name="MAIN")
    other = _Other()
    manager = AsyncCallbackManager(
        handlers=[parent_tracer, other], inheritable_handlers=[parent_tracer, other]
    )
    return {"callbacks": manager, "configurable": {"thread_id": "t"}}, parent_tracer, other


def _tracers(manager: AsyncCallbackManager) -> list[LangChainTracer]:
    return [h for h in manager.inheritable_handlers if isinstance(h, LangChainTracer)]


def test_isolate_replaces_parent_tracer_with_category_project() -> None:
    config, parent_tracer, other = _parent_config()

    isolated = _isolate_trace(config, "Okta_one_People")

    manager = isolated["callbacks"]
    tracers = _tracers(manager)
    assert len(tracers) == 1
    assert tracers[0] is not parent_tracer
    assert tracers[0].project_name == "Okta_one_People"
    assert parent_tracer not in manager.handlers
    assert other in manager.handlers and other in manager.inheritable_handlers
    assert isolated["configurable"] == {"thread_id": "t"}


def test_isolate_with_no_project_leaves_run_untraced() -> None:
    config, _, other = _parent_config()

    isolated = _isolate_trace(config, None)

    manager = isolated["callbacks"]
    assert not any(isinstance(h, LangChainTracer) for h in manager.handlers)
    assert not _tracers(manager)
    assert other in manager.handlers


def test_isolate_does_not_mutate_parent_callbacks() -> None:
    config, parent_tracer, _ = _parent_config()
    original = config["callbacks"]

    _isolate_trace(config, "Okta_one_People")

    assert parent_tracer in original.handlers
    assert parent_tracer in original.inheritable_handlers


def test_isolate_handles_list_callbacks() -> None:
    tracer = LangChainTracer(project_name="MAIN")
    other = _Other()

    isolated = _isolate_trace({"callbacks": [tracer, other]}, "Okta_one_People")

    manager = isolated["callbacks"]
    assert [t.project_name for t in _tracers(manager)] == ["Okta_one_People"]
    assert other in manager.handlers


def test_isolate_handles_missing_callbacks() -> None:
    isolated = _isolate_trace({}, "Okta_one_People")

    assert [t.project_name for t in _tracers(isolated["callbacks"])] == ["Okta_one_People"]


def _builder(decision: TracingDecision) -> GraphBuilder:
    builder = GraphBuilder.__new__(GraphBuilder)
    token_client = MagicMock()
    token_client.enabled = False
    builder.category_token_client = token_client
    builder.skill_subgraph = MagicMock()
    builder.tracing_router = MagicMock()
    builder.tracing_router.decide = MagicMock(return_value=decision)
    builder.tracing_router.route_by_traffic = MagicMock(side_effect=lambda d, _t: d)
    return builder


_STATE = {
    "router_result": {
        "skill_id": "skill-1",
        "skill_name": "people-skill",
        "category_name": "People",
    }
}


def _record_invoke(builder: GraphBuilder) -> dict:
    """Make ainvoke record the config and contextvar it ran under."""
    seen: dict = {}

    async def _ainvoke(_state, config):
        seen["config"] = config
        seen["child_config"] = var_child_runnable_config.get()
        return {"ok": True}

    builder.skill_subgraph.ainvoke = _ainvoke
    return seen


@pytest.mark.asyncio
async def test_skill_run_is_isolated_root_in_category_project() -> None:
    builder = _builder(TracingDecision(project="Okta_one_People", enabled=True))
    seen = _record_invoke(builder)
    config, _, _ = _parent_config()
    parent_ctx = {"callbacks": config["callbacks"]}
    token = var_child_runnable_config.set(parent_ctx)

    try:
        result = await builder._skill_execution(_STATE, config)
        restored = var_child_runnable_config.get()
    finally:
        var_child_runnable_config.reset(token)

    assert result == {"ok": True}
    assert [t.project_name for t in _tracers(seen["config"]["callbacks"])] == ["Okta_one_People"]
    assert seen["child_config"] is None
    assert restored is parent_ctx
    assert seen["config"]["run_name"] == "skill_execution"
    assert "skill:people_skill" in seen["config"]["tags"]
    builder.tracing_router.decide.assert_called_once_with("People")


@pytest.mark.asyncio
async def test_disabled_decision_is_untraced() -> None:
    builder = _builder(TracingDecision(project=None, enabled=False))
    seen = _record_invoke(builder)
    config, _, _ = _parent_config()

    await builder._skill_execution(_STATE, config)

    assert not any(
        isinstance(h, LangChainTracer) for h in seen["config"]["callbacks"].handlers
    )


@pytest.mark.asyncio
async def test_traffic_type_from_run_config_drives_routing() -> None:
    builder = _builder(TracingDecision(project="sandbox", enabled=True))
    _record_invoke(builder)

    await builder._skill_execution(
        {**_STATE, "traffic_type": "organic"},
        {"configurable": {"traffic_type": "eval_runs"}},
    )

    assert builder.tracing_router.route_by_traffic.call_args.args[1] == "eval_runs"


@pytest.mark.asyncio
async def test_contextvar_restored_when_subgraph_raises() -> None:
    builder = _builder(TracingDecision(project="Okta_one_People", enabled=True))
    builder.skill_subgraph.ainvoke = AsyncMock(side_effect=RuntimeError("boom"))
    parent_ctx = {"callbacks": None}
    token = var_child_runnable_config.set(parent_ctx)

    try:
        with pytest.raises(RuntimeError):
            await builder._skill_execution(_STATE, {"configurable": {}})
        restored = var_child_runnable_config.get()
    finally:
        var_child_runnable_config.reset(token)

    assert restored is parent_ctx


@pytest.mark.asyncio
async def test_kill_switch_keeps_subgraph_in_main_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DISABLE_SELF_MANAGED_TRACING", "true")
    builder = _builder(TracingDecision(project="Okta_one_People", enabled=True))
    seen = _record_invoke(builder)
    config, parent_tracer, _ = _parent_config()
    parent_ctx = {"callbacks": config["callbacks"]}
    token = var_child_runnable_config.set(parent_ctx)

    try:
        await builder._skill_execution(_STATE, config)
    finally:
        var_child_runnable_config.reset(token)

    assert seen["config"]["callbacks"] is config["callbacks"]
    assert parent_tracer in seen["config"]["callbacks"].handlers
    assert seen["child_config"] is parent_ctx
    builder.tracing_router.decide.assert_not_called()
