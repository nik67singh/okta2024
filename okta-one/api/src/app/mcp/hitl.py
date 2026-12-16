"""Text fallback for Dex pauses (HITL) on hosts without MCP Apps.

A host can answer Dex's questions and cancel a pending action. It cannot
approve one: approval needs a human click in a UI, so a model that reads a
prompt injection, or decides on its own, cannot submit on the user's behalf.
Until an MCP App carries that click, the user approves in the Dex web app.

Every resume value is built here as an explicit shape. Never resume an
approval pause with free text: the agent classifies "yes", "ok" or "submit"
as approve.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.hitl_render import format_interrupt_prompt, is_tool_approval

# Display-only form components; they carry no answer.
_DISPLAY_ONLY = frozenset({"markdown", "info_banner"})

DECISIONS = ("answer", "feedback", "cancel", "submit")


@dataclass(frozen=True)
class Pause:
    """The interrupt a paused thread is waiting on, as the MCP surface sees it."""

    kind: str  # "approval" or "question"
    prompt: str
    tool_call_id: str
    can_give_feedback: bool
    fields: list[dict[str, Any]]


def describe_pause(interrupt: dict[str, Any]) -> Pause:
    approval = is_tool_approval(interrupt)
    decisions = [d for d in (interrupt.get("decisions") or []) if isinstance(d, str)]
    fields: list[dict[str, Any]] = []
    form = interrupt.get("form")
    if not approval and isinstance(form, dict):
        for field in form.get("fields") or []:
            if not isinstance(field, dict) or not field.get("id"):
                continue
            if field.get("component_type") in _DISPLAY_ONLY:
                continue
            entry: dict[str, Any] = {
                "id": str(field["id"]),
                "label": str(field.get("label") or field["id"]),
                "type": str(field.get("component_type") or "input_text"),
                "required": bool(field.get("required")),
            }
            options = [
                {"value": str(o.get("value")), "label": str(o.get("label") or o.get("value"))}
                for o in (field.get("options") or [])
                if isinstance(o, dict) and o.get("value") is not None
            ]
            if options:
                entry["options"] = options
            fields.append(entry)
    return Pause(
        kind="approval" if approval else "question",
        prompt=format_interrupt_prompt(interrupt),
        tool_call_id=str(interrupt.get("tool_call_id") or ""),
        can_give_feedback=approval and "respond" in decisions,
        fields=fields,
    )


def _field_line(field: dict[str, Any]) -> str:
    parts = [f'"{field["id"]}"', field["type"], "required" if field["required"] else "optional"]
    options = field.get("options")
    if options:
        parts.append("one of: " + ", ".join(f'"{o["value"]}" ({o["label"]})' for o in options))
    return f"- {field['label']} ({'; '.join(parts)})"


def pause_text(pause: Pause, *, thread_id: str, web_url: str) -> str:
    """The tool result text for a paused thread, written for the host's model."""
    if pause.kind == "approval":
        lines = [
            "Dex has prepared an action and is waiting for the user to approve it.",
            "NOTHING HAS BEEN SUBMITTED YET.",
            "",
            pause.prompt,
            "",
            "Show the details above to the user, then tell them, including this link:",
            f'"This has not been submitted yet. To submit it, open {web_url} and click Submit."',
            "You cannot submit it for them.",
            f'- To cancel: call dex_respond with thread_id "{thread_id}" and decision "cancel".',
        ]
        if pause.can_give_feedback:
            lines.append(
                f'- To change it: call dex_respond with thread_id "{thread_id}", '
                'decision "feedback", and the change in "answer".'
            )
        lines.append("Do not tell the user that it was submitted.")
        return "\n".join(lines)

    lines = [
        "Dex needs more information from the user before it can continue.",
        "Nothing has been submitted yet.",
        "",
        pause.prompt,
    ]
    if pause.fields:
        lines += ["", "Fields:", *(_field_line(f) for f in pause.fields)]
    lines += [
        "",
        "Ask the user. Use only what the user tells you; do not guess the answers.",
        f'Then call dex_respond with thread_id "{thread_id}", decision "answer", and the '
        'reply in "answer".'
        + (
            ' You can also send the values in "form_values", keyed by field id.'
            if pause.fields
            else ""
        ),
        f'To stop, call dex_respond with thread_id "{thread_id}" and decision "cancel".',
        f"The user can also answer at {web_url}.",
    ]
    return "\n".join(lines)


def pause_structured(pause: Pause, *, thread_id: str, web_url: str) -> dict[str, Any]:
    actions = ["cancel"] + (["feedback"] if pause.can_give_feedback else [])
    if pause.kind == "question":
        actions.insert(0, "answer")
    data: dict[str, Any] = {
        "thread_id": thread_id,
        "status": "needs_input",
        "input_type": pause.kind,
        "submitted": False,
        "host_actions": actions,
        "web_url": web_url,
    }
    if pause.tool_call_id:
        data["tool_call_id"] = pause.tool_call_id
    if pause.fields:
        data["fields"] = pause.fields
    return data


class RefusedDecision(Exception):
    """The decision is not allowed for this pause. ``reason`` is shown to the model."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def resume_value(
    pause: Pause,
    *,
    decision: str,
    answer: str,
    form_values: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build the LangGraph resume value for a host decision, or refuse it."""
    value: dict[str, Any]
    if decision == "submit":
        raise RefusedDecision("Only the user can submit, in the Dex web app.")
    if decision == "cancel":
        # Matches what the web app's Cancel sends; the agent maps it to reject/cancel.
        value = {"message": "cancel"}
    elif pause.kind == "approval":
        if decision != "feedback" or not pause.can_give_feedback:
            raise RefusedDecision('For this action, use decision "cancel", or let the user submit.')
        if not answer.strip():
            raise RefusedDecision('Put the requested change in "answer".')
        # Explicit shape: free text would be classified, and "ok" means approve.
        value = {"decision": "respond", "text": answer.strip()}
    elif decision == "answer":
        if form_values:
            value = {"form_values": form_values}
        elif answer.strip():
            value = {"message": answer.strip()}
        else:
            raise RefusedDecision('Put the user\'s reply in "answer".')
    else:
        raise RefusedDecision('For a question, use decision "answer" or "cancel".')
    if pause.tool_call_id:
        value["tool_call_id"] = pause.tool_call_id
    return value
