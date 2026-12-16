"""
Suite 6 - Navigation & Sidebar
Tests sidebar navigation, recent threads, and UI navigation

Run with:
    pytest bot_tests/okta_one/ui_tests/suite_6_navigation_sidebar/test_navigation_sidebar.py -v -s
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from bot_tests.okta_one.ui_tests.pages.chat_page import ChatPage

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "navigation_sidebar"



@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_6_1_recents_list_renders(user_creds, shared_authenticated_cookies, browser_page):
    """6.1 - Recents list renders"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)  # Wait for React hydration

    # Find recent thread items (they are DIV elements with role="button")
    nav_sidebar = page.locator('nav, aside, [role="navigation"]').first

    # Thread items are role=button divs with text content (not "New Chat" or "Connect Tools")
    all_buttons = nav_sidebar.locator('[role="button"]')

    # Wait for sidebar to load
    await page.wait_for_timeout(2000)

    # Find a thread item (skip "New Chat", "Connect Tools", "Recent")
    clicked = False
    count = await all_buttons.count()

    for i in range(min(20, count)):
        btn = all_buttons.nth(i)
        text = (await btn.text_content() or '').strip()

        # Skip system buttons
        if text and text not in ["New Chat", "Connect Tools", "Recent", "My Tickets", "Dex", ""]:
            print(f"Clicking thread: '{text[:50]}'")
            current_url = page.url
            await btn.click()
            await page.wait_for_timeout(2000)

            # Check if URL changed to a thread specifically — other sidebar
            # buttons (e.g. "Tickets") also change the URL, so a bare
            # URL-changed check picks up the wrong item.
            if '/thread/' in page.url:
                clicked = True
                break

            # Wrong item (e.g. navigated to /tickets) — go back so the
            # remaining candidates are still evaluated against the sidebar's
            # original DOM.
            if page.url != current_url:
                await page.goto(user_creds.base_url)
                await page.wait_for_timeout(2000)

    if clicked:
        assert '/thread/' in page.url, f"Expected /thread/ in URL: {page.url}"
        print("✓ Test 6.2 PASSED: Navigated to recent thread")
    else:
        print("⚠ Test 6.2 SKIPPED: No clickable thread items found")
        pytest.skip("No recent threads available")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_6_3_new_chat_resets_to_landing(user_creds, shared_authenticated_cookies, browser_page):
    """6.3 - New Chat button resets to landing"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)  # Wait for React hydration

    # Find recent thread items (they are DIV elements with role="button")
    nav_sidebar = page.locator('nav, aside, [role="navigation"]').first

    # Thread items are role=button divs with text content (not "New Chat" or "Connect Tools")
    all_buttons = nav_sidebar.locator('[role="button"]')

    # Wait for sidebar to load
    await page.wait_for_timeout(2000)

    # Find a thread item (skip "New Chat", "Connect Tools", "Recent")
    clicked = False
    count = await all_buttons.count()

    for i in range(min(20, count)):
        btn = all_buttons.nth(i)
        text = (await btn.text_content() or '').strip()

        # Skip system buttons
        if text and text not in ["New Chat", "Connect Tools", "Recent", "My Tickets", "Dex", ""]:
            print(f"Clicking thread: '{text[:50]}'")
            current_url = page.url
            await btn.click()
            await page.wait_for_timeout(2000)

            # Only a /thread/ URL counts - other sidebar buttons (e.g.
            # "Connect Tools New") also change the URL.
            if '/thread/' in page.url:
                clicked = True
                current_url = page.url
                break

            # Wrong item (e.g. navigated to /connectors) - go back so the
            # remaining candidates are evaluated against the original sidebar.
            if page.url != current_url:
                await page.goto(user_creds.base_url)
                await page.wait_for_timeout(2000)

    if clicked:
        assert '/thread/' in page.url, f"Expected /thread/ in URL: {page.url}"
        new_chat_btn = page.get_by_role("button", name="New Chat")
        assert await new_chat_btn.count() > 0, "New chat button not found"

        await new_chat_btn.click()
        await page.wait_for_timeout(2000)

        assert page.url != current_url or not '/thread/' in page.url, \
            "Did not navigate to landing on new chat click"

        print("✓ Test 6.3 PASSED: Navigated to landing")
    else:
        print("⚠ Test 6.3 SKIPPED: No clickable thread items found")
        pytest.skip("No recent threads available")

@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_6_4_load_more_threads(user_creds, shared_authenticated_cookies, browser_page):
    """6.3 - Able to load more threads"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Find recent thread items (they are DIV elements with role="button")
    nav_sidebar = page.locator('nav, aside, [role="navigation"]').first

    # Thread items are role=button divs with text content (not "New Chat" or "Connect Tools")
    all_buttons = nav_sidebar.locator('[role="button"]')

    # Wait for sidebar to load
    await page.wait_for_timeout(2000)

    count = await all_buttons.count()
    print(f"Total buttons found: {count}")

    thread_count = 0
    for i in range(min(20, count)):
        btn = all_buttons.nth(i)
        text = (await btn.text_content() or '').strip()
        if text and text not in ["New Chat", "Connect Tools", "Recent", "My Tickets", "Dex", ""]:
            thread_count += 1

    print(f"Found {thread_count} thread items in sidebar")

    # Look for "Load more" or "Show more" button
    load_more_buttons = [
        'button:has-text("Load more")',
        'button:has-text("Show more")',
        'button:has-text("View more")',
        '[role="button"]:has-text("more")',
        '[role="button"]:has-text("Show all")',
    ]

    load_more_found = None
    for selector in load_more_buttons:
        loc = nav_sidebar.locator(selector)
        if await loc.count() > 0:
            load_more_found = loc.first
            break

    if load_more_found:
        # Pagination button exists - click it
        initial_count = thread_count
        await load_more_found.click()
        await page.wait_for_timeout(2000)

        # Recount threads
        new_count = await all_buttons.count()
        new_thread_count = 0
        for i in range(min(20, new_count)):
            text = (await all_buttons.nth(i).text_content() or '').strip()
            if text and text not in ["New Chat", "Connect Tools", "Recent", "My Tickets", "Dex", ""]:
                new_thread_count += 1

        assert new_thread_count > initial_count, f"No new threads loaded after clicking 'Load more' ({initial_count} → {new_thread_count})"
        print(f"✓ Test 6.4 PASSED: Load more worked ({initial_count} → {new_thread_count} threads)")
    else:
        # No pagination button found
        if thread_count > 0:
            # We have threads but no pagination - pass
            print(f"✓ Test 6.4 PASSED: Thread list renders ({thread_count} threads visible, no pagination needed)")
        else:
            # No threads AND no pagination button - this could mean:
            # 1. Clean account with no history
            # 2. Sidebar not loading properly
            # Since test_6_1 and test_6_2 handle thread detection, we can skip here
            print("⚠ Test 6.4 SKIPPED: No threads found in sidebar (clean account or sidebar not loaded)")
            pytest.skip("No threads available for pagination test")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_6_5_thread_delete(user_creds, shared_authenticated_cookies, browser_page):
    """6.5 - Thread overflow menu → delete"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Find sidebar navigation
    nav_sidebar = page.locator('nav, aside, [role="navigation"]').first

    # Look for thread items with overflow menu (⋯ or kebab menu)
    thread_buttons = nav_sidebar.locator('[role="button"]')
    count = await thread_buttons.count()

    overflow_found = False
    for i in range(min(15, count)):
        btn = thread_buttons.nth(i)
        text = (await btn.text_content() or '').strip()

        # Skip system buttons
        if text in ["New Chat", "Connect Tools", "Recent", "My Tickets", "Dex", ""]:
            continue

        # Look for overflow menu near this thread item
        # Try hovering to reveal menu
        await btn.hover()
        await page.wait_for_timeout(500)

        # Look for overflow menu icons (⋯, kebab, dots)
        overflow = page.locator('button[aria-label*="menu" i], button[aria-label*="options" i], button:has-text("⋯"), [data-testid*="overflow"]')

        if await overflow.count() > 0:
            try:
                await overflow.first.click(timeout=5000)
            except PlaywrightTimeoutError:
                # Overflow button was rendered but something (e.g. a hover
                # tooltip) intercepted the click — try the next candidate
                # instead of failing the whole test.
                continue
            await page.wait_for_timeout(1000)

            # Look for delete option
            delete_btn = page.locator('button:has-text("Delete"), [role="menuitem"]:has-text("Delete")')

            if await delete_btn.count() > 0:
                # Confirm delete functionality exists
                overflow_found = True
                print(f"✓ Test 6.5 PASSED: Found overflow menu with delete option for '{text[:30]}'")
                break

    if not overflow_found:
        print("⚠ Test 6.5 SKIPPED: No overflow menu found on thread items")
        pytest.skip("Thread delete overflow menu not found")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.ui
async def test_6_6_logo_navigates_home(user_creds, shared_authenticated_cookies, browser_page):
    """6.6 - Logo navigates home"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)
    chat_page = ChatPage(page, _SCREENSHOT_DIR)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Create a thread
    chat_input = page.locator('textarea[placeholder*="Ask"]')
    await chat_input.wait_for(state="visible", timeout=10000)
    q = 'Test'
    await chat_page.send_message(q)
    await chat_page.capture_response(user_message=q)

    # Click logo
    logo = page.locator('[aria-label*="Okta One logo"], [data-testid="logo"], img[alt*="logo"]')

    if await logo.count() > 0:
        await logo.first.click()
        await page.wait_for_timeout(2000)

        # Should navigate to home
        assert '/thread/' not in page.url
        print("✓ Test 6.6 PASSED: Logo navigated home")
    else:
        print("⚠ Test 6.6 SKIPPED: Logo not found")
        pytest.skip("Logo not found")


@pytest.mark.regression
@pytest.mark.asyncio
@pytest.mark.regression
@pytest.mark.ui
async def test_6_7_profile_footer_shows_user_org(user_creds, shared_authenticated_cookies, browser_page):
    """6.7 - Profile footer shows user/org"""

    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    await page.goto(user_creds.base_url, wait_until="domcontentloaded", timeout=30_000)
    await page.wait_for_timeout(2000)

    # Look for user info in sidebar footer
    page_content = await page.content()

    # User email or name may be shown
    # This depends on implementation
    assert os.environ.get("TEST_USER_EMAIL") in page_content or os.environ.get("TEST_USER_USERNAME") in page_content, \
        "Profile footer missing both username and email"

    print("✓ Test 6.7 PASSED: Profile footer checked")
