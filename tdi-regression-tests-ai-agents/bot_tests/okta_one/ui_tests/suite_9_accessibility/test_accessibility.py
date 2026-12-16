"""
Suite 9 - Accessibility (P2)
Real axe-core scans of the login, landing, and chat-with-messages pages.

Report-only: violations are written to reports/accessibility/ and rendered
into one consolidated HTML report (generate_accessibility_report.py) for the
business to review. Tests only fail on real infra errors (e.g. navigation
failing) — never because axe-core found a violation.

Run with:
    pytest bot_tests/okta_one/ui_tests/suite_9_accessibility/test_accessibility.py -v -s
"""

from __future__ import annotations

from pathlib import Path

import pytest
from bot_tests.okta_one.ui_tests.pages import axe_helper
from bot_tests.okta_one.ui_tests.pages.chat_page import ChatPage, landing_heading
from bot_tests.okta_one.ui_tests.suite_9_accessibility.generate_accessibility_report import generate_report

_REPO_ROOT = Path(__file__).resolve().parents[4]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "accessibility"
_AXE_RESULTS_DIR = _REPO_ROOT / "reports" / "accessibility"

def _first_paragraph(response: str) -> str:
    """Return the first substantial line of a captured response.

    capture_response() joins the answer's paragraphs with "\\n"; the reopened thread
    renders each paragraph as a separate element, so we match on a single paragraph
    (which lives in one element) rather than the full joined string.
    """
    for line in response.split("\n"):
        line = line.strip()
        if len(line) > 15:
            return line
    return response.strip()


@pytest.fixture(scope="module", autouse=True)
def _build_accessibility_report(request):
    """Render the consolidated HTML report once, after all scans in this module finish."""
    yield
    # --report-name is registered by ui_tests/conftest.py; absent when this module runs alone elsewhere.
    generate_report(report_name=request.config.getoption("--report-name", default=None))


@pytest.mark.asyncio
@pytest.mark.accessibility
@pytest.mark.ui
async def test_9_1_login_page_axe_scan(base_url: str, browser_page):
    """9.1 - Login page axe scan"""
    _, page = browser_page

    login_url = f"{base_url.rstrip('/')}/login"
    await page.goto(login_url)
    await page.wait_for_timeout(2000)

    await axe_helper.scan_page(page, "login_page", _AXE_RESULTS_DIR)

    print("✓ Test 9.1 PASSED: Login page axe scan complete (see accessibility report for findings)")


@pytest.mark.asyncio
@pytest.mark.accessibility
@pytest.mark.ui
async def test_9_2_landing_page_axe_scan(user_creds, shared_authenticated_cookies, browser_page):
    """9.2 - Landing page axe scan"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Basic check: landing rendered (dev greeting or uat empty-state heading)
    heading = landing_heading(page)
    assert await heading.count() > 0, f"Landing heading not found. URL: {page.url}"

    await axe_helper.scan_page(page, "landing_page", _AXE_RESULTS_DIR)

    print("✓ Test 9.2 PASSED: Landing page axe scan complete (see accessibility report for findings)")


@pytest.mark.asyncio
@pytest.mark.accessibility
@pytest.mark.ui
async def test_9_3_chat_with_messages_axe_scan(user_creds, shared_authenticated_cookies, browser_page):
    """9.3 - Chat with messages axe scan"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Create a chat with messages
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    await chat_input.fill('What is Okta?')
    await chat_input.press('Enter')
    await page.wait_for_timeout(12000)

    await axe_helper.scan_page(page, "chat_with_messages", _AXE_RESULTS_DIR)

    print("✓ Test 9.3 PASSED: Chat page axe scan complete (see accessibility report for findings)")


@pytest.mark.asyncio
@pytest.mark.accessibility
@pytest.mark.ui
async def test_9_4_keyboard_only_navigation(user_creds, shared_authenticated_cookies, browser_page):
    """9.4 - Keyboard-only: enter prompt, get response, create new chat, get response,
    open old chat.
    """
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Use only keyboard to interact
    chat_input = page.locator('textarea[placeholder*="Ask"]')

    # Check if input is focusable
    await chat_input.focus()
    is_focused = await chat_input.evaluate('el => el === document.activeElement')

    assert is_focused, "Could not focus on input"

    # Type using keyboard
    await page.keyboard.type('Keyboard test')
    await page.keyboard.press('Enter')

    chat_page = ChatPage(page, _SCREENSHOT_DIR)
    first_response = await chat_page.capture_response('Keyboard test')
    assert first_response, "Response not received"

    # Create a new chat
    new_chat = page.get_by_role("button", name="New Chat")
    for _ in range(20):
        await page.keyboard.press('Tab')
        is_focused = await new_chat.evaluate('el => el === document.activeElement')
        if is_focused:
            break
    await page.wait_for_timeout(2000)
    assert is_focused, "Could not focus on new chat button"

    await page.keyboard.press('Enter')
    await page.wait_for_timeout(2000)

    heading = landing_heading(page)
    assert await heading.count() > 0, f"Landing heading not found after new thread creation. URL: {page.url}"

    # Send another message
    await page.wait_for_timeout(2000)
    await page.keyboard.type('Chat create test')
    await page.keyboard.press('Enter')

    second_response = await chat_page.capture_response('Chat create test')
    assert second_response, "Response not received"

    # Navigate to old chat. The sidebar row itself (div[role="button"]
    # tabindex="0") is a real, natively keyboard-focusable control that
    # navigates to the thread on Enter — confirmed live: focusing it and
    # pressing Enter changes the URL to that thread. The row's separate
    # "More options" (rename/delete) button is NOT a viable keyboard route
    # to open a thread: live DOM inspection showed it's portal-rendered as
    # a direct child of <body>, absolutely positioned over whichever row
    # the mouse is currently hovering, and never attaches to the DOM on
    # keyboard focus alone — only on real mouse hover. A locator combining
    # the thread title with "More options" as one accessible name never
    # matched anything (the button's actual aria-label is just "More
    # options", with no thread-specific text), which is what timed out
    # here before; routing through the row itself instead of that button
    # is also the only way an actual keyboard-only user could do this.
    old_thread = page.get_by_role("button", name="Keyboard test").first
    for _ in range(20):
        await page.keyboard.press('Tab')
        is_focused = await old_thread.evaluate('el => el === document.activeElement')
        if is_focused:
            break
    await page.wait_for_timeout(2000)
    assert is_focused, "Could not focus on old thread row"

    # Open old chat
    await page.keyboard.press('Enter')
    await page.wait_for_timeout(2000)
    old_response = page.get_by_text(_first_paragraph(first_response))
    await old_response.first.wait_for(state="visible", timeout=10000)
    assert await old_response.count() > 0, "Could not find response sent on old thread"
    new_response = page.get_by_text(_first_paragraph(second_response))
    assert await new_response.count() == 0, "Found new response on old thread"

    print("✓ Test 9.4 PASSED: Keyboard-only navigation works")
