"""Shared feedback-context resolution — pulling question/answer/skills/
source_docs/run_id for a given (thread, message_id) out of LangGraph thread
state, and emitting the structured `user_feedback` log event.

Used by both api/v1/routers/langgraph.py::submit_feedback (web/CLI) and
slack_feedback.py (Slack) so the two surfaces stay in lockstep on how a
feedback row's metadata is derived.

Data classification: Okta Restricted — handles question/answer text and
user identifiers, hashed before logging.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from observability import get_logger

from app.services.langgraph_client import LangGraphApiError, LangGraphClient, extract_source_list

if TYPE_CHECKING:
    from app.api.v1.schemas import Source

logger = get_logger(__name__)


def hash_pii(value: str | None) -> str | None:
    """Return a sha256 digest of a free-text value, for logging without exposing PII."""
    if not value:
        return value
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass
class FeedbackContext:
    question: str = ""
    answer: str = ""
    # Raw response_metadata["skills"] entries (e.g. {"skill_name", "skill_type",
    # "status", "result_summary"}) — this is what the pre-existing user_feedback
    # log event's payload.skills carries, so log_user_feedback must keep reading
    # this field, not a flattened one.
    skills_used: list[dict[str, Any]] = field(default_factory=list)
    # Flattened skill names only, for feedback_repository.insert's TEXT[] column.
    skill_names: list[str] = field(default_factory=list)
    source_docs: list[str] = field(default_factory=list)
    # Full {uri, title} pairs, for a UI re-render (e.g. Slack's feedback-click
    # chat.update) that needs a title, not just source_docs' flattened URIs.
    sources: list[Source] | None = None
    run_id: str | None = None


async def lookup_feedback_context(
    *, langgraph: LangGraphClient, thread_id: str, message_id: str, access_token: str,
) -> FeedbackContext:
    """Scan a thread's checkpointed state for the AI message matching
    message_id and pull its response_metadata plus the preceding human
    message as the question.

    Fails soft: a LangGraphApiError or missing message leaves every field at
    its default — the caller still inserts a feedback row with blank
    question/answer/skills rather than dropping the feedback outright, since
    the click itself (helpful=true/false) is the signal that matters most.
    """
    context = FeedbackContext()
    try:
        state = await langgraph.get_thread_state(thread_id, access_token)
    except LangGraphApiError:
        return context

    messages = (state.get("values") or {}).get("messages") or []
    for idx, msg in enumerate(messages):
        if not (isinstance(msg, dict) and msg.get("id") == message_id):
            continue
        content = msg.get("content")
        if isinstance(content, str):
            context.answer = content
        meta = msg.get("response_metadata")
        if not isinstance(meta, dict):
            meta = {}
        skills_raw = meta.get("skills")
        skills_used_raw = skills_raw if isinstance(skills_raw, list) else []
        context.skills_used = [s for s in skills_used_raw if isinstance(s, dict)]
        context.skill_names = [
            s["skill_name"]
            for s in skills_used_raw
            if isinstance(s, dict) and isinstance(s.get("skill_name"), str) and s["skill_name"]
        ]
        sources_raw = meta.get("sources")
        source_docs_raw = sources_raw if isinstance(sources_raw, list) else []
        context.source_docs = [
            s["uri"]
            for s in source_docs_raw
            if isinstance(s, dict) and isinstance(s.get("uri"), str) and s["uri"]
        ]
        context.sources = extract_source_list(msg)
        context.run_id = meta.get("run_id") if isinstance(meta.get("run_id"), str) else None
        # Walk backward for the nearest preceding human message as "question" —
        # Slack has no separate client-supplied question/answer the way the
        # web FeedbackRequest body does, so both are derived from thread state.
        for prior in reversed(messages[:idx]):
            if isinstance(prior, dict) and (prior.get("type") or prior.get("role")) == "human":
                prior_content = prior.get("content")
                if isinstance(prior_content, str):
                    context.question = prior_content
                break
        break
    return context


def log_user_feedback(
    *,
    thread_id: str,
    message_id: str,
    user_id: str,
    helpful: bool,
    reasons: list[str],
    comment: str | None,
    question: str,
    answer: str,
    skills_used: list[dict[str, Any]],
    source_docs: list[str],
    run_id: str | None,
    channel: str = "web",
) -> None:
    """Emit the structured `user_feedback` structlog event both surfaces log
    identically — this exact shape (event_type=user_feedback, hashed
    question/answer) feeds the fetch-negative-feedback-logs /
    classify-negative-feedback CloudWatch skills, so field names AND the
    `skills` field's existing shape (the raw response_metadata skill dicts,
    not just names) must not change. `channel` lets a downstream consumer
    tell Slack feedback apart from web feedback.
    """
    logger.info(
        "user_feedback",
        event_id=str(uuid.uuid4()),
        event_type="user_feedback",
        event_timestamp=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        payload={
            "thread_id": thread_id,
            "message_id": message_id,
            "user_id": user_id,
            "helpful": helpful,
            "reasons": reasons,
            "text": comment,
            "question": hash_pii(question),
            "answer": hash_pii(answer),
            "skills": skills_used,
            "source_docs": source_docs,
            "run_id": run_id,
            "channel": channel,
        },
    )
