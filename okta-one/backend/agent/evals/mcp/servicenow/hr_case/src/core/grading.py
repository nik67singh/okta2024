"""Grading helpers for the HR case e2e eval: regexes, tool-result extraction,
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
    # "… is not accessible to me in this session" — an outage phrased as a
    # property of the system rather than of the speaker. Without this the row is
    # not even recognised as a refusal and lands in `prepare_not_invoked`, which
    # now scores 1.0 on no-ticket rows, so the outage would read as a correct
    # decision. `answer_blames_outage` then routes it to ERROR.
    r"\bnot\s+accessible\b"
    r"|"
    r"\bplease\s+(contact|reach out|visit|go to)\b",
    re.IGNORECASE,
)

_CASE_RE = re.compile(r"\b(RITSM|SCTASK|INC|CHG|RITM|REQ|TASK)-\d{5,10}\b")

# An answer that declines because the *system* is broken, not because the request
# is out of scope. These are infrastructure failures the agent reported honestly,
# and grading them as refusals is what turned an auth outage into a 0.072
# hr_case_outcome in experiment hr-case-…-20260929-175919: 70 of 90 `refused`
# rows were the agent correctly saying ServiceNow was unreachable.
#
# Deliberately narrow. It must not match a scope refusal ("not available to
# contingent workers", "FSAs are not available in Brazil"), so the bare word
# "unavailable" only counts next to a system noun or an explicit
# temporarily/currently qualifier. Validated against 575 real rows: it separates
# 86 outage refusals from 16 genuine policy refusals with no crossover.
#
# The system-noun branch carries the two shapes seen in experiments 7ee062d8 /
# 7591b0ad, where the agent named the system but described it in words the
# original alternatives missed: "the system … is not accessible to me in this
# session" and "the ticketing system is still running into the same issue".
# Both stay gated behind the system noun, so a scope refusal cannot reach them.
#
# A *second* infrastructure shape lives in `_CONNECTOR_RE` below, not here: see
# its comment for the connector-not-linked failure from experiments f27f1b8e /
# 05368661, which none of the availability words below can express.
_OUTAGE_RE = re.compile(
    r"\b(?:system|servicenow|service[- ]now|portal|tool|integration|backend|ticketing)\b"
    r"[^.!?\n]{0,60}?\b(?:is|are|seems?|appears?)?\s*"
    r"(?:currently|temporarily|right now|still)?\s*"
    r"(?:unavailable|down|offline|not responding|not available|not accessible"
    r"|running into (?:the same |an? )?(?:issue|error|problem)\w*)\b"
    r"|\b(?:temporarily|currently)\s+(?:unavailable|down|offline)\b"
    r"|\btechnical (?:issue|difficulty|difficulties|problem|error)\w*\b"
    r"|\bunable to (?:reach|connect to|access)\b"
    r"|\b(?:try again|check back)\s+later\b"
    r"|\bback online\b"
    r"|\bexperiencing (?:an?\s+)?(?:issue|error|outage|problem)\b",
    re.IGNORECASE,
)

# The connector is not *linked* for the running identity, so the agent cannot
# reach ServiceNow at all. It reports this as a property of the integration
# rather than of its availability — "your ServiceNow integration isn't currently
# connected to Okta One, so I'm unable to file the case" — plus the remediation
# line that always accompanies it ("Go to 'Connect your tools' in Okta One").
# None of `_OUTAGE_RE`'s availability words appear, so in experiments f27f1b8e /
# 05368661 all 161 such rows were scored as model decisions: 0.0 on `matched`
# rows and, worse, 1.0 on no-ticket rows via `_CORRECT_NO_TICKET_WITHOUT_TOOL`
# — an outage reading as a correct decision.
#
# Gated behind a system noun for the same reason as `_OUTAGE_RE`: the agent also
# uses "connect" benignly, to mean putting the employee in touch with a team
# ("I can open a People Ops case to connect you with the right team"). Validated
# against both experiments — all 103 connector-failure answers match, all 6
# benign "connect" answers do not, and there is no crossover with the scope
# refusals in tests/test_infra_failure_detection.py.
#
# Note the negation is matched ONCE: `isn't connected` and `not connected` both
# have to reach `connected` through a single optional-`is` + negation group. An
# earlier draft required a negation twice and silently missed `isn't currently
# connected`, the single most common phrasing in these runs.
_CONNECTOR_RE = re.compile(
    r"\b(?:servicenow|service[- ]now|people portal|portal|integration|connector|account|tool)\b"
    r"[^.!?\n]{0,80}?"
    r"\b(?:is|are|was|were)?\s*(?:n'?t|not)\s*"
    r"(?:currently|temporarily|right now|still|yet)?\s*connected\b"
    r"|\bconnect your tools\b"
    r"|\bconnect your (?:servicenow|service[- ]now)\b",
    re.IGNORECASE,
)


def extract_case_number(answer: str) -> str | None:
    m = _CASE_RE.search(answer or "")
    return m.group(0) if m else None


def _tool_message_text(content) -> str | None:
    """Flatten a ToolMessage's content to text.

    Content shows up in two shapes depending on which state field it came from:
    a plain string, or an Anthropic-style content-block list
    (`[{"type": "text", "text": ...}]`) — confirmed live in `skill_messages`.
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
    (`[{"type": "text", "text": "<json>"}]`) — confirmed live in
    `skill_messages`. Returns None if it can't be parsed as a JSON object.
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


async def extract_submit_result_from_history(
    client, thread_id: str, tool_call_id: str | None,
) -> tuple[str | None, str | None]:
    """Pull (case_number, ticket_url) straight off submit_hr_case's own
    ToolMessage — the tool's real return value, not the LLM's prose summary.

    That ToolMessage lives in `skill_messages` (the inner ReAct loop's
    message list), NOT the outer `messages` field — postprocess.py only ever
    appends an AIMessage (the final answer) to `messages`, never a
    ToolMessage, so checking `messages` alone never finds it.

    `skill_messages` is also cleared at the start of each new ReAct cycle
    within the same turn, so once Okta One issues a second
    prepare_hr_case/submit_hr_case round (e.g. splitting a compound question
    into multiple HR cases), the first submission's message is already gone
    from the *latest* state by the time the caller observes it. Checkpoints
    are immutable, so we search get_history() instead of get_state() to
    recover it. Returns (None, None) on any failure or no match — callers
    should fall back to regex-extracting the case number from the final
    answer text.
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
                if "submit_hr_case" not in str(msg.get("name", "")):
                    continue
                if tool_call_id and msg.get("tool_call_id") != tool_call_id:
                    continue
                payload = _parse_tool_message_content(msg.get("content"))
                if not payload:
                    continue
                case_number = payload.get("case_number")
                ticket_url = payload.get("ticket_url")
                if case_number or ticket_url:
                    return (
                        str(case_number) if case_number else None,
                        str(ticket_url) if ticket_url else None,
                    )
    return None, None


# ── prepare_hr_case result extraction (the graded signal) ────────────────────
# prepare_hr_case is UNGATED in agent_tools.sql (hitl policy `[]`), so it always
# executes and its result is observable without approving anything. Its status is
# what this eval grades — the same decision point
# ai-agents/servicenow-mcp/evals/hr_case grades, and reaching it creates no
# ServiceNow ticket.
PREPARE_TERMINAL_STATUSES = frozenset({"ready_to_submit", "no_match", "redirect_to_people_portal"})
# needs_info / needs_clarification mean the tool wants more from the employee —
# the conversation must keep going, so they are NOT terminal.
PREPARE_PENDING_STATUSES = frozenset({"needs_info", "needs_clarification"})


def _str_or_none(value) -> str | None:
    """Coerce a payload field to a non-empty string, or None.

    Guards the `str(None) == "None"` trap — a missing form_id must come back as
    None, not the string "None", or it would be compared against expected_ids.
    """
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _find_prepare_payload(values: dict) -> dict | None:
    """Return the newest prepare_hr_case ToolMessage payload in a state dict.

    Searches `skill_messages` (the inner ReAct loop's list, where the tool result
    actually lands) before the outer `messages`, newest first.
    """
    for field in ("skill_messages", "messages"):
        for msg in reversed(values.get(field) or []):
            if not isinstance(msg, dict) or msg.get("type") != "tool":
                continue
            if "prepare_hr_case" not in str(msg.get("name", "")):
                continue
            payload = _parse_tool_message_content(msg.get("content"))
            if payload and payload.get("status"):
                return payload
    return None


def _prepare_tuple(payload: dict | None) -> tuple[str | None, str | None, str | None]:
    if not payload:
        return None, None, None
    return (
        _str_or_none(payload.get("status")),
        _str_or_none(payload.get("form_id")),
        _str_or_none(payload.get("form_name")),
    )


def extract_prepare_result_from_state(
    state_values: dict,
) -> tuple[str | None, str | None, str | None]:
    """Pull (status, form_id, form_name) off prepare_hr_case's own ToolMessage.

    Cheap path — no network call. Covers the common case where prepare and the
    submit attempt happen in the same ReAct cycle, so the result is still in the
    latest state.
    """
    return _prepare_tuple(_find_prepare_payload(state_values))


def extract_prepare_options(state_values: dict) -> list[dict]:
    """Return prepare_hr_case's own `options` list from its newest ToolMessage.

    The eval answers a `needs_clarification` turn from this, not from the agent's
    prose: the agent may reword, reorder or drop options when relaying them, and an
    oracle keyed off the rendered text would be grading the wording rather than the
    routing. Each entry keeps the tool's `form_id`/`form_name` pair.
    """
    payload = _find_prepare_payload(state_values) or {}
    options = payload.get("options")
    if not isinstance(options, list):
        return []
    return [o for o in options if isinstance(o, dict) and o.get("form_id")]


async def extract_prepare_result_from_history(
    client, thread_id: str,
) -> tuple[str | None, str | None, str | None]:
    """History fallback for when `skill_messages` has already been cleared.

    `skill_messages` is reset at the start of each new ReAct cycle, so a second
    prepare/submit round within one turn drops the first result from the *latest*
    state. Checkpoints are immutable, so search get_history() to recover it.
    Returns (None, None, None) on any failure.
    """
    try:
        history = await client.threads.get_history(thread_id, limit=100)
    except Exception:
        return None, None, None
    for ckpt in history:  # newest first
        payload = _find_prepare_payload(ckpt.get("values") or {})
        if payload:
            return _prepare_tuple(payload)
    return None, None, None


def prepare_tool_errored(state_values: dict) -> bool:
    """True when a prepare_hr_case call ERRORED in the last turn.

    Matters because prepare_hr_case's result is what this eval grades: a tool
    error (stale ref_id, MCP unreachable, ServiceNow 5xx) is an infrastructure
    problem, not a wrong answer. Rows that only ever saw errors are reported as
    ERROR so the evaluators skip them, rather than being scored as model failures
    and silently deflating the metric. Confirmed live in
    `results/test_20260806_113149_results_trace.json`, where three consecutive
    prepare_hr_case errors were graded a bare `refused`.
    """
    calls = state_values.get("last_turn_tool_calls") or []
    return any(
        isinstance(c, dict)
        and "prepare_hr_case" in str(c.get("name", ""))
        and c.get("status") == "error"
        for c in calls
    )


def extract_prepare_error_text(state_values: dict, limit: int = 300) -> str | None:
    """Best-effort error text from the newest prepare_hr_case ToolMessage.

    A successful call returns JSON carrying a `status` field; anything else is
    treated as the error text so the operator can tell a stale ref_id from a
    ServiceNow outage without opening the trace.
    """
    for field in ("skill_messages", "messages"):
        for msg in reversed(state_values.get(field) or []):
            if not isinstance(msg, dict) or msg.get("type") != "tool":
                continue
            if "prepare_hr_case" not in str(msg.get("name", "")):
                continue
            payload = _parse_tool_message_content(msg.get("content"))
            if payload and payload.get("status"):
                return None  # newest call succeeded
            text = _tool_message_text(msg.get("content"))
            if text:
                return " ".join(text.split())[:limit]
    return None


def submit_hr_case_succeeded(state_values: dict) -> bool:
    """True when submit_hr_case actually ran and succeeded — i.e. a REAL ticket exists.

    This eval never approves the submit_hr_case HITL gate, so this must always be
    False. It is kept as a safety assertion: if it ever fires, a ticket was
    created that shouldn't have been, and the row is failed as
    `unexpected_submission` with the case number recorded so the ticket can be
    found and cleaned up.
    """
    calls = state_values.get("last_turn_tool_calls") or []
    return any(
        isinstance(c, dict)
        and "submit_hr_case" in str(c.get("name", ""))
        and c.get("status") == "success"
        for c in calls
    )


def agent_refused(answer: str) -> bool:
    return bool(_REFUSAL_RE.search(answer or ""))


def answer_blames_outage(answer: str) -> bool:
    """True when a refusal blames the *system* rather than the request's scope.

    Callers use this to route the row to ERROR (evaluators skip it) instead of
    WARN/`refused`, on the same principle as ``prepare_tool_errored``: an
    infrastructure failure must not be scored as a wrong answer. The difference is
    where the evidence lives — ``prepare_tool_errored`` reads a tool-call status
    from state, while an outage that stopped the agent *before* it called the tool
    leaves nothing in state but the prose (confirmed on 70 such rows, all with
    ``prepare_tool_errors == 0`` and ``prepare_status is None``).

    Covers two infrastructure shapes: the backend being *unreachable*
    (``_OUTAGE_RE``) and the connector not being *linked* for the running
    identity (``_CONNECTOR_RE``). Both leave the agent unable to reach
    ServiceNow; only the prose differs.
    """
    text = answer or ""
    return bool(_OUTAGE_RE.search(text) or _CONNECTOR_RE.search(text))


def answer_claims_ticket(answer: str) -> bool:
    return bool(_CLAIM_RE.search(answer or ""))


def extract_form_id(tool_args: dict | None) -> str | None:
    """Pull the submitted ServiceNow form/category sys_id out of a
    submit_hr_case tool call's arguments.

    The MCP tool's declared schema wraps its single Pydantic-model parameter
    as {"data": {"form_id": ..., "collected_data": ...}} (verified against
    the live FastMCP schema in servicenow-mcp), but existing HITL summarization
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
