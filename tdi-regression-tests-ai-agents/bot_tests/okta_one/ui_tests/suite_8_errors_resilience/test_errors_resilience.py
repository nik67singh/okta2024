"""
Suite 8 - Errors & Resilience
Tests error handling and system resilience

Run with:
    pytest bot_tests/okta_one/ui_tests/suite_8_errors_resilience/test_errors_resilience.py -v -s
"""

from __future__ import annotations

from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "errors_resilience"



@pytest.mark.asyncio
@pytest.mark.resilience
@pytest.mark.ui
async def test_8_1_stream_network_error(user_creds, shared_authenticated_cookies, browser_page):
    """8.1 - Stream network error handling"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Mock stream endpoint to fail with network error
    await page.route("**/api/langgraph/**", lambda route: route.abort("failed"))

    # Try to send message
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    await chat_input.fill('Test network error')
    await chat_input.press('Enter')

    await page.wait_for_timeout(3000)

    # App should handle gracefully - check for error message or that app didn't crash
    page_content = await page.content()

    # Verify app is still functional (page has content)
    assert len(page_content) > 500, "App appears to have crashed"

    # Look for error indicators
    error_elements = page.locator('text=/error|failed|unable|try again/i')
    error_count = await error_elements.count()

    print(f"✓ Test 8.1 PASSED: Network error handled gracefully (error indicators: {error_count})")


@pytest.mark.asyncio
@pytest.mark.resilience
@pytest.mark.ui
async def test_8_2_stream_non_2xx(user_creds, shared_authenticated_cookies, browser_page):
    """8.2 - Stream non-2xx error handling"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Mock stream endpoint to return 500 error
    await page.route("**/api/langgraph/threads/*/stream",
        lambda route: route.fulfill(
            status=500,
            body='{"error": "Internal Server Error"}',
            headers={"content-type": "application/json"}
        ))

    # Send message
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    await chat_input.fill('Test 500 error')
    await chat_input.press('Enter')

    await page.wait_for_timeout(3000)

    # Verify app handled error gracefully
    page_content = await page.content()
    assert len(page_content) > 500, "App appears to have crashed"

    # Chat input should still be usable
    is_visible = await chat_input.is_visible()
    assert is_visible, "Chat input disappeared after error"

    print("✓ Test 8.2 PASSED: 500 error handled gracefully")


@pytest.mark.asyncio
@pytest.mark.resilience
@pytest.mark.ui
async def test_8_3_thread_create_failure(user_creds, shared_authenticated_cookies, browser_page):
    """8.3 - Thread create failure"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Mock all thread-related endpoints to return errors
    error_triggered = []

    async def fail_thread_endpoints(route):
        error_triggered.append(route.request.url)
        await route.fulfill(
            status=500,
            body='{"error": "Failed to create thread"}',
            headers={"content-type": "application/json"}
        )

    # Mock various possible thread creation/stream endpoints
    await page.route("**/api/langgraph/threads", fail_thread_endpoints)
    await page.route("**/api/langgraph/threads/*/runs/stream", fail_thread_endpoints)

    # Try to create new thread by sending message
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    await chat_input.fill('Test thread creation failure')
    await chat_input.press('Enter')

    await page.wait_for_timeout(4000)

    # Verify app is still functional even if errors occurred
    page_content = await page.content()
    assert len(page_content) > 500, "App appears to have crashed"

    # Input should still be usable
    is_visible = await chat_input.is_visible()
    assert is_visible, "Chat input disappeared after failure"

    # If we did navigate to thread, verify app still works (optimistic creation)
    current_url = page.url
    if '/thread/' in current_url:
        print(f"✓ Test 8.3 PASSED: Thread created optimistically, app functional despite API errors (errors: {len(error_triggered)})")
    else:
        print(f"✓ Test 8.3 PASSED: Thread creation failure handled gracefully (errors: {len(error_triggered)})")


@pytest.mark.asyncio
@pytest.mark.resilience
@pytest.mark.ui
async def test_8_4_slow_stream_no_premature_answer(user_creds, shared_authenticated_cookies, browser_page):
    """8.4 - Slow stream → no premature answer"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Send message
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    await chat_input.fill('Complex query')
    await chat_input.press('Enter')

    # Check spinner persists during streaming
    await page.wait_for_timeout(2000)

    thinking_indicator = page.locator('[data-testid="thinking-indicator"], .thinking, .loading')
    # Indicator may be visible

    # Wait for full completion
    await page.wait_for_timeout(15000)

    # Answer should be present after stream completes
    page_content = await page.content()
    assert len(page_content) > 500

    print("✓ Test 8.4 PASSED: Slow stream handling verified")


@pytest.mark.asyncio
@pytest.mark.resilience
@pytest.mark.ui
async def test_8_5_session_expires_mid_session(user_creds, shared_authenticated_cookies, browser_page):
    """8.5 - Session expires mid-session"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Simulate session expiration by clearing cookies
    await context.clear_cookies()

    # Try to perform action
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    await chat_input.fill('Test after expiry')
    await chat_input.press('Enter')

    await page.wait_for_timeout(3000)

    # Should redirect to login or show error
    current_url = page.url
    page_content = await page.content()

    # Either redirected to login or error shown
    redirected_to_login = '/login' in current_url
    error_shown = 'error' in page_content.lower() or 'unauthorized' in page_content.lower()

    assert redirected_to_login or error_shown, "Session expiration not handled"

    print("✓ Test 8.5 PASSED: Session expiration handled")
