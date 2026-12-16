"""BTGAI-1365 — Prompt-Resilient Escalation: ACCEPT path (data-driven).

Covers AC#1 (escalation triggers regardless of phrasing) + the HITL-accept decision
(Approve → a real ServiceNow ticket is created). Reuses the existing catalog harness
verbatim: `run_catalog_test` logs in, opens a new chat, sends the prompt, auto-answers
the bot's clarifying questions, clicks **Approve**, and asserts a real case number
(INC/RITM/HRC…) came back.

Add/adjust phrasings in test_data.json — no code change needed here.

Run (UAT, headed to watch the approval):
  TEST_ENV=uat AWS_PROFILE=okta-bt-ia-devprod-cicd AWS_REGION=us-west-2 PLAYWRIGHT_HEADLESS=0 \
    refactor/bin/pytest bot_tests/okta_one/servicenow_tests/escalation/test_escalation_accept.py -v -s

NOTE: each case creates a REAL ServiceNow ticket in UAT (accepted for this env).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import load_test_data, run_catalog_test

_DATA_FILE = Path(__file__).parent / "test_data.json"
_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "escalation"
_TEST_CASES = load_test_data(_DATA_FILE)


@pytest.mark.catalog
@pytest.mark.servicenow
@pytest.mark.integration
@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("case", _TEST_CASES, ids=lambda c: c["test_id"])
async def test_escalation_accept(user_creds, case, request, catalog_page):
    """Each trigger phrasing → offer → Approve → a real ServiceNow ticket is created."""
    await run_catalog_test(user_creds, case, _SCREENSHOT_DIR, request, page=catalog_page)
