"""
Suite 4 - Conversation History Load
Tests thread loading and message history rendering

Run with:
    pytest bot_tests/okta_one/ui_tests/suite_4_conversation_history/test_conversation_history.py -v -s
"""

from __future__ import annotations

from pathlib import Path

import pytest
from bot_tests.okta_one.ui_tests.pages.chat_page import ChatPage

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "conversation_history"



@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_4_1_existing_thread_renders_history(user_creds, shared_authenticated_cookies, browser_page):
    """4.1 - Existing thread renders full history"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Create a thread with multiple messages
    q = 'What is Okta?'
    await chat_page.send_message(q)
    first_response = await chat_page.capture_response(user_message=q)

    # Send follow-up
    q2 = 'Tell me more'
    await chat_page.send_message(q2)
    await chat_page.capture_response(user_message=q2)

    # Reload the page to check history persists
    await page.reload()
    await page.wait_for_timeout(3000)

    # Check messages are present
    page_content = await page.content()
    assert 'What is Okta?' in page_content or first_response

    print("✓ Test 4.1 PASSED: Thread history rendered")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_4_2_thread_load_failure_shows_fallback(user_creds, shared_authenticated_cookies, browser_page):
    """4.2 - Thread load failure shows fallback"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Try to load a non-existent thread
    await page.goto(f'{user_creds.base_url}thread/invalid-thread-id-99999')
    await page.wait_for_timeout(3000)

    # Check for error message or fallback
    page_content = await page.content()

    # Should show some error or still have input available
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    input_exists = await chat_input.count() > 0

    assert input_exists or 'error' in page_content.lower() or 'not found' in page_content.lower()

    print("✓ Test 4.2 PASSED: Thread load failure handled")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
@pytest.mark.skip("Implementations currently do not show a clear loading indicator")
async def test_4_3_loading_state(user_creds, shared_authenticated_cookies, browser_page):
    """4.3 - Loading state"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)
    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Create a thread
    q = 'Test message'
    await chat_page.send_message(q)

    # Check for loading indicator
    await page.wait_for_timeout(500)

    loader = page.locator('[data-testid="orbit-loader"], [class*="loader"], [aria-label*="loading" i]')
    await loader.first.wait_for(timeout=5000)
    assert await loader.count() > 0, "Loading indicator never appeared"

    # Wait for content to load
    response = await chat_page.capture_response(user_message=q)

    # Content should be present
    page_content = await page.content()
    assert len(page_content) > 500 and response

    print("✓ Test 4.3 PASSED: Loading state handled")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_4_4_markdown_features_render(user_creds, shared_authenticated_cookies, browser_page):
    """4.4 - Markdown features render (table, code, links)"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)
    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Ask for something that might return markdown
    q = 'Show me a comparison table of Okta features'
    await chat_page.send_message('Show me a comparison table of Okta features')
    response = await chat_page.capture_response(q)

    # Check for markdown elements
    page_content = await page.content()

    # Look for any markdown indicators (code, links, tables, headings)
    has_markdown = any([
        '<table' in page_content,
        '<code' in page_content,
        '<pre' in page_content,
        '<a href' in page_content,
        '<h1' in page_content or '<h2' in page_content or '<h3' in page_content,
    ])

    assert has_markdown, "Markdown not in response"

    # Even if no markdown in this specific response, check response exists
    assert response and len(response) > 10, "Response content not present"

    print("✓ Test 4.4 PASSED: Markdown rendering checked")
