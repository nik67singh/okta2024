"""
LangSmith tracing instrumentation for the agent pipeline.

Wraps the compiled agent graph with metadata tags (environment, app_version,
session_id) on every invocation. Does NOT modify agent logic -- only adds
an outer tracing layer via LangSmith's RunTree / config metadata.

Usage:
    from evals.tracing import invoke_with_tracing

    result = await invoke_with_tracing(initial_state)
"""
import os
import uuid
from typing import Any

from langsmith import traceable


def _get_app_version() -> str:
    """Read app version from APP_VERSION env var, falling back to package metadata."""
    version = os.getenv("APP_VERSION")
    if version:
        return version
    try:
        import importlib.metadata
        return importlib.metadata.version("okta-one")
    except Exception:
        return "unknown"


def _get_environment() -> str:
    """Read environment from ENVIRONMENT env var, defaulting to 'local'."""
    return os.getenv("ENVIRONMENT", "local")


def get_trace_metadata(session_id: str | None = None) -> dict[str, str]:
    """Build the standard metadata dict attached to every traced run."""
    return {
        "environment": _get_environment(),
        "app_version": _get_app_version(),
        "session_id": session_id or str(uuid.uuid4()),
    }


def get_trace_config(session_id: str | None = None) -> dict[str, Any]:
    """Return a LangGraph-compatible config dict with tracing metadata.

    Pass this as the ``config`` argument (or merge into an existing config)
    when calling ``compiled_graph.ainvoke()`` or ``.astream_events()``.
    """
    metadata = get_trace_metadata(session_id)
    return {
        "metadata": metadata,
        "tags": [
            f"env:{metadata['environment']}",
            f"version:{metadata['app_version']}",
        ],
    }


@traceable(name="agent-eval-run")
async def invoke_with_tracing(
    initial_state: dict,
    *,
    compiled_graph: Any | None = None,
    session_id: str | None = None,
    extra_config: dict | None = None,
) -> dict:
    """Invoke the agent graph with LangSmith tracing metadata.

    Parameters
    ----------
    initial_state : dict
        The AgentState input (messages, user_id, etc.).
    compiled_graph : CompiledGraph, optional
        The compiled LangGraph graph. If None, imports from ``graph.py``.
    session_id : str, optional
        Session ID for tracing. Generated if not provided.
    extra_config : dict, optional
        Additional LangGraph config to merge (e.g. configurable, run_name).

    Returns
    -------
    dict
        The final AgentState output.
    """
    if compiled_graph is None:
        from graph import compiled_graph as _graph
        compiled_graph = _graph

    trace_config = get_trace_config(session_id)

    if extra_config:
        # Merge metadata and tags, preserving both sides
        merged_metadata = {
            **trace_config.get("metadata", {}),
            **extra_config.get("metadata", {}),
        }
        merged_tags = list(dict.fromkeys(
            trace_config.get("tags", []) + extra_config.get("tags", [])
        ))
        config = {**extra_config, "metadata": merged_metadata, "tags": merged_tags}
    else:
        config = trace_config

    return await compiled_graph.ainvoke(initial_state, config=config)
