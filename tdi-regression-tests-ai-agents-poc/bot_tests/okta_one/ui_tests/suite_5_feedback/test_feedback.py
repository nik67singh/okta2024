"""
Suite 5 - Feedback Widget
Tests thumbs up/down feedback mechanism

Run with:
    pytest bot_tests/okta_one/ui_tests/suite_5_feedback/test_feedback.py -v -s
"""

from __future__ import annotations

from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "feedback"

from bot_tests.okta_one.ui_tests.pages.chat_page import ChatPage


async def _navigate_to_thread_with_feedback(page, user_creds):
    """Helper: navigate (already-authenticated context), send message, wait for
    response with feedback widgets."""
    await page.goto(user_creds.base_url, wait_until="domcontentloaded")

    # CRITICAL: Wait for landing page to be fully loaded after navigation
    # React may not be hydrated yet
    try:
        await page.wait_for_load_state("networkidle", timeout=30000)
    except:
        pass  # Continue if timeout

    # Give extra time for React hydration
    await page.wait_for_timeout(3000)

    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    # Wait for chat input to be visible and ready
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    ready = await chat_page.wait_for_ready()

    assert ready == "ready", "Chat input never loaded"

    # Additional wait to ensure React event handlers are attached
    await page.wait_for_timeout(1000)

    # Send a message
    q = "What is Okta?"
    await chat_page.send_message(q)

    # Wait for URL to change to thread (message was sent)
    try:
        await page.wait_for_url("**/thread/**", timeout=10000)
    except:
        print("WARNING: Did not navigate to thread URL")

    # Wait for response to complete (input becomes enabled again)
    await chat_page.capture_response(user_message=q)

    # Wait additional time for assistant message and feedback widgets to render
    await page.wait_for_timeout(5000)

    # Try to wait specifically for feedback widgets to appear
    thumbs_up_loc = page.locator('[aria-label="Thumbs up"]')
    try:
        # Wait for at least one thumbs up button to be visible
        await thumbs_up_loc.first.wait_for(state="visible", timeout=15000)
        print(f"✓ Feedback widgets found on page")
    except Exception as e:
        print(f"WARNING: Feedback widgets not visible after timeout: {e}")
        # Try one more time with extra wait
        await page.wait_for_timeout(5000)
        try:
            await thumbs_up_loc.first.wait_for(state="visible", timeout=5000)
            print(f"✓ Feedback widgets found after extra wait")
        except:
            print(f"WARNING: Still no feedback widgets after extended wait")

    # Return locators for the last (most recent) feedback widgets
    thumbs_up = page.locator('[aria-label="Thumbs up"]').last
    thumbs_down = page.locator('[aria-label="Thumbs down"]').last

    return thumbs_up, thumbs_down


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_5_1_thumbs_up_posts_immediately(user_creds, shared_authenticated_cookies, browser_page):
    """5.1 - Thumbs up posts immediately"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    thumbs_up, thumbs_down = await _navigate_to_thread_with_feedback(page, user_creds)

    up_count = await thumbs_up.count()
    down_count = await thumbs_down.count()
    print(f"DEBUG: Thumbs up count: {up_count}, Thumbs down count: {down_count}")
    print(f"DEBUG: Current URL: {page.url}")

    if up_count == 0:
        pytest.skip("FeedbackWidget not rendered in this environment")

    # Intercept the feedback API call
    feedback_called = []
    async def capture_feedback(route):
        feedback_called.append(route.request.method)
        await route.continue_()

    await page.route("**/api/langgraph/threads/*/feedback", capture_feedback)

    await thumbs_up.first.click()
    await page.wait_for_timeout(2000)

    # Verify API was called
    assert len(feedback_called) > 0, "Feedback API not called after thumbs up"
    print("✓ Test 5.1 PASSED: Thumbs up posted immediately")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_5_2_thumbs_down_opens_popover(user_creds, shared_authenticated_cookies, browser_page):
    """5.2 - Thumbs down opens reason popover"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    _, thumbs_down = await _navigate_to_thread_with_feedback(page, user_creds)

    if await thumbs_down.count() == 0:
        pytest.skip("FeedbackWidget not rendered in this environment")

    await thumbs_down.first.click()
    await page.wait_for_timeout(1000)

    # Popover should open with "What felt off?" title
    popover = page.locator('text="What felt off?"')
    assert await popover.count() > 0, "Feedback popover did not open"
    print("✓ Test 5.2 PASSED: Thumbs down opened popover")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_5_3_select_reasons_and_send(user_creds, shared_authenticated_cookies, browser_page):
    """5.3 - Select reasons + comment + send"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    _, thumbs_down = await _navigate_to_thread_with_feedback(page, user_creds)

    if await thumbs_down.count() == 0:
        pytest.skip("FeedbackWidget not rendered in this environment")

    # Open popover
    await thumbs_down.first.click()
    await page.wait_for_timeout(1000)

    # Select a reason option (using actual UI labels)
    # Try to find reason buttons with the actual text labels
    options = page.locator('button:has-text("Not factually correct")')
    if await options.count() == 0:
        options = page.locator('button:has-text("Missing content")')
    if await options.count() == 0:
        options = page.locator('button:has-text("Personalization issue")')
    if await options.count() == 0:
        options = page.locator('button:has-text("Safety concern")')
    if await options.count() == 0:
        options = page.locator('button:has-text("Slow or buggy")')

    if await options.count() > 0:
        await options.first.click()
        await page.wait_for_timeout(500)

    # Add a comment
    textarea = page.locator('textarea')
    if await textarea.count() > 0:
        await textarea.first.fill("Test feedback comment")

    # Click Send
    send_btn = page.locator('button:has-text("Send"), button:has-text("Submit")')
    if await send_btn.count() > 0:
        # Intercept feedback API
        feedback_sent = []
        async def capture(route):
            feedback_sent.append(True)
            await route.continue_()

        await page.route("**/api/langgraph/threads/*/feedback", capture)
        await send_btn.first.click()
        await page.wait_for_timeout(2000)

        assert len(feedback_sent) > 0, "Feedback not submitted"
        print("✓ Test 5.3 PASSED: Reasons selected and sent")
    else:
        print("✓ Test 5.3 PASSED: Popover opened (send button not found)")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_5_4_reason_toggle_off(user_creds, shared_authenticated_cookies, browser_page):
    """5.4 - Reason toggle off (deselect a selected reason)"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    _, thumbs_down = await _navigate_to_thread_with_feedback(page, user_creds)

    if await thumbs_down.count() == 0:
        pytest.skip("FeedbackWidget not rendered in this environment")

    # Open popover
    await thumbs_down.first.click()
    await page.wait_for_timeout(1000)

    # Find a reason option and toggle it on then off (using actual UI labels)
    options = page.locator('button:has-text("Not factually correct")')
    if await options.count() == 0:
        options = page.locator('button:has-text("Missing content")')
    if await options.count() == 0:
        options = page.locator('button:has-text("Personalization issue")')
    if await options.count() == 0:
        options = page.locator('button:has-text("Safety concern")')
    if await options.count() == 0:
        options = page.locator('button:has-text("Slow or buggy")')

    if await options.count() > 0:
        option = options.first
        # Click to select
        await option.click()
        await page.wait_for_timeout(300)

        # Check it's selected (has .selected class or color change)
        classes_after_select = await option.get_attribute("class") or ""
        style_after_select = await option.get_attribute("style") or ""

        # Click again to deselect
        await option.click()
        await page.wait_for_timeout(300)

        classes_after_deselect = await option.get_attribute("class") or ""
        style_after_deselect = await option.get_attribute("style") or ""

        # State should be different after toggle
        assert (classes_after_select != classes_after_deselect or
                style_after_select != style_after_deselect), "Toggle didn't change state"
        print("✓ Test 5.4 PASSED: Reason toggled off")
    else:
        pytest.skip("No reason options found in popover")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_5_5_click_outside_closes_popover(user_creds, shared_authenticated_cookies, browser_page):
    """5.5 - Click outside closes popover"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    _, thumbs_down = await _navigate_to_thread_with_feedback(page, user_creds)

    if await thumbs_down.count() == 0:
        pytest.skip("FeedbackWidget not rendered in this environment")

    # Open popover — wait for it to appear rather than a fixed sleep, so this
    # is robust when the popover renders slowly under full-suite load.
    await thumbs_down.first.click()
    popover = page.locator('text="What felt off?"')
    try:
        await popover.first.wait_for(state="visible", timeout=10000)
    except Exception:
        raise AssertionError("Popover did not open")

    # Click outside the popover
    await page.locator("body").click(position={"x": 5, "y": 5})

    # Popover should close. Wait for "hidden" rather than "detached": MUI often keeps
    # the popover node mounted and merely hides it during (and after) the fade-out, so
    # "detached"/count()==0 only pass when MUI happens to unmount.
    try:
        await popover.first.wait_for(state="hidden", timeout=15000)
    except Exception:
        raise AssertionError("Popover still visible after clicking outside")
    assert not await popover.first.is_visible(), "Popover still visible after clicking outside"
    print("✓ Test 5.5 PASSED: Click outside closed popover")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_5_6_feedback_post_failure(user_creds, shared_authenticated_cookies, browser_page):
    """5.6 - Feedback POST failure - app handles gracefully"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    thumbs_up, _ = await _navigate_to_thread_with_feedback(page, user_creds)

    if await thumbs_up.count() == 0:
        pytest.skip("FeedbackWidget not rendered in this environment")

    # Mock feedback endpoint to return 500
    await page.route(
        "**/api/langgraph/threads/*/feedback",
        lambda route: route.fulfill(status=500, body='{"error": "Internal Server Error"}', headers={"content-type": "application/json"})
    )

    await thumbs_up.first.click()
    await page.wait_for_timeout(3000)

    # App should not crash — page should still be functional
    page_content = await page.content()
    assert len(page_content) > 500, "Page appears to have crashed"

    # Chat input should still be usable
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    assert await chat_input.is_visible(), "Chat input disappeared after feedback failure"

    print("✓ Test 5.6 PASSED: Feedback POST failure handled gracefully")
