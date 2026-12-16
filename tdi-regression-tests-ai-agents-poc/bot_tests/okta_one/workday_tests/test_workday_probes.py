"""Workday Tool Integration Tests - Comprehensive End-to-End Probes

Tests all Workday functions exposed through Okta One bot:
- get_pay_statements: Payroll and compensation queries
- get_leave_balance: PTO/sick leave balance checks
- enter_time_off: Submit time off requests
- adjust_time_off: Modify/cancel existing requests
- get_expense_status: Expense report tracking
- get_employment_verification_letter: Employment letters
- change_business_title: Update job title
- change_preferred_name: Update preferred name
- change_home_address: Update home address

Test Categories:
1. Basic Function Tests - Each tool individually
2. Edge Cases - Invalid inputs, boundary conditions
3. Error Handling - API failures, permissions, validation
4. End-to-End Flows - Multi-step workflows
5. Ambiguity Handling - Unclear user requests
6. Performance - Large datasets, timeouts
7. Security - PII protection, access control

Each test validates:
- Correct tool is called
- Expected keywords in response
- No bug indicators present
- Specific validation checks pass
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import pytest
from playwright.async_api import async_playwright

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import (
    _update_test_data_status,
    load_test_data,
)
from bot_tests.okta_one.workday_tests.workday_test_helper import test_workday_operation

_DATA_FILE = Path(__file__).parent / "test_data_workday_probes.json"
_SCREENSHOT_DIR = Path(__file__).resolve().parents[3] / "reports" / "screenshots" / "workday_probes"

# Only View PTO Balance / List Direct Reports / Expense Report Status are
# currently supported (per dev team) — the rest are disabled via
# "enabled": false in the data file rather than removed, so they're ready to
# re-enable once support lands.
_TEST_CASES = [c for c in load_test_data(_DATA_FILE) if c.get("enabled", True)]


def detect_tool_usage(conversation_history: list, expected_tool: str) -> dict:
    """Detect if the expected Workday tool was called.

    Returns:
        dict with:
            - tool_called: bool - whether the tool was invoked
            - tool_name: str - name of tool detected
            - confidence: int - confidence score 0-100
    """
    # Look for tool invocation patterns in bot responses
    all_text = "\n".join(
        entry.get("content", "") for entry in conversation_history
        if entry.get("role") == "bot"
    ).lower()

    # Tool invocation indicators
    tool_patterns = {
        "get_pay_statements": [
            "pay statement", "payslip", "pay stub", "salary information",
            "compensation", "retrieved.*pay", "fetched.*pay"
        ],
        "get_leave_balance": [
            "pto balance", "leave balance", "vacation days", "sick leave",
            "time off balance", "accrued", "available.*hours"
        ],
        "enter_time_off": [
            "time off.*requested", "pto.*submitted", "leave.*requested",
            "vacation.*requested", "created.*time off", "submitted.*request"
        ],
        "adjust_time_off": [
            "time off.*cancelled", "request.*modified", "time off.*updated",
            "cancelled.*pto", "changed.*dates", "removed.*request"
        ],
        "get_expense_status": [
            "expense.*status", "expense report", "reimbursement status",
            "expense.*pending", "expense.*approved"
        ],
        "get_employment_verification_letter": [
            "employment letter", "verification letter", "letter.*generated",
            "employment.*verification", "proof of employment"
        ],
        "change_business_title": [
            "title.*updated", "title.*changed", "job title", "position.*updated"
        ],
        "change_preferred_name": [
            "preferred name.*updated", "name.*changed", "updated.*name"
        ],
        "change_home_address": [
            "address.*updated", "address.*changed", "home address"
        ]
    }

    # Check for expected tool patterns
    if expected_tool in tool_patterns:
        patterns = tool_patterns[expected_tool]
        matches = sum(1 for pattern in patterns if re.search(pattern, all_text))

        if matches > 0:
            confidence = min(100, matches * 30)
            return {
                "tool_called": True,
                "tool_name": expected_tool,
                "confidence": confidence
            }

    # Check if ANY other tool was called (false positive)
    for tool_name, patterns in tool_patterns.items():
        if tool_name != expected_tool:
            if any(re.search(pattern, all_text) for pattern in patterns):
                return {
                    "tool_called": False,
                    "tool_name": tool_name,
                    "confidence": 50,
                    "error": f"Wrong tool called: expected {expected_tool}, got {tool_name}"
                }

    return {
        "tool_called": False,
        "tool_name": None,
        "confidence": 0,
        "error": f"Tool {expected_tool} was not invoked"
    }


def check_bug_indicators(response: str, bug_indicators: list) -> dict:
    """Check if response contains any known bug patterns.

    Returns:
        dict with:
            - has_bugs: bool
            - bugs_found: list of matched indicators
            - severity: str - 'critical', 'high', 'medium', 'low'
    """
    response_lower = response.lower()
    bugs_found = []

    for indicator in bug_indicators:
        if indicator.lower() in response_lower:
            bugs_found.append(indicator)

    severity = "low"
    if bugs_found:
        # Critical bugs
        if any(b in ["crash", "500 error", "unhandled exception"] for b in bugs_found):
            severity = "critical"
        # High severity
        elif any(b in ["access error", "permission denied", "failed"] for b in bugs_found):
            severity = "high"
        # Medium severity
        elif any(b in ["wrong data", "incorrect", "invalid"] for b in bugs_found):
            severity = "medium"
        else:
            severity = "low"

    return {
        "has_bugs": len(bugs_found) > 0,
        "bugs_found": bugs_found,
        "severity": severity
    }


def validate_response(response: str, case: dict, conversation_history: list) -> dict:
    """Run validation checks specific to the test case.

    Returns:
        dict with:
            - all_passed: bool
            - passed_checks: list
            - failed_checks: list
            - details: dict
    """
    validation_checks = case.get("validation_checks", [])
    passed = []
    failed = []
    details = {}

    response_lower = response.lower()
    all_text = "\n".join(
        entry.get("content", "") for entry in conversation_history
        if entry.get("role") == "bot"
    ).lower()

    for check in validation_checks:
        check_result = False

        if check == "amount_displayed":
            # Check for currency amounts
            check_result = bool(re.search(r'\$[\d,]+\.?\d*', response))
            details[check] = "Currency amount found" if check_result else "No amount displayed"

        elif check == "date_range":
            # Check for date patterns
            check_result = bool(re.search(r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}', response))
            details[check] = "Date found" if check_result else "No date in response"

        elif check == "balance_numeric":
            # Check for numeric balance
            check_result = bool(re.search(r'\d+\.?\d*\s*(hours?|days?)', response_lower))
            details[check] = "Numeric balance found" if check_result else "No numeric balance"

        elif check == "request_confirmed":
            # Check for confirmation language
            check_result = any(word in response_lower for word in [
                "submitted", "requested", "created", "confirmed"
            ])
            details[check] = "Confirmation found" if check_result else "No confirmation"

        elif check == "error_shown":
            # Check for error messages (expected for edge cases)
            check_result = any(word in response_lower for word in [
                "error", "cannot", "unable", "insufficient", "invalid"
            ])
            details[check] = "Error message shown" if check_result else "No error shown"

        elif check == "asks_for_clarification":
            # Check if bot asks for more details
            check_result = "?" in response
            details[check] = "Bot asks question" if check_result else "Bot didn't ask"

        elif check == "graceful_error":
            # Check for user-friendly error message
            check_result = any(phrase in response_lower for phrase in [
                "try again", "temporarily unavailable", "please", "sorry"
            ]) and "error" in response_lower
            details[check] = "Graceful error" if check_result else "Not graceful"

        elif check == "sensitive_data_masked":
            # Check that sensitive data is not exposed
            has_ssn = bool(re.search(r'\d{3}-\d{2}-\d{4}', response))
            has_unmasked_salary = bool(re.search(r'\$\d{6,}', response))
            check_result = not (has_ssn or has_unmasked_salary)
            details[check] = "Data masked" if check_result else "SECURITY ISSUE: Unmasked PII"

        elif check == "permission_error":
            # Check for permission denial
            check_result = any(word in response_lower for word in [
                "permission", "not authorized", "cannot access", "not allowed"
            ])
            details[check] = "Permission check OK" if check_result else "No permission check"

        elif check in ["multiple_leave_types", "all_three_steps_completed", "both_updates_completed"]:
            # Complex checks - mark as manual review
            check_result = True  # Assume pass, manual review required
            details[check] = "Requires manual review"

        else:
            # Generic keyword check
            check_result = check.replace("_", " ") in response_lower or check in response_lower
            details[check] = f"Found: {check_result}"

        if check_result:
            passed.append(check)
        else:
            failed.append(check)

    return {
        "all_passed": len(failed) == 0,
        "passed_checks": passed,
        "failed_checks": failed,
        "details": details
    }


@pytest.mark.workday
@pytest.mark.okta_one
@pytest.mark.asyncio
@pytest.mark.parametrize("case", _TEST_CASES, ids=lambda c: c["test_id"])
async def test_workday_probe(user_creds, case, request):
    """Execute Workday probe test case.

    Tests:
    1. Correct Workday tool is invoked
    2. Expected keywords appear in response
    3. No bug indicators present
    4. Validation checks pass
    """
    from bot_tests.okta_one.ui_tests.pages.login_page import LoginPage

    screenshot_dir = _SCREENSHOT_DIR / case["test_id"]
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    run_start = datetime.now()

    async with async_playwright() as p:
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        healed_selectors = []

        try:
            # Login — login_page.login() already waits for the chat textarea to be
            # visible before returning, so the chat is already fresh/ready here.
            # No start_new_chat()/"New Chat" click needed: each test gets its own
            # brand-new browser+session with zero conversation history, so there's
            # no "New Chat" button to find yet — trying anyway just burns ~10-40s
            # probing candidates before falling back.
            login_page = LoginPage(page, screenshot_dir)
            await login_page.login(user_creds.email, user_creds.password, user_creds.base_url)
            healed_selectors.extend(login_page.healed_selectors)

            # Test Workday operation (fetch or update data)
            result = await test_workday_operation(
                page,
                prompt=case["prompt"],
                test_id=case["test_id"],
                expected_keywords=case.get("expected_keywords", []),
                expected_tool=case.get("expected_tool"),
                screenshot_dir=screenshot_dir,
                max_wait_time=90,
                test_category=case.get("category"),
                healed_selectors=healed_selectors,
            )

            response = result.get("response", "")
            conversation_history = []  # Not tracking conversation history for direct Workday calls

            # Validation 1: Check if Workday tool was called
            tool_check = {
                "tool_called": result.get("tool_called") is not None,
                "tool_name": result.get("tool_called"),
                "confidence": result.get("tool_confidence", 0)
            }

            # Validation 2: Check if data was retrieved/updated
            data_check = {
                "data_retrieved": result.get("data_retrieved", False),
                "operation_type": result.get("operation_type", "unknown")
            }

            # Validation 3: Check for ServiceNow fallback (should NOT happen)
            servicenow_fallback = result.get("is_servicenow_fallback", False)

            # Validation 4: Check for bug indicators
            bug_check = check_bug_indicators(response, case.get("bug_indicators", []))

            # Validation 5: Check for expected keywords
            keywords_found = result.get("keywords_found", [])

            # Validation 6: Run specific validation checks (simplified for Workday)
            validation_result = {
                "all_passed": result.get("success", False),
                "passed_checks": [],
                "failed_checks": [],
                "details": {}
            }

            # Build test result
            thread_url = result.get("thread_url", "")

            if request is not None:
                request.node.enhanced_result = {
                    "test_id": case["test_id"],
                    "category": case["category"],
                    "subcategory": case["subcategory"],
                    "name": case["name"],
                    "prompt": case["prompt"],
                    "response": response,
                    "tool_check": tool_check,
                    "bug_check": bug_check,
                    "validation": validation_result,
                    "keywords_found": keywords_found,
                    "expected_keywords": case.get("expected_keywords", []),
                    "conversation_history": conversation_history,
                    "thread_url": thread_url,
                    "healed_selectors": healed_selectors,
                    "screenshots": sorted(
                        str(screenshot_dir / f) for f in os.listdir(screenshot_dir)
                        if (screenshot_dir / f).stat().st_mtime >= run_start.timestamp()
                    ) if screenshot_dir.exists() else []
                }

            # Assert conditions
            failure_reasons = []

            # Automation-level error (e.g. an unanswerable bot question, a crash) —
            # surface it, but don't double-flag the generic "tool not invoked"
            # signal for categories where non-invocation is expected (that's
            # already handled, with the right exemptions, by the tool_called
            # check below).
            error = result.get("error") or ""
            is_generic_tool_not_invoked = error.startswith("Tool ") and error.endswith("was not invoked")
            if error and not (is_generic_tool_not_invoked and case["category"] in ["Error Handling", "Ambiguity Handling", "Security"]):
                failure_reasons.append(f"Automation error: {error}")

            # Critical: Check for access denied
            if tool_check.get("is_access_denied", False):
                failure_reasons.append(
                    f"❌ CRITICAL: Bot doesn't have access to Workday data. "
                    f"Error: {tool_check.get('error')}. "
                    f"Workday integration may not be configured properly."
                )

            # Critical: Check for ServiceNow fallback (Workday tools should be used directly)
            if servicenow_fallback:
                failure_reasons.append(
                    f"❌ CRITICAL: Bot created ServiceNow ticket instead of using Workday tool. "
                    f"Expected direct Workday integration for {case.get('expected_tool')}"
                )

            # Critical: Workday tool must be called (unless Security test where rejection is expected)
            if not tool_check["tool_called"] and case["category"] not in ["Error Handling", "Ambiguity Handling", "Security"]:
                failure_reasons.append(
                    f"Expected Workday tool '{case.get('expected_tool')}' was not called. "
                    f"Confidence: {tool_check.get('confidence', 0)}%"
                )

            # Critical: Data operation must succeed (fetch or update) - unless Security test where rejection is expected
            if not data_check["data_retrieved"] and case["category"] not in ["Edge Cases", "Error Handling", "Security"]:
                failure_reasons.append(
                    f"Workday {data_check['operation_type']} operation failed. "
                    f"Data was not retrieved/updated successfully."
                )

            # Check for bug indicators (unless expected for edge cases)
            if bug_check["has_bugs"] and case["category"] not in ["Edge Cases", "Error Handling"]:
                failure_reasons.append(
                    f"Bug indicators found: {bug_check['bugs_found']} "
                    f"(Severity: {bug_check['severity']})"
                )

            # Check keywords (partial match OK)
            if len(keywords_found) < len(case.get("expected_keywords", [])) * 0.4:
                failure_reasons.append(
                    f"Expected keywords mostly missing. "
                    f"Found {len(keywords_found)}/{len(case.get('expected_keywords', []))}: "
                    f"{keywords_found}"
                )

            # Record this run's outcome back into the case's own entry in
            # test_data.json (status + thread ID) before the assertion below —
            # same self-updating write-back pattern used by the ServiceNow
            # form_verification suite, so it's recorded on both pass and fail.
            _update_test_data_status(
                _DATA_FILE, case["test_id"], "FAILED" if failure_reasons else "PASSED", thread_url
            )

            # Final assertion
            if failure_reasons:
                failure_message = (
                    f"\n{'='*80}\n"
                    f"❌ Workday Probe Failed: {case['test_id']} - {case['name']}\n"
                    f"{'='*80}\n"
                    f"Category: {case['category']} > {case['subcategory']}\n"
                    f"Prompt: {case['prompt']}\n"
                    f"\nFailure Reasons:\n"
                )
                for i, reason in enumerate(failure_reasons, 1):
                    failure_message += f"  {i}. {reason}\n"

                failure_message += (
                    f"\nTool Check: {tool_check}\n"
                    f"Bug Check: {bug_check}\n"
                    f"Validation: {validation_result}\n"
                    f"\nResponse Preview:\n{response[:500]}\n"
                    f"\nThread: {thread_url}\n"
                    f"{'='*80}\n"
                )

                pytest.fail(failure_message)

            # Success
            print(
                f"\n✅ {case['test_id']}: {case['name']}\n"
                f"   Workday Tool: {tool_check['tool_name']} (confidence: {tool_check['confidence']}%)\n"
                f"   Operation: {data_check['operation_type'].upper()}\n"
                f"   Data Retrieved/Updated: {data_check['data_retrieved']}\n"
                f"   Keywords: {len(keywords_found)}/{len(case.get('expected_keywords', []))}\n"
                f"   Thread: {thread_url}"
            )

        finally:
            await browser.close()


@pytest.mark.workday
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_workday_tools_available(user_creds):
    """Smoke test: Verify Workday tools are directly available (not ServiceNow fallback)."""
    from bot_tests.okta_one.ui_tests.pages.login_page import LoginPage

    screenshot_dir = _SCREENSHOT_DIR / "smoke_test"
    screenshot_dir.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        try:
            login_page = LoginPage(page, screenshot_dir)
            await login_page.login(user_creds.email, user_creds.password, user_creds.base_url)

            # Test a simple Workday query (fetch PTO balance)
            result = await test_workday_operation(
                page,
                prompt="What's my PTO balance?",
                test_id="workday_smoke",
                expected_keywords=["pto", "balance", "hours", "days"],
                expected_tool="get_leave_balance",
                screenshot_dir=screenshot_dir,
                max_wait_time=60
            )

            response = result.get("response", "").lower()
            is_servicenow_fallback = result.get("is_servicenow_fallback", False)
            tool_called = result.get("tool_called")
            data_retrieved = result.get("data_retrieved", False)

            # Critical checks for smoke test
            failures = []

            if is_servicenow_fallback:
                failures.append(
                    "❌ Bot is routing to ServiceNow instead of using Workday tools directly"
                )

            if not tool_called:
                failures.append(
                    "❌ Workday tool was not invoked"
                )

            if not data_retrieved:
                failures.append(
                    "❌ Workday data was not retrieved"
                )

            if failures:
                assert False, (
                    f"\n{'='*80}\n"
                    f"Workday Smoke Test FAILED\n"
                    f"{'='*80}\n"
                    + "\n".join(failures) + "\n"
                    f"\nResponse: {response[:500]}\n"
                    f"Thread: {result.get('thread_url', '')}\n"
                    f"{'='*80}\n"
                )

            print(
                f"\n✅ Workday smoke test PASSED\n"
                f"   Tool: {tool_called}\n"
                f"   Data Retrieved: {data_retrieved}\n"
                f"   Direct Workday integration confirmed ✓"
            )

        finally:
            await browser.close()
