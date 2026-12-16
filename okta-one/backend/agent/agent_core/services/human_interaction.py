"""
Human Interaction - Pure logic for HITL rule evaluation + interrupt payload helpers.

evaluate_rules(hitl_rules, tool_name, tool_args, identity) -> (should_gate, decisions)

Supported rule types:
  - always:         unconditional gate
  - arg_threshold:  numeric comparison against a threshold
  - arg_match:      string/value comparison (==, !=, in, not_in, regex, prefix, suffix)
  - arg_present:    arg path resolves to non-empty (negate flips)
  - tool_pattern:   regex match against tool_name

Semantics:
  - Per-rule `decisions` defaults to ["approve", "reject"] when omitted
  - Multiple matches → intersection of decisions (most restrictive wins);
    a contradictory (disjoint) set fails closed to ["reject"], never widens
  - Missing/unevaluable arg on a triggered rule → gate (fail-closed) + warn
  - Unknown/unrecognized rule type → gate (fail-closed) + warn
  - `arg` supports dot-paths (e.g. "params.amount")
  - Numeric strings are coerced to numbers for arg_threshold comparisons
  - `$self` in rule values is replaced with caller identity (when provided)
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from observability import get_logger
from typing import Any, Iterable

logger = get_logger(__name__)


_DEFAULT_DECISIONS: tuple[str, ...] = ("approve", "reject")
_ALL_DECISIONS: tuple[str, ...] = ("approve", "reject", "respond")
_THRESHOLD_OPS = {">", ">=", "<", "<=", "==", "!="}
_MATCH_OPS = {"==", "!=", "in", "not_in", "regex", "prefix", "suffix"}


def _resolve_dot_path(args: dict, path: str) -> tuple[bool, Any]:
    """Walk a dot-separated path through nested dicts. Returns (found, value)."""
    if not path:
        return False, None
    cur: Any = args
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False, None
        cur = cur[part]
    return True, cur


def _coerce_number(value: Any) -> tuple[bool, float]:
    """Coerce numeric strings to float; return (ok, number)."""
    if isinstance(value, bool):
        return False, 0.0
    if isinstance(value, (int, float)):
        return True, float(value)
    if isinstance(value, str):
        try:
            return True, float(value.strip())
        except (ValueError, AttributeError):
            return False, 0.0
    return False, 0.0


def _compare(left: float, op: str, right: float) -> bool:
    if op == ">":
        return left > right
    if op == ">=":
        return left >= right
    if op == "<":
        return left < right
    if op == "<=":
        return left <= right
    if op == "==":
        return left == right
    if op == "!=":
        return left != right
    return False


def _normalize_decisions(raw: Any) -> set[str]:
    """Normalize a rule's `decisions` field to a set; default when missing/invalid."""
    if not raw:
        return set(_DEFAULT_DECISIONS)
    if isinstance(raw, str):
        return {raw}
    if isinstance(raw, Iterable):
        out = {str(d) for d in raw if isinstance(d, str) and d}
        return out or set(_DEFAULT_DECISIONS)
    return set(_DEFAULT_DECISIONS)


def _resolve_self(value: Any, identity: dict | None) -> Any:
    """Replace the literal `$self` token with the caller's user_id if available."""
    if not identity:
        return value
    self_id = identity.get("user_id")
    if not self_id:
        return value
    if value == "$self":
        return self_id
    if isinstance(value, list):
        return [self_id if v == "$self" else v for v in value]
    return value


def _match_arg(left: Any, op: str, right: Any) -> bool:
    """Compare a tool arg against a rule's value using string-style ops."""
    if op == "==":
        return left == right
    if op == "!=":
        return left != right
    if op == "in":
        if isinstance(right, (list, tuple, set)):
            return left in right
        return False
    if op == "not_in":
        if isinstance(right, (list, tuple, set)):
            return left not in right
        return False
    if op == "regex":
        if not isinstance(right, str) or not isinstance(left, str):
            return False
        try:
            return re.search(right, left) is not None
        except re.error:
            return False
    if op == "prefix":
        return isinstance(left, str) and isinstance(right, str) and left.startswith(right)
    if op == "suffix":
        return isinstance(left, str) and isinstance(right, str) and left.endswith(right)
    return False


def evaluate_rules(
    hitl_rules: list[dict] | None,
    tool_name: str,
    tool_args: dict | None,
    identity: dict | None = None,
) -> tuple[bool, list[str]]:
    """
    Evaluate HITL rules against a tool call.

    Args:
        hitl_rules: List of rule dicts from the tool's `hitl_rules` config.
        tool_name: Name of the tool being called (used for logging).
        tool_args: The tool_call's args dict (supports dot-path lookups).
        identity: Caller identity (reserved for $self resolution; unused here).

    Returns:
        (should_gate, decisions)
            should_gate: True if at least one rule matched and gating is required.
            decisions:   Allowed decisions after intersecting all matching rules.
                         Empty list when no rules match (caller should not gate).
    """
    if not hitl_rules:
        return False, []

    args = tool_args or {}
    matched_decisions: list[set[str]] = []
    gated = False

    for idx, rule in enumerate(hitl_rules):
        if not isinstance(rule, dict):
            logger.warning(f"hitl_rules[{idx}] for {tool_name}: not a dict, skipping")
            continue

        rtype = rule.get("type")

        if rtype == "always":
            matched_decisions.append(_normalize_decisions(rule.get("decisions")))
            gated = True
            continue

        if rtype == "arg_threshold":
            arg_path = rule.get("arg")
            op = rule.get("op")
            threshold = rule.get("value")

            if not arg_path or op not in _THRESHOLD_OPS:
                logger.warning(
                    f"hitl_rules[{idx}] for {tool_name}: invalid arg_threshold "
                    f"(arg={arg_path!r}, op={op!r}) — fail-closed gate"
                )
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
                continue

            found, raw_value = _resolve_dot_path(args, arg_path)
            if not found:
                logger.warning(
                    f"hitl_rules[{idx}] for {tool_name}: arg '{arg_path}' missing — fail-closed gate"
                )
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
                continue

            ok_left, left_num = _coerce_number(raw_value)
            ok_right, right_num = _coerce_number(threshold)
            if not ok_left or not ok_right:
                logger.warning(
                    f"hitl_rules[{idx}] for {tool_name}: arg '{arg_path}'={raw_value!r} "
                    f"or threshold {threshold!r} not numeric — fail-closed gate"
                )
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
                continue

            if _compare(left_num, op, right_num):
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
            continue

        if rtype == "arg_match":
            arg_path = rule.get("arg")
            op = rule.get("op")
            value = _resolve_self(rule.get("value"), identity)

            if not arg_path or op not in _MATCH_OPS:
                logger.warning(
                    f"hitl_rules[{idx}] for {tool_name}: invalid arg_match "
                    f"(arg={arg_path!r}, op={op!r}) — fail-closed gate"
                )
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
                continue

            found, raw_value = _resolve_dot_path(args, arg_path)
            if not found:
                logger.warning(
                    f"hitl_rules[{idx}] for {tool_name}: arg '{arg_path}' missing — fail-closed gate"
                )
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
                continue

            if _match_arg(raw_value, op, value):
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
            continue

        if rtype == "arg_present":
            arg_path = rule.get("arg")
            negate = bool(rule.get("negate", False))

            if not arg_path:
                logger.warning(
                    f"hitl_rules[{idx}] for {tool_name}: arg_present missing 'arg' — fail-closed gate"
                )
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
                continue

            found, raw_value = _resolve_dot_path(args, arg_path)
            present = found and raw_value not in (None, "", [], {})
            triggered = (not present) if negate else present
            if triggered:
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
            continue

        if rtype == "tool_pattern":
            pattern = rule.get("pattern")
            if not isinstance(pattern, str) or not pattern:
                logger.warning(
                    f"hitl_rules[{idx}] for {tool_name}: tool_pattern missing/invalid 'pattern' — fail-closed gate"
                )
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
                continue
            try:
                if re.search(pattern, tool_name or "", re.IGNORECASE):
                    matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                    gated = True
            except re.error as exc:
                logger.warning(
                    f"hitl_rules[{idx}] for {tool_name}: tool_pattern regex error {exc!r} — fail-closed gate"
                )
                matched_decisions.append(_normalize_decisions(rule.get("decisions")))
                gated = True
            continue

        # Unknown/unrecognized rule type. A present-but-uninterpretable rule must
        # NOT silently disappear (that would let a typo'd type — e.g. "alway" —
        # leave a write tool ungated). Fail closed: gate it.
        logger.warning(
            f"hitl_rules[{idx}] for {tool_name}: rule type {rtype!r} not implemented — fail-closed gate"
        )
        matched_decisions.append(_normalize_decisions(rule.get("decisions")))
        gated = True

    if not gated:
        return False, []

    # Intersection across all matched rules — most restrictive wins.
    decisions = matched_decisions[0]
    for ds in matched_decisions[1:]:
        decisions = decisions & ds

    # Preserve a stable order for downstream consumers.
    ordered = [d for d in _ALL_DECISIONS if d in decisions]
    ordered += sorted(d for d in decisions if d not in _ALL_DECISIONS)

    # Fail closed on a contradictory rule set: if matched rules have disjoint
    # decision sets the intersection is empty. "Most restrictive wins" then means
    # the action cannot be approved through — return reject-only rather than
    # letting a downstream `or [...]` default widen it back to approve/reject.
    if not ordered:
        logger.warning(
            f"{tool_name}: matched HITL rules have disjoint decision sets — "
            f"failing closed (reject-only)"
        )
        return True, ["reject"]
    return True, ordered


def build_interrupt_payload(
    tool_call: dict,
    decisions: list[str],
    reason: str = "",
    prompt: str = "",
    title: str = "",
    summary: str = "",
) -> dict:
    """Construct the payload passed to LangGraph's `interrupt()`.

    The frontend reads this to render the approval UI; the API echoes the
    `tool_call_id` back via `/runs/resume`.

    ``prompt`` is the canonical user-facing approval text rendered by
    ``render_hitl_prompt``. The API surfaces it verbatim so the paused-thread
    prompt and the persisted conversation turn stay in sync.

    ``title`` and ``summary`` are agent-generated card fields (set by
    hitl_gate) and forwarded directly to the API so no additional LLM
    call is needed there.

    """
    payload = {
        "type": "tool_approval",
        "tool_call_id": tool_call.get("id") or tool_call.get("tool_call_id") or "",
        "tool_name": tool_call.get("name") or tool_call.get("tool_name") or "",
        "tool_args": tool_call.get("args") or {},
        "decisions": list(decisions) if decisions else list(_DEFAULT_DECISIONS),
        "reason": reason or "",
    }
    if prompt:
        payload["prompt"] = prompt
    if title:
        payload["title"] = title
    if summary:
        payload["summary"] = summary
    # Read-only form (edit disabled — approve/reject only) so the client can
    # render the action details as a form card. Actions on the form carry the
    # decisions with display metadata (label / variant) for v2 clients; v1
    # clients still read the top-level ``decisions`` list unchanged. Omitted
    # only when there is nothing to show at all — the text ``prompt`` above
    # always carries the approval ask.
    # Forward ``prompt`` (the rendered approval text) as the form's
    # description/fallback content instead of the long agent-generated
    # ``summary`` — the prompt is the canonical user-facing string and is what
    # we want the card to read. ``ask_user`` / ``clarification`` don't go
    # through this builder, so they're unaffected.
    form = build_tool_approval_form(
        payload["tool_args"],
        decisions=payload["decisions"],
        title=title,
        summary=prompt,
        reason=reason,
    )
    if form:
        payload["form"] = form
    return payload


def _decision_hint(decisions: list[str] | None) -> str:
    """Render the reply-guidance line from the allowed decisions.

    Uses the wire vocabulary (``submit``/``cancel``/``respond``) so the hint
    text matches the button labels the user actually sees — see
    ``_ACTION_WIRE_NAME``. Internal decisions (``approve``/``reject``) are
    translated to their wire equivalents; unknown decisions pass through
    unchanged.

    Always names every allowed decision so the user knows what's valid — in
    particular a ``respond`` gate must not render without telling the user free
    text is accepted (an empty hint would leave them stuck).
    """
    ds = [
        _ACTION_WIRE_NAME.get(d, d)
        for d in (decisions or [])
        if isinstance(d, str)
    ]
    if not ds:
        return ""
    if len(ds) == 1:
        return f"Reply *{ds[0]}* to continue."
    if len(ds) == 2:
        return f"Reply *{ds[0]}* to continue or *{ds[1]}* to cancel."
    quoted = [f"*{d}*" for d in ds]
    listed = ", ".join(quoted[:-1]) + f", or {quoted[-1]}"
    hint = f"Reply {listed}."
    if "respond" in ds:
        hint += " (Reply with any other text to send feedback instead.)"
    return hint


# Data classification: Okta Restricted — Okta Data Classification and Handling
# Standard. The HITL summary path below handles user-provided collected_data /
# user_message content (e.g. HR-case form fields) that can carry personal
# information, so this interaction content is Restricted. The sensitive-key
# denylist and value cap below are handling controls that keep secrets and
# oversized values out of the user-visible, persisted approval prompt.
#
# Args that are internal plumbing, never shown in an approval summary.
_HITL_SUMMARY_SKIP_KEYS = {"form_id", "user_context", "user_message"}

# Substrings that mark a field as sensitive — never surfaced in an approval
# prompt (which is persisted into user-visible history). Defense-in-depth on
# top of the collected_data-only restriction below.
_HITL_SENSITIVE_KEY_TOKENS = (
    "token", "secret", "password", "passwd", "credential", "api_key", "apikey",
    "authorization", "auth", "bearer", "ssn", "social_security", "private",
    "session", "cookie", "signature", "access_key", "client_secret",
)

# Cap any single summarized value so a large blob can't flood the prompt.
_HITL_SUMMARY_VALUE_MAX = 600


def _is_sensitive_key(key: str) -> bool:
    k = key.lower()
    return any(tok in k for tok in _HITL_SENSITIVE_KEY_TOKENS)


def _summarize_tool_args(tool_args: Any) -> str:
    """Readable summary of a tool call's curated form data for an approval prompt.

    Used when the call carries no ``user_message`` (e.g. ``submit_hr_case``,
    whose args are ``{collected_data, form_id}``).

    Only the nested ``collected_data`` dict is summarized — these are fields the
    user explicitly provided. We deliberately do NOT fall back to arbitrary
    top-level args: those can carry tokens, secrets, internal IDs, or other
    plumbing that must never land in user-visible, persisted history. A
    sensitive-key denylist and a per-value length cap apply as defense-in-depth.
    Returns "" when there is nothing safe to show (caller uses a generic prompt).
    """
    if not isinstance(tool_args, dict):
        return ""
    data = tool_args.get("collected_data")
    if not isinstance(data, dict):
        return ""
    lines: list[str] = []
    for key, value in data.items():
        if key in _HITL_SUMMARY_SKIP_KEYS or _is_sensitive_key(str(key)):
            continue
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            continue
        text = str(value).strip()
        if not text:
            continue
        if len(text) > _HITL_SUMMARY_VALUE_MAX:
            text = text[:_HITL_SUMMARY_VALUE_MAX].rstrip() + "…"
        label = key[2:] if key.startswith("u_") else key
        label = label.replace("_", " ").strip().capitalize()
        lines.append(f"- **{label}:** {text}")
    return "\n".join(lines)


_ACTION_META: dict[str, tuple[str, str | None]] = {
    # decision → (button label, variant)
    "approve": ("Submit", "primary"),
    "reject": ("Cancel", "floating"),
    "respond": ("Send feedback", None),
}

# Wire vocabulary for tool_approval buttons: the ``id``/``action`` fields the
# client sees (and echoes back in ``{"message": ...}``) are named after the
# button labels — ``submit``/``cancel`` — while the internal decision vocab
# (``approve``/``reject``/``respond``) stays intact for the graph, rules, and
# hitl_log. ``normalize_resume`` / ``_classify_text`` translate the wire names
# back to the internal decisions on resume.
_ACTION_WIRE_NAME: dict[str, str] = {
    "approve": "submit",
    "reject": "cancel",
}

# Canonical button order: destructive/secondary first, primary last.
_ACTION_ORDER: tuple[str, ...] = ("reject", "respond", "approve")


def _build_decision_actions(decisions: list[str] | None) -> list[dict]:
    """Turn a decisions list into display-ready ``form.actions`` entries.

    Order is stable (``reject`` → ``respond`` → ``approve``), regardless of the
    input order. Unknown decisions (rare — e.g. future extensions) are appended
    at the end with a title-cased label so a client rendering ``actions`` still
    sees every allowed decision.
    """
    seen = {d for d in (decisions or []) if isinstance(d, str) and d}
    if not seen:
        return []
    actions: list[dict] = []
    for decision in _ACTION_ORDER:
        if decision not in seen:
            continue
        label, variant = _ACTION_META[decision]
        wire = _ACTION_WIRE_NAME.get(decision, decision)
        entry: dict = {"id": wire, "label": label, "action": wire}
        if variant:
            entry["variant"] = variant
        actions.append(entry)
    for decision in decisions or []:
        if not isinstance(decision, str) or decision in _ACTION_META:
            continue
        actions.append({
            "id": decision,
            "label": decision.strip().capitalize() or decision,
            "action": decision,
        })
    return actions


def build_tool_approval_form(
    tool_args: Any,
    *,
    decisions: list[str] | None = None,
    title: str = "",
    summary: str = "",
    reason: str = "",
) -> dict | None:
    """Build the approval form for a ``tool_approval`` pause.

    The MCP values the agent is about to send are rendered as a single
    display-only ``markdown`` field (``id: "review_summary"``) — the whole
    "what you're approving" block is one rendered chunk, not a stack of
    disabled input rows. ``actions`` carries the button metadata for
    ``decisions``. The client keys off the interrupt ``type: "tool_approval"``
    to disable the card as a whole; the markdown field is inherently non-editable
    so no per-field ``readonly`` flag is emitted.

    Content source: ``collected_data`` scalars for form-tools when present,
    otherwise top-level ``tool_args`` scalars for plain MCP tools. Sensitive/
    plumbing keys are denied in either case, values are length-capped, labels
    humanized. Falls back to the ``summary`` string when nothing safe survives.

    Always returns a form when ``decisions`` is non-empty, even if no safe
    fields could be curated — the actions still need to reach the v2 client.
    Returns ``None`` only when there is nothing to show at all (no safe content,
    no summary, and no decisions).
    """
    # Show the ACTUAL MCP values the agent is about to send, as one rendered
    # markdown block. Form-tools that bundle user-supplied data under
    # ``collected_data`` (e.g. ``submit_hr_case``) win when present; otherwise
    # iterate top-level ``tool_args`` directly so plain MCP tools like
    # ``create_incident`` also get structured rows. The sensitive-key denylist
    # + skip list runs on either source, so tokens/secrets/plumbing never surface.
    lines: list[str] = []
    data: Any = None
    if isinstance(tool_args, dict):
        inner = tool_args.get("collected_data")
        data = inner if isinstance(inner, dict) else tool_args
    if isinstance(data, dict):
        for key, value in data.items():
            if key in _HITL_SUMMARY_SKIP_KEYS or _is_sensitive_key(str(key)):
                continue
            if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                continue
            text = str(value).strip()
            if not text:
                continue
            if len(text) > _HITL_SUMMARY_VALUE_MAX:
                text = text[:_HITL_SUMMARY_VALUE_MAX].rstrip() + "…"
            label = key[2:] if key.startswith("u_") else key
            label = label.replace("_", " ").strip().capitalize()
            lines.append(f"- **{label}:** {text}")

    fields: list[dict] = []
    if lines:
        fields.append({
            "id": "review_summary",
            "component_type": "markdown",
            "value": "## Submitted summary\n" + "\n".join(lines),
        })
    else:
        fallback = (summary or "").strip()
        if fallback:
            if len(fallback) > _HITL_SUMMARY_VALUE_MAX:
                fallback = fallback[:_HITL_SUMMARY_VALUE_MAX].rstrip() + "…"
            fields.append({
                "id": "review_summary",
                "component_type": "markdown",
                "value": fallback,
            })

    actions = _build_decision_actions(decisions)
    if not fields and not actions:
        # Nothing safe to show and no buttons to render — leave the form off
        # entirely; the text ``prompt`` on the interrupt still carries the ask.
        return None
    form: dict = {
        "title": (title or "Approve this action").strip() or "Approve this action",
        "fields": fields,
        "actions": actions,
    }
    desc = (summary or reason or "").strip()
    if desc:
        form["description"] = desc
    return form


def render_hitl_prompt(
    tool_name: str,
    tool_args: Any,
    decisions: list[str] | None,
    reason: str = "",
) -> str:
    """Render the canonical user-facing text for a tool-approval pause.

    Single source of truth for the approval prompt: ``HumanInputNode`` embeds
    this in the ``interrupt()`` payload (so the API surfaces it while paused)
    and persists the identical text as an AIMessage on resume, so the live
    prompt and the conversation history never drift.

    The reply-guidance line (``Reply submit / cancel …``) is deliberately
    OMITTED — the UI renders that guidance as a caption below the action
    buttons (see ``_FORM_CAPTIONS`` in the v2 router). Duplicating it in the
    body was redundant. ``decisions`` is still accepted so callers don't have
    to change; it's unused here.
    """
    user_message = tool_args.get("user_message") if isinstance(tool_args, dict) else None
    if user_message:
        # Blockquote each line so multi-line summaries stay inside the quote.
        quoted = "\n".join(f"> {line}" for line in str(user_message).splitlines())
        body = f"Before I proceed with your request, I need your approval:\n\n{quoted}"
    else:
        summary = _summarize_tool_args(tool_args)
        if summary:
            body = f"Before I proceed with your request, I need your approval:\n\n{summary}"
        else:
            body = "Before I proceed with your request, I need your approval"
    return body.strip()


def hitl_log_entries(
    prompt_text: str,
    reply_text: str,
    *,
    anchor: str = "",
    tool_call_id: str = "",
    thinking_steps: list[dict] | None = None,
) -> list[dict]:
    """Build the {ai: prompt} + {human: reply} pair for the HITL transcript.

    Single source of truth for ``hitl_log`` entry shape. Plain dicts (not
    BaseMessages) keep this channel unambiguously distinct from model-facing
    ``messages`` and trivially serializable for checkpoints. ``anchor`` is the
    id of the human message this exchange belongs to so the API can position
    it under the correct turn (transcript is cumulative across the thread).
    ``tool_call_id`` is stored on the AI entry so the API can key ``hitl_cards``
    per-HITL rather than per-turn — required for multi-HITL single-turn flows.

    ``thinking_steps`` — optional snapshot of the reasoning trail leading up to
    this pause (``[{"node": str, "text": str}, ...]``). Attached to the AI
    entry so history renderers can surface the pre-pause thinking on the HITL
    card; kept out of the human reply entry (replies don't reason). Callers
    typically pass ``get_all_thinking_steps()`` captured just before
    ``interrupt(...)`` since the run's step accumulator resets on resume.
    """
    ai_entry: dict = {"role": "ai", "content": prompt_text or "", "anchor": anchor}
    if tool_call_id:
        ai_entry["tool_call_id"] = tool_call_id
    if thinking_steps:
        ai_entry["thinking_steps"] = list(thinking_steps)
    return [
        ai_entry,
        {
            "role": "human",
            "content": reply_text or "Acknowledged",
            "anchor": anchor,
        },
    ]


def utc_now_iso() -> str:
    """Return an RFC3339-ish UTC timestamp for structured audit events."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def hash_tool_args(tool_args: Any) -> str:
    """Hash tool args for audit logs without emitting sensitive raw values."""
    try:
        payload = json.dumps(tool_args or {}, sort_keys=True, default=str, separators=(",", ":"))
    except Exception:
        payload = repr(tool_args)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _classify_text(raw_text: str) -> tuple[str, str]:
    """Classify a free-text resume reply into (decision, text).

    Affirmative/negative words map to approve/reject; the bare words
    "respond"/"answer" select that mode; anything else is treated as free-text
    feedback (decision="respond", text=<the message>).
    """
    low = raw_text.strip().lower()
    # "submit" / "cancel" are the wire names the tool_approval buttons carry
    # back — see ``_ACTION_WIRE_NAME`` — and must resolve to the internal
    # ``approve`` / ``reject`` decisions here.
    if low in {"submit", "approve", "approved", "yes", "y", "ok", "true"}:
        return "approve", ""
    if low in {"cancel", "canceled", "cancelled", "reject", "rejected", "deny", "denied", "no", "n", "false"}:
        return "reject", ""
    if low in {"respond", "answer"}:
        return low, ""
    return "respond", raw_text


def normalize_resume(raw: Any, allowed_decisions: list[str] | None = None) -> dict:
    """Coerce a heterogeneous resume payload into `{decision, text, tool_call_id}`.

    Accepts:
      - bool / truthy / "approve" / "approved"   → decision="approve"
      - falsy / "reject" / "deny" / "denied"     → decision="reject"
      - {"decision": "...", "text": "..."}       → passes through (with validation)
      - {"approved": bool, "reason": "..."}      → legacy hitl_gate shape
      - {"answer": "..."} or {"decision":"answer","text":...} → ask_user reply
      - {"form_values": {...}}                   → ask_user form submission
            (decision="answer"; label-aware rendering is done by the caller that
            holds the form spec — here we carry a JSON fallback).
      - {"message": "..."}                       → API plain-message bridge:
            classified like a bare string for tool_approval; taken verbatim as
            the answer when the only allowed decision is "answer" (ask_user).
    """
    allowed = set(allowed_decisions) if allowed_decisions else set(_DEFAULT_DECISIONS)
    decision: str = "reject"
    text: str = ""
    tool_call_id: str = ""

    if isinstance(raw, bool):
        decision = "approve" if raw else "reject"
    elif isinstance(raw, str):
        decision, text = _classify_text(raw)
    elif isinstance(raw, dict):
        tool_call_id = str(raw.get("tool_call_id") or "")
        if "decision" in raw:
            decision = str(raw.get("decision") or "").strip().lower()
            text = str(raw.get("text") or raw.get("answer") or raw.get("reason") or "")
        elif "approved" in raw:  # legacy
            decision = "approve" if raw.get("approved") else "reject"
            text = str(raw.get("reason") or "")
        elif "answer" in raw:
            decision = "answer"
            text = str(raw.get("answer") or "")
        elif "form_values" in raw:
            # ask_user form submission. The label-aware rendering happens in
            # HumanInputNode (which has the form spec); classify as an answer
            # and carry a JSON fallback for any text-only consumer.
            decision = "answer"
            fv = raw.get("form_values")
            try:
                text = json.dumps(fv, ensure_ascii=False) if isinstance(fv, dict) else str(fv or "")
            except Exception:
                text = str(fv or "")
        elif "message" in raw:
            # API plain-message bridge — one user reply, carried as {"message": ...}.
            msg = str(raw.get("message") or "")
            if allowed == {"answer"}:
                # ask_user pause: the whole message is the answer, verbatim —
                # never misread "yes"/"no" as an approve/reject decision.
                return {"decision": "answer", "text": msg, "tool_call_id": tool_call_id}
            decision, text = _classify_text(msg)
        else:
            decision = "reject"

    if decision == "answer":
        # ask_user replies use a separate channel — not subject to allowed_decisions.
        return {"decision": "answer", "text": text, "tool_call_id": tool_call_id}

    if decision not in allowed:
        logger.warning(
            f"normalize_resume: decision {decision!r} not in allowed {sorted(allowed)} — falling back to reject"
        )
        decision = "reject"

    if decision == "respond" and not text:
        logger.warning("normalize_resume: respond decision without text — falling back to reject")
        decision = "reject"

    return {"decision": decision, "text": text, "tool_call_id": tool_call_id}


def is_answer_to(pending: dict | None, raw_resume: Any) -> bool:
    """Defensive check: does the resume payload reference the pending interrupt?

    If pending has no `tool_call_id`, we accept anything (back-compat). If the
    resume payload omits the id, we also accept (single in-flight interrupt).
    Mismatch is the only rejection.
    """
    if not pending or not isinstance(pending, dict):
        return True
    pending_id = str(pending.get("tool_call_id") or "")
    if not pending_id:
        return True
    if isinstance(raw_resume, dict):
        resume_id = str(raw_resume.get("tool_call_id") or "")
        if not resume_id:
            return True
        return resume_id == pending_id
    return True


def resolve_approver(identity: dict | None) -> str:
    """Return the caller's user_id, falling back to the literal `$self`.

    Wire-only helper for `$self` rule shapes; never sourced from the model.
    """
    if not identity:
        return "$self"
    return str(identity.get("user_id") or "$self")


# Words that, when a reply STARTS with one, suggest a fresh standalone request
# rather than an answer to the clarifying/ask_user question.
_NEW_REQUEST_PREFIXES = (
    "what", "what's", "whats", "how", "why", "when", "where", "who", "which",
    "can you", "could you", "can i", "do you", "does", "is there", "are there",
    "please", "help me", "i need", "i want", "i'd like", "id like", "show me",
    "tell me", "give me", "find", "list", "create", "open", "submit", "reset",
    "book", "schedule", "cancel", "update", "change", "file", "raise", "escalate",
    "check", "look up", "lookup", "search", "add", "remove", "delete", "send",
)
# Short replies are almost always an answer fragment, never a topic change.
_TOPIC_CHANGE_MIN_WORDS = 4

# Function words are shared by almost any two English sentences, so counting them
# as "shared vocabulary" made the overlap test in is_topic_change meaningless:
# "What is the weather in SF" collided with a refundable-ticket question on
# {the, what} alone, so a total topic change was merged into the pending question
# and answered as though it were the reply. Only CONTENT words indicate the reply
# is still about the same subject.
_STOPWORDS = frozenset({
    "the", "and", "for", "are", "you", "your", "yours", "can", "could", "would",
    "what", "whats", "what's", "it's", "how", "why", "when", "where", "who", "which", "was", "were",
    "this", "that", "these", "those", "there", "here", "with", "from", "into",
    "about", "have", "has", "had", "not", "but", "any", "all", "some", "get",
    "got", "does", "did", "will", "shall", "may", "might", "must", "please",
    "need", "want", "like", "just", "now", "then", "than", "also", "more", "most",
    "its", "our", "their", "them", "they", "his", "her", "she", "him", "yes", "no",
})


def _tokens(text: str) -> set[str]:
    """Lowercase CONTENT word tokens, length >= 3, for cheap overlap checks."""
    return {
        w for w in re.findall(r"[a-z0-9']+", (text or "").lower())
        if len(w) >= 3 and w not in _STOPWORDS
    }


def is_topic_change(question: str, reply: str) -> bool:
    """Cheap heuristic: is `reply` a NEW standalone request, not an answer to `question`?

    SCOPE: in-skill ``ask_user`` replies ONLY (execute_mcp_tool), where the sole
    decision is whether to tell the model "the user did not answer" instead of
    feeding the reply back as the missing tool argument. It is NOT a router.

    The pre-routing clarification path used to call this to decide abandon vs.
    merge, and that was wrong: the guard below returns False for ANY reply under
    ``_TOPIC_CHANGE_MIN_WORDS`` words, so a flat subject change ("who is dex") was
    silently concatenated onto the pending question and routed to the previous
    skill. Clarification replies now go through followup_check, whose `relation`
    axis makes that judgement with the resolver LLM and the full conversation.
    The same short-reply blindness still applies on the ask_user path — a terse
    off-topic reply is fed back as the missing detail — which is tolerated because
    mid-skill re-routing is out of scope; the skill degrades rather than misroutes.

    Fail-safe toward "not a topic change" (False) when uncertain, since
    treating a genuine answer as a topic change is the worse error (it would drop
    the user's reply). Conservative by design:

      - empty / short reply (< _TOPIC_CHANGE_MIN_WORDS words) → False (answer fragment)
      - reply that reads like a standalone request (ends with '?' or starts with a
        new-request prefix) AND shares little vocabulary with the question → True
      - otherwise → False
    """
    r = (reply or "").strip()
    if not r:
        return False
    words = r.split()
    if len(words) < _TOPIC_CHANGE_MIN_WORDS:
        return False

    low = r.lower()
    looks_standalone = low.endswith("?") or any(
        low.startswith(p) for p in _NEW_REQUEST_PREFIXES
    )
    if not looks_standalone:
        return False

    # A standalone-looking reply that still talks about the same thing as the
    # question is a verbose answer, not a topic change — require ZERO shared
    # CONTENT words (stopwords are filtered by _tokens, so any remaining overlap
    # is a real subject-word match).
    q_tokens = _tokens(question)
    if not q_tokens:
        # No question context to compare against — trust the standalone signal.
        return True
    overlap = q_tokens & _tokens(r)
    return len(overlap) == 0
