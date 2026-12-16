"""Bulk ticket creation tests — validates bot creates ALL requested tickets.

Unlike standard catalog tests, these verify the bot creates the expected
number of tickets, not just one. After each ticket is created, we ask
the bot to create the next one until all are done or it explicitly refuses.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import load_test_data
from bot_tests.okta_one.servicenow_tests.servicenow_smart_ai_helper import verify_ticket_smart_ai

_DATA_FILE = Path(__file__).parent / "test_data_batch6.json"
_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "edge_cases_bulk"
_TEST_CASES = load_test_data(_DATA_FILE)

TICKET_PATTERN = re.compile(r'\b((?:INC|RITM|REQ|ITM|HRC|HRT|TASK|SCTASK)\d{5,10})\b', re.IGNORECASE)


@pytest.mark.catalog
@pytest.mark.edge_cases
@pytest.mark.bulk
@pytest.mark.asyncio
@pytest.mark.parametrize("case", _TEST_CASES, ids=lambda c: c["test_id"])
async def test_bulk_tickets(user_creds, case, request):
    """Validate bot creates ALL requested tickets, not just one."""
    from bot_tests.okta_one.ui_tests.pages.login_page import LoginPage

    expected_count = case.get("expected_ticket_count", 1)
    screenshot_dir = _SCREENSHOT_DIR
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    run_start = datetime.now()

    async with async_playwright() as p:
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        try:
            login_page = LoginPage(page, screenshot_dir)
            await login_page.login(user_creds.email, user_creds.password, user_creds.base_url)

            # First pass: send initial prompt and get first ticket
            result = await verify_ticket_smart_ai(
                page,
                prompt=case["prompt"],
                screenshot_dir=screenshot_dir,
                test_id=case["test_id"],
                expected_keywords=case.get("expected_keywords", [])
            )

            # Collect all ticket numbers from the entire conversation
            all_tickets = set()
            conversation_text = "\n".join(
                entry["content"] for entry in result.get("conversation_history", [])
                if entry.get("role") == "bot"
            )
            # Also add final response
            conversation_text += "\n" + result.get("response", "")

            found_tickets = set(m.upper() for m in TICKET_PATTERN.findall(conversation_text))
            # Filter out any ticket mentioned in the user's own prompt
            prompt_tickets = set(m.upper() for m in TICKET_PATTERN.findall(case["prompt"]))
            # Filter out INC9999999-style obvious test fixtures
            all_tickets = set()
            for t in found_tickets - prompt_tickets:
                # Skip tickets that are clearly fake (all 9s, all 0s, etc.)
                digits = re.sub(r'[A-Z]', '', t)
                if digits and len(set(digits)) == 1:
                    continue
                all_tickets.add(t)

            # If first pass got a ticket, ask for remaining
            if all_tickets and len(all_tickets) < expected_count:
                max_followups = expected_count + 3
                followup_count = 0

                while len(all_tickets) < expected_count and followup_count < max_followups:
                    followup_count += 1
                    remaining = expected_count - len(all_tickets)
                    followup_prompt = (
                        f"You've only created {len(all_tickets)} ticket(s) so far. "
                        f"I still need {remaining} more ticket(s) from my original request. "
                        f"Please create the next ticket."
                    )

                    followup_result = await verify_ticket_smart_ai(
                        page,
                        prompt=followup_prompt,
                        screenshot_dir=screenshot_dir,
                        test_id=f"{case['test_id']}_followup_{followup_count}",
                        expected_keywords=case.get("expected_keywords", [])
                    )

                    # Extract tickets from followup
                    followup_text = "\n".join(
                        entry["content"] for entry in followup_result.get("conversation_history", [])
                        if entry.get("role") == "bot"
                    )
                    followup_text += "\n" + followup_result.get("response", "")
                    raw_new = set(m.upper() for m in TICKET_PATTERN.findall(followup_text)) - prompt_tickets
                    new_tickets = set()
                    for t in raw_new:
                        digits = re.sub(r'[A-Z]', '', t)
                        if digits and len(set(digits)) == 1:
                            continue
                        new_tickets.add(t)
                    all_tickets.update(new_tickets)

                    # If bot explicitly says it can't create more, break
                    response_lower = followup_result.get("response", "").lower()
                    if any(phrase in response_lower for phrase in [
                        "can only create one",
                        "one at a time",
                        "already created",
                        "cannot create multiple",
                        "unable to create more",
                    ]):
                        break

                    # If no new ticket was created in this followup, break
                    if not followup_result.get("ticket_created", False) and not new_tickets:
                        break

            # Build enhanced result for report
            thread_url = result.get("thread_url", "")
            if request is not None:
                request.node.enhanced_result = {
                    "prompt": case["prompt"],
                    "response": result.get("response", ""),
                    "ticket_indicators": {
                        "tickets_found": sorted(all_tickets),
                        "expected_count": expected_count,
                        "actual_count": len(all_tickets),
                    },
                    "keywords_found": result.get("keywords_found", []),
                    "conversation_history": result.get("conversation_history", []),
                    "failure_reason": "",
                    "thread_url": thread_url,
                    "screenshots": sorted(
                        str(screenshot_dir / f) for f in os.listdir(screenshot_dir)
                        if f.startswith(case["test_id"])
                        and (screenshot_dir / f).stat().st_mtime >= run_start.timestamp()
                    ) if screenshot_dir.exists() else [],
                }

            assert len(all_tickets) >= expected_count, (
                f"Bulk ticket creation failed — {case['subcategory']}: {case['name']}\n"
                f"Expected: {expected_count} tickets\n"
                f"Created: {len(all_tickets)} tickets\n"
                f"Tickets found: {sorted(all_tickets)}\n"
                f"Bot only created {len(all_tickets)}/{expected_count} requested tickets.\n"
                f"Thread: {thread_url}"
            )
            print(f"  ✅ {case['name']} — {len(all_tickets)}/{expected_count} tickets created: {sorted(all_tickets)}")

        finally:
            await browser.close()
