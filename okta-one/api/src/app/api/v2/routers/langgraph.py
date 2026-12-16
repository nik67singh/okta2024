"""LangGraph v2 router — HITL form-enriched variants of the affected endpoints.

The interrupt-read and stream-run endpoints have v2 variants for the structured
``form`` contract. Everything else stays v1-only. These handlers reuse the v1
shared implementation (``_load_paused_interrupt`` / ``_interrupt_common_fields``
/ ``_stream_run_impl``) so the wire mapping stays single-source.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.api.v1.dependencies import (
    get_auth_context,
    get_hitl_thread_lock,
)
from app.api.v1.routers.langgraph import (
    _interrupt_common_fields,
    _load_paused_interrupt,
    _stream_run_impl,
)
from app.api.v1.schemas import ErrorResponse
from app.api.v2.schemas import HitlForm, HitlInterrupt, StreamRunRequest
from app.middleware.auth_adapters.base import AuthContext
from app.services.hitl_render import is_single_text_question
from app.services.hitl_thread_lock import HitlThreadLock

router = APIRouter()


# Hardcoded per-type helper text rendered below the form title. tool_approval is
# a review-and-decide flow (Submit=approve, Cancel=reject); ask_user and
# clarification are fill-and-submit flows.
_FORM_CAPTIONS: dict[str, str] = {
    "tool_approval": "Review the details, then Submit to create the ticket or Cancel.",
    "ask_user": "Review the details above, then Continue or Cancel.",
    "clarification": "Review the details above, then Continue or Cancel.",
}

def _parse_hitl_form(raw: Any, interrupt_type: str = "") -> Optional[HitlForm]:
    """Parse the agent's ``form`` payload into a ``HitlForm``.

    Returns ``None`` for a missing/malformed shape so a bad payload never breaks
    the interrupt response — the text ``prompt`` still carries the questions.
    Only well-formed field dicts (with a non-empty ``id``, ``label`` and
    ``component_type``) are kept, and only well-formed action dicts (non-empty
    ``id``, ``label`` and ``action``).

    For ``ask_user`` and ``clarification`` interrupts that reduce to a single
    free-text question, the form is suppressed so the client renders the
    ``prompt`` as a plain chat message and the user replies via the normal
    chat input. The resume then flows through the ``{"message": ...}`` bridge,
    which the agent already normalizes to ``decision="answer"``. Structured
    pickers (select, toggle, date_picker, multi_select), multi-field forms,
    and every other interrupt type (e.g. ``tool_approval``) continue to emit
    a form.
    """
    if not isinstance(raw, dict):
        return None
    fields: list[dict] = []
    for field in raw.get("fields") or []:
        if not isinstance(field, dict):
            continue
        fid = field.get("id")
        label = field.get("label")
        component_type = field.get("component_type")
        if not isinstance(fid, str) or not fid:
            continue
        # component_type drives client rendering — a field missing it is
        # unrenderable, so filter it out with the same defensiveness as id.
        if not isinstance(component_type, str) or not component_type:
            continue
        # ``markdown`` is a display-only component (its ``value`` is the whole
        # rendered block, e.g. tool_approval's review summary) — no label is
        # required. Every other component_type still needs a label.
        if component_type != "markdown":
            if not isinstance(label, str) or not label:
                continue
        fields.append(field)
    actions: list[dict] = []
    for action in raw.get("actions") or []:
        if not isinstance(action, dict):
            continue
        aid = action.get("id")
        alabel = action.get("label")
        averb = action.get("action")
        if not isinstance(aid, str) or not aid:
            continue
        if not isinstance(alabel, str) or not alabel:
            continue
        if not isinstance(averb, str) or not averb:
            continue
        actions.append(action)
    if not fields and not actions:
        return None
    if is_single_text_question(interrupt_type, fields):
        return None
    title = raw.get("title")
    description = raw.get("description")
    return HitlForm(
        title=str(title) if isinstance(title, str) and title else "A few more details",
        description=str(description) if isinstance(description, str) and description else None,
        caption=_FORM_CAPTIONS.get(interrupt_type),
        fields=fields,
        actions=actions,
    )


@router.get(
    "/langgraph/threads/{thread_id}/interrupt",
    response_model=HitlInterrupt | None,
    summary="Get the pending interrupt (with structured form) for a paused thread",
    description=(
        "v2 of the interrupt endpoint: same as v1 plus a structured ``form`` "
        "(editable for ask_user, read-only for tool_approval) when the agent "
        "emits one. Returns 200 with a ``null`` body if the thread is not "
        "currently paused."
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
    # v2 drops top-level fields that ``form`` already carries or that are
    # v1-specific: ``decisions`` (now ``form.actions``), ``title``
    # (now ``form.title``), and ``summary`` (now ``form.description``).
    common = _interrupt_common_fields(payload)
    for key in ("decisions", "title", "summary"):
        common.pop(key, None)
    return HitlInterrupt(
        **common,
        form=_parse_hitl_form(payload.get("form"), str(payload.get("type", ""))),
    )


@router.post(
    "/langgraph/threads/{thread_id}/runs/stream",
    summary="Stream a run (with form-aware resume) on a thread",
    description=(
        "v2 of the stream endpoint: identical to v1 but accepts a structured "
        "``form_values`` body to resume an ask_user form submission. When "
        "``form_values`` is present it is forwarded as the resume value in "
        "preference to the plain ``message``."
    ),
    response_class=StreamingResponse,
    responses={
        401: {"model": ErrorResponse},
        409: {"model": ErrorResponse, "description": "Another run is already in flight on this thread"},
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
        thread_id, request, auth_context, thread_lock,
        message=body.message,
        form_values=body.form_values,
        pinned_skill_ids=body.pinned_skill_ids,
        pinned_category_ids=body.pinned_category_ids,
    )
