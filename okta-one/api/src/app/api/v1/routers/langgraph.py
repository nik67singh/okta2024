"""LangGraph proxy router — Phase 2: real LangGraph Platform integration.

All endpoints live behind ``/api/v1/langgraph`` and require a valid
authenticated caller context (enforced by ``AuthMiddleware``).

Flow per endpoint:
  1. ``AuthMiddleware`` normalizes the caller into ``AuthContext``.
  2. ``AuthHydrationMiddleware`` preloads a fresh Okta access token for
      LangGraph requests and proactively refreshes the ref_id for the
      streaming endpoint before the route runs.
  3. Build per-call ``context = { user_id, ref_id, user_meta }`` from session.
  4. Call the hosted LangGraph Platform deployment via ``LangGraphClient``,
      forwarding the access_token as ``Authorization: Bearer``.
  5. For the streaming endpoint: pipe LGP's SSE frames straight to the
      caller via ``StreamingResponse``.

Ownership is enforced in two independent places: explicitly here via
``_assert_thread_owner`` (comparing ``metadata.user_sub``), and inside the
LangGraph deployment's own authorization layer (``backend/agent/auth.py``),
which scopes ``threads.read``/``threads.search``/``threads.create_run`` to
the caller's own threads. LangGraph Platform itself does not enforce
per-user thread isolation — removing either layer would let any
authenticated token read another user's thread by id.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, cast

import anyio

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
import time
from observability import get_logger, emit_metric, bind_context, get_context_value
from observability.client_context import normalize_client, normalize_traffic

from app.api.v1.dependencies import (
    get_auth_context,
    get_feedback_repo,
    get_hitl_thread_lock,
)
from app.api.v1.schemas import (
    ChatRequest,
    CreateThreadRequest,
    ErrorResponse,
    EvalRequest,
    FeedbackRequest,
    HitlApproval,
    HitlInterrupt,
    Message,
    MessageFeedback,
    MessageHistory,
    OkResponse,
    RunIdLookupResponse,
    StreamRunRequest,
    ThinkingStep,
    Thread,
    ThreadList,
    ThreadMetadata,
)
from app.middleware.auth_adapters.base import AuthContext
from app.services.feedback_repository import FeedbackRepository
from app.services.feedback_service import log_user_feedback, lookup_feedback_context
from app.services.hitl_render import format_interrupt_prompt
from app.services.hitl_thread_lock import HitlThreadLock
from app.services.langgraph_client import (
    SSE_HEARTBEAT,
    LangGraphApiError,
    LangGraphClient,
    extract_a2ui,
    extract_answer_turn,
    extract_interrupts,
    extract_source_list,
    with_heartbeat,
)
from app.services.turn_listeners import ORIGIN_WEB, CompletedTurn
from app.utils.title_generator import generate_thread_title

logger = get_logger(__name__)

router = APIRouter()

# Holds references to in-flight title-generation tasks so the event loop does
# not garbage-collect them before they complete.
_title_tasks: set[asyncio.Task[None]] = set()


# ── Helpers ───────────────────────────────────────────────────────────────


def _langgraph_client(request: Request) -> LangGraphClient:
    """Return the LangGraph client from app.state."""
    return cast(LangGraphClient, request.app.state.langgraph)


def _submitted_question(message: str, form_values: Optional[dict[str, Any]]) -> str:
    """Render what the user actually submitted, as text.

    A v2 HITL form submission carries the response in ``form_values`` and is allowed
    to send an empty ``message``, so using ``message`` alone would describe a turn
    with no sign of what prompted it. Resolved once here rather than by every
    listener.
    """
    if message.strip():
        return message
    if not form_values:
        return ""
    return "\n".join(f"{key}: {value}" for key, value in form_values.items())


async def _completed_turn(
    request: Request,
    *,
    thread_id: str,
    user_sub: str,
    question: str,
    access_token: str,
    completed: bool,
) -> Optional[CompletedTurn]:
    """The finished turn to announce, or None when there is nothing to announce.

    Must be called while the thread lock is STILL HELD: reading after release would
    race the next turn's checkpoint and could pair this question with that answer.

    Returns None for a run that did not finish (state would still hold the PREVIOUS
    turn's answer) and for one that ended paused — a HITL prompt is a question, not
    a result, and a surface with no way to action it would be a dead end.
    """
    # getattr, not attribute access: a test app or a trimmed-down deployment may not
    # register the registry at all, and an unannounced turn is not an error.
    listeners = getattr(request.app.state, "turn_listeners", None)
    if not completed or not listeners:
        return None
    try:
        state = await _langgraph_client(request).get_thread_state(thread_id, access_token)
    except Exception as exc:
        logger.warning("Could not read state for turn listeners", error=str(exc))
        return None
    if extract_interrupts(state):
        logger.info("Turn ended paused — not announcing it", thread_id=thread_id)
        return None
    # Answer and message together: citation sources hang off that message's
    # response_metadata, so reading them from a separately-located message could
    # pair an answer with another turn's sources.
    answer, message = extract_answer_turn(state)
    if not answer:
        return None
    return CompletedTurn(
        thread_id=thread_id,
        user_sub=user_sub,
        question=question,
        answer=answer,
        origin=ORIGIN_WEB,
        sources=extract_source_list(message),
    )


def _preloaded_access_token(auth_context: AuthContext) -> str:
    """Return the Okta access token that middleware hydrated for this request."""
    access_token = auth_context.okta_access_token
    if access_token:
        return access_token
    logger.error(
        "Langgraph request missing preloaded access token",
        user_sub=auth_context.user_sub[:8],
    )
    raise HTTPException(status_code=500, detail="Request auth context not hydrated")


def _build_context(session: dict[str, Any]) -> dict[str, Any]:
    """Build the per-run ``context`` payload sent to LangGraph.

    Mirrors the shape the agent-side expects: user_id + ref_id at the top,
    and all the Okta-derived profile attributes bundled under user_meta.

    Data classification: Okta Restricted — Okta Data Classification and
    Handling Standard. ``user_meta`` carries Okta-derived employee personal
    information (name, email, department, manager, employee number), so the
    payload is Restricted for the duration it is held and transmitted.
    """
    user = session.get("user", {}) or {}
    return {
        "user_id": user.get("sub", ""),
        "ref_id": session.get("token_ref_id", ""),
        "user_meta": {
            "name": user.get("name", ""),
            "email": user.get("email", ""),
            "country": user.get("country", ""),
            "state": user.get("state", ""),
            "department": user.get("department", ""),
            "direct_report": user.get("direct_report", False),
            "location": user.get("location", ""),
            "manager": user.get("manager", ""),
            "worker_type": user.get("worker_type", ""),
            "employee_number": user.get("employee_number", ""),
        },
    }


def _api_error_to_http(exc: LangGraphApiError) -> HTTPException:
    """Translate an upstream error to an HTTPException to send to the browser."""
    # Preserve 4xx codes verbatim; anything else gets flattened to 502 since
    # from the browser's perspective the upstream is internal.
    if 400 <= exc.status < 500:
        return HTTPException(status_code=exc.status, detail=exc.detail)
    return HTTPException(
        status_code=502,
        detail=f"LangGraph upstream error: {exc.detail[:200]}",
    )


def _assert_thread_owner(lgp_thread: dict[str, Any], user_sub: str) -> None:
    """Raise 403 if the thread's metadata.user_sub does not match the caller.

    LangGraph Platform does not enforce per-user thread isolation via the
    Bearer token — any authenticated token can read any thread by ID.  We
    perform the ownership check ourselves using the user_sub we stamped into
    metadata at create-thread time.

    Only blocks when metadata.user_sub is explicitly set and does not match,
    so threads created before metadata was introduced are not accidentally
    locked out.
    """
    owner_sub = (lgp_thread.get("metadata") or {}).get("user_sub", "")
    if owner_sub and owner_sub != user_sub:
        logger.warning(
            "Thread ownership check failed",
            owner_sub=owner_sub[:8],
            caller_sub=user_sub[:8],
        )
        raise HTTPException(
            status_code=403,
            detail="Thread does not belong to the current user",
        )


# ── Thread / message mapping ──────────────────────────────────────────────


def _format_interrupt_prompt(payload: dict[str, Any]) -> str:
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
        f"Reply *{decisions[0]}* to continue or *{decisions[1]}* to cancel."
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
                f"I'd like to take this action on your behalf:\n\n{quoted}\n\n{decision_hint}"
            ).strip()
        return f"I'd like to take an action on your behalf. {decision_hint}".strip()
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
                return (
                    "\n".join(f"{i}. {label}" for i, label in enumerate(labels, start=1))
                    if len(labels) > 1
                    else labels[0]
                )
        return "Could you share a few more details so I can continue?"
    return f"The agent is waiting for your input. {decision_hint}".strip()
# Re-exported so existing callers/tests importing ``_format_interrupt_prompt``
# from this module keep working — the implementation now lives in
# ``app.services.hitl_render`` so other surfaces can share it without a
# router → service dependency inversion.
_format_interrupt_prompt = format_interrupt_prompt


def _hitl_cards_from_metadata(lgp_thread: Any) -> dict[str, Any]:
    """Pull the ``hitl_cards`` cache out of a LangGraph thread descriptor.

    Returns ``{}`` for any shape problem — the cache is best-effort, never
    a correctness gate, so callers can lookup-then-default without branching
    on three layers of optionality.
    """
    if not isinstance(lgp_thread, dict):
        return {}
    metadata = lgp_thread.get("metadata")
    if not isinstance(metadata, dict):
        return {}
    cards = metadata.get("hitl_cards")
    return cards if isinstance(cards, dict) else {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_VALID_TITLE_STATUSES = {"ready", "pending", "failed"}


def _map_thread(lgp_thread: dict[str, Any], user_sub: str) -> Thread:
    """Map an LGP thread payload to our Thread schema.

    Threads created before ``title_status`` existed have no such metadata key;
    they default to ``ready`` so the client never shows a stuck loading state
    for legacy data. The same goes for ``client`` / ``traffic_type``: a thread
    with no stored tags (or an unregistered value) reports the defaults, which
    is what the agent logs for it.
    """
    metadata = lgp_thread.get("metadata", {}) or {}
    raw_status = str(metadata.get("title_status", "") or "ready")
    title_status = raw_status if raw_status in _VALID_TITLE_STATUSES else "ready"
    return Thread(
        thread_id=str(lgp_thread.get("thread_id", "")),
        created_at=str(lgp_thread.get("created_at") or _now_iso()),
        updated_at=str(lgp_thread.get("updated_at") or _now_iso()),
        title=str(metadata.get("title", "") or "New conversation"),
        title_status=title_status,  # type: ignore[arg-type]
        metadata=ThreadMetadata(
            user_sub=str(metadata.get("user_sub", user_sub)),
            channel=str(metadata.get("channel", "web")),
            pinned_skill_ids=metadata.get("pinned_skill_ids") or None,
            pinned_category_ids=metadata.get("pinned_category_ids") or None,
            client=normalize_client(metadata.get("client")),
            traffic_type=normalize_traffic(metadata.get("traffic_type")),
        ),
    )


def _pin_metadata(
    pinned_skill_ids: list[str] | None,
    pinned_category_ids: list[str] | None,
) -> dict[str, list[str]]:
    """Persist only pin dimensions supplied by the caller."""
    metadata: dict[str, list[str]] = {}
    if pinned_skill_ids:
        metadata["pinned_skill_ids"] = pinned_skill_ids
    if pinned_category_ids:
        metadata["pinned_category_ids"] = pinned_category_ids
    return metadata


def _extract_thinking_steps(raw: Any) -> Optional[list[ThinkingStep]]:
    """Pull ``response_metadata.status_trail`` off an AI message dict.

    The agent's ``postprocess`` node persists the consolidated reasoning
    trail here (see ``backend/agent/agent_core/services/status.py``). We
    only surface ``node`` + ``text`` — any other ``response_metadata``
    fields (token usage, stop reason, etc.) are internal and intentionally
    not leaked to the client.

    Returns ``None`` when the message has no trail, so clients can
    distinguish "no steps recorded" from "empty list".
    """
    if not isinstance(raw, dict):
        return None
    meta = raw.get("response_metadata") or {}
    trail = meta.get("status_trail")
    return _thinking_steps_from_trail(trail)


def _extract_hitl_kind(raw: Any) -> Optional[str]:
    """Return the HITL kind off an AI message that is a control prompt.

    The agent stamps ``response_metadata.hitl_kind`` on the prompt half of a
    resolved HITL exchange (see ``_hitl_exchange`` in human_input.py), which it
    persists into ``messages`` so the model remembers the exchange on later
    turns. Clients read this to suppress answer-only affordances — feedback and
    copy controls — on what is really a control turn. ``None`` for ordinary
    assistant answers.
    """
    if not isinstance(raw, dict):
        return None
    meta = raw.get("response_metadata") or {}
    if not isinstance(meta, dict):
        return None
    kind = meta.get("hitl_kind")
    return kind if isinstance(kind, str) and kind else None


def _steps_from_hitl_entry(entry: Any) -> Optional[list[ThinkingStep]]:
    """Extract the pre-pause reasoning trail off a ``hitl_log`` AI entry.

    Snapshotted by the upstream node at pending_hitl creation time (see
    ``_clarification_pending`` in followup_check + hitl_gate's tool_approval
    return), because the module-level step accumulator resets on resume.
    Returns ``None`` when absent so clients see the same shape as v1 messages
    without a trail.
    """
    if not isinstance(entry, dict):
        return None
    return _thinking_steps_from_trail(entry.get("thinking_steps"))


def _thinking_steps_from_trail(trail: Any) -> Optional[list[ThinkingStep]]:
    """Coerce a list of ``{node, text}`` dicts into ``[ThinkingStep]``.

    Shared shape validator used by both ``_extract_thinking_steps`` (reads
    from ``AIMessage.response_metadata.status_trail``) and
    ``_steps_from_hitl_entry`` (reads from the ``hitl_log`` AI entry).
    """
    if not isinstance(trail, list):
        return None
    steps: list[ThinkingStep] = []
    for entry in trail:
        if not isinstance(entry, dict):
            continue
        node = entry.get("node")
        text = entry.get("text")
        if not isinstance(node, str) or not isinstance(text, str):
            continue
        steps.append(ThinkingStep(node=node, text=text))
    return steps or None


def _extract_routed_skills(raw: Any) -> Optional[list[str]]:
    """Every skill the agent used for this response, in routing order (primary first).

    Read from ``response_metadata.skills``, which postprocess writes in the order the skills ran and
    already de-duplicated. Entries without a name are dropped and repeats are collapsed here too, so a
    malformed or hand-edited checkpoint cannot produce a blank or doubled chip. ``None`` when the
    message carries no routed skill (a human message, or an answer no skill handled).
    """
    if not isinstance(raw, dict):
        return None
    meta = raw.get("response_metadata")
    if not isinstance(meta, dict):
        return None
    skills = meta.get("skills")
    if not isinstance(skills, list):
        return None
    names: list[str] = []
    for skill in skills:
        if not isinstance(skill, dict):
            continue
        name = skill.get("skill_name")
        # Trimmed before the checks, as the chip does, so the primary the API reports is the name
        # the chip shows and the one Play looks up to attribute feedback.
        name = name.strip() if isinstance(name, str) else ""
        if name and name not in names:
            names.append(name)
    return names or None


def _map_history(
    state: dict[str, Any],
    hitl_cards: Optional[dict[str, Any]] = None,
    feedback_by_message: dict[str, dict[str, Any]] | None = None,
) -> MessageHistory:
    """Extract human/ai messages from a thread state checkpoint.

    LangGraph state.values.messages is a list of LangChain BaseMessage dicts.
    Each has a ``type`` (``"human"`` / ``"ai"`` / ``"system"`` / ``"tool"``)
    and ``content``. We filter to just human + ai and map into our shape.
    For AI messages we also surface the reasoning trail from
    ``response_metadata.status_trail`` and any persisted feedback from the DB
    so the client can render it under each turn.

    HITL control turns (approval prompts + the user's decisions) live in a
    SEPARATE ``hitl_log`` channel — deliberately kept out of ``messages`` so
    they never reach the model. We merge them in here, for display only,
    positioned right after the active turn's user message (and before that
    turn's final answer).

    ``hitl_cards`` is the per-tool_call_id cache of LLM-generated approval-card
    data persisted to thread metadata by ``get_thread_interrupt``. When present,
    AI ``hitl_log`` entries get a structured ``hitl`` payload attached so the
    frontend renders the approval card persistently — even after the user has
    already approved/rejected. Legacy entries (pre-keying-change) fall back to
    anchor-based lookup in ``_merge_hitl_log``.
    """
    values = state.get("values", {}) or {}
    raw_messages = values.get("messages", []) or []
    mapped: list[Message] = []
    for i, m in enumerate(raw_messages):
        if not isinstance(m, dict):
            continue
        mtype = m.get("type") or m.get("role")
        if mtype not in ("human", "ai"):
            continue
        content = m.get("content")
        if not isinstance(content, str):
            # Multi-part content (images, tool calls) — best-effort string-ify.
            content = json.dumps(content) if content is not None else ""
        thinking_steps = _extract_thinking_steps(m) if mtype == "ai" else None
        source_list = extract_source_list(m) if mtype == "ai" else None
        routed_skills = _extract_routed_skills(m) if mtype == "ai" else None
        msg_id = str(m.get("id") or f"m{i}")
        feedback: Optional[MessageFeedback] = None
        if mtype == "ai" and feedback_by_message and msg_id in feedback_by_message:
            fb = feedback_by_message[msg_id]
            feedback = MessageFeedback(
                helpful=bool(fb["helpful"]),
                reasons=fb.get("reasons") or None,
                comment=fb.get("comment"),
            )
        mapped.append(
            Message(
                id=msg_id,
                role="human" if mtype == "human" else "ai",
                content=content,
                timestamp=str(m.get("created_at") or _now_iso()),
                thinking_steps=thinking_steps,
                source_list=source_list,
                a2ui=extract_a2ui(m) if mtype == "ai" else None,
                # `routed_skill` stays the primary skill for clients that only know one (feedback
                # attributes a response to it); `routed_skills` is the full ordered list.
                routed_skill=routed_skills[0] if routed_skills else None,
                routed_skills=routed_skills,
                feedback=feedback,
                hitl_kind=_extract_hitl_kind(m) if mtype == "ai" else None,
            ),
        )
    mapped = _merge_hitl_log(mapped, values.get("hitl_log"), hitl_cards)
    return MessageHistory(messages=mapped)


def _hitl_approval_from_cache(entry: Any) -> Optional[HitlApproval]:
    """Parse one cached ``hitl_cards`` entry into a ``HitlApproval``.

    Returns ``None`` for malformed entries so a single bad cache row never
    breaks history rendering.
    """
    if not isinstance(entry, dict):
        return None
    title = entry.get("title")
    summary = entry.get("summary")
    if not isinstance(title, str) or not title:
        return None
    if not isinstance(summary, str) or not summary:
        return None
    decisions = [d for d in (entry.get("decisions") or []) if isinstance(d, str)]
    return HitlApproval(
        type=str(entry.get("type") or "tool_approval"),
        title=title,
        summary=summary,
        decisions=decisions,
    )


def _merge_hitl_log(
    mapped: list[Message],
    hitl_log: Any,
    hitl_cards: Optional[dict[str, Any]] = None,
) -> list[Message]:
    """Splice UI-only HITL control turns into the rendered history.

    ``hitl_log`` is the thread's cumulative transcript: ``[{role, content,
    anchor}, ...]`` of approval prompts and the user's decisions, in order.
    Each entry's ``anchor`` is the id of the human message its exchange belongs
    to, so a multi-turn transcript stays interleaved under the correct turn — we
    insert each entry right after the human message whose id matches its anchor.
    Entries with an empty or unknown anchor fall back to the last human message
    (covers legacy entries written before ``anchor`` existed, and the
    still-paused current turn). Defensive: any shape problem leaves the history
    untouched. The internal ``anchor`` field is positioning-only and never
    surfaced on the returned ``Message`` objects.

    Card lookup for AI entries: ``hitl_cards`` is keyed by ``tool_call_id``
    (stored on the AI entry). Falls back to ``anchor`` for threads persisted
    before the per-HITL keying was introduced.
    """
    if not isinstance(hitl_log, list) or not hitl_log:
        return mapped

    # Index where each anchor's group should be inserted (after that human msg).
    anchor_insert_at: dict[str, int] = {}
    last_human_at = len(mapped)
    for idx, msg in enumerate(mapped):
        if msg.role == "human":
            anchor_insert_at[msg.id] = idx + 1
            last_human_at = idx + 1

    # Build the HITL Message objects, grouped by resolved insertion point.
    # Preserve transcript order within each group via stable enumeration.
    cards = hitl_cards if isinstance(hitl_cards, dict) else {}
    groups: dict[int, list[Message]] = {}
    for j, entry in enumerate(hitl_log):
        if not isinstance(entry, dict):
            continue
        role = entry.get("role")
        if role not in ("human", "ai"):
            continue
        content = entry.get("content")
        if not isinstance(content, str):
            content = json.dumps(content) if content is not None else ""
        anchor = entry.get("anchor")
        insert_at = anchor_insert_at.get(anchor, last_human_at) if anchor else last_human_at

        hitl_payload: Optional[HitlApproval] = None
        entry_thinking_steps: Optional[list[ThinkingStep]] = None
        if role == "ai" and isinstance(anchor, str) and anchor:
            # Prefer tool_call_id key (new); fall back to anchor for threads
            # paused before this deployment whose cards are still keyed by anchor.
            tcid = entry.get("tool_call_id")
            cached = cards.get(tcid) if (isinstance(tcid, str) and tcid) else None
            if cached is None:
                cached = cards.get(anchor)
            hitl_payload = _hitl_approval_from_cache(cached)
            # Pre-pause reasoning trail is stored on the AI entry itself
            # (populated by the upstream node that set pending_hitl.status =
            # "awaiting" — followup_check for clarification, hitl_gate for
            # tool_approval). Human reply entries carry no thinking. Callers
            # that want a clean transcript can drop this field client-side.
            entry_thinking_steps = _steps_from_hitl_entry(entry)
        groups.setdefault(insert_at, []).append(
            Message(
                id=f"hitl-log-{j}",
                role=role,  # type: ignore[arg-type]
                content=content,
                timestamp=_now_iso(),
                thinking_steps=entry_thinking_steps,
                hitl=hitl_payload,
            ),
        )
    if not groups:
        return mapped

    # Stitch groups back in, walking original positions left-to-right so later
    # inserts don't shift earlier ones.
    result: list[Message] = []
    for idx in range(len(mapped) + 1):
        if idx in groups:
            result.extend(groups[idx])
        if idx < len(mapped):
            result.append(mapped[idx])
    return result


# ── REST endpoints ────────────────────────────────────────────────────────


# Bounded retry around the metadata PATCH so a transient LangGraph/network
# blip doesn't permanently leave a thread stuck on "New conversation".
_TITLE_PATCH_ATTEMPTS = 3
_TITLE_PATCH_BACKOFF_S = 0.5


def _fallback_title(prompt: str, max_words: int = 6, max_chars: int = 48) -> str:
    """Deterministic title from the first words of *prompt*.

    Used when title generation raises so the thread always lands on a real,
    human-readable title instead of remaining "New conversation".
    """
    cleaned = " ".join(prompt.split())
    if not cleaned:
        return "New conversation"
    title = " ".join(cleaned.split()[:max_words])
    if len(title) > max_chars:
        title = title[:max_chars].rstrip() + "\u2026"
    return title[0].upper() + title[1:]


async def _update_thread_title(
    langgraph: LangGraphClient,
    thread_id: str,
    access_token: str,
    prompt: str,
) -> None:
    """Generate a title from *prompt* and patch the thread metadata.

    Runs as a background task so thread creation is not blocked by the
    Bedrock call inside ``generate_thread_title``. The thread's
    ``title_status`` is moved off ``pending`` (to ``ready`` on success,
    ``failed`` on a generation error) so the client can stop showing a
    loading state deterministically rather than polling on a magic string.
    The PATCH is retried a few times to survive transient upstream errors.
    """
    try:
        title = await anyio.to_thread.run_sync(lambda: generate_thread_title(prompt))
        status = "ready"
    except Exception as exc:
        logger.warning(
            "title_generator.generation_failed",
            thread_id=thread_id,
            error=str(exc),
        )
        title = _fallback_title(prompt)
        status = "failed"

    last_exc: Exception | None = None
    for attempt in range(1, _TITLE_PATCH_ATTEMPTS + 1):
        try:
            # Fetch existing metadata so the PATCH merges rather than replaces —
            # LangGraph PATCH /threads may replace metadata entirely, which would
            # drop user_sub/channel fields used for ownership enforcement.
            existing = await langgraph.get_thread(thread_id, access_token)
            merged_metadata = {
                **(existing.get("metadata") or {}),
                "title": title,
                "title_status": status,
            }
            await langgraph.patch_thread(thread_id, access_token, metadata=merged_metadata)
            logger.info(
                "title_generator.thread_title_updated",
                thread_id=thread_id,
                title=title,
                status=status,
            )
            return
        except Exception as exc:
            last_exc = exc
            if attempt < _TITLE_PATCH_ATTEMPTS:
                await asyncio.sleep(_TITLE_PATCH_BACKOFF_S * attempt)

    logger.warning(
        "title_generator.background_update_failed",
        thread_id=thread_id,
        error=str(last_exc),
    )


async def _persist_hitl_card(
    langgraph: LangGraphClient,
    thread_id: str,
    access_token: str,
    lgp_thread: dict[str, Any],
    *,
    key: str,
    card: dict[str, Any],
) -> None:
    """Cache an LLM-generated HITL approval card in thread metadata.

    The cache is keyed by ``key`` — the tool_call_id of the HITL pause. Using
    tool_call_id instead of the human message anchor ensures each HITL in a
    multi-HITL single-turn flow gets its own cache entry; keying by anchor
    caused the second card to always look up the first (same human message →
    same anchor → idempotent guard blocked the second write).

    Idempotent: if a card already exists for this key we skip the PATCH so
    we don't churn metadata. Failure is logged but not propagated — the user
    still gets the live card from this response, and the next paused-thread
    visit re-attempts persistence.
    """
    existing_metadata = (lgp_thread.get("metadata") if isinstance(lgp_thread, dict) else None) or {}
    existing_cards = existing_metadata.get("hitl_cards")
    if isinstance(existing_cards, dict) and key in existing_cards:
        return
    last_exc: Exception | None = None
    for attempt in range(1, _TITLE_PATCH_ATTEMPTS + 1):
        try:
            current = await langgraph.get_thread(thread_id, access_token)
            current_metadata = (
                current.get("metadata") if isinstance(current, dict) else None
            ) or {}
            current_cards = current_metadata.get("hitl_cards")
            merged_cards: dict[str, Any] = (
                dict(current_cards) if isinstance(current_cards, dict) else {}
            )
            if key in merged_cards:
                return
            merged_cards[key] = card
            merged_metadata = {**current_metadata, "hitl_cards": merged_cards}
            await langgraph.patch_thread(thread_id, access_token, metadata=merged_metadata)
            return
        except Exception as exc:
            last_exc = exc
            if attempt < _TITLE_PATCH_ATTEMPTS:
                await asyncio.sleep(_TITLE_PATCH_BACKOFF_S * attempt)

    logger.warning(
        "hitl_card_cache.persist_failed",
        thread_id=thread_id,
        key=key,
        error=str(last_exc),
    )


@router.post(
    "/langgraph/threads",
    response_model=Thread,
    summary="Create a new thread",
    description="Calls LangGraph Platform to create a fresh thread owned by the current user.",
    responses={401: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
async def create_thread(
    request: Request,
    body: CreateThreadRequest,
    auth_context: AuthContext = Depends(get_auth_context),
) -> Thread:
    langgraph = _langgraph_client(request)
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub

    title = body.title or "New conversation"
    # A title is generated asynchronously only when a prompt is supplied
    # without an explicit title. Persist that intent as title_status so any
    # client (including after a reload or on another device) knows to show a
    # loading state, rather than inferring it from ephemeral in-memory state.
    will_generate_title = bool(body.prompt and not body.title)
    title_status = "pending" if will_generate_title else "ready"

    try:
        lgp_thread = await langgraph.create_thread(
            access_token,
            metadata={
                "user_sub": user_sub,
                "channel": auth_context.channel,
                "title": title,
                "title_status": title_status,
                **_pin_metadata(body.pinned_skill_ids, body.pinned_category_ids),
            },
        )
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc

    if will_generate_title and body.prompt:
        thread_id = str(lgp_thread.get("thread_id", ""))
        task = asyncio.create_task(
            _update_thread_title(langgraph, thread_id, access_token, body.prompt)
        )
        _title_tasks.add(task)
        task.add_done_callback(_title_tasks.discard)

    return _map_thread(lgp_thread, user_sub)


@router.get(
    "/langgraph/threads",
    response_model=ThreadList,
    summary="List the current user's threads",
    description="Queries LangGraph Platform for threads owned by the current user (metadata.user_sub filter).",
    responses={401: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
async def list_threads(
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> ThreadList:
    langgraph = _langgraph_client(request)
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub
    try:
        lgp_threads = await langgraph.search_threads(
            access_token,
            metadata={"user_sub": user_sub} if user_sub else None,
            limit=limit,
            offset=offset,
        )
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    return ThreadList(threads=[_map_thread(t, user_sub) for t in lgp_threads])


_SEARCH_PAGE = 50
_SEARCH_MAX_THREADS = 200
_SNIPPET_CHARS = 160


def _message_text(message: Any) -> str:
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            block if isinstance(block, str) else str(block.get("text") or "")
            for block in content
            if isinstance(block, (str, dict))
        )
    return ""


def _match_thread(
    lgp_thread: dict[str, Any], terms: list[str]
) -> Optional[tuple[str, str]]:
    """Return (title, snippet) when every term appears in the title or message text."""
    metadata = lgp_thread.get("metadata") or {}
    title = str(metadata.get("title") or "New conversation")
    messages = (lgp_thread.get("values") or {}).get("messages") or []
    texts = [
        " ".join(_message_text(m).split())
        for m in messages
        if isinstance(m, dict) and m.get("type") in ("human", "ai")
    ]
    haystack = " ".join([title, *texts]).lower()
    if not all(t in haystack for t in terms):
        return None
    snippet = ""
    for text in texts:
        pos = text.lower().find(terms[0])
        if pos >= 0:
            start = max(pos - _SNIPPET_CHARS // 4, 0)
            snippet = text[start : start + _SNIPPET_CHARS]
            break
    return title, snippet


@router.get(
    "/langgraph/threads/search",
    summary="Search the current user's conversations",
    description=(
        "Searches the title and human/AI message text of the caller's 200 most recent "
        "conversations; older conversations are not searched, and `truncated` is true when the "
        "scan stopped at that limit before reaching the end. Matching is case-insensitive "
        "and requires every query term. Threads are filtered by metadata.user_sub, so only "
        "the caller's own threads are ever read."
    ),
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
    },
)
async def search_threads(
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
    q: str = Query(..., max_length=200),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    query = q.strip()
    if not query:
        raise HTTPException(status_code=422, detail="q must not be empty")

    langgraph = _langgraph_client(request)
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub
    if not user_sub:
        raise HTTPException(status_code=401, detail="Authenticated user required")

    terms = query.lower().split()
    matches: list[dict[str, Any]] = []
    scanned = 0
    truncated = True
    try:
        while scanned < _SEARCH_MAX_THREADS:
            page = await langgraph.search_threads(
                access_token,
                metadata={"user_sub": user_sub},
                limit=_SEARCH_PAGE,
                offset=scanned,
                sort_by="updated_at",
                sort_order="desc",
                select=["thread_id", "updated_at", "metadata", "values"],
            )
            for lgp_thread in page:
                hit = _match_thread(lgp_thread, terms)
                if hit is not None:
                    title, snippet = hit
                    matches.append(
                        {
                            "thread_id": str(lgp_thread.get("thread_id", "")),
                            "title": title,
                            "snippet": snippet,
                            "updated_at": str(lgp_thread.get("updated_at") or ""),
                        }
                    )
            scanned += len(page)
            if len(page) < _SEARCH_PAGE:
                truncated = False
                break
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc

    return {
        "results": matches[offset : offset + limit],
        "total": len(matches),
        "truncated": truncated,
    }


@router.get(
    "/langgraph/threads/{thread_id}",
    response_model=Thread,
    summary="Get a specific thread",
    description="Returns thread metadata. Ownership enforced via metadata.user_sub check.",
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse, "description": "Unknown thread id"},
        502: {"model": ErrorResponse},
    },
)
async def get_thread(
    thread_id: str,
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
) -> Thread:
    bind_context(thread_id=thread_id)
    langgraph = _langgraph_client(request)
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub
    try:
        lgp_thread = await langgraph.get_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    _assert_thread_owner(lgp_thread, user_sub)
    return _map_thread(lgp_thread, user_sub)


@router.get(
    "/langgraph/threads/{thread_id}/history",
    response_model=MessageHistory,
    summary="Get a thread's message history",
    description="Pulls the latest checkpointed state from LangGraph Platform and returns the human/ai messages.",
    responses={401: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
async def get_thread_history(
    thread_id: str,
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
    feedback_repo: Optional[FeedbackRepository] = Depends(get_feedback_repo),
) -> MessageHistory:
    bind_context(thread_id=thread_id)
    langgraph = _langgraph_client(request)
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub
    # Ownership check: fetch thread metadata before reading its content.
    try:
        lgp_thread = await langgraph.get_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        if exc.status == 404:
            return MessageHistory(messages=[])
        raise _api_error_to_http(exc) from exc
    _assert_thread_owner(lgp_thread, user_sub)
    try:
        state = await langgraph.get_thread_state(thread_id, access_token)
    except LangGraphApiError as exc:
        if exc.status == 404:
            return MessageHistory(messages=[])
        raise _api_error_to_http(exc) from exc
    feedback_by_message = await feedback_repo.get_by_thread(thread_id) if feedback_repo else {}
    return _map_history(
        state,
        _hitl_cards_from_metadata(lgp_thread),
        feedback_by_message,
    )


def _maybe_persist_hitl_card(
    langgraph: LangGraphClient,
    thread_id: str,
    access_token: str,
    lgp_thread: dict[str, Any],
    payload: dict[str, Any],
) -> None:
    """Fire the best-effort approval-card persistence for a paused interrupt.

    Keyed by tool_call_id (not anchor) so each HITL in a multi-HITL single-turn
    flow gets its own cache entry. No-op unless the payload carries title +
    summary + tool_call_id. Shared by the v1 and v2 interrupt endpoints.
    """
    interrupt_type = str(payload.get("type", ""))
    decisions = [d for d in (payload.get("decisions") or []) if isinstance(d, str)]
    title = payload.get("title") if isinstance(payload.get("title"), str) else None
    summary = payload.get("summary") if isinstance(payload.get("summary"), str) else None
    _tcid = payload.get("tool_call_id")
    tool_call_id_for_key = _tcid.strip() if isinstance(_tcid, str) else ""
    if title and summary and tool_call_id_for_key:
        task = asyncio.create_task(
            _persist_hitl_card(
                langgraph,
                thread_id,
                access_token,
                lgp_thread,
                key=tool_call_id_for_key,
                card={
                    "type": interrupt_type,
                    "title": title,
                    "summary": summary,
                    "decisions": decisions,
                },
            )
        )
        _title_tasks.add(task)
        task.add_done_callback(_title_tasks.discard)


async def _load_paused_interrupt(
    thread_id: str,
    request: Request,
    auth_context: AuthContext,
) -> dict[str, Any] | None:
    """Shared interrupt loader for the v1 + v2 ``/interrupt`` endpoints.

    Ownership-checks the thread, reads its checkpointed state, extracts the
    pending HITL interrupt payload, and fires the best-effort approval-card
    persistence side effect. Returns the raw interrupt ``payload`` dict, or
    ``None`` when the thread is not paused. Each version shapes its own
    response from the payload.
    """
    bind_context(thread_id=thread_id)
    langgraph = _langgraph_client(request)
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub
    try:
        lgp_thread = await langgraph.get_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    _assert_thread_owner(lgp_thread, user_sub)

    try:
        state = await langgraph.get_thread_state(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc

    interrupts = extract_interrupts(state)
    if not interrupts:
        # Not an error: clients call this on every thread load. A 4xx here
        # counts as a client error in the request metrics.
        return None
    if len(interrupts) > 1:
        logger.warning("multiple_interrupts_found", count=len(interrupts), thread_id=thread_id)

    payload = interrupts[0]
    _maybe_persist_hitl_card(langgraph, thread_id, access_token, lgp_thread, payload)
    return payload


def _interrupt_common_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """Shared ``HitlInterrupt`` kwargs for v1 + v2.

    Title and summary come directly from the agent's pending_hitl payload (set by
    hitl_gate from the action description — no API-side LLM call). v2 layers a
    structured ``form`` on top of these fields.
    """
    tool_name = payload.get("tool_name")
    title = payload.get("title") if isinstance(payload.get("title"), str) else None
    summary = payload.get("summary") if isinstance(payload.get("summary"), str) else None
    return {
        "type": str(payload.get("type", "")),
        "prompt": _format_interrupt_prompt(payload),
        "decisions": [d for d in (payload.get("decisions") or []) if isinstance(d, str)],
        "tool_name": str(tool_name) if isinstance(tool_name, str) and tool_name else None,
        "title": title,
        "summary": summary,
    }


@router.get(
    "/langgraph/threads/{thread_id}/interrupt",
    response_model=HitlInterrupt | None,
    summary="Get the pending interrupt prompt for a paused thread",
    description=(
        "Returns the formatted prompt for a thread paused awaiting human "
        "input (HITL interrupt). Returns 200 with a ``null`` body if the "
        "thread is not currently paused."
    ),
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse, "description": "Thread not found"},
        502: {"model": ErrorResponse},
    },
)
async def get_thread_interrupt(
    thread_id: str,
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
) -> HitlInterrupt | None:
    payload = await _load_paused_interrupt(thread_id, request, auth_context)
    if payload is None:
        return None
    return HitlInterrupt(**_interrupt_common_fields(payload))


@router.delete(
    "/langgraph/threads/{thread_id}",
    response_model=OkResponse,
    summary="Delete a thread",
    description="Deletes the thread from LangGraph Platform.",
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
    },
)
async def delete_thread(
    thread_id: str,
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
) -> OkResponse:
    bind_context(thread_id=thread_id)
    langgraph = _langgraph_client(request)
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub
    # Ownership check before deletion.
    try:
        lgp_thread = await langgraph.get_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    _assert_thread_owner(lgp_thread, user_sub)
    try:
        await langgraph.delete_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    return OkResponse(ok=True)


# ── Chat run  ────────────────────────────────────────────────────────────


@router.post(
    "/langgraph/threads/runs/chat",
    summary="Wait for a run on a thread",
    description=(
        "Calls LangGraph Platform's non-streaming wait endpoint. If the "
        "request body omits thread_id, creates a new thread first. Forwards "
        "the Okta access token as Authorization: Bearer and includes per-user "
        "context (user_id, ref_id, user_meta) in the request body so the "
        "agent can route and personalise its response."
    ),
    responses={
        401: {"model": ErrorResponse},
        502: {"model": ErrorResponse, "description": "LangGraph upstream error"},
    },
)
async def chat_run(
    request: Request,
    body: ChatRequest,
    auth_context: AuthContext = Depends(get_auth_context),
) -> dict[str, Any]:
    langgraph = _langgraph_client(request)
    session = auth_context.session
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub
    thread_id = body.thread_id
    if thread_id:
        bind_context(thread_id=thread_id)

    if not thread_id:
        # No thread_id in the body — create a new thread for this chat.
        try:
            lgp_thread = await langgraph.create_thread(
                access_token,
                metadata={
                    "user_sub": user_sub,
                    "channel": auth_context.channel,
                    "title": "New conversation - untitled",
                    **_pin_metadata(body.pinned_skill_ids, body.pinned_category_ids),
                },
            )
            thread_id = str(lgp_thread.get("thread_id", ""))
            bind_context(thread_id=thread_id)
        except LangGraphApiError as exc:
            raise _api_error_to_http(exc) from exc
        ## schedule async thread name update
        if body.message:
            task = asyncio.create_task(
                _update_thread_title(langgraph, thread_id, access_token, body.message)
            )
            _title_tasks.add(task)
            task.add_done_callback(_title_tasks.discard)

    # Ownership check — prevent users from waiting on another user's thread.
    try:
        lgp_thread = await langgraph.get_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    _assert_thread_owner(lgp_thread, user_sub)

    context = _build_context(session)

    logger.info(
        "Waiting for LangGraph run",
        user_sub=(context["user_id"] or "")[:8],
        has_ref_id=bool(context["ref_id"]),
        message_preview=body.message[:40],
    )

    # Race wait_run against a disconnect watcher. If the CLI drops the
    # connection before the run finishes, cancel the wait_run task — this
    # closes the httpx connection to LangGraph, which triggers the
    # on_disconnect:"cancel" behaviour and frees the worker slot immediately.
    async def _watch_disconnect() -> None:
        while not await request.is_disconnected():
            await asyncio.sleep(0.5)

    wait_task = asyncio.create_task(
        langgraph.wait_run(
            thread_id,
            user_message=body.message,
            context=context,
            access_token=access_token,
            pinned_skill_ids=body.pinned_skill_ids or None,
            pinned_category_ids=body.pinned_category_ids or None,
        )
    )
    disconnect_task = asyncio.create_task(_watch_disconnect())

    done, pending = await asyncio.wait(
        {wait_task, disconnect_task},
        return_when=asyncio.FIRST_COMPLETED,
    )
    for t in pending:
        t.cancel()

    if disconnect_task in done:
        await asyncio.gather(wait_task, return_exceptions=True)
        raise HTTPException(status_code=499, detail="Client disconnected")

    try:
        response = wait_task.result()
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    response["thread_id"] = thread_id
    return response


@router.post(
    "/langgraph/threads/runs/eval",
    summary="Wait for a run and include Kendra retrieval context (eval)",
    description=(
        "Same external contract as /langgraph/threads/runs/chat — caller sees "
        "a single JSON response — but internally driven by /runs/stream with "
        "``stream_mode=values`` so the Kendra retrieval payload can be captured "
        "from intermediate snapshots before postprocess clears ``skill_messages`` "
        "from the terminal checkpoint. Returns the same shape as /chat plus a "
        "top-level ``kendra_context: {context_text, source_docs}``. Defaults to "
        "empty fields when the active skill did not perform Kendra retrieval. "
        "If the thread is already paused on a HITL interrupt, the message is "
        "forwarded as a resume value (matching /runs/stream's behavior)."
    ),
    responses={
        401: {"model": ErrorResponse},
        409: {
            "model": ErrorResponse,
            "description": "Another run is already in flight on this thread",
        },
        502: {"model": ErrorResponse, "description": "LangGraph upstream error"},
    },
)
async def eval_run(
    request: Request,
    body: EvalRequest,
    auth_context: AuthContext = Depends(get_auth_context),
    thread_lock: HitlThreadLock = Depends(get_hitl_thread_lock),
) -> dict[str, Any]:
    # traffic_type=eval_runs is bound for this endpoint by RequestContextMiddleware
    # (core/logging.py), before auth, so it covers every log line of the request.
    langgraph = _langgraph_client(request)
    session = auth_context.session
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub
    thread_id = body.thread_id
    if thread_id:
        bind_context(thread_id=thread_id)

    # Auto-create a thread when caller didn't supply one. Skip the async
    # title generation that chat_run kicks off — /eval is for evaluation
    # runs where the Bedrock call is wasted overhead.
    if not thread_id:
        try:
            lgp_thread = await langgraph.create_thread(
                access_token,
                metadata={
                    "user_sub": user_sub,
                    "channel": auth_context.channel,
                    "title": "Eval run",
                    **_pin_metadata(body.pinned_skill_ids, body.pinned_category_ids),
                },
            )
            thread_id = str(lgp_thread.get("thread_id", ""))
            bind_context(thread_id=thread_id)
        except LangGraphApiError as exc:
            raise _api_error_to_http(exc) from exc

    # Ownership check — prevent /eval against another user's thread.
    try:
        lgp_thread = await langgraph.get_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    _assert_thread_owner(lgp_thread, user_sub)

    # Hold the same concurrency lock /runs/stream uses — internally we drive
    # the same upstream endpoint, so two /eval runs on the same thread would
    # collide just as cleanly as two streams would.
    lock_token = thread_lock.try_lock(thread_id)
    if lock_token is None:
        raise HTTPException(
            status_code=409,
            detail="A response is already pending on this thread",
        )

    try:
        # Fresh-vs-resume routing mirrors /runs/stream (langgraph.py:1035-1047):
        # if the thread is currently paused awaiting human input, send the
        # message as the resume value the agent's interrupt() will receive.
        try:
            state = await langgraph.get_thread_state(thread_id, access_token)
            is_paused = bool(extract_interrupts(state))
        except LangGraphApiError as exc:
            logger.warning(
                "eval is_paused check failed — defaulting to fresh run",
                status=exc.status,
                detail=exc.detail[:200],
            )
            is_paused = False

        context = _build_context(session)

        logger.info(
            "Opening eval stream",
            user_sub=(context["user_id"] or "")[:8],
            has_ref_id=bool(context["ref_id"]),
            message_preview=body.message[:40],
            mode="resume" if is_paused else "fresh",
        )

        try:
            if is_paused:
                final_values, kendra_context = await langgraph.wait_run_streamed(
                    thread_id,
                    resume_value={"message": body.message},
                    context=context,
                    access_token=access_token,
                )
            else:
                final_values, kendra_context = await langgraph.wait_run_streamed(
                    thread_id,
                    user_message=body.message,
                    context=context,
                    access_token=access_token,
                    pinned_skill_ids=body.pinned_skill_ids or None,
                    pinned_category_ids=body.pinned_category_ids or None,
                )
        except LangGraphApiError as exc:
            raise _api_error_to_http(exc) from exc
    finally:
        thread_lock.unlock(thread_id, lock_token)

    return {
        **final_values,
        "thread_id": thread_id,
        "kendra_context": kendra_context,
    }


# ── SSE stream ────────────────────────────────────────────────────────────


async def _stream_run_impl(
    thread_id: str,
    request: Request,
    auth_context: AuthContext,
    thread_lock: HitlThreadLock,
    *,
    message: str,
    form_values: Optional[dict[str, Any]] = None,
    pinned_skill_ids: Optional[list[str]] = None,
    pinned_category_ids: list[str] | None = None,
) -> StreamingResponse:
    """Shared streaming-run implementation for the v1 + v2 stream endpoints.

    Handles ownership, the per-thread concurrency lock, fresh-vs-resume routing,
    and the heartbeat SSE iterator. On resume, a structured ``form_values``
    submission (v2 only) is sent as ``{"form_values": {...}}``; otherwise the
    plain ``{"message": ...}`` bridge is used.
    """
    bind_context(thread_id=thread_id)
    langgraph = _langgraph_client(request)
    session = auth_context.session
    access_token = _preloaded_access_token(auth_context)
    user_sub = auth_context.user_sub

    # Ownership check — prevent users from streaming runs on another user's thread.
    try:
        lgp_thread = await langgraph.get_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    _assert_thread_owner(lgp_thread, user_sub)

    # Concurrency guard — block a second message on the same thread while the
    # first is still being processed. SET NX EX is atomic; the lock auto-releases
    # at the same horizon the stream itself would time out.
    lock_token = thread_lock.try_lock(thread_id)
    if lock_token is None:
        logger.info("Stream blocked — another run is in flight")
        raise HTTPException(
            status_code=409,
            detail="A response is already pending on this thread",
        )

    # From here on, any failure path MUST release the lock. The iterator
    # uses try/finally; the synchronous setup below uses try/except.
    # AuthHydrationMiddleware has already refreshed the ref_id and preloaded
    # the access token before this route runs, so no inline refresh is needed.
    try:
        context = _build_context(session)

        # Play allows skill selection to change on an existing thread. Persist
        # the pins used for this turn so the latest selection survives refresh.
        supplied_pin_metadata = _pin_metadata(
            pinned_skill_ids,
            pinned_category_ids,
        )
        existing_metadata = lgp_thread.get("metadata") or {}
        if supplied_pin_metadata and any(
            existing_metadata.get(key) != value
            for key, value in supplied_pin_metadata.items()
        ):
            try:
                await langgraph.patch_thread(
                    thread_id,
                    access_token,
                    metadata={**existing_metadata, **supplied_pin_metadata},
                )
            except LangGraphApiError as exc:
                raise _api_error_to_http(exc) from exc

        # Decide whether this message starts a fresh turn or resumes a pause
        # by reading LGP's checkpointed state directly. LGP itself owns the
        # paused-thread truth — no Redis mirror to drift or expire.
        try:
            state = await langgraph.get_thread_state(thread_id, access_token)
            is_paused = bool(extract_interrupts(state))
        except LangGraphApiError as exc:
            # If we can't read state, default to a fresh run. A fresh input
            # against an actually-paused thread is recoverable (LGP returns
            # an error the user can retry); blocking here would be worse.
            logger.warning(
                "is_paused check failed — defaulting to fresh run",
                status=exc.status,
                detail=exc.detail[:200],
            )
            is_paused = False

        logger.info(
            "Opening LangGraph stream",
            user_sub=(context["user_id"] or "")[:8],
            has_ref_id=bool(context["ref_id"]),
            message_preview=message[:40],
            mode="resume" if is_paused else "fresh",
        )
    except Exception:
        # Anything thrown before the iterator starts must release the lock.
        thread_lock.unlock(thread_id, lock_token)
        raise

    _request_start = time.perf_counter()
    _first_chunk = True
    _completed = False

    async def iterator():
        nonlocal _first_chunk, _completed
        try:
            if is_paused:
                # Resume contract: agent's interrupt() receives this dict.
                # Default shape is {"message": "<raw text>"} (the agent classifies
                # the text into approve/reject/feedback/answer). A structured
                # ask_user form submission (v2) is sent as {"form_values": {...}}
                # instead, which the agent renders into the reply.
                # Presence-based (``is not None``) so an explicit empty form
                # submission ``{}`` still routes through the form-values path
                # rather than silently falling back to the message bridge.
                resume_value = (
                    {"form_values": form_values}
                    if form_values is not None
                    else {"message": message}
                )
                upstream = langgraph.resume_run(
                    thread_id,
                    resume_value=resume_value,
                    context=context,
                    access_token=access_token,
                )
            else:
                upstream = langgraph.stream_run(
                    thread_id,
                    user_message=message,
                    context=context,
                    access_token=access_token,
                    pinned_skill_ids=pinned_skill_ids,
                    pinned_category_ids=pinned_category_ids,
                )
            try:
                # with_heartbeat injects periodic SSE keepalives during quiet
                # gaps so the ALB's idle timeout doesn't tear down the stream
                # while the agent is still working. Heartbeat frames are not
                # real tokens, so they must not trigger the TTFT metric.
                async for chunk in with_heartbeat(upstream):
                    if chunk == SSE_HEARTBEAT:
                        yield chunk
                        continue
                    if _first_chunk:
                        # log_run_created (called inside langgraph.stream_run/
                        # resume_run once the run's headers arrive) already
                        # bound run_id into context by this point — read it
                        # back for the explicit payload field below; the
                        # stream-error warning further down gets it for free
                        # via the contextvars merge, same as thread_id.
                        ttft_ms = (time.perf_counter() - _request_start) * 1000
                        emit_metric(
                            "TimeToFirstToken",
                            ttft_ms,
                            unit="Milliseconds",
                            namespace="OktaOne/API",
                        )
                        logger.info(
                            "time_to_first_token",
                            event_id=str(uuid.uuid4()),
                            event_type="time_to_first_token",
                            event_timestamp=datetime.now(timezone.utc).strftime(
                                "%Y-%m-%dT%H:%M:%SZ"
                            ),
                            tags="business",
                            payload={
                                "thread_id": thread_id,
                                "run_id": get_context_value("run_id"),
                                "ttft_ms": ttft_ms,
                            },
                        )
                        _first_chunk = False
                    yield chunk
                _completed = True
            except LangGraphApiError as exc:
                # An upstream failure mid-stream surfaces as a synthetic SSE error
                # event so the browser can react rather than silently closing.
                # run_id is already bound into context (see above) — no
                # explicit kwarg needed.
                logger.warning(
                    "LangGraph stream errored",
                    event_type="agent_error",
                    status=exc.status,
                    detail=exc.detail[:200],
                )
                err_frame = (
                    f"event: error\ndata: "
                    f'{{"status": {exc.status}, "detail": {json.dumps(exc.detail[:200])}}}\n\n'
                )
                yield err_frame.encode("utf-8")

            # Announcing the turn belongs in the try, not the finally: the finally
            # only has to release the lock, and work that can fail does not belong
            # on a path with nothing to catch it. Reading state here also keeps it
            # BEFORE the unlock below — once the lock is free the next turn can
            # advance the checkpoint, and a later read would pair this question with
            # that answer.
            turn = await _completed_turn(
                request,
                thread_id=thread_id,
                user_sub=user_sub,
                question=_submitted_question(message, form_values),
                access_token=access_token,
                completed=_completed,
            )
            if turn is not None:
                request.app.state.turn_listeners.dispatch(turn)
        finally:
            # The next user message will read LGP state itself to decide
            # fresh-vs-resume routing — no mirror state to update here.
            thread_lock.unlock(thread_id, lock_token)

    return StreamingResponse(
        iterator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/langgraph/threads/{thread_id}/runs/stream",
    summary="Stream a new run on a thread (or resume a paused one)",
    description=(
        "Proxies a Server-Sent Events run from LangGraph Platform. If the "
        "thread is paused awaiting human input (HITL interrupt), the user's "
        "message is sent as a resume command instead of starting a new turn. "
        "Forwards the Okta access token as Authorization: Bearer and includes "
        "per-user context (user_id, ref_id, user_meta) in the request body "
        "so the agent can route and personalise its response."
    ),
    response_class=StreamingResponse,
    responses={
        401: {"model": ErrorResponse},
        409: {
            "model": ErrorResponse,
            "description": "Another run is already in flight on this thread",
        },
        502: {"model": ErrorResponse, "description": "LangGraph upstream error"},
    },
)
async def stream_run(
    thread_id: str,
    request: Request,
    body: StreamRunRequest,
    auth_context: AuthContext = Depends(get_auth_context),
    thread_lock: HitlThreadLock = Depends(get_hitl_thread_lock),
) -> StreamingResponse:
    return await _stream_run_impl(
        thread_id,
        request,
        auth_context,
        thread_lock,
        message=body.message,
        form_values=None,
        pinned_skill_ids=body.pinned_skill_ids,
        pinned_category_ids=body.pinned_category_ids,
    )


# ── Feedback ──────────────────────────────────────────────────────────────


@router.post(
    "/langgraph/threads/{thread_id}/feedback",
    response_model=OkResponse,
    summary="Submit feedback for a thread run",
    description=(
        "Logs user feedback for a specific agent run. Feedback is captured "
        "via structlog and picked up by the observability pipeline."
    ),
    responses={401: {"model": ErrorResponse}},
)
async def submit_feedback(
    thread_id: str,
    body: FeedbackRequest,
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
    feedback_repo: Optional[FeedbackRepository] = Depends(get_feedback_repo),
) -> OkResponse:
    bind_context(thread_id=thread_id)
    session = auth_context.session
    langgraph = _langgraph_client(request)
    access_token = _preloaded_access_token(auth_context)
    user = session.get("user", {}) or {}
    user_id = user.get("sub", "")
    try:
        lgp_thread = await langgraph.get_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    _assert_thread_owner(lgp_thread, user_id)
    context = await lookup_feedback_context(
        langgraph=langgraph,
        thread_id=thread_id,
        message_id=body.message_id,
        access_token=access_token,
    )
    if feedback_repo is not None:
        await feedback_repo.insert(
            thread_id=thread_id,
            message_id=body.message_id,
            user_id=user_id,
            user_email=None,
            helpful=body.helpful,
            reasons=body.reasons or [],
            comment=body.text,
            question=body.question,
            answer=body.answer,
            agent_name="okta-one",
            skills_used=context.skill_names,
            source_docs=context.source_docs,
            run_id=context.run_id,
            channel="web",
        )
    log_user_feedback(
        thread_id=thread_id,
        message_id=body.message_id,
        user_id=user_id,
        helpful=body.helpful,
        reasons=body.reasons or [],
        comment=body.text,
        question=body.question,
        answer=body.answer,
        skills_used=context.skills_used,
        source_docs=context.source_docs,
        run_id=context.run_id,
        channel="web",
    )
    return OkResponse(ok=True)


@router.get(
    "/langgraph/threads/{thread_id}/messages/{message_id}/run-id",
    response_model=RunIdLookupResponse,
    summary="Resolve the LangGraph run id for one message, for feedback metadata",
    description=(
        "Studio's own feedback store (studio_feedback) has no access to the LangGraph "
        "Platform run id a message belongs to — only the BFF's thread-state lookup can "
        "resolve it. This exposes just that one field via lookup_feedback_context, the "
        "same resolution submit_feedback already uses for the middleware feedback table, "
        "so Studio's write path can call it at submission time rather than Studio needing "
        "its own LangGraph access or thread-ownership logic."
    ),
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def get_message_run_id(
    thread_id: str,
    message_id: str,
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
) -> RunIdLookupResponse:
    session = auth_context.session
    langgraph = _langgraph_client(request)
    access_token = _preloaded_access_token(auth_context)
    user = session.get("user", {}) or {}
    user_id = user.get("sub", "")
    try:
        lgp_thread = await langgraph.get_thread(thread_id, access_token)
    except LangGraphApiError as exc:
        raise _api_error_to_http(exc) from exc
    _assert_thread_owner(lgp_thread, user_id)
    # lookup_feedback_context fails soft (LangGraphApiError or an unmatched message_id
    # leaves every field at its default) — a missing run_id here is a normal, expected
    # outcome for the caller to handle, not something this route escalates to an error.
    context = await lookup_feedback_context(
        langgraph=langgraph,
        thread_id=thread_id,
        message_id=message_id,
        access_token=access_token,
    )
    return RunIdLookupResponse(run_id=context.run_id)


# Caps response size/DB load for a query with no other pagination — a wide date range with a
# lot of matching rows would otherwise return every question/answer/comment in one payload.
MAX_FEEDBACK_ROWS = 1000


@router.get(
    "/langgraph/feedback",
    summary="Query feedback rows by date range and skill",
    description=(
        "Read-only feedback listing for admin tooling (e.g. Studio's observability tab). "
        "`skills` filters to rows whose skills_used overlaps the given list; omit it to "
        "get every skill — this endpoint has no notion of ownership/roles, so the caller "
        "is trusted to only omit `skills` when it has already decided that is allowed."
    ),
    responses={401: {"model": ErrorResponse}, 400: {"model": ErrorResponse}},
)
async def query_feedback(
    start_date: str = Query(..., description="Inclusive start date, YYYY-MM-DD"),
    end_date: str = Query(..., description="Inclusive end date, YYYY-MM-DD"),
    skills: Optional[list[str]] = Query(
        None,
        description="Skill names to filter by (repeat the param for multiple). Omit for all skills.",
    ),
    limit: int = Query(MAX_FEEDBACK_ROWS, ge=1, le=MAX_FEEDBACK_ROWS),
    offset: int = Query(0, ge=0),
    # Unused, but required: Depends(get_auth_context) is the auth guard itself — every
    # request must resolve a valid AuthContext to reach the handler at all, regardless
    # of whether the handler reads it. Prefixed to satisfy Ruff's ARG001.
    _auth_context: AuthContext = Depends(get_auth_context),
    feedback_repo: Optional[FeedbackRepository] = Depends(get_feedback_repo),
) -> dict[str, Any]:
    # created_at is timestamptz; asyncpg/psycopg need real datetimes, not date/ISO strings,
    # for a >=/< bind. end_date is treated as inclusive through end-of-day so a same-day
    # range (start_date == end_date) isn't empty. Explicit UTC rather than a naive datetime
    # so this doesn't silently follow the connection's timezone instead of what the caller
    # meant by these dates.
    try:
        start_dt = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
        end_dt = datetime.fromisoformat(end_date).replace(tzinfo=timezone.utc) + timedelta(days=1)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid start_date or end_date") from exc

    if feedback_repo is None:
        return {"columns": [], "rows": [], "count": 0, "truncated": False}

    rows = await feedback_repo.list_feedback(
        start=start_dt,
        end=end_dt,
        skill_names=skills,
        limit=limit,
        offset=offset,
    )
    # Whether this specific page came back full — not a total-count check, so a page that
    # happens to exactly fill `limit` and truly is the last one still reads as "truncated".
    # Same page-level semantics list_threads uses elsewhere in this router (no total either).
    truncated = len(rows) == limit
    return {
        "columns": list(rows[0].keys()) if rows else [],
        "rows": rows,
        "count": len(rows),
        "truncated": truncated,
    }
