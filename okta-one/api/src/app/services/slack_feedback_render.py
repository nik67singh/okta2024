"""Rendering helpers for thumbs up/down feedback on Slack agent replies.

Shared by slack_agent.py (building the buttons on a finalized stream),
slack_feedback.py (building the thumbs-down modal and parsing its
submission), and slack_events.py (the action_id/callback_id constants used
for interactivity dispatch).

Data classification: Okta Restricted — carries employee identity indirectly
via ids passed through private_metadata (for example channel_id, thread_ts,
message_ts, and message_id). Question/answer content is not stored in
private_metadata; it is re-fetched from LangGraph when feedback is
submitted.
"""

from __future__ import annotations

import json
from typing import Any

from app.services.slack_markdown import markdown_to_slack_blocks

# Mirrors NEGATIVE_REASONS in frontend/src/components/FeedbackWidget/FeedbackWidget.tsx —
# keep in sync; a reason added on web with no Slack equivalent produces
# feedback rows that can't be filtered consistently between surfaces.
NEGATIVE_REASONS = [
    "Personalization issue",
    "Not factually correct",
    "Safety concern",
    "Missing content",
    "Slow or buggy",
]

FEEDBACK_UP_ACTION_ID = "feedback:helpful"
FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID = "feedback:open_modal"
FEEDBACK_MODAL_CALLBACK_ID = "feedback_modal"
FEEDBACK_BLOCK_ID = "feedback_buttons"

# Slack action `value` hard limit (2000 chars) — message_id is a LangChain-
# generated short id, well under this, but length is defensively enforced
# rather than assumed.
_MAX_ACTION_VALUE_LEN = 2000


def build_feedback_blocks(
    *, message_id: str, selected: bool | None = None,
) -> list[dict[str, Any]]:
    """The thumbs up/down `actions` block appended to a finalized stream.

    Thumbs-up value is the bare message_id (round-trips through block_actions
    and is handled immediately, no modal). Thumbs-down is a *different*
    action_id (`open_modal`, not `helpful`) because its click must open a
    modal via views.open rather than insert feedback directly.

    ``selected`` marks which button reflects the last-submitted feedback for
    this message, so the buttons stay live (clickable, re-switchable) rather
    than being replaced by a static confirmation note. Slack buttons have no
    native pressed/toggle state, so this is simulated with ``style`` plus a
    checkmark appended to the button's own text. ``None`` (the initial
    render, before any submission) renders both buttons plain.
    """
    value = message_id[:_MAX_ACTION_VALUE_LEN]
    up_selected = selected is True
    down_selected = selected is False
    return [
        {
            "type": "actions",
            "block_id": FEEDBACK_BLOCK_ID,
            "elements": [
                {
                    "type": "button",
                    "text": {
                        "type": "plain_text",
                        "text": "👍 ✓" if up_selected else "👍",
                        "emoji": True,
                    },
                    "action_id": FEEDBACK_UP_ACTION_ID,
                    "value": value,
                    **({"style": "primary"} if up_selected else {}),
                },
                {
                    "type": "button",
                    "text": {
                        "type": "plain_text",
                        "text": "👎 ✓" if down_selected else "👎",
                        "emoji": True,
                    },
                    "action_id": FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID,
                    "value": value,
                    **({"style": "danger"} if down_selected else {}),
                },
            ],
        }
    ]


def build_feedback_result_blocks(
    *,
    answer_text: str,
    message_id: str,
    helpful: bool,
    extra_blocks: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Full block list for ``chat.update`` after a submission lands.

    ``chat.update`` replaces the ENTIRE rendered body with whatever
    ``blocks`` are passed — the top-level ``text`` is only a notification
    fallback, not shown alongside blocks. So this must re-render the
    answer itself — through the same GFM-to-Slack-mrkdwn conversion the
    original post used (``markdown_to_slack_blocks``), not just chunked raw
    text, or a GFM table/list/link in the answer reaches Slack as literal
    pipes/asterisks — and append the live feedback buttons plus a thank-you
    note, rather than replacing the actions block with a static
    confirmation.

    ``extra_blocks`` renders between the answer and the feedback buttons —
    the caller's citation blocks (``_source_blocks`` in slack_agent.py),
    mirroring ``_stop_stream``'s own ``extra_blocks`` ordering so citations
    present on the original post survive a feedback-click re-render too.
    """
    blocks: list[dict[str, Any]] = list(markdown_to_slack_blocks(answer_text))
    blocks.extend(extra_blocks or [])
    blocks.extend(build_feedback_blocks(message_id=message_id, selected=helpful))
    blocks.append(
        {
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": "Thanks for your feedback!"}],
        }
    )
    return blocks


def build_feedback_modal_view(*, private_metadata: str) -> dict[str, Any]:
    """The view payload for views.open on a thumbs-down click.

    private_metadata carries everything the view_submission handler needs
    (channel_id, thread_ts, message_ts, message_id) since the modal payload
    carries neither channel nor message context on its own.
    """
    checkbox_options = [
        {"text": {"type": "plain_text", "text": reason}, "value": reason}
        for reason in NEGATIVE_REASONS
    ]
    return {
        "type": "modal",
        "callback_id": FEEDBACK_MODAL_CALLBACK_ID,
        "private_metadata": private_metadata,
        "notify_on_close": False,
        "title": {"type": "plain_text", "text": "What felt off?"},
        "submit": {"type": "plain_text", "text": "Send feedback"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": [
            {
                "type": "input",
                "block_id": "feedback_reasons",
                "label": {"type": "plain_text", "text": "Select any that apply"},
                "optional": False,
                "element": {
                    "type": "checkboxes",
                    "action_id": "feedback_reasons",
                    "options": checkbox_options,
                },
            },
            {
                "type": "input",
                "block_id": "feedback_comment",
                "label": {"type": "plain_text", "text": "Tell us more"},
                "optional": True,
                "element": {
                    "type": "plain_text_input",
                    "action_id": "feedback_comment",
                    "multiline": True,
                },
            },
        ],
    }


def extract_feedback_modal_values(view: dict[str, Any]) -> tuple[list[str], str]:
    """Read a feedback modal's view_submission state into (reasons, comment)."""
    values = ((view or {}).get("state") or {}).get("values") or {}
    reasons: list[str] = []
    reasons_el = (values.get("feedback_reasons") or {}).get("feedback_reasons") or {}
    for opt in reasons_el.get("selected_options") or []:
        if isinstance(opt, dict):
            val = str(opt.get("value", "")).strip()
            if val:
                reasons.append(val)
    comment_el = (values.get("feedback_comment") or {}).get("feedback_comment") or {}
    comment = str(comment_el.get("value") or "").strip()
    return reasons, comment


def encode_feedback_private_metadata(
    *, channel_id: str, thread_ts: str, message_ts: str, message_id: str,
) -> str:
    """JSON-encode the context a thumbs-down modal needs to survive to its
    view_submission. question/answer/skills/run_id are deliberately NOT
    carried here — private_metadata has a 3000-char Slack limit and an
    answer can run long; they are re-fetched from LangGraph thread state in
    the submission handler instead.
    """
    return json.dumps(
        {
            "channel_id": channel_id,
            "thread_ts": thread_ts,
            "message_ts": message_ts,
            "message_id": message_id,
        }
    )


def decode_feedback_private_metadata(view: dict[str, Any]) -> dict[str, str] | None:
    raw = view.get("private_metadata") if isinstance(view, dict) else None
    if not isinstance(raw, str) or not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    channel_id = str(data.get("channel_id") or "")
    thread_ts = str(data.get("thread_ts") or "")
    message_id = str(data.get("message_id") or "")
    if not (channel_id and thread_ts and message_id):
        return None
    return {
        "channel_id": channel_id,
        "thread_ts": thread_ts,
        "message_ts": str(data.get("message_ts") or ""),
        "message_id": message_id,
    }
