"""
Request and skill context propagation via structlog contextvars.

All context fields automatically appear in every log line emitted within
the same async task / thread, thanks to structlog's ``merge_contextvars``
processor.

Usage::

    from observability import set_request_context, set_skill_context

    set_request_context(user_id="u123", session_id="s456")
    set_skill_context(skill_name="jira-lookup")
"""

from __future__ import annotations

from typing import Optional

import structlog

_REQUEST_KEYS = (
    "user_id",
    "session_id",
    "thread_id",
    "run_id",
    "agent_id",
    "agent_name",
    "client",
    "traffic_type",
)
_SKILL_KEYS = ("skill_id", "skill_name", "skill_type", "category_name", "system_prompt_name")


def set_request_context(
    *,
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    thread_id: Optional[str] = None,
    run_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    agent_name: Optional[str] = None,
    client: Optional[str] = None,
    traffic_type: Optional[str] = None,
) -> None:
    """Populate request-scoped fields for the current turn.

    Clears any skill-related keys so they don't bleed from a previous turn.

    ``client`` (which interface sent the request) and ``traffic_type`` (what
    kind of traffic it is) are advisory log tags; see
    ``observability.client_context``. Callers should pass values already run
    through ``normalize_client`` / ``normalize_traffic``; the logging pipeline
    also normalizes them on every line, so an invalid value never reaches the
    logs.
    """
    # Remove stale skill keys
    structlog.contextvars.unbind_contextvars(*_SKILL_KEYS)

    bindings: dict[str, str] = {}
    for key, val in (
        ("user_id", user_id),
        ("session_id", session_id),
        ("thread_id", thread_id),
        ("run_id", run_id),
        ("agent_id", agent_id),
        ("agent_name", agent_name),
        ("client", client),
        ("traffic_type", traffic_type),
    ):
        if val:  # skip None and empty string
            bindings[key] = val

    if bindings:
        structlog.contextvars.bind_contextvars(**bindings)


def set_skill_context(
    *,
    skill_id: Optional[str] = None,
    skill_name: Optional[str] = None,
    skill_type: Optional[str] = None,
    category_name: Optional[str] = None,
    system_prompt_name: Optional[str] = None,
) -> None:
    """Update skill-related keys in the current request context."""
    bindings: dict[str, str] = {}
    for key, val in (
        ("skill_id", skill_id),
        ("skill_name", skill_name),
        ("skill_type", skill_type),
        ("category_name", category_name),
        ("system_prompt_name", system_prompt_name),
    ):
        if val is not None:
            bindings[key] = val

    if bindings:
        structlog.contextvars.bind_contextvars(**bindings)


def ensure_request_context(state: dict) -> None:
    """Re-inject all ``_REQUEST_KEYS`` fields from graph state into log context.

    Call at the top of any node to guarantee request-scoped fields (user_id,
    session_id, thread_id, run_id, agent_id, agent_name, client, traffic_type)
    appear in every log
    — even inside parallel branches where contextvars may not have been
    inherited from the parent task.  Only keys present in *state* are bound;
    absent or falsy values are silently skipped.
    """
    bindings: dict[str, str] = {}
    for key in _REQUEST_KEYS:
        val = state.get(key)
        if val:
            bindings[key] = val

    if bindings:
        structlog.contextvars.bind_contextvars(**bindings)


def clear_context() -> None:
    """Clear all bound contextvars (call between requests)."""
    structlog.contextvars.clear_contextvars()


def bind_context(**kwargs: str) -> None:
    """Bind arbitrary key-value pairs into the current log context."""
    structlog.contextvars.bind_contextvars(**kwargs)


def get_context_value(key: str) -> Optional[str]:
    """Read back a single value previously bound via ``bind_context``/``set_*_context``.

    For business-event logs whose schema nests identifiers under an explicit
    ``payload={...}`` dict (rather than relying on structlog's automatic
    top-level contextvars merge), this lets a call site pull the
    already-bound value instead of threading it through as a function param.
    """
    return structlog.contextvars.get_contextvars().get(key)
