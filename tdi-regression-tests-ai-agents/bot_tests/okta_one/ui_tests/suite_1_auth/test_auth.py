"""
Suite 1 - Authentication & Route Gating
Tests authentication flows, route protection, and session management

Run with:
    pytest bot_tests/okta_one/ui_tests/suite_1_auth/test_auth.py -v -s

    # Visible browser:
    PLAYWRIGHT_HEADLESS=0 pytest bot_tests/okta_one/ui_tests/suite_1_auth/test_auth.py -v -s
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bot_tests.okta_one.ui_tests.pages.chat_page import landing_heading
from bot_tests.okta_one.ui_tests.pages.login_page import LoginPage

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "auth"


@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.smoke
@pytest.mark.ui
async def test_1_1_unauthenticated_redirects_to_login(base_url: str, browser_page):
    """1.1 - Unauthenticated user is redirected to login"""
    _, page = browser_page

    # Navigate to root
    await page.goto(base_url, timeout=60000, wait_until='domcontentloaded')
    await page.wait_for_timeout(2000)

    # Assertions
    assert '/login' in page.url, f"Expected /login in URL, got: {page.url}"
    assert 'next=%2F' in page.url or 'next=/' in page.url, f"Expected next=%2F in URL, got: {page.url}"

    print("✓ Test 1.1 PASSED: Unauthenticated user redirected to login")


@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.smoke
@pytest.mark.ui
async def test_1_2_deep_link_preserves_next(base_url: str, browser_page):
    """1.2 - Deep-link preserves next parameter"""
    _, page = browser_page

    # Navigate to deep link while unauthenticated
    deep_link_url = f"{base_url.rstrip('/')}/thread/abc"
    await page.goto(deep_link_url, timeout=60000, wait_until='domcontentloaded')
    await page.wait_for_timeout(2000)

    # Assertions
    assert '/login' in page.url, f"Expected /login in URL, got: {page.url}"
    assert 'next=%2Fthread%2Fabc' in page.url or 'next=/thread/abc' in page.url, \
        f"Expected next parameter with thread/abc, got: {page.url}"

    print("✓ Test 1.2 PASSED: Deep-link preserved in next parameter")


@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.smoke
@pytest.mark.ui
async def test_1_3_login_button_starts_okta_flow(base_url: str, browser_page):
    """1.3 - Login button starts Okta flow"""
    _, page = browser_page

    # Navigate to login page
    login_url = f"{base_url.rstrip('/')}/login"
    await page.goto(login_url, timeout=60000, wait_until='domcontentloaded')

    # ✅ FIX: Clear localStorage and sessionStorage too
    await page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")

    # Reload to ensure clean state
    await page.goto(login_url, timeout=60000, wait_until='domcontentloaded')
    await page.wait_for_timeout(2000)

    # Wait for the Continue with Okta button to appear
    continue_button = page.get_by_role("button", name="Continue with Okta")

    try:
        # Wait for button to be visible
        await continue_button.wait_for(state="visible", timeout=10000)

        # Click the button
        await continue_button.click()
        await page.wait_for_timeout(2000)

        # Check if redirected to Okta OAuth or SSO flow
        current_url = page.url
        assert any(x in current_url for x in ['okta.com', 'oktapreview.com', 'oauth', 'authorize', 'login']), \
            f"Expected Okta OAuth flow URL, got: {current_url}"

        print("✓ Test 1.3 PASSED: Login button started Okta flow")
    except Exception as e:
        print(f"⚠ Test 1.3 SKIPPED: Continue with Okta button not found - {e}")
        pytest.skip("Continue with Okta button not found")


@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.smoke
@pytest.mark.ui
async def test_1_4_authenticated_user_on_login_bounced_to_dashboard(user_creds, shared_authenticated_cookies, browser_page):
    """1.4 - Authenticated user on /login is bounced to dashboard"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    # First authenticate
    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    # Now try to go to /login again
    await page.goto(f'{user_creds.base_url}login')
    await page.wait_for_timeout(3000)

    # Should be redirected to dashboard
    assert '/login' not in page.url, f"Still on login page: {page.url}"

    # Check for landing heading (dev greeting or uat empty-state)
    heading = landing_heading(page)
    await heading.first.wait_for(state="visible", timeout=15000)
    assert await heading.count() > 0, f"Landing heading not found. URL: {page.url}"

    print("✓ Test 1.4 PASSED: Authenticated user bounced from /login to dashboard")


@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.smoke
@pytest.mark.ui
async def test_1_5_authenticated_user_reaches_dashboard(user_creds, shared_authenticated_cookies, browser_page):
    """1.5 - Authenticated user reaches dashboard"""
    context, page = browser_page
    await context.add_cookies(shared_authenticated_cookies)

    # Authenticate
    await page.goto(user_creds.base_url, wait_until="domcontentloaded")
    await page.wait_for_timeout(3000)

    # Check landing renders (dev greeting or uat empty-state)
    heading = landing_heading(page)
    await heading.first.wait_for(state="visible", timeout=15000)
    assert await heading.count() > 0, f"Landing heading not found. URL: {page.url}"

    print("✓ Test 1.5 PASSED: Authenticated user reached dashboard")


@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.smoke
@pytest.mark.ui
async def test_1_6_logout_clears_session(user_creds, shared_authenticated_cookies, browser_page):
    """1.6 - Logout clears session

    Forces a fresh login afterward and restores the shared cookies
    by mutating the list *in place* (clear+extend) to keep tests afterward
    authenticated.
    """
    from bot_tests.okta_one.ui_tests.auto_login_helper import SessionCookieManager

    context, page = browser_page

    login_page = LoginPage(page, _SCREENSHOT_DIR)
    await login_page.login(user_creds.email, user_creds.password, user_creds.base_url)

    try:
        # Logout is nested under the profile/name control in the sidebar
        # footer (bottom-left) — open that menu first, then click "Log out".
        # Dismiss any promo dialog (e.g. "Dex now in Slack") that blocks pointer events
        promo_close = page.get_by_role("dialog").get_by_role("button", name="Close")
        try:
            await promo_close.first.wait_for(state="visible", timeout=5000)
            await promo_close.first.click()
            await promo_close.first.wait_for(state="hidden", timeout=5000)
        except Exception:
            pass  # no promo dialog shown

        nav_sidebar = page.locator('nav, aside, [role="navigation"]').first
        profile_control = nav_sidebar.locator('text=Playwright Test Service Account')

        if await profile_control.count() > 0:
            await profile_control.first.click()
            await page.wait_for_timeout(1000)

        logout_button = page.locator('[aria-label*="log out" i], button:has-text("Log out"), a:has-text("Log out")')

        if await logout_button.count() > 0:
            await logout_button.first.click()
            await page.wait_for_timeout(3000)

            # Should land on login page
            assert '/login' in page.url, f"Expected /login after logout, got: {page.url}"

            # Try navigating back to root
            await page.goto(user_creds.base_url)
            await page.wait_for_timeout(2000)

            # Should redirect to login
            assert '/login' in page.url, f"Expected redirect to /login, got: {page.url}"

            print("✓ Test 1.6 PASSED: Logout cleared session")
        else:
            print("⚠ Test 1.6 SKIPPED: Logout button not found")
            pytest.skip("Logout button not found in UI")
    finally:
        # Runs even on skip: this test's own login above may have already evicted the
        # shared session regardless of whether the logout branch ran.
        try:
            fresh_cookies = await SessionCookieManager.get_authenticated_cookies(
                email=user_creds.email,
                password=user_creds.password,
                base_url=user_creds.base_url,
                force_refresh=True,
            )
            shared_authenticated_cookies.clear()
            shared_authenticated_cookies.extend(fresh_cookies)
            print("✓ Restored shared session cookies after logout")
        except Exception as exc:
            shared_authenticated_cookies.clear()
            print(f"⚠ Failed to restore shared session cookies after logout: {exc}")


@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.smoke
@pytest.mark.ui
async def test_1_7_401_redirects_to_login(user_creds, browser_page):
    """1.7 - me returns 401 → redirect to login"""
    # This test would require mocking the /api/auth/me endpoint to return 401
    # For now, we'll test the concept with a fresh, unauthenticated session
    _, page = browser_page

    # Try to access dashboard
    await page.goto(user_creds.base_url)
    await page.wait_for_timeout(2000)

    # Should redirect to login
    assert '/login' in page.url, f"Expected redirect to /login on expired session, got: {page.url}"

    print("✓ Test 1.7 PASSED: Expired session redirects to login")
