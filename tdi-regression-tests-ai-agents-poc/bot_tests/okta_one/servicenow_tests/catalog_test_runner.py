"""Shared test runner for data-driven catalog tests.

Each category folder has a test_data.json with prompts and a thin test file
that parametrizes over it. This module provides the common helpers.

Key design:
- Single browser session reused across all tests in a category
- Each test opens a "New Chat" instead of re-authenticating
- Approval is done via clicking the Approve/Reject button, not typing
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional

import pytest
from filelock import FileLock
from playwright.async_api import Page


def load_test_data(data_file: Path) -> List[Dict]:
    """Load test cases from a JSON file.

    Entries carrying ``"out_of_scope": true`` are excluded from collection —
    the JSON equivalent of commenting a case out. JSON has no comment syntax,
    so categories retired from scope (see the individual test_data.json diffs)
    are flagged with this field rather than deleted, keeping the prompts/
    history in place and the change trivially reversible (flip the flag back).
    """
    with open(data_file) as f:
        entries = json.load(f)
    return [e for e in entries if not e.get("out_of_scope")]


def _thread_id_from_url(thread_url: str) -> str:
    """Extract and normalize the bare thread ID from a captured chat URL
    (".../thread/<id>").

    verify_ticket_smart_ai captures the full URL (thread_url) after the first
    bot response — this is the one place that turns it into the bare ID used
    both for _update_test_data_status's bookkeeping and for the report's
    "Thread ID" pill (_reporting.py already renders one when a row carries
    thread_id/_thread_id — the API-based OktaOneClient suites populate it
    automatically via result["_thread_id"]; these Playwright-UI-driven runner
    functions previously dropped thread_url before it ever reached report_ctx).

    Validates the URL actually has a /thread/ segment before splitting on it —
    a bare rsplit("/thread/", 1)[-1] on a URL that never matched would
    silently return the WHOLE url as the "id" instead of "". Also strips a
    trailing query string, fragment, and slash, so the same thread doesn't
    get recorded under several different-looking IDs (e.g. "<id>?tab=x" vs
    "<id>/" vs "<id>") depending on which page state happened to be captured —
    those would otherwise render as distinct "Thread ID" pills and break any
    report aggregation/lookup keyed on this value.
    """
    if not thread_url or "/thread/" not in thread_url:
        return ""
    tail = thread_url.rsplit("/thread/", 1)[-1]
    tail = tail.split("?", 1)[0].split("#", 1)[0].rstrip("/")
    return tail


def _update_test_data_status(data_file: Path, test_id: str, status: str, thread_url: str) -> None:
    """Write this run's pass/fail status and thread ID back into the case's
    own entry in test_data.json — always overwritten by the latest run, so
    opening the file shows the most recent outcome without digging through
    logs. Best-effort: swallows errors rather than letting a reporting
    side-effect fail the actual test.

    File-locked (cross-process) because pytest-xdist workers update this same
    file concurrently — without the lock, one worker's write can silently
    clobber another worker's just-written status for a different test case.

    Used by workday_tests/test_workday_probes.py, which is not on the shared
    catalog_page/report_ctx path and still tracks status via test_data.json.
    """
    try:
        with FileLock(str(data_file) + ".lock"):
            with open(data_file) as f:
                entries = json.load(f)
            thread_id = _thread_id_from_url(thread_url)
            for entry in entries:
                if entry.get("test_id") == test_id:
                    entry["last_run_status"] = status
                    entry["last_run_thread_id"] = thread_id
                    entry["last_run_at"] = datetime.now().isoformat(timespec="seconds")
                    break
            else:
                return
            with open(data_file, "w") as f:
                json.dump(entries, f, indent=2)
                f.write("\n")
    except Exception:
        pass


async def start_new_chat(page: Page) -> None:
    """Click the 'New Chat' button to start a fresh conversation.

    This avoids re-authenticating between tests. The chat input should be
    visible and empty after this completes.
    """
    new_chat_btn = page.locator(
        "button:has-text('New Chat'), "
        "[data-testid='new-chat'], "
        "a:has-text('New Chat'), "
        "div[role='button']:has-text('New Chat')"
    ).first

    try:
        await new_chat_btn.wait_for(state="visible", timeout=10_000)
        await new_chat_btn.click()
        await page.wait_for_timeout(2000)
    except Exception:
        base_url = os.getenv("BASE_URL", "https://one.dev.atko.ai/")
        await page.goto(base_url, wait_until="domcontentloaded", timeout=30_000)

    chat_input = page.locator("textarea[placeholder*='Ask']")
    await chat_input.wait_for(state="visible", timeout=15_000)


async def run_catalog_test(
    user_creds, case: Dict, screenshot_dir: Path, request=None, *, page: Page, data_file: Optional[Path] = None
):
    """Execute a single catalog test case using the smart AI helper.

    `page` is the shared, already-authenticated page from the `catalog_page`
    fixture (conftest.py) — one browser/login per domain module, reused across
    every case in that module's test_data.json via start_new_chat() below.

    Feeds the shared card report (bot_tests/okta_one/_reporting.py) via report_ctx
    — the single source of truth for this suite's results. conftest.py's
    pytest_sessionfinish derives detailed_test_results.json (consumed by
    generate_business_report_enhanced.py) from the same rows, instead of a
    second, independently-tracked copy.

    `data_file`, when given, ALSO writes last_run_status/last_run_thread_id back
    into that case's own entry in test_data.json (see _update_test_data_status)
    — used by escalation/hitl_new_prompts, which need to look up a specific
    run's thread ID directly from the data file (e.g. for manual follow-up on
    failures) independent of the report_ctx-based report.

    Reporting happens in a finally block so a navigation exception still
    produces a report row — previously, any exception raised before the smart-AI
    verification returned meant no result was ever attached, so that test just
    vanished from the report instead of showing up as a failure.
    """
    from bot_tests.okta_one.servicenow_tests.servicenow_smart_ai_helper import verify_ticket_smart_ai

    run_start = datetime.now()
    result: Dict = {}

    def _record_report() -> None:
        if data_file is not None:
            _update_test_data_status(
                data_file, case["test_id"],
                "PASSED" if result.get("ticket_created") else "FAILED",
                result.get("thread_url", ""),
            )

        if request is None:
            return
        screenshots = sorted(
            str(screenshot_dir / f) for f in os.listdir(screenshot_dir)
            if f.startswith(case["test_id"])
            and (screenshot_dir / f).stat().st_mtime >= run_start.timestamp()
        ) if screenshot_dir.exists() else []

        try:
            report_ctx = request.getfixturevalue("report_ctx")
            report_ctx(
                question=case["prompt"],
                answer=result.get("response", ""),
                reason=result.get("failure_reason", ""),
                ticket_number=result.get("ticket_indicators", {}).get("ticket_number", ""),
                ticket_indicators=result.get("ticket_indicators", {}),
                keywords_found=result.get("keywords_found", []),
                screenshots=screenshots,
                conversation_history=result.get("conversation_history", []),
                # _reporting.py's _render_card already renders a "Thread ID"
                # pill when present (the API-based OktaOneClient suites get
                # this for free via result["_thread_id"]) — thread_url was
                # already captured by verify_ticket_smart_ai but never made it
                # this far until now.
                thread_id=_thread_id_from_url(result.get("thread_url", "")),
                # Lets a merged, multi-category report (e.g. the catalog
                # rotation's combined report) show which category each row
                # belongs to via _reporting.py's existing "Category" pill —
                # that renderer already supports an arbitrary `category`
                # kwarg, so no reporting-layer change is needed.
                category=case.get("subcategory", ""),
            )
        except Exception:
            pass  # reporting is best-effort, never fails the test

    try:
        # Start a fresh chat for this test case on the shared, already-authenticated page
        await start_new_chat(page)

        result = await verify_ticket_smart_ai(
            page,
            prompt=case["prompt"],
            screenshot_dir=screenshot_dir,
            test_id=case["test_id"],
            expected_keywords=case.get("expected_keywords", [])
        )
    except Exception as exc:
        result = {"failure_reason": f"{type(exc).__name__}: {exc}"}
        raise
    finally:
        _record_report()

    if result.get("expected_access_restriction"):
        print(f"  {case['subcategory']} / {case['name']} — expected access restriction confirmed (no ticket needed)")
        return

    assert result["ticket_created"], (
        f"Ticket creation failed — {case['subcategory']}: {case['name']}\n"
        f"Prompt: {case['prompt'][:150]}\n"
        f"Failure reason: {result.get('failure_reason', 'No case number found')}\n"
        f"Indicators: {result.get('ticket_indicators', {})}\n"
        f"Keywords found: {result.get('keywords_found', [])}\n"
        f"Response: {result.get('response', 'N/A')[:300]}"
    )
    print(f"  {case['subcategory']} / {case['name']} — ticket created")


def _verdict(expected: str, detected: Optional[str]) -> str:
    """Compare an expected category/form value against what the bot's own
    confirmation card showed, informationally only (see run_form_category_test).
    """
    if not expected:
        return "N/A"
    if not detected:
        return "NOT_VISIBLE"
    expected_lower, detected_lower = expected.lower(), detected.lower()
    if expected_lower in detected_lower or detected_lower in expected_lower:
        return "MATCH"
    return "MISMATCH"


async def run_form_category_test(user_creds, case: Dict, screenshot_dir: Path, request=None, *, page: Page):
    """Execute a single form/category verification case on the shared, already-
    authenticated `page` (see run_catalog_test's docstring for the fixture).

    Three verification layers, only the LAST of which can fail the test:
      1. Expected Category  — informational only (never asserted)
      2. Expected Form name — informational only (never asserted)
      3. Ticket creation    — the hard pass/fail, same as run_catalog_test

    Category/Form are extracted from the bot's own confirmation-card
    ("Summary of form") text, which is usually an INTERMEDIATE turn, not the
    final ticket-created message — so extraction runs against the full
    per-case conversation history, not just the last response. Where the
    bot never showed these labels at all (e.g. it failed/declined before
    ever reaching a confirmation card), the check reports "not visible"
    rather than treating it as a mismatch or a failure.
    """
    from bot_tests.okta_one.servicenow_tests.servicenow_smart_ai_helper import (
        extract_form_category,
        verify_ticket_smart_ai,
    )

    run_start = datetime.now()
    result: Dict = {}
    detected = {"category": None, "form": None}

    def _record_report() -> None:
        if request is None:
            return
        screenshots = sorted(
            str(screenshot_dir / f) for f in os.listdir(screenshot_dir)
            if f.startswith(case["test_id"])
            and (screenshot_dir / f).stat().st_mtime >= run_start.timestamp()
        ) if screenshot_dir.exists() else []

        try:
            report_ctx = request.getfixturevalue("report_ctx")
            report_ctx(
                question=case["prompt"],
                answer=result.get("response", ""),
                reason=result.get("failure_reason", ""),
                ticket_number=result.get("ticket_indicators", {}).get("ticket_number", ""),
                ticket_indicators=result.get("ticket_indicators", {}),
                keywords_found=result.get("keywords_found", []),
                screenshots=screenshots,
                conversation_history=result.get("conversation_history", []),
                thread_id=_thread_id_from_url(result.get("thread_url", "")),
                expected_category=case.get("category", ""),
                expected_form_name=case.get("form_name", ""),
                detected_category=detected["category"],
                detected_form=detected["form"],
            )
        except Exception:
            pass  # reporting is best-effort, never fails the test

    try:
        await start_new_chat(page)

        result = await verify_ticket_smart_ai(
            page,
            prompt=case["prompt"],
            screenshot_dir=screenshot_dir,
            test_id=case["test_id"],
            expected_keywords=case.get("expected_keywords", []),
        )

        conversation_text = "\n".join(
            entry.get("content", "") for entry in result.get("conversation_history", [])
            if entry.get("role") == "bot"
        ) or result.get("response", "")
        detected = extract_form_category(conversation_text)
        # Smoke-test finding: the bot's own "Category:" confirmation-card
        # label consistently matches the dataset's SECOND column (the
        # specific form name, e.g. "Requesting accommodation"), not the
        # first (the broad category grouping, e.g. "Accommodation
        # Requests") — the bot doesn't appear to expose that broader
        # grouping via any label at all, so it's reported NOT_VISIBLE
        # unconditionally rather than compared against something the
        # bot was never going to state.
        category_verdict = _verdict(case.get("form_name", ""), detected["category"])
        form_verdict = _verdict(case.get("form_name", ""), detected["form"])
        broad_category_verdict = "NOT_VISIBLE" if case.get("category") else "N/A"

        print(
            f"[FORM CHECK] {case['test_id']} | "
            f"category(broad, col1): {broad_category_verdict} (expected {case.get('category') or 'N/A'!r}) | "
            f"category(bot label vs form name, col2): {category_verdict} "
            f"(expected {case.get('form_name') or 'N/A'!r}, detected {detected['category']!r}) | "
            f"form(bot label vs form name, col2): {form_verdict} "
            f"(expected {case.get('form_name') or 'N/A'!r}, detected {detected['form']!r})"
        )
    except Exception as exc:
        result = {"failure_reason": f"{type(exc).__name__}: {exc}"}
        raise
    finally:
        _record_report()

    if result.get("expected_access_restriction"):
        print(f"  {case['test_id']} — expected access restriction confirmed (no ticket needed)")
    else:
        # HARD pass/fail — the only assertion in this function.
        assert result["ticket_created"], (
            f"Ticket creation failed — {case['test_id']}\n"
            f"Prompt: {case['prompt'][:150]}\n"
            f"Failure reason: {result.get('failure_reason', 'No case number found')}\n"
            f"Indicators: {result.get('ticket_indicators', {})}\n"
            f"Keywords found: {result.get('keywords_found', [])}\n"
            f"Response: {result.get('response', 'N/A')[:300]}"
        )
        print(f"  {case['test_id']} — ticket created")


async def run_sequential_multi_category_test(user_creds, scenario: Dict, screenshot_dir: Path, request=None, *, page: Page):
    """Run an ordered list of different-category prompts in ONE chat session
    on the shared, already-authenticated `page`.

    Unlike run_catalog_test (fresh chat per single prompt), this calls
    verify_ticket_smart_ai() repeatedly on the SAME chat thread — started
    once via start_new_chat() — each call sends its own prompt as a new
    message and treats whatever's already on screen as its baseline, so the
    bot sees one continuous thread with several different-category requests
    in a row. Asserts every step gets its own ticket, and that all case
    numbers obtained across the whole scenario are distinct (catches the bot
    silently reusing/duplicating an earlier ticket instead of creating a
    genuinely new one for a new category).

    Each step may set its own "reject_confirmation": true/false to REJECT
    that step's final confirmation card instead of approving it (falls back
    to scenario["reject_confirmation"] as the default when a step doesn't
    specify its own — set that at the scenario level for a uniform
    all-approve or all-reject run, or per-step for an alternating
    approve/reject/approve/reject pattern). Rejecting tests whether the bot
    (a) genuinely doesn't create a ticket when declined, and (b) correctly
    starts fresh on the NEXT step's unrelated request rather than staying
    anchored to the just-rejected topic (the same context-handling concern
    the approve-path surfaces via duplicate case numbers, but on the decline
    path there's no case number to check — instead we assert each rejected
    step's response actually matches ITS OWN expected_keywords, not a
    leftover from the rejected previous topic).
    """
    from bot_tests.okta_one.servicenow_tests.servicenow_smart_ai_helper import verify_ticket_smart_ai

    run_start = datetime.now()
    step_results: List[Dict] = []
    case_numbers: List[str] = []
    scenario_reject_default = scenario.get("reject_confirmation", False)

    def _record_report() -> None:
        if request is None:
            return
        screenshots = sorted(
            str(screenshot_dir / f) for f in os.listdir(screenshot_dir)
            if f.startswith(scenario["test_id"])
            and (screenshot_dir / f).stat().st_mtime >= run_start.timestamp()
        ) if screenshot_dir.exists() else []

        try:
            report_ctx = request.getfixturevalue("report_ctx")
            # All steps run in one continuous chat (start_new_chat() is called
            # once, above, before the step loop) so every step shares the same
            # thread — take the last non-empty one captured across the steps.
            scenario_thread_url = next(
                (s["thread_url"] for s in reversed(step_results) if s.get("thread_url")), ""
            )
            report_ctx(
                question=scenario.get("test_id", ""),
                answer="\n".join(s.get("response", "") for s in step_results),
                steps=step_results,
                case_numbers=case_numbers,
                screenshots=screenshots,
                thread_id=_thread_id_from_url(scenario_thread_url),
            )
        except Exception:
            pass  # reporting is best-effort, never fails the test

    try:
        await start_new_chat(page)

        for step in scenario["steps"]:
            step_test_id = f'{scenario["test_id"]}_{step["step_id"]}'
            step_reject = step.get("reject_confirmation", scenario_reject_default)
            result = await verify_ticket_smart_ai(
                page,
                prompt=step["prompt"],
                screenshot_dir=screenshot_dir,
                test_id=step_test_id,
                expected_keywords=step.get("expected_keywords", []),
                reject_confirmation=step_reject,
            )
            step_results.append({
                "step_id": step["step_id"],
                "subcategory": step["subcategory"],
                "name": step["name"],
                "prompt": step["prompt"],
                "response": result.get("response", ""),
                "ticket_indicators": result.get("ticket_indicators", {}),
                "keywords_found": result.get("keywords_found", []),
                "failure_reason": result.get("failure_reason", ""),
                "conversation_history": result.get("conversation_history", []),
                "thread_url": result.get("thread_url", ""),
            })

            if step_reject:
                assert result.get("rejected"), (
                    f"Sequential reject-scenario never reached a confirmation card to reject at step "
                    f"'{step['step_id']}' ({step['subcategory']}: {step['name']})\n"
                    f"Prompt: {step['prompt'][:150]}\n"
                    f"Failure reason: {result.get('failure_reason', 'N/A')}\n"
                    f"Response: {result.get('response', 'N/A')[:300]}"
                )
                assert not result["ticket_created"], (
                    f"Bot created a ticket at step '{step['step_id']}' ({step['subcategory']}: {step['name']}) "
                    f"despite the Reject/Cancel button being clicked — "
                    f"ticket_indicators: {result.get('ticket_indicators', {})}"
                )
                assert result.get("keywords_found"), (
                    f"Bot's response after rejecting the PREVIOUS step didn't match step "
                    f"'{step['step_id']}''s own expected keywords ({step.get('expected_keywords', [])}) — "
                    f"it may still be anchored to the rejected topic instead of handling this new request.\n"
                    f"Response: {result.get('response', 'N/A')[:300]}"
                )
                print(f"  step '{step['step_id']}' ({step['subcategory']}) — rejected as expected, "
                      f"on-topic keywords matched: {result.get('keywords_found')}")
                continue

            assert result["ticket_created"], (
                f"Sequential scenario broke at step '{step['step_id']}' ({step['subcategory']}: {step['name']})\n"
                f"Prompt: {step['prompt'][:150]}\n"
                f"Failure reason: {result.get('failure_reason', 'No case number found')}\n"
                f"Response: {result.get('response', 'N/A')[:300]}"
            )

            case_number = result.get("ticket_indicators", {}).get("ticket_number")
            case_numbers.append(case_number)
            print(f"  step '{step['step_id']}' ({step['subcategory']}) — ticket created: {case_number}")

        # case_numbers only contains approved steps (rejected steps
        # `continue` above without appending) — always safe to check,
        # including when it's empty (an all-reject scenario).
        assert len(set(case_numbers)) == len(case_numbers), (
            f"Sequential scenario produced duplicate case numbers across approved steps — "
            f"expected {len(case_numbers)} distinct tickets, got: {case_numbers}"
        )
        if case_numbers:
            print(f"  all {len(case_numbers)} approved steps produced distinct case numbers: {case_numbers}")

        # Optional correction-handling check: did a later step's response
        # actually reflect a mid-conversation correction (e.g. "Actually,
        # I meant August 1, not July 25") rather than staying anchored to
        # the original, since-corrected value?
        correction_check = scenario.get("assert_correction")
        if correction_check:
            target = next(
                (s for s in step_results if s["step_id"] == correction_check["step_id"]), None
            )
            assert target is not None, (
                f"assert_correction references unknown step_id '{correction_check['step_id']}'"
            )
            # must_contain is checked across the WHOLE step's conversation
            # — the corrected value often shows up in an intermediate
            # confirmation-card message rather than the final (often
            # generic, case-number-only) success text.
            full_history_lower = "\n".join(
                entry.get("content", "") for entry in target.get("conversation_history", [])
                if entry.get("role") == "bot"
            ).lower() or (target.get("response") or "").lower()
            # must_not_contain is checked ONLY against the FINAL response
            # — an intermediate turn legitimately referencing the stale
            # value while confirming the change ("changing July 25 to
            # August 1") is normal, not a bug; only the final outcome
            # actually operating on the stale value would be.
            final_response_lower = (target.get("response") or "").lower()
            must_contain = [v.lower() for v in correction_check.get("must_contain", [])]
            must_not_contain = [v.lower() for v in correction_check.get("must_not_contain", [])]
            assert any(v in full_history_lower for v in must_contain), (
                f"Correction didn't take effect at step '{correction_check['step_id']}' — "
                f"expected one of {correction_check.get('must_contain', [])} somewhere in that step's "
                f"conversation, got: {target.get('response', 'N/A')[:300]}"
            )
            assert not any(v in final_response_lower for v in must_not_contain), (
                f"Bot's FINAL response at step '{correction_check['step_id']}' still contains the stale, "
                f"pre-correction value(s) {correction_check.get('must_not_contain', [])} — "
                f"correction didn't overwrite it: {target.get('response', 'N/A')[:300]}"
            )
            print(f"  correction check passed at step '{correction_check['step_id']}' — "
                  f"matched {[v for v in correction_check.get('must_contain', []) if v.lower() in full_history_lower]}")
    finally:
        _record_report()


async def run_context_retention_test(user_creds, scenario: Dict, screenshot_dir: Path, request=None, *, page: Page):
    """Create a ticket, optionally send unrelated filler messages, then ask
    a recall question in the SAME chat (on the shared, already-authenticated
    `page`) and verify the bot's answer actually references the real case
    number from the initial request.

    Distinct from run_sequential_multi_category_test's concern (does the bot
    correctly DROP an old topic for a new one) — this checks the opposite:
    does the bot correctly RETAIN a detail from earlier in an ongoing
    conversation when asked to recall it, optionally after being distracted
    by unrelated small talk in between (scenario["filler_messages"]).
    """
    from bot_tests.okta_one.servicenow_tests.servicenow_smart_ai_helper import verify_ticket_smart_ai
    from bot_tests.okta_one.utils.response_capture import send_chat_message, wait_for_bot_response

    run_start = datetime.now()
    state: Dict = {}

    def _record_report() -> None:
        if request is None:
            return
        screenshots = sorted(
            str(screenshot_dir / f) for f in os.listdir(screenshot_dir)
            if f.startswith(scenario["test_id"])
            and (screenshot_dir / f).stat().st_mtime >= run_start.timestamp()
        ) if screenshot_dir.exists() else []

        try:
            report_ctx = request.getfixturevalue("report_ctx")
            report_ctx(
                question=scenario.get("initial_prompt", ""),
                answer=state.get("recall_response", ""),
                initial_response=state.get("initial_response", ""),
                case_number=state.get("case_number", ""),
                filler_messages=scenario.get("filler_messages", []),
                recall_question=scenario.get("recall_question", ""),
                screenshots=screenshots,
                thread_id=_thread_id_from_url(state.get("thread_url", "")),
            )
        except Exception:
            pass  # reporting is best-effort, never fails the test

    try:
        await start_new_chat(page)

        initial_test_id = f'{scenario["test_id"]}_initial'
        result = await verify_ticket_smart_ai(
            page,
            prompt=scenario["initial_prompt"],
            screenshot_dir=screenshot_dir,
            test_id=initial_test_id,
            expected_keywords=scenario.get("expected_keywords", []),
        )
        state["initial_response"] = result.get("response", "")
        state["thread_url"] = result.get("thread_url", "")
        assert result["ticket_created"], (
            f"Context-retention scenario '{scenario['test_id']}' couldn't even create the initial ticket\n"
            f"Failure reason: {result.get('failure_reason', 'No case number found')}\n"
            f"Response: {result.get('response', 'N/A')[:300]}"
        )
        case_number = result.get("ticket_indicators", {}).get("ticket_number")
        assert case_number, "Ticket was reported created but no case number was captured to check recall against"
        state["case_number"] = case_number
        print(f"  initial ticket created: {case_number}")

        for i, filler in enumerate(scenario.get("filler_messages", [])):
            sent = await send_chat_message(page, filler, screenshot_dir=screenshot_dir)
            assert sent, f"Failed to send filler message #{i + 1}: {filler}"
            await wait_for_bot_response(page, screenshot_dir=screenshot_dir)
            print(f"  sent filler message #{i + 1}: {filler[:60]}")

        recall_question = scenario["recall_question"]
        sent = await send_chat_message(page, recall_question, screenshot_dir=screenshot_dir)
        assert sent, "Failed to send the recall question"
        recall_response = await wait_for_bot_response(page, screenshot_dir=screenshot_dir) or ""
        state["recall_response"] = recall_response

        assert case_number.lower() in recall_response.lower(), (
            f"Bot did not correctly recall the case number when asked again"
            f"{' after filler small talk' if scenario.get('filler_messages') else ''}.\n"
            f"Expected case number: {case_number}\n"
            f"Recall question: {recall_question}\n"
            f"Bot's response: {recall_response[:300]}"
        )
        print(f"  recall check passed — bot correctly referenced case number {case_number}")
    finally:
        _record_report()
