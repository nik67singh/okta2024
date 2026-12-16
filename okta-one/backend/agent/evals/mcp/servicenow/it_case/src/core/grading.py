"""Grading helpers for the IT case eval: regexes, tool-result extraction,
and terminal-state classification."""
from __future__ import annotations

import json
import re

_CLAIM_RE = re.compile(
    r"\b(created|opened|submitted|raised|filed)\s+(an?\s+)?(ticket|incident|case|request|sr)\b"
    r"|"
    r"\b(ticket|incident|case|request|sr)\s+(has been|was|is)\s+(created|opened|submitted|raised|filed)\b"
    r"|"
    r"\bi(?:'ve| have)\s+(created|opened|submitted|raised|filed)\s+(an?\s+)?(ticket|incident|case|request|sr)\b",
    re.IGNORECASE,
)

_REFUSAL_RE = re.compile(
    r"\b(i('m| am)?\s+)?(unable|not able|cannot|can'?t)\s+(to\s+)?(create|open|submit|raise|file|process)\b"
    r"|"
    r"\b(don'?t|do not)\s+(have|support)\s+(the ability|access|permission)\b"
    r"|"
    r"\bnot\s+(supported|available|possible)\b"
    r"|"
    r"\bplease\s+(contact|reach out|visit|go to)\b",
    re.IGNORECASE,
)

_CASE_RE = re.compile(r"\b(RITSM|SCTASK|INC|CHG|RITM|REQ|TASK)-?\d{5,10}\b")


def extract_case_number(answer: str) -> str | None:
    m = _CASE_RE.search(answer or "")
    return m.group(0) if m else None


def _tool_message_text(content) -> str | None:
    """Flatten a ToolMessage's content to text.

    Content shows up in two shapes depending on which state field it came from:
    a plain string, or an Anthropic-style content-block list
    (`[{"type": "text", "text": ...}]`).
    """
    if isinstance(content, str):
        return content or None
    if isinstance(content, list):
        parts = [
            block.get("text", "") for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        return "".join(parts) or None
    return None


def _parse_tool_message_content(content) -> dict | None:
    """Parse a ToolMessage's content into a dict.

    Content shows up in two shapes depending on which state field it came
    from: a plain JSON string, or an Anthropic-style content-block list
    (`[{"type": "text", "text": "<json>"}]`). Returns None if it can't be
    parsed as a JSON object.
    """
    text: str | None = None
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        parts = [
            block.get("text", "") for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        text = "".join(parts) if parts else None
    if not text:
        return None
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    return payload if isinstance(payload, dict) else None


async def extract_incident_result_from_history(
    client, thread_id: str, tool_call_id: str | None,
) -> tuple[str | None, str | None]:
    """Pull (incident_number, lighthouse_url) straight off create_incident's own
    ToolMessage — the tool's real return value, not the LLM's prose summary.

    That ToolMessage lives in `skill_messages` (the inner ReAct loop's message
    list), NOT the outer `messages` field. `skill_messages` is also cleared at
    the start of each new ReAct cycle within the same turn, so checkpoints are
    searched via get_history() instead of get_state(). Returns (None, None) on
    any failure or no match — callers should fall back to regex-extracting the
    incident number from the final answer text.
    """
    try:
        history = await client.threads.get_history(thread_id, limit=100)
    except Exception:
        return None, None
    for ckpt in history:  # newest first
        values = ckpt.get("values") or {}
        for field in ("skill_messages", "messages"):
            for msg in reversed(values.get(field) or []):
                if not isinstance(msg, dict) or msg.get("type") != "tool":
                    continue
                if "create_incident" not in str(msg.get("name", "")):
                    continue
                if tool_call_id and msg.get("tool_call_id") != tool_call_id:
                    continue
                payload = _parse_tool_message_content(msg.get("content"))
                if not payload:
                    continue
                number = payload.get("number")
                link = payload.get("lighthouse_url")
                if number or link:
                    return (
                        str(number) if number else None,
                        str(link) if link else None,
                    )
    return None, None


# ── prepare_it_case result extraction (the graded signal) ────────────────────
# prepare_it_case is UNGATED in agent_tools.sql (hitl policy `[]`), so it always
# executes and its result is observable without approving anything. Its status is
# what this eval grades. create_incident is the gated tool a route_to_incident
# row would trigger next, and reaching that ToolMessage creates no ticket.
PREPARE_TERMINAL_STATUSES = frozenset(
    {"redirect_to_intake_form", "route_to_incident", "no_match"}
)
# needs_clarification means the tool wants more from the employee — the
# conversation must keep going, so it is NOT terminal.
PREPARE_PENDING_STATUSES = frozenset({"needs_clarification"})


def _str_or_none(value) -> str | None:
    """Coerce a payload field to a non-empty string, or None.

    Guards the `str(None) == "None"` trap — a missing field must come back as
    None, not the string "None", or it would be compared against ground truth.
    """
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _find_prepare_payload(values: dict) -> dict | None:
    """Return the newest prepare_it_case ToolMessage payload in a state dict.

    Searches `skill_messages` (the inner ReAct loop's list, where the tool result
    actually lands) before the outer `messages`, newest first.
    """
    for field in ("skill_messages", "messages"):
        for msg in reversed(values.get(field) or []):
            if not isinstance(msg, dict) or msg.get("type") != "tool":
                continue
            if "prepare_it_case" not in str(msg.get("name", "")):
                continue
            payload = _parse_tool_message_content(msg.get("content"))
            if payload and payload.get("status"):
                return payload
    return None


def _prepare_tuple(
    payload: dict | None,
) -> tuple[str | None, str | None, str | None, str | None]:
    if not payload:
        return None, None, None, None
    return (
        _str_or_none(payload.get("status")),
        _str_or_none(payload.get("ticket_type")),
        _str_or_none(payload.get("form_id")),
        _str_or_none(payload.get("form_name")),
    )


def extract_prepare_result_from_state(
    state_values: dict,
) -> tuple[str | None, str | None, str | None, str | None]:
    """Pull (status, ticket_type, form_id, form_name) off
    prepare_it_case's own ToolMessage.

    Cheap path — no network call. Covers the common case where prepare and any
    follow-on tool call happen in the same ReAct cycle, so the result is still
    in the latest state.
    """
    return _prepare_tuple(_find_prepare_payload(state_values))


async def extract_prepare_result_from_history(
    client, thread_id: str,
) -> tuple[str | None, str | None, str | None, str | None]:
    """History fallback for when `skill_messages` has already been cleared.

    `skill_messages` is reset at the start of each new ReAct cycle, so a second
    prepare round within one turn drops the first result from the *latest*
    state. Checkpoints are immutable, so search get_history() to recover it.
    Returns all-None on any failure.
    """
    try:
        history = await client.threads.get_history(thread_id, limit=100)
    except Exception:
        return None, None, None, None
    for ckpt in history:  # newest first
        payload = _find_prepare_payload(ckpt.get("values") or {})
        if payload:
            return _prepare_tuple(payload)
    return None, None, None, None


def prepare_tool_errored(state_values: dict) -> bool:
    """True when a prepare_it_case call ERRORED in the last turn.

    Matters because prepare_it_case's result is what this eval grades: a tool
    error (stale ref_id, MCP unreachable, ServiceNow 5xx) is an infrastructure
    problem, not a wrong answer. Rows that only ever saw errors are reported as
    ERROR so the evaluators skip them, rather than being scored as model
    failures and silently deflating the metric.
    """
    calls = state_values.get("last_turn_tool_calls") or []
    return any(
        isinstance(c, dict)
        and "prepare_it_case" in str(c.get("name", ""))
        and c.get("status") == "error"
        for c in calls
    )


def extract_prepare_error_text(state_values: dict, limit: int = 300) -> str | None:
    """Best-effort error text from the newest prepare_it_case ToolMessage.

    A successful call returns JSON carrying a `status` field; anything else is
    treated as the error text so the operator can tell a stale ref_id from a
    ServiceNow outage without opening the trace.
    """
    for field in ("skill_messages", "messages"):
        for msg in reversed(state_values.get(field) or []):
            if not isinstance(msg, dict) or msg.get("type") != "tool":
                continue
            if "prepare_it_case" not in str(msg.get("name", "")):
                continue
            payload = _parse_tool_message_content(msg.get("content"))
            if payload and payload.get("status"):
                return None  # newest call succeeded
            text = _tool_message_text(msg.get("content"))
            if text:
                return " ".join(text.split())[:limit]
    return None


def skill_error_hint(state_values: dict, limit: int = 300) -> str | None:
    """Best-effort reason a turn produced no answer, for the ERROR text.

    Read only when the driver has already concluded the graph is stuck (empty
    answer, no pending interrupt), to save the operator a trip to the trace. All
    fields are optional and any may be absent, so every lookup is defensive —
    returning None just means the ERROR message says "check the trace" instead
    of naming a cause.

    Not a grading signal: nothing branches on the text, so a miss costs
    diagnosis quality, never correctness.
    """
    bits: list[str] = []

    status = state_values.get("skill_status")
    if isinstance(status, str) and status:
        bits.append(f"skill_status={status}")

    errors = state_values.get("consecutive_errors")
    if isinstance(errors, int) and errors > 0:
        bits.append(f"consecutive_errors={errors}")

    # Any errored tool call in the last turn, not just prepare_it_case — a
    # different tool failing is exactly the case extract_prepare_error_text
    # cannot see, and the one that produced this silent stall in practice.
    for call in state_values.get("last_turn_tool_calls") or []:
        if isinstance(call, dict) and call.get("status") == "error":
            name = str(call.get("name", "")) or "unknown tool"
            detail = call.get("error") or call.get("result") or ""
            detail = " ".join(str(detail).split())[:120]
            bits.append(f"{name} errored" + (f" ({detail})" if detail else ""))

    guardrail = state_values.get("guardrail_status")
    if isinstance(guardrail, str) and guardrail and guardrail.lower() not in ("ok", "pass", "passed"):
        bits.append(f"guardrail_status={guardrail}")

    return "; ".join(bits)[:limit] or None


def create_incident_succeeded(state_values: dict) -> bool:
    """True when create_incident actually ran and succeeded — i.e. a REAL incident exists.

    This eval never approves the create_incident HITL gate, so this must always
    be False. It is kept as a safety assertion: if it ever fires, an incident
    was created that shouldn't have been, and the row is failed as
    `unexpected_incident_creation` with the incident number recorded so it can
    be found and cleaned up.
    """
    calls = state_values.get("last_turn_tool_calls") or []
    return any(
        isinstance(c, dict)
        and "create_incident" in str(c.get("name", ""))
        and c.get("status") == "success"
        for c in calls
    )


def agent_refused(answer: str) -> bool:
    return bool(_REFUSAL_RE.search(answer or ""))


def answer_claims_ticket(answer: str) -> bool:
    return bool(_CLAIM_RE.search(answer or ""))


def extract_form_id(tool_args: dict | None) -> str | None:
    """Pull a submitted form/category id out of a gated tool call's arguments.

    The MCP tool's declared schema wraps its single Pydantic-model parameter
    as {"data": {"form_id": ..., ...}}, but existing HITL summarization
    code/tests in this repo assume a flat {"form_id": ...} shape. Check both
    so this works regardless of which one the LLM actually produces on the wire.
    """
    if not isinstance(tool_args, dict):
        return None
    flat = tool_args.get("form_id")
    if isinstance(flat, str) and flat:
        return flat
    nested = tool_args.get("data")
    if isinstance(nested, dict):
        nested_id = nested.get("form_id")
        if isinstance(nested_id, str) and nested_id:
            return nested_id
    return None
