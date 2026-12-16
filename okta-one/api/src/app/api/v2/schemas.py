"""Pydantic schemas for the v2 API.

v2 layers the structured HITL ``form`` contract on top of the v1 shapes; every
other v2 endpoint reuses the v1 models directly. v1 stays intentionally
form-free (see ``app.api.v1.schemas``) — the form contract lives only here.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel

from app.api.v1.schemas import StreamRunRequest as StreamRunRequestV1


class HitlForm(BaseModel):
    """Structured form the client renders for a HITL pause.

    Emitted by the agent for both ``ask_user`` / ``clarification`` (editable)
    and ``tool_approval`` interrupts. Whether the whole card renders in a
    disabled/view mode is driven by ``HitlInterrupt.type`` — the client can
    treat every ``tool_approval`` card as disabled regardless of what the
    agent emitted. Per-field ``readonly`` on each field is available for a
    future flow that mixes editable + read-only fields on a single form.

    ``fields`` and ``actions`` are loosely-typed dicts (each field carries at
    least ``id``, ``label``, ``component_type`` and ``readonly``; each action
    carries at least ``id``, ``label`` and ``action``) so new field types and
    action verbs can be added agent-side without a schema bump.

    ``actions`` is display-ready button metadata (id / label / action /
    variant?) that carries the caller's decision back to the agent. In v2 it
    is the single source of truth for buttons — the v1 ``decisions`` field is
    intentionally NOT part of ``HitlInterrupt`` below.
    """

    title: str
    description: Optional[str] = None
    caption: Optional[str] = None
    fields: list[dict] = []
    actions: list[dict] = []


class HitlInterrupt(BaseModel):
    """User-facing interrupt for a paused thread (v2 shape).

    Intentionally NOT inheriting from the v1 model — v2 drops fields that
    ``form`` already carries or that are v1-specific:

    - ``decisions`` — replaced by ``form.actions`` (buttons with display
      metadata: label, variant).
    - ``title`` — carried by ``form.title``.
    - ``summary`` — carried by ``form.description``.

    ``prompt`` remains as the text fallback for any client that hasn't wired
    the form up yet. ``tool_name`` is a technical identifier (not a display
    field) so it stays at the top level.
    """

    type: str
    prompt: str
    tool_name: Optional[str] = None
    form: Optional[HitlForm] = None


class StreamRunRequest(StreamRunRequestV1):
    """v1 stream body + structured ``ask_user`` answers on resume.

    ``form_values`` (keyed by field id) is forwarded to the agent as the resume
    value in preference to the plain ``message`` when present.
    """

    form_values: Optional[dict[str, Any]] = None
