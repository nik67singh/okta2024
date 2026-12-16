"""Rendering helpers for HITL interrupt payloads.

Shared between the web/CLI router (``api/v1/routers/langgraph.py``) and the
Slack surface (``slack_agent.py``, ``slack_hitl.py``) — a service module, not
a router, so it can be imported from either side without inverting the
dependency direction (routers depend on services, never the reverse).

Data classification: Okta Restricted — interrupt payloads can carry the raw
arguments of an action pending approval (e.g. ``tool_args``), which may
include employee personal information.
"""

from __future__ import annotations

from typing import Any

from app.services.slack_markdown import escape_mrkdwn, markdown_to_slack_blocks


def format_interrupt_prompt(payload: dict[str, Any]) -> str:
    """Render a stored HITL interrupt payload as user-facing text.

    For ``tool_approval``, the agent's ``tool_args`` typically carries a
    ``user_message`` summarising the action; we surface that verbatim and
    deliberately omit ``tool_name`` and ``user_context`` (internal/metadata,
    not for the end user). Unknown interrupt types fall back to a generic
    prompt so the user is never left looking at a frozen thread with no
    signal.
    """
    # Prefer the canonical prompt rendered agent-side (build_interrupt_payload).
    # It is the exact text HumanInputNode persists into the conversation on
    # resume, so the paused prompt and the message history stay identical.
    pre_rendered = payload.get("prompt")
    if isinstance(pre_rendered, str) and pre_rendered.strip():
        return pre_rendered.strip()

    interrupt_type = payload.get("type", "")
    decisions = [d for d in (payload.get("decisions") or []) if isinstance(d, str)]
    decision_hint = (
        f"Reply **{decisions[0]}** to continue or **{decisions[1]}** to cancel."
        if len(decisions) == 2
        else ""
    )
    if interrupt_type == "tool_approval":
        args = payload.get("tool_args") or {}
        user_message = args.get("user_message") if isinstance(args, dict) else None
        if user_message:
            # Prefix every line with `> ` so multi-line summaries stay inside
            # the blockquote (lazy continuation is renderer-dependent). Blank
            # line after so the decision hint isn't absorbed into the quote.
            quoted = "\n".join(f"> {line}" for line in user_message.splitlines())
            return (
                f"I'd like to take this action on your behalf:\n\n"
                f"{quoted}\n\n"
                f"{decision_hint}"
            ).strip()
        return (
            f"I'd like to take an action on your behalf. {decision_hint}".strip()
        )
    if interrupt_type in ("ask_user", "clarification"):
        question = payload.get("question")
        if isinstance(question, str) and question.strip():
            return question.strip()
        # Fallback: derive text from the form's field labels when no ``question``
        # string was carried (e.g. a form-only ask_user payload).
        form = payload.get("form")
        if isinstance(form, dict):
            labels = [
                str(f.get("label")).strip()
                for f in (form.get("fields") or [])
                if isinstance(f, dict) and str(f.get("label") or "").strip()
            ]
            if labels:
                return "\n".join(
                    f"{i}. {label}" for i, label in enumerate(labels, start=1)
                ) if len(labels) > 1 else labels[0]
        return "Could you share a few more details so I can continue?"
    return f"The agent is waiting for your input. {decision_hint}".strip()


def is_tool_approval(payload: dict[str, Any]) -> bool:
    """True when the paused interrupt is a ``tool_approval`` (Submit/Cancel)."""
    return str(payload.get("type", "")) == "tool_approval"


def is_ask_user_or_clarification(payload: dict[str, Any]) -> bool:
    """True when the paused interrupt is ``ask_user`` or ``clarification``."""
    return str(payload.get("type", "")) in ("ask_user", "clarification")


def is_single_text_question(interrupt_type: str, fields: list[dict[str, Any]]) -> bool:
    """True for an ask_user/clarification that is just one free-text question.

    Such a pause needs no form: the client shows the prompt as a plain message
    and the user answers in the normal chat input, which resumes the thread via
    the ``{"message": ...}`` bridge. Structured pickers, multi-field forms and
    every other interrupt type still need their form. Shared by the v2 router
    and the Slack surface so the two cannot drift apart.
    """
    return (
        interrupt_type in ("ask_user", "clarification")
        and len(fields) == 1
        and fields[0].get("component_type") == "input_text"
    )


def modal_form(payload: dict[str, Any]) -> dict[str, Any] | None:
    """The interrupt's form when it still needs Slack's "Fill out form" modal,
    else ``None`` (no form, or a single free-text question — see
    ``is_single_text_question``)."""
    form = payload.get("form")
    if not isinstance(form, dict):
        return None
    fields = [f for f in (form.get("fields") or []) if isinstance(f, dict)]
    if is_single_text_question(str(payload.get("type", "")), fields):
        return None
    return form


# Matches the web UI's own labeling for this interrupt type (see
# ``_ACTION_META`` in ``backend/agent/agent_core/services/human_interaction.py``:
# approve -> ("Submit", "primary"), reject -> ("Cancel", "floating")) so the
# two renderings of the same interrupt use the same vocabulary.
_BUTTON_LABEL = {"approve": "Submit", "reject": "Cancel"}
# Slack Block Kit buttons only support "primary" (green) or "danger" (red);
# omitting "style" gives the default neutral/gray button, which is the
# correct equivalent of the web's "floating" (ghost/secondary) Cancel variant
# — reject deliberately has no entry here, not a "danger" style.
_BUTTON_STYLE = {"approve": "primary"}

# Slack's hard limit on a `header` block's text.
_MAX_HEADER_TEXT_LEN = 150


def _header_block(text: str) -> dict[str, Any]:
    """A bold `header` block — Slack's largest text size, valid in a regular
    channel message (not modal-only). Gives each HITL pause a visual anchor
    so consecutive Dex messages in a thread don't all read as the same
    undifferentiated block of gray text."""
    return {"type": "header", "text": {"type": "plain_text", "text": text[:_MAX_HEADER_TEXT_LEN]}}


def _encode_decision_value(decision: str, tool_call_id: str) -> str:
    """Pack the decision and the interrupt's own ``tool_call_id`` into one
    button ``value`` — the only field a ``block_actions`` click round-trips
    verbatim. ``tool_call_id`` never contains ``:`` (it's an opaque LangGraph
    tool-call id), so a plain split is safe; parsed back apart in
    ``slack_events.py``.
    """
    return f"{decision}:{tool_call_id}" if tool_call_id else decision


def build_approval_blocks(
    *, prompt: str, decisions: list[str], tool_call_id: str = "",
) -> list[dict[str, Any]]:
    """Render a Slack Block Kit Submit/Cancel card.

    ``prompt`` is GFM (``format_interrupt_prompt`` emits GFM, e.g. ``**text**``
    bold) — converted via ``markdown_to_slack_blocks`` rather than dropped
    straight into one mrkdwn ``section``, so a tool_args-derived summary that
    happens to contain a table or list still renders correctly. Follows the
    same overall shape as the existing "Connect Okta account" button
    (``slack_agent.py::_send_connect_prompt``): body blocks, then an
    ``actions`` block appended after — but each button here carries a
    ``value`` encoding the decision (and, when known, the interrupt's own
    ``tool_call_id``) instead of a ``url``, since a ``value`` button
    round-trips through Slack as a ``block_actions`` interactivity payload
    rather than opening a link, which is what lets a click resume the paused
    run. The embedded ``tool_call_id`` lets the resume handler notice a
    stale click against an interrupt that already resolved and moved on,
    rather than blindly resuming whatever the thread happens to be paused on
    now.

    A leading header + divider gives this card a visual anchor distinct from
    an ask_user/clarification pause, since several pauses can land back to
    back in the same thread with nothing else to tell them apart at a glance.

    Unrecognized decisions (anything other than approve/reject — e.g. a
    ``respond`` free-text option) are silently omitted; they are handled by
    the user typing a plain reply instead of clicking a button.
    """
    blocks: list[dict[str, Any]] = [
        _header_block("✅ Approval needed"),
        {"type": "divider"},
        *markdown_to_slack_blocks(prompt),
    ]
    elements = [
        {
            "type": "button",
            "text": {"type": "plain_text", "text": _BUTTON_LABEL[d]},
            "action_id": f"hitl_decision:{d}",
            "value": _encode_decision_value(d, tool_call_id),
            **({"style": _BUTTON_STYLE[d]} if d in _BUTTON_STYLE else {}),
        }
        for d in decisions
        if d in _BUTTON_LABEL
    ]
    if elements:
        blocks.append({"type": "actions", "block_id": "hitl_approval", "elements": elements})
    return blocks


ASK_USER_OPEN_MODAL_ACTION_ID = "hitl_ask_user_open_modal"
ASK_USER_MODAL_CALLBACK_ID = "hitl_ask_user_modal"

# Slack's own limits.
_MAX_SELECT_OPTIONS = 100
# Option object `text` — docs.slack.dev/reference/block-kit/composition-objects/option-object.
_MAX_OPTION_TEXT_LEN = 75
# Input block `label` — docs.slack.dev/reference/block-kit/blocks/input-block. For a single-field
# ask_user form the label IS the question text, so this must not share _MAX_OPTION_TEXT_LEN's
# much tighter Option-object limit or a normal-length question gets cut off mid-sentence.
_MAX_LABEL_TEXT_LEN = 2000
_MAX_MODAL_TITLE_LEN = 24

# component_type -> Slack Block Kit element type used inside a modal `input`
# block. Only 5 component_types ever reach the wire (FieldType literal,
# backend/agent/agent_core/services/tools/ask_user.py) — every other key here
# exists only because a modal (unlike a plain message) has a real element for
# it: plain_text_input for input_text, radio_buttons for toggle (fixed
# Yes/No — not checkboxes, which would wrongly allow zero-or-both), datepicker
# for date_picker.
_TOGGLE_OPTIONS = [{"text": {"type": "plain_text", "text": "Yes"}, "value": "yes"},
                    {"text": {"type": "plain_text", "text": "No"}, "value": "no"}]


def build_ask_user_prompt_blocks(*, question: str, form: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The channel message for an ``ask_user``/``clarification`` pause.

    The question text, plus a single "Fill out form" button when a form exists —
    every per-field element now lives in the modal opened by that button
    (``build_ask_user_modal_view``), not in this message. A form-less pause
    (plain clarification with no structured fields) renders as plain text
    with no button, same as before.
    """
    blocks: list[dict[str, Any]] = [
        *markdown_to_slack_blocks(question),
    ]
    if isinstance(form, dict) and (form.get("fields") or []):
        blocks.append(
            {
                "type": "actions",
                "block_id": "hitl_ask_user_open",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "Fill out form"},
                        "action_id": ASK_USER_OPEN_MODAL_ACTION_ID,
                        "style": "primary",
                    }
                ],
            }
        )
    return blocks


_MAX_SUMMARY_TEXT_LEN = 2900  # Slack section text caps at 3000 chars


def build_submitted_summary_text(form: dict[str, Any], values: dict[str, Any]) -> str:
    """Question/answer recap of a submitted form — the Slack counterpart of
    the web UI's "Submitted summary" bubble (``formValuesToText`` in
    ``frontend/src/lib/hitlForm.ts``). Select values are shown as their
    option labels; unanswered fields read "None"."""
    lines: list[str] = []
    for field in form.get("fields") or []:
        if not isinstance(field, dict) or field.get("component_type") == "info_banner":
            continue
        field_id = str(field.get("id") or "").strip()
        if not field_id:
            continue
        label = escape_mrkdwn(str(field.get("label") or "").strip() or field_id)
        labels_by_value = {value: opt_label for opt_label, value in _option_pairs(field)}
        raw = values.get(field_id)
        entries = raw if isinstance(raw, list) else [raw]
        shown = [
            escape_mrkdwn(labels_by_value.get(str(e), str(e))) for e in entries if e not in (None, "")
        ]
        lines.append(f"• *{label}:* {', '.join(shown) if shown else 'None'}")
    text = "*Submitted summary*\n\n" + "\n".join(lines)
    text = text[:_MAX_SUMMARY_TEXT_LEN]
    # Don't leave a half-cut entity (e.g. "&am") at the truncation point.
    amp = text.rfind("&")
    if amp != -1 and ";" not in text[amp:]:
        text = text[:amp]
    return text


def _option_pairs(field: dict[str, Any]) -> list[tuple[str, str]]:
    """(label, value) pairs for a select/multi_select field's options,
    truncated to Slack's option-count/text-length limits."""
    pairs: list[tuple[str, str]] = []
    for opt in field.get("options") or []:
        if not isinstance(opt, dict):
            continue
        label = str(opt.get("label") or opt.get("value") or "").strip()
        value = str(opt.get("value") or opt.get("label") or "").strip()
        if label and value:
            pairs.append((label[:_MAX_OPTION_TEXT_LEN], value[:_MAX_OPTION_TEXT_LEN]))
    return pairs[:_MAX_SELECT_OPTIONS]


def _modal_input_block(field: dict[str, Any]) -> dict[str, Any] | None:
    """One modal ``input`` block for a single form field, or ``None`` when
    the field has no usable id."""
    field_id = str(field.get("id") or "").strip()
    if not field_id:
        return None
    component_type = field.get("component_type") or "input_text"
    label = str(field.get("label") or "").strip() or field_id
    required = bool(field.get("required", True))

    option_pairs = _option_pairs(field) if component_type in ("select", "multi_select") else []
    # A static_select/multi_static_select with zero options is rejected
    # outright by views.open (for the WHOLE modal, not just this field) — an
    # options-less select/multi_select degrades to plain_text_input instead,
    # mirroring _field_spec_to_wire's own defensive downgrade agent-side.
    if component_type in ("select", "multi_select") and not option_pairs:
        component_type = "input_text"

    if component_type == "select":
        element: dict[str, Any] = {
            "type": "static_select",
            "action_id": field_id,
            "options": [
                {"text": {"type": "plain_text", "text": lbl}, "value": val}
                for lbl, val in option_pairs
            ],
        }
    elif component_type == "multi_select":
        element = {
            "type": "multi_static_select",
            "action_id": field_id,
            "options": [
                {"text": {"type": "plain_text", "text": lbl}, "value": val}
                for lbl, val in option_pairs
            ],
        }
    elif component_type == "toggle":
        element = {
            "type": "radio_buttons",
            "action_id": field_id,
            "options": _TOGGLE_OPTIONS,
        }
        # `required` already carries the agent's own resolved default
        # (_TYPE_DEFAULT_REQUIRED defaults toggle to False) — not overridden
        # here, since the agent can also explicitly set `required: true` for
        # a toggle it needs an answer on.
    elif component_type == "date_picker":
        element = {"type": "datepicker", "action_id": field_id}
    else:
        element = {
            "type": "plain_text_input",
            "action_id": field_id,
            "multiline": True,
        }

    return {
        "type": "input",
        "block_id": field_id,
        "label": {"type": "plain_text", "text": label[:_MAX_LABEL_TEXT_LEN] or " "},
        "optional": not required,
        "element": element,
    }


def build_ask_user_modal_view(*, form: dict[str, Any], private_metadata: str) -> dict[str, Any]:
    """The ``view`` payload for ``views.open`` — one ``input`` block per form
    field, keyed by the field's own wire id (``q1``, ``q2``, ...) so
    ``view_submission``'s ``state.values`` maps straight back with no
    separate id-tracking (see ``extract_modal_form_values``).

    ``private_metadata`` carries the channel_id/thread_ts/card_message_ts the
    ``view_submission``/``view_closed`` handlers need to resume the right
    thread — Slack's own modal payload carries no channel/thread context
    (unlike a ``block_actions`` click), so this is the only place to smuggle
    it through. Caller is responsible for JSON-encoding it.
    """
    blocks = [
        block
        for block in (
            _modal_input_block(field)
            for field in form.get("fields") or []
            if isinstance(field, dict)
        )
        if block is not None
    ]
    title = str(form.get("title") or "A few more details").strip() or "A few more details"
    return {
        "type": "modal",
        "callback_id": ASK_USER_MODAL_CALLBACK_ID,
        "private_metadata": private_metadata,
        "notify_on_close": True,
        "title": {"type": "plain_text", "text": title[:_MAX_MODAL_TITLE_LEN]},
        "submit": {"type": "plain_text", "text": "Continue"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": blocks,
    }


def extract_modal_form_values(
    view: dict[str, Any], form: dict[str, Any]
) -> dict[str, str | list[str]]:
    """Read a ``view_submission``'s ``view.state.values`` back into
    ``{field_id: value}``, one entry per field the form actually declared.

    Dispatches on each field's own ``component_type`` (mirrors the inline
    card's retired ``_selected_form_values`` in shape, but also handles
    ``plain_text_input``, ``radio_buttons``, and ``datepicker`` — element
    types a modal can carry that a plain message never could). A field the
    user left blank is simply absent from the result, matching the agent's
    existing tolerance for a partial ``form_values`` submission
    (``render_form_answers`` in ``backend/agent/agent_core/services/tools/
    ask_user.py`` skips missing keys with no validation error).

    A ``multi_select`` answer is kept as a ``list[str]``, not joined into a
    comma-separated string — ``render_form_answers``'s own ``multi_select``
    branch only accepts a list/tuple (``_render_one``, same module) and
    silently renders a string as empty, so joining here would make a real
    multi-select answer vanish before it ever reaches the model.
    """
    values = ((view or {}).get("state") or {}).get("values") or {}
    out: dict[str, str | list[str]] = {}
    for field in form.get("fields") or []:
        if not isinstance(field, dict):
            continue
        field_id = str(field.get("id") or "").strip()
        if not field_id:
            continue
        element = (values.get(field_id) or {}).get(field_id)
        if not isinstance(element, dict):
            continue

        text_value = element.get("value")
        if isinstance(text_value, str) and text_value.strip():
            out[field_id] = text_value.strip()
            continue

        single = element.get("selected_option")
        if isinstance(single, dict):
            value = str(single.get("value", "")).strip()
            if value:
                out[field_id] = value
            continue

        multi = element.get("selected_options")
        if isinstance(multi, list):
            vals = [str(o.get("value", "")).strip() for o in multi if isinstance(o, dict)]
            vals = [v for v in vals if v]
            if vals:
                out[field_id] = vals
            continue

        date_value = element.get("selected_date")
        if isinstance(date_value, str) and date_value.strip():
            out[field_id] = date_value.strip()
    return out
