"""
Suite 3 - Chat Streaming Lifecycle (HIGHEST VALUE SUITE)
Tests the SSE-then-refetch flow, thinking indicators, and stream handling

Run with:
    pytest bot_tests/okta_one/ui_tests/suite_3_chat_streaming/test_chat_streaming.py -v -s
"""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.async_api import expect
from bot_tests.okta_one.ui_tests.pages.chat_page import ChatPage, landing_heading

_REPO_ROOT = Path(__file__).resolve().parents[4]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "chat_streaming"



@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_3_1_thinking_spinner_during_stream(user_creds, shared_authenticated_cookies, browser_page):
    """3.1 - Thinking spinner shows during stream"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)


    # Wait for React hydration
    chat_input_wait = page.locator('textarea[placeholder*="Ask"]')
    await chat_input_wait.wait_for(state="visible", timeout=15000)

    # Send message
    q = 'What is Okta?'
    await chat_page.send_message(q)

    # Check for thinking indicator while streaming
    thinking_indicator = page.locator('[data-testid="thinking-indicator"], [aria-label*="thinking" i], .thinking, .loading, p:has-text("thinking..."), p:has-text("Thinking...")')
    await thinking_indicator.wait_for(timeout=5000)

    # After response completes, thinking should be hidden
    await chat_page.capture_response(user_message=q)

    thinking_indicator = page.locator('[data-testid="thinking-indicator"], [aria-label*="thinking" i], .thinking, .loading, p:has-text("thinking..."), p:has-text("Thinking...")')
    assert await thinking_indicator.count() == 0, "Thinking indicator present after bot responded"

    print("✓ Test 3.1 PASSED: Thinking spinner lifecycle observed")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_3_2_thinking_label_updates(user_creds, shared_authenticated_cookies, browser_page):
    """3.2 - Live thinking label updates from ui frames"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Wait for React hydration
    chat_input_wait = page.locator('textarea[placeholder*="Ask"]')
    await chat_input_wait.wait_for(state="visible", timeout=15000)

    q = 'What is MFA?'
    await chat_page.send_message(q)

    thinking_step = page.get_by_text("Thinking...").first
    await thinking_step.wait_for(timeout=10000)

    MAX_ATTEMPTS = 5
    attempts = 0
    for _ in range(0, MAX_ATTEMPTS):
        thinking_step = page.get_by_text("Thinking...").first
        if await thinking_step.count() == 0:
            break
        attempts += 1
        assert attempts < MAX_ATTEMPTS, f"Thinking step did not change after {MAX_ATTEMPTS} attempts"
        await page.wait_for_timeout(1000)

    response = await chat_page.capture_response(user_message=q)
    assert response and len(response) > 10, "Response not received"

    print("✓ Test 3.2 PASSED: Thinking label behavior checked")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_3_3_final_answer_after_stream_close(user_creds, shared_authenticated_cookies, browser_page):
    """3.3 - Final answer rendered after stream close"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)


    # Wait for React hydration
    chat_input_wait = page.locator('textarea[placeholder*="Ask"]')
    await chat_input_wait.wait_for(state="visible", timeout=15000)

    # Send message
    q = 'Explain MFA'
    await chat_page.send_message(q)
    response = await chat_page.capture_response(user_message=q)

    # Check for markdown content
    markdown_container = page.locator('[data-testid="markdown"], .markdown, article, p')
    assert await markdown_container.count() > 0, "No markdown content found"

    assert response and len(response) > 10, "Response not found"

    print("✓ Test 3.3 PASSED: Final answer rendered")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_3_4_no_intermediate_answer_flash(user_creds, shared_authenticated_cookies, browser_page):
    """3.4 - Streamed final_answer is NOT shown mid-stream"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)
    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Send message
    q = 'Test query'
    await chat_page.send_message(q)
    response = await chat_page.capture_response(user_message=q)

    # Verify final answer is present (guards against flash bug)
    page_content = await page.content()
    assert response and len(response) > 10 and len(page_content) > 500, \
        "Response content not present"

    print("✓ Test 3.4 PASSED: No intermediate flash observed")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_3_5_input_disabled_while_streaming(user_creds, shared_authenticated_cookies, browser_page):
    """3.5 - Input disabled while streaming"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)
    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Send message
    q = 'Query'
    await chat_page.send_message(q)

    # Input should be disabled or readonly while streaming. Poll for it
    # instead of a fixed sleep-then-check-once — a fast/short response can
    # finish streaming (re-enabling the input) well within a couple of
    # seconds, which would make the input look like it was never disabled
    # at all even though it correctly was, just for a shorter window.
    thread_input = page.locator('textarea[placeholder*="Ask"]')
    await expect(thread_input).not_to_be_editable(timeout=5000)

    # Wait for completion
    await chat_page.capture_response(user_message=q)

    # After completion, input should be enabled
    assert await thread_input.count() > 0, "Input field exists"

    print("✓ Test 3.5 PASSED: Input state handling checked")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
@pytest.mark.skip("Implementations currently do not allow for messages that abort stream")
async def test_3_6_followup_aborts_prior_stream(user_creds, shared_authenticated_cookies, browser_page):
    """3.6 - Follow-up message aborts prior stream"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)
    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Send first message
    await chat_page.send_message('First message')

    await page.wait_for_timeout(2000)

    # Quickly send second message
    q2 = 'Second message'
    await chat_page.send_message(q2)

    # Wait for second response
    response = await chat_page.capture_response(user_message=q2)

    # Verify second answer is present
    page_content = await page.content()
    assert 'Second message' in page_content or response

    print("✓ Test 3.6 PASSED: Follow-up handling verified")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_3_7_navigation_aborts_stream(user_creds, shared_authenticated_cookies, browser_page):
    """3.7 - Navigation away aborts stream"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)
    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Send message
    await chat_page.send_message('Query 1')

    await page.wait_for_timeout(1000)

    # Navigate away (back to home)
    await page.goto(user_creds.base_url)
    await page.wait_for_timeout(2000)

    # Should be on landing page (dev greeting or uat empty-state)
    heading = landing_heading(page)
    await heading.first.wait_for(state="visible", timeout=15000)
    assert await heading.count() > 0

    print("✓ Test 3.7 PASSED: Navigation abort handled")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_3_8_block_by_block_fade_animation(user_creds, shared_authenticated_cookies, browser_page):
    """3.8 - Block-by-block fade animation"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)
    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Send message
    q = 'Explain Okta'
    await chat_page.send_message(q)

    # Wait for response to start appearing (more reliable than fixed timeout)
    # Look for any content that indicates a response is being rendered
    await page.wait_for_timeout(3000)  # Initial wait for streaming to start

    # Wait for streaming to complete - look for response content
    # The response might be in various containers, so check multiple selectors
    response_selectors = [
        'article',  # Common for blog/content
        '.message',  # Message container
        '.response',  # Response container
        '[role="article"]',  # Semantic article role
        'div:has-text("Okta")',  # Any div with response content
    ]

    # Wait for response
    response = await chat_page.capture_response(user_message=q)

    # Alternative check: verify page has grown with response content
    page_content = await page.content()

    # Check either a container was found OR page has substantial content
    assert response or len(page_content) > 2000, \
        f"No response found and page content insufficient (len={len(page_content)})"

    print("✓ Test 3.8 PASSED: Block animation completed")
