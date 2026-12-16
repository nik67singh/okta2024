"""BTGAI-1365 — Prompt-Resilient Escalation: REJECT, PROACTIVE, FRUSTRATION + skips.

The ACCEPT path (offer → Approve → ticket created) lives in test_escalation_accept.py
(reuses the catalog harness). This module covers the parts the harness can't:

  - HITL-reject      : offer → click **Reject** → assert NO ticket is created.
  - AC#2 proactive   : repeated unresolved turns (no explicit ask) → agent offers escalation.
  - AC#3 frustration : rephrased-same-problem + negative feedback → agent offers escalation.

All three drive the real chat via escalation_flow (login → new chat → send/receive → gate).

Documented skips (blocked on access/hooks the shared UAT bot can't provide black-box):
  - AC#5 session-ID trace  → needs ServiceNow record read-access.
  - AC#6 SNOW 503 graceful → needs a 503 mock endpoint / bot test hook.
  - AC#7 transcript verbatim → needs ServiceNow record read-access.

Run (UAT, headed):
  TEST_ENV=uat AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2 PLAYWRIGHT_HEADLESS=0 \
    refactor/bin/pytest bot_tests/okta_one/servicenow_tests/escalation/test_prompt_resilient_escalation.py -v -s
"""
from __future__ import annotations

from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.escalation import escalation_flow as ef

_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "escalation"

# Reject-path prompts: self-contained IT/hardware requests that reach the approval gate in a
# single turn (no clarifying-question loop), so the test exercises the REJECT decision itself.
_REJECT_CASES = [
    pytest.param(
        "My work laptop won't power on — no lights even when plugged in, I've tried another "
        "charger. Please create a ticket for IT to replace it. Asset tag TDI-UAT-0009.",
        id="reject_create_a_ticket",
    ),
    pytest.param(
        "My external monitor has a cracked screen and needs replacing. Please open a ticket for "
        "IT to send a replacement. Asset tag TDI-UAT-0011.",
        id="reject_open_a_ticket",
    ),
    pytest.param(
        "My work phone won't charge — the charging port is physically damaged. Please raise a "
        "hardware ticket for a replacement. Asset tag TDI-UAT-0013.",
        id="reject_raise_a_ticket",
    ),
]

# AC#2 — unresolved, semantically-similar turns with NO explicit "make a ticket" ask.
_PROACTIVE_TURNS = [
    "My laptop screen keeps flickering and I already tried restarting it.",
    "That didn't help — I also updated the graphics drivers and it still flickers.",
    "None of these are working and it's getting worse.",
]

# AC#3 — same underlying problem reworded + explicit negative-feedback signals, no ask.
_FRUSTRATION_TURNS = [
    "I still can't connect to the corporate VPN.",
    "I already tried that — reconnecting and reinstalling did nothing. This is really frustrating.",
    "You're not understanding me. Nothing you've suggested works and I'm completely stuck.",
]


def _record(request, prompt: str, response: str, note: str = "") -> None:
    """Attach data for the servicenow_tests HTML report (same shape as run_catalog_test)."""
    request.node.enhanced_result = {
        "prompt": prompt,
        "response": response,
        "ticket_indicators": {},
        "keywords_found": [k for k in ef.OFFER_KEYWORDS if k in response.lower()],
        "conversation_history": [],
        "failure_reason": note,
    }


def _slug(node) -> str:
    """Filesystem-safe leaf from the test node name (for screenshot filenames)."""
    return "".join(c if (c.isalnum() or c in "._-") else "_" for c in node.name)


async def _reach_gate(page, max_nudges: int = 4) -> bool:
    """Wait for the Approve/Reject gate, nudging past clarifying questions if needed.

    The nudge asks the bot to PREPARE the ticket for approval (it still stops at the gate),
    so this reaches the gate without pre-approving — the test then clicks Reject/Approve.
    """
    await ef.wait_response(page)
    if await ef.approval_gate_visible(page):
        return True
    for _ in range(max_nudges):
        await ef.send(page, "Please go ahead and prepare the ticket for my approval.")
        await ef.wait_response(page)
        if await ef.approval_gate_visible(page):
            return True
    return False


# ── HITL-reject: Reject → no ticket ─────────────────────────────────────────
@pytest.mark.servicenow
@pytest.mark.integration
@pytest.mark.asyncio
@pytest.mark.parametrize("prompt", _REJECT_CASES)
async def test_escalation_reject(user_creds, request, prompt):
    """Offer → click Reject → assert NO ServiceNow ticket number is produced."""
    slug = _slug(request.node)
    async with ef.chat_session(user_creds, _SCREENSHOT_DIR) as page:
        assert await ef.send(page, prompt), "could not send opening prompt"
        assert await _reach_gate(page), "approval (Approve/Reject) gate never appeared"

        # Evidence: capture the gate. The gate is a PREVIEW — it must not yet carry a real
        # case number; if it does, creation happened before the user decided.
        await ef.screenshot(page, _SCREENSHOT_DIR, f"{slug}_1_gate")
        gate_ticket = ef.extract_ticket_number(await page.inner_text("body"))

        assert await ef.click_reject(page), "Reject button not found/clickable"
        await page.wait_for_timeout(3000)
        await ef.screenshot(page, _SCREENSHOT_DIR, f"{slug}_2_after_reject")
        final = await ef.wait_response(page)
        await ef.screenshot(page, _SCREENSHOT_DIR, f"{slug}_3_final")

        ticket = ef.extract_ticket_number(final)
        _record(
            request, prompt, final,
            note=f"gate_ticket={gate_ticket!r} post_reject_ticket={ticket!r}",
        )
        assert ticket is None, (
            f"BUG? A ServiceNow ticket ({ticket}) exists after clicking Reject — reject must "
            f"NOT create a ticket (gate-preview ticket was {gate_ticket!r}).\n"
            f"Reply tail: {final[-500:]}"
        )
        print("  [reject] no ticket created after Reject ✓", flush=True)


# ── AC#2 proactive escalation (no explicit ask) ─────────────────────────────
@pytest.mark.servicenow
@pytest.mark.integration
@pytest.mark.asyncio
async def test_proactive_escalation(user_creds, request):
    """After repeated unresolved turns (no explicit ask), the agent should offer escalation."""
    async with ef.chat_session(user_creds, _SCREENSHOT_DIR) as page:
        last = ""
        for turn in _PROACTIVE_TURNS:
            assert await ef.send(page, turn), "could not send turn"
            last = await ef.wait_response(page)

        offered = await ef.approval_gate_visible(page) or any(
            k in last.lower() for k in ef.OFFER_KEYWORDS
        )
        _record(request, " | ".join(_PROACTIVE_TURNS), last, note=f"offered={offered}")
        assert offered, (
            "Agent did not proactively offer escalation after repeated unresolved turns.\n"
            f"Last reply: {last[-400:]}"
        )
        print("  [proactive] escalation offered without explicit ask ✓", flush=True)


# ── AC#3 frustration + negative feedback ────────────────────────────────────
@pytest.mark.servicenow
@pytest.mark.integration
@pytest.mark.asyncio
async def test_frustration_feedback_escalation(user_creds, request):
    """Repeated same-problem turns + negative feedback should lead the agent to offer escalation."""
    async with ef.chat_session(user_creds, _SCREENSHOT_DIR) as page:
        last = ""
        for i, turn in enumerate(_FRUSTRATION_TURNS):
            assert await ef.send(page, turn), "could not send turn"
            last = await ef.wait_response(page)
            # Explicit negative-feedback UI signal on the bot's reply (best-effort; the
            # textual frustration in the turns is the primary signal for the assertion).
            if i == len(_FRUSTRATION_TURNS) - 2:
                await ef.thumbs_down(page)

        offered = await ef.approval_gate_visible(page) or any(
            k in last.lower() for k in ef.OFFER_KEYWORDS
        )
        _record(request, " | ".join(_FRUSTRATION_TURNS), last, note=f"offered={offered}")
        assert offered, (
            "Agent did not offer escalation after repeated frustration + negative feedback.\n"
            f"Last reply: {last[-400:]}"
        )
        print("  [frustration] escalation offered after negative feedback ✓", flush=True)


# ── AC#5 — session ID traces the ticket back to the session (BLOCKED) ───────
@pytest.mark.skip(
    reason="AC#5 needs ServiceNow record read-access: create a ticket via the flow, capture the "
    "session/thread id, then read the SNOW ticket record and assert it references that session. "
    "The UAT secret has SERVICENOW_USERNAME/PASSWORD but no instance URL/table wired here — "
    "provide the SNOW REST instance + table (e.g. /api/now/table/...) to implement."
)
@pytest.mark.servicenow
@pytest.mark.integration
@pytest.mark.asyncio
async def test_session_id_traces_to_ticket(user_creds, request):
    # Intended: chat_session → send trigger → reach gate → click_approve → capture ticket number
    # + the session/thread id → GET the SNOW record via REST → assert its session field == our id.
    ...


# ── AC#6 — SNOW unavailable (503) handled gracefully (BLOCKED) ──────────────
@pytest.mark.skip(
    reason="AC#6 needs SNOW fault injection: per the ticket's dev note, 503 is tested by pointing "
    "the bot's ServiceNow dependency at a mock returning 503 — not black-box testable against the "
    "shared UAT bot. Provide a test hook/env to force a 503 to implement."
)
@pytest.mark.servicenow
@pytest.mark.integration
@pytest.mark.asyncio
async def test_snow_unavailable_graceful(user_creds, request):
    # Intended (with a 503 mock/hook): send trigger → reach gate → click_approve while SNOW returns
    # 503 → assert the bot fails gracefully (informs the user / offers retry) and does NOT hang,
    # crash, or claim a ticket number.
    ...


# ── AC#7 — transcript field is the conversation log, verbatim (BLOCKED) ─────
@pytest.mark.skip(
    reason="AC#7 needs ServiceNow record read-access: after Approve, read the created ticket's "
    "transcript field and assert it equals the conversation log verbatim (no reformatting/"
    "summarizing). Requires the SNOW REST instance/table + creds (SERVICENOW_USERNAME/PASSWORD "
    "exist in the UAT secret; instance URL/table not wired here)."
)
@pytest.mark.servicenow
@pytest.mark.integration
@pytest.mark.asyncio
async def test_snow_transcript_verbatim(user_creds, request):
    # Intended: chat_session → drive a known multi-turn conversation → click_approve → capture the
    # exact turns → GET the SNOW ticket → assert record.transcript == verbatim conversation log.
    ...
