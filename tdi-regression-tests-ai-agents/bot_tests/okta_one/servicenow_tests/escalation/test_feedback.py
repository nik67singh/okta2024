"""BTGAI-1378 — Feedback Backend Connection (light UI).

The thumbs up / thumbs down control on a bot reply must be present and clickable, and a
thumbs-down must open the feedback reason UI. This verifies the UI wiring end-to-end (login →
ask → give feedback); verifying the feedback is persisted to the backend / LangSmith is out of
black-box scope and left as a follow-up.

Placed under servicenow_tests/escalation/ to reuse the `user_creds` fixture and escalation_flow.

Run (UAT, headed):
  TEST_ENV=uat AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2 PLAYWRIGHT_HEADLESS=0 \
    refactor/bin/pytest bot_tests/okta_one/servicenow_tests/escalation/test_feedback.py -v -s
"""
from __future__ import annotations

from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.escalation import escalation_flow as ef

_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "feedback"
_QUESTION = "What is Okta Verify and how do I set it up?"


@pytest.mark.servicenow
@pytest.mark.integration
@pytest.mark.asyncio
async def test_thumbs_up_registers(user_creds, request):
    """A bot reply exposes feedback controls and thumbs-up is clickable without error."""
    async with ef.chat_session(user_creds, _SCREENSHOT_DIR) as page:
        assert await ef.send(page, _QUESTION), "could not send question"
        await ef.wait_response(page)
        assert await ef.wait_for_feedback_controls(page), (
            "BUG (BTGAI-1378): no thumbs up/down feedback controls on the bot reply"
        )
        await ef.screenshot(page, _SCREENSHOT_DIR, "thumbs_up_1_before")
        assert await ef.thumbs_up(page), "thumbs-up control not clickable"
        await page.wait_for_timeout(2000)
        await ef.screenshot(page, _SCREENSHOT_DIR, "thumbs_up_2_after")
        print("  [feedback] thumbs-up registered ✓", flush=True)


@pytest.mark.servicenow
@pytest.mark.integration
@pytest.mark.asyncio
async def test_thumbs_down_opens_reason(user_creds, request):
    """Thumbs-down opens the feedback reason UI (per BTGAI-1465 taxonomy)."""
    async with ef.chat_session(user_creds, _SCREENSHOT_DIR) as page:
        assert await ef.send(page, _QUESTION), "could not send question"
        await ef.wait_response(page)
        assert await ef.wait_for_feedback_controls(page), (
            "BUG (BTGAI-1378): no thumbs up/down feedback controls on the bot reply"
        )
        assert await ef.thumbs_down(page), "thumbs-down control not clickable"
        await page.wait_for_timeout(2000)
        await ef.screenshot(page, _SCREENSHOT_DIR, "thumbs_down_reason")
        # A reason prompt / taxonomy should appear after thumbs-down.
        body = (await page.inner_text("body")).lower()
        reason_shown = any(
            kw in body for kw in ("feedback", "what went wrong", "reason", "tell us", "inaccurate", "not helpful")
        )
        assert reason_shown, (
            "BUG (BTGAI-1378/1465): thumbs-down did not surface a feedback reason prompt"
        )
        print("  [feedback] thumbs-down opened reason UI ✓", flush=True)
