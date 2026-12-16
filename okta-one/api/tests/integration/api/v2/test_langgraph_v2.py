"""Integration tests for the v2 langgraph endpoints (HITL form contract).

v2 adds a structured ``form`` to the interrupt response and accepts
``form_values`` on the stream resume. Everything else mirrors v1 (which is tested
in ``tests/integration/api/v1/test_langgraph.py``).

Reuses the ``authed_client`` fixture from the v1 conftest — ``create_app`` mounts
both v1 and v2, so the same client can hit ``/api/v2`` paths.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

# Re-export the shared fixture so pytest resolves it for this module (same
# pattern as tests/integration/api/v1/test_auth_middleware.py).
from tests.integration.api.v1.conftest import authed_client  # noqa: F401

if TYPE_CHECKING:
    from httpx import AsyncClient


_OWN_THREAD = {
    "thread_id": "t1",
    "metadata": {"user_sub": "00u1testuser", "channel": "web"},
}

_INTERRUPT_PAYLOAD = {
    "type": "tool_approval",
    "tool_call_id": "call_abc",
    "tool_name": "submit_hr_case",
    "tool_args": {"summary": "PTO request"},
}


def _state_with_interrupts(*payloads: dict) -> dict:
    """Thread-state dict shaped like LGP's /threads/{id}/state response."""
    return {
        "values": {"messages": []},
        "next": ["execute_mcp_tool"] if payloads else [],
        "tasks": (
            [{"id": "t-1", "name": "hitl_gate",
              "interrupts": [{"value": p} for p in payloads]}]
            if payloads else []
        ),
    }


# ── GET /api/v2/.../interrupt — structured form ─────────────────────────────


async def test_v2_interrupt_ask_user_carries_editable_form(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """v2 surfaces the ask_user editable form on HitlInterrupt.form; prompt still
    carries the text fallback."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OWN_THREAD
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts({
        "type": "ask_user",
        "tool_call_id": "call_1",
        "question": "1. Which env?\n2. Which region?",
        "form": {
            "title": "A few more details",
            "description": "Please answer so I can continue.",
            "fields": [
                {"id": "q1", "component_type": "input_text", "label": "Which env?", "required": True},
                {"id": "q2", "component_type": "input_text", "label": "Which region?", "required": True},
            ],
        },
    })

    r = await ac.get("/api/v2/langgraph/threads/t1/interrupt")
    assert r.status_code == 200
    body = r.json()
    assert body["type"] == "ask_user"
    # v2 drops top-level fields that ``form`` already carries. Guard the drop
    # so a regression can't silently reintroduce them.
    assert "decisions" not in body
    assert "title" not in body
    assert "summary" not in body
    assert body["form"] is not None
    assert body["form"]["title"] == "A few more details"
    assert [f["id"] for f in body["form"]["fields"]] == ["q1", "q2"]
    assert "Which env?" in body["prompt"]


async def test_v2_interrupt_ask_user_form_preserves_structured_field_types(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """v2 passes structured field types (select, multi_select, toggle,
    date_picker) through unchanged — options + component_type land on the wire
    as the agent produced them. The loose ``HitlForm.fields: list[dict]``
    shape is what keeps the round trip lossless."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OWN_THREAD
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts({
        "type": "ask_user",
        "tool_call_id": "call_1",
        "question": "1. Which env?\n2. Urgent?",
        "form": {
            "title": "A few more details",
            "description": "Please answer so I can continue.",
            "fields": [
                {
                    "id": "q1",
                    "component_type": "select",
                    "label": "Which env?",
                    "required": True,
                    "options": [
                        {"label": "Prod", "value": "prod"},
                        {"label": "Staging", "value": "staging"},
                    ],
                },
                {
                    "id": "q2",
                    "component_type": "toggle",
                    "label": "Urgent?",
                    "required": False,
                },
            ],
        },
    })

    r = await ac.get("/api/v2/langgraph/threads/t1/interrupt")
    assert r.status_code == 200
    fields = r.json()["form"]["fields"]
    assert [f["component_type"] for f in fields] == ["select", "toggle"]
    assert fields[0]["options"] == [
        {"label": "Prod", "value": "prod"},
        {"label": "Staging", "value": "staging"},
    ]
    assert fields[1]["required"] is False


async def test_v2_interrupt_tool_approval_carries_readonly_form(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """v2 surfaces the tool_approval read-only form (per-field readonly); field
    values are preserved and ``form.actions`` carries the decisions as
    display-ready buttons (v2 drops the top-level ``decisions`` list)."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OWN_THREAD
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts({
        "type": "tool_approval",
        "tool_name": "create_incident",
        "tool_args": {"collected_data": {"short_description": "Broken screen"}},
        "decisions": ["approve", "reject"],
        "title": "Create Hardware Incident",
        "summary": "Filing a hardware ticket.",
        "form": {
            "title": "Create Hardware Incident",
            "description": "Filing a hardware ticket.",
            "fields": [{
                "id": "short_description",
                "component_type": "input_text",
                "label": "Short description",
                "value": "Broken screen",
                "readonly": True,
            }],
            "actions": [
                {"id": "cancel", "label": "Cancel", "action": "cancel"},
                {"id": "submit", "label": "Submit", "action": "submit", "variant": "primary"},
            ],
        },
    })

    r = await ac.get("/api/v2/langgraph/threads/t1/interrupt")
    assert r.status_code == 200
    body = r.json()
    assert body["type"] == "tool_approval"
    # v2 drops top-level fields that ``form`` already carries.
    assert "decisions" not in body
    assert "title" not in body
    assert "summary" not in body
    # No form-level readonly flag — the client keys off ``type`` to disable
    # the whole card. Per-field ``readonly`` is preserved.
    assert "readonly" not in body["form"]
    assert body["form"]["fields"][0]["value"] == "Broken screen"
    assert body["form"]["fields"][0]["readonly"] is True
    # Actions are display-ready buttons: destructive first, primary last. Wire
    # verbs match the visible button labels (``submit`` / ``cancel``); the
    # internal decision vocab (approve/reject) stays agent-side.
    verbs = [a["action"] for a in body["form"]["actions"]]
    assert verbs == ["cancel", "submit"]
    submit = next(a for a in body["form"]["actions"] if a["action"] == "submit")
    assert submit["variant"] == "primary"


async def test_v2_interrupt_ask_user_form_actions_include_cancel_and_submit(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """ask_user forms carry [Cancel, Submit(primary)] actions in that order.

    Uses a two-field form so it does not fall under the single-input_text
    suppression rule (which returns form=None for the chat-bridge case).
    """
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OWN_THREAD
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts({
        "type": "ask_user",
        "tool_call_id": "call_1",
        "question": "1. Which env?\n2. Which region?",
        "form": {
            "title": "A few more details",
            "fields": [
                {"id": "q1", "component_type": "input_text", "label": "Which env?", "required": True},
                {"id": "q2", "component_type": "input_text", "label": "Which region?", "required": True},
            ],
            "actions": [
                {"id": "cancel", "label": "Cancel", "action": "cancel"},
                {"id": "submit", "label": "Submit", "action": "submit", "variant": "primary"},
            ],
        },
    })

    r = await ac.get("/api/v2/langgraph/threads/t1/interrupt")
    assert r.status_code == 200
    actions = r.json()["form"]["actions"]
    assert [a["action"] for a in actions] == ["cancel", "submit"]
    submit = next(a for a in actions if a["action"] == "submit")
    assert submit["variant"] == "primary"
    cancel = next(a for a in actions if a["action"] == "cancel")
    assert "variant" not in cancel


async def test_v2_interrupt_no_form_when_agent_omits_it(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """When the agent payload has no form, v2 returns form=None (graceful)."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OWN_THREAD
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts({
        "type": "tool_approval",
        "tool_name": "submit_hr_case",
        "tool_args": {"user_message": "File HR case."},
        "decisions": ["approve", "reject"],
    })

    r = await ac.get("/api/v2/langgraph/threads/t1/interrupt")
    assert r.status_code == 200
    assert r.json()["form"] is None


async def test_v2_interrupt_null_when_not_paused(
    authed_client: tuple[AsyncClient, str],
) -> None:
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]
    app.state.langgraph.get_thread.return_value = _OWN_THREAD
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts()

    r = await ac.get("/api/v2/langgraph/threads/t1/interrupt")
    assert r.status_code == 200
    assert r.json() is None


# ── POST /api/v2/.../runs/stream — form_values resume ───────────────────────


async def test_v2_stream_forwards_form_values_as_resume_value(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """A paused thread resumed with form_values sends {'form_values': {...}} as
    the resume value instead of {'message': ...}."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    resume_called: dict = {}

    async def _resume(*_args, **kwargs):
        resume_called.update(kwargs)
        yield b'event: done\ndata: {}\n\n'

    app.state.langgraph.resume_run = _resume
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts(_INTERRUPT_PAYLOAD)

    r = await ac.post(
        "/api/v2/langgraph/threads/t1/runs/stream",
        json={"message": "", "form_values": {"q1": "prod", "q2": "us-east"}},
    )
    assert r.status_code == 200
    assert resume_called.get("resume_value") == {"form_values": {"q1": "prod", "q2": "us-east"}}


async def test_v2_stream_without_form_values_uses_message_bridge(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Omitting form_values falls back to the {'message': ...} resume bridge."""
    ac, _ = authed_client
    app = ac._transport.app  # type: ignore[attr-defined]

    resume_called: dict = {}

    async def _resume(*_args, **kwargs):
        resume_called.update(kwargs)
        yield b'event: done\ndata: {}\n\n'

    app.state.langgraph.resume_run = _resume
    app.state.langgraph.get_thread_state.return_value = _state_with_interrupts(_INTERRUPT_PAYLOAD)

    r = await ac.post(
        "/api/v2/langgraph/threads/t1/runs/stream",
        json={"message": "submit"},
    )
    assert r.status_code == 200
    assert resume_called.get("resume_value") == {"message": "submit"}


# ── _parse_hitl_form (v2 helper) ────────────────────────────────────────────


def test_v2_parse_hitl_form_rejects_malformed_fields() -> None:
    """Keeps only well-formed fields; returns None when none survive."""
    from app.api.v2.routers.langgraph import _parse_hitl_form

    assert _parse_hitl_form(None) is None
    assert _parse_hitl_form({"fields": [{"id": "", "label": "x"}, {"nope": 1}]}) is None
    good = _parse_hitl_form({"fields": [{"id": "q1", "label": "Which env?", "component_type": "input_text"}]})
    assert good is not None and good.fields[0]["id"] == "q1"
    assert good.title  # missing title defaults, not crashes


def test_v2_parse_hitl_form_suppresses_single_input_text_for_ask_user() -> None:
    """An ask_user OR clarification interrupt whose form is a single free-text
    question is suppressed at the API — the client renders the ``prompt`` as
    a chat message and the user replies via the normal input, resuming through
    the ``{"message": ...}`` bridge.

    Both ``ask_user`` (model-invoked) and ``clarification`` (followup_check
    routing pause) produce the same single-input_text shape, so both collapse.
    """
    from app.api.v2.routers.langgraph import _parse_hitl_form

    raw = {
        "fields": [{"id": "q1", "label": "Which env?", "component_type": "input_text"}],
        "actions": [
            {"id": "cancel", "label": "Cancel", "action": "cancel"},
            {"id": "submit", "label": "Continue", "action": "submit"},
        ],
    }
    assert _parse_hitl_form(raw, "ask_user") is None
    assert _parse_hitl_form(raw, "clarification") is None
    # Other interrupt types keep the form (e.g. plain-input tool_approval variant).
    assert _parse_hitl_form(raw, "tool_approval") is not None
    # Default (no interrupt_type) preserves prior behavior.
    assert _parse_hitl_form(raw) is not None


def test_v2_parse_hitl_form_keeps_structured_ask_user_fields() -> None:
    """ask_user / clarification with a picker / toggle / date / multi-field
    form still emits a structured form — only the pure single-input_text case
    collapses."""
    from app.api.v2.routers.langgraph import _parse_hitl_form

    for itype in ("ask_user", "clarification"):
        # Single non-text field: keep the form so the picker still renders.
        for ctype in ("select", "multi_select", "toggle", "date_picker"):
            raw = {"fields": [{"id": "q1", "label": "L", "component_type": ctype}]}
            assert _parse_hitl_form(raw, itype) is not None, f"{itype}/{ctype}"

        # Two input_text fields: keep the form (multi-question pause).
        raw_two = {
            "fields": [
                {"id": "q1", "label": "First?", "component_type": "input_text"},
                {"id": "q2", "label": "Second?", "component_type": "input_text"},
            ],
        }
        assert _parse_hitl_form(raw_two, itype) is not None

        # Mixed: input_text + a picker → keep the form.
        raw_mixed = {
            "fields": [
                {"id": "q1", "label": "Free?", "component_type": "input_text"},
                {"id": "q2", "label": "Pick?", "component_type": "select"},
            ],
        }
        assert _parse_hitl_form(raw_mixed, itype) is not None
