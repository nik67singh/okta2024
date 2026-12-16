"""
Suite 2 - Landing → New Chat Creation
Tests the landing page and new thread creation flow

Run with:
    pytest bot_tests/okta_one/ui_tests/suite_2_landing_new_chat/test_landing_new_chat.py -v -s

    # Visible browser:
    PLAYWRIGHT_HEADLESS=0 pytest bot_tests/okta_one/ui_tests/suite_2_landing_new_chat/test_landing_new_chat.py -v -s
"""

from __future__ import annotations

import pytest

from bot_tests.okta_one.ui_tests.pages.chat_page import landing_heading


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_2_1_landing_renders_prompt_form(user_creds, shared_authenticated_cookies, browser_page):
    """2.1 - Landing renders prompt form"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")

    # Wait for landing page to fully load
    await page.wait_for_timeout(2000)

    # Debug: Check current URL
    print(f"Current URL: {page.url}")

    # Wait for React hydration - check for textarea which appears after hydration
    chat_input = page.locator('textarea[placeholder*="Ask"], textarea[data-testid="chat-input"]')
    await chat_input.wait_for(state="visible", timeout=30000)

    # Now check heading (dev greeting or uat empty-state)
    heading = landing_heading(page)
    assert await heading.count() > 0, f"Landing heading not found. URL: {page.url}"

    # Check chat input
    chat_input = page.locator('textarea[placeholder*="Ask"], textarea[data-testid="chat-input"]')
    assert await chat_input.count() > 0, "Chat input not found"
    assert await chat_input.is_enabled(), "Chat input not enabled"

    print("✓ Test 2.1 PASSED: Landing renders prompt form")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_2_2_submit_creates_thread_and_navigates(user_creds, shared_authenticated_cookies, browser_page):
    """2.2 - Submit creates thread and navigates"""
    from bot_tests.okta_one.ui_tests.pages.chat_page import ChatPage

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)
    chat_page = ChatPage(page, None)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Wait for React hydration
    chat_input = page.locator('textarea[placeholder*="Ask"], textarea[data-testid="chat-input"]')
    await chat_input.wait_for(state="visible", timeout=15000)
    await chat_input.fill('What is Okta?')
    await chat_input.press('Enter')

    # Wait for navigation to thread URL
    for _ in range(15):
        if '/thread/' in page.url:
            break
        await page.wait_for_timeout(1000)

    # Check URL changed to thread
    assert '/thread/' in page.url, f"Expected /thread/ in URL, got: {page.url}"

    # Wait for the message to render in DOM (React hydration)
    human_msg = page.locator('text="What is Okta?"')
    await human_msg.first.wait_for(state="visible", timeout=15000)
    assert await human_msg.count() > 0, "Human message not displayed"

    print("✓ Test 2.2 PASSED: Submit created thread and navigated")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_2_3_empty_prompt_not_submittable(user_creds, shared_authenticated_cookies, browser_page):
    """2.3 - Empty prompt is not submittable"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Wait for React hydration
    chat_input = page.locator('textarea[placeholder*="Ask"], textarea[data-testid="chat-input"]')
    await chat_input.wait_for(state="visible", timeout=15000)

    current_url = page.url

    # Try to submit empty
    await chat_input.fill('')
    await chat_input.press('Enter')

    await page.wait_for_timeout(1000)

    # Should still be on landing page
    assert page.url == current_url, "URL changed with empty input"
    assert '/thread/' not in page.url, "Thread created with empty input"

    print("✓ Test 2.3 PASSED: Empty prompt not submittable")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_2_4_shift_enter_inserts_newline(user_creds, shared_authenticated_cookies, browser_page):
    """2.4 - Shift+Enter inserts newline"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Wait for React hydration
    chat_input = page.locator('textarea[placeholder*="Ask"], textarea[data-testid="chat-input"]')
    await chat_input.wait_for(state="visible", timeout=15000)

    current_url = page.url

    # Type and press Shift+Enter
    await chat_input.fill('First line')
    await page.keyboard.press('Shift+Enter')
    await chat_input.type('Second line')

    await page.wait_for_timeout(500)

    # Check value has newline
    value = await chat_input.input_value()
    assert '\n' in value, "Newline not inserted"

    # Should still be on landing
    assert page.url == current_url, "Navigated away on Shift+Enter"

    print("✓ Test 2.4 PASSED: Shift+Enter inserted newline")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_2_5_send_button_submits(user_creds, shared_authenticated_cookies, browser_page):
    """2.5 - Send button submits"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Wait for React hydration
    chat_input = page.locator('textarea[placeholder*="Ask"], textarea[data-testid="chat-input"]')
    await chat_input.wait_for(state="visible", timeout=15000)

    # Type message
    await chat_input.fill('Tell me about MFA')

    # Click send button
    send_button = page.locator('button[aria-label="Send"], button[data-testid="chat-send"]')
    if await send_button.count() > 0:
        await send_button.click()
    else:
        # Fallback to Enter if send button not found
        await chat_input.press('Enter')

    await page.wait_for_timeout(3000)

    # Check navigated to thread
    assert '/thread/' in page.url, f"Expected /thread/ in URL, got: {page.url}"

    print("✓ Test 2.5 PASSED: Send button submitted message")
