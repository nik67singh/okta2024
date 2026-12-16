"""Automated login helper to get session cookies for UI tests.

This module provides functionality to:
1. Perform automated login once per test session
2. Extract and cache session cookies
3. Provide cookies to tests that don't need to test login flow

The actual login flow (click "Continue with Okta", submit identifier, submit
password, wait for landing) lives in exactly one place —
bot_tests.okta_one.ui_tests.pages.login_page.LoginPage — and is reused here so
the two don't drift out of sync.
"""

import os
from pathlib import Path
from typing import Optional

from playwright.async_api import async_playwright, Browser, BrowserContext

from bot_tests.okta_one.ui_tests.pages.login_page import LoginPage

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "auto_login"


class SessionCookieManager:
    """Manages authenticated session cookies for Okta One UI tests."""

    _cached_cookies: Optional[list] = None
    _cookie_cache_file = Path("/tmp/okta_one_ui_test_cookies.json")

    @classmethod
    async def get_authenticated_cookies(
        cls,
        email: str,
        password: str,
        base_url: str,
        force_refresh: bool = False
    ) -> list:
        """Get authenticated session cookies, using cache if available.

        Args:
            email: Test user email
            password: Test user password
            base_url: Okta One base URL
            force_refresh: If True, ignores cache and performs fresh login

        Returns:
            List of cookie dictionaries ready for browser context
        """
        # Check if running in CI/CD (GitHub Actions, Jenkins, etc.)
        is_ci = os.getenv("CI") == "true" or os.getenv("GITHUB_ACTIONS") == "true"

        # In CI, always validate cookie freshness
        if is_ci and not force_refresh:
            print("  [auth] Running in CI environment - validating cookie freshness")
            force_refresh = not await cls._are_cookies_valid(cls._cached_cookies, base_url)

        # Return cached cookies if available and not forcing refresh
        if cls._cached_cookies and not force_refresh:
            if await cls._are_cookies_valid(cls._cached_cookies, base_url):
                print("  [auth] Using cached session cookies (validated)")
                return cls._cached_cookies
            else:
                print("  [auth] Cached cookies expired or domain mismatch - forcing refresh")
                force_refresh = True

        # Try loading from file cache
        if not force_refresh and cls._cookie_cache_file.exists():
            try:
                import json
                with open(cls._cookie_cache_file, 'r') as f:
                    cookies = json.load(f)
                    if cookies and await cls._are_cookies_valid(cookies, base_url):
                        print(f"  [auth] Loaded valid cookies from cache file: {cls._cookie_cache_file}")
                        cls._cached_cookies = cookies
                        return cookies
                    else:
                        print("  [auth] Cached file cookies expired or domain mismatch - performing fresh login")
            except Exception as e:
                print(f"  [auth] Failed to load cached cookies: {e}")

        # Perform fresh login
        print("  [auth] Performing automated login to get session cookies...")
        cookies = await cls._perform_login(email, password, base_url)

        # Cache in memory and file
        cls._cached_cookies = cookies
        cls._save_cookies_to_file(cookies)

        return cookies

    @classmethod
    async def _are_cookies_valid(cls, cookies: Optional[list], base_url: str = None) -> bool:
        """Check if cookies are still valid (not expired, matching domain, and
        still accepted by the server).

        Args:
            cookies: List of cookie dictionaries
            base_url: Current base URL to validate cookie domain against, and
                to live-check server-side session validity against

        Returns:
            True if cookies exist, are not expired, match the current domain,
            and (when base_url is given) the server still accepts the session.
        """
        if not cookies:
            return False

        from datetime import datetime
        from urllib.parse import urlparse

        # Find the main session cookie
        session_cookie = None
        for cookie in cookies:
            if cookie.get('name') == 'okta1_session':
                session_cookie = cookie
                break

        if not session_cookie:
            print("  [auth] No okta1_session cookie found")
            return False

        # Check if cookie domain matches current base_url domain
        if base_url:
            current_domain = urlparse(base_url).netloc
            cookie_domain = session_cookie.get('domain', '').lstrip('.')

            # Cookie domain should match or be a parent of current domain
            if cookie_domain and cookie_domain not in current_domain:
                print(f"  [auth] Cookie domain mismatch: cookie={cookie_domain}, current={current_domain}")
                return False

        # Check expiration
        expires = session_cookie.get('expires')

        # Playwright uses -1 (and sometimes 0) for session cookies
        if expires is None or expires <= 0:
            print(f"  [auth] Session cookie with expires={expires} (session cookie - valid until browser closes)")
        else:
            # Check if expired (positive timestamp)
            try:
                expiry_time = datetime.fromtimestamp(expires)
            except (ValueError, OSError) as e:
                # Invalid timestamp - treat as session cookie
                print(f"  [auth] Invalid expires timestamp ({expires}), treating as session cookie: {e}")
            else:
                now = datetime.now()

                if expiry_time < now:
                    print(f"  [auth] Session cookie expired at {expiry_time}")
                    return False

                # Warn if expiring soon (within 1 hour)
                time_until_expiry = (expiry_time - now).total_seconds()
                if time_until_expiry < 3600:
                    print(f"  [auth] Warning: Session cookie expires in {time_until_expiry/60:.1f} minutes")

        # All local checks passed. A cookie can look fine by every check above
        # yet already be dead server-side (e.g. something else in the run
        # explicitly logged this user out) — confirm the server still accepts
        # it before trusting it.
        if base_url and not await cls._session_still_authenticated(cookies, base_url):
            print("  [auth] Session cookie rejected by server (logged out?) - treating as invalid")
            return False

        return True

    @classmethod
    async def _session_still_authenticated(cls, cookies: list, base_url: str) -> bool:
        """Live-check whether `cookies` still authenticate against base_url.

        Injects the cookies into a fresh, throwaway browser context and
        navigates to base_url — if the app redirects to /login, the session
        is dead server-side regardless of what the cookie itself claims.
        Mirrors the redirect check ui_tests/suite_1_auth/test_auth.py already
        uses to detect an unauthenticated/expired session.
        """
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                context = await browser.new_context(ignore_https_errors=True)
                await context.add_cookies(cookies)
                page = await context.new_page()
                try:
                    await page.goto(base_url, wait_until="domcontentloaded", timeout=15_000)
                    await page.wait_for_timeout(1_000)
                    return "/login" not in page.url
                except Exception as exc:
                    print(f"  [auth] Live session check failed ({exc}) - treating cookies as invalid")
                    return False
            finally:
                await browser.close()

    @classmethod
    async def _perform_login(cls, email: str, password: str, base_url: str) -> list:
        """Perform automated login (via LoginPage) and extract cookies.

        Returns:
            List of cookie dictionaries
        """
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                ignore_https_errors=True
            )
            page = await context.new_page()

            try:
                login_page = LoginPage(page, _SCREENSHOT_DIR)
                await login_page.login(email, password, base_url)

                print("  [auth] ✓ Login successful! Extracting cookies...")
                cookies = await context.cookies()

                # Verify we got the session cookie
                has_session = any(c['name'] == 'okta1_session' for c in cookies)
                if not has_session:
                    raise Exception("Login succeeded but no okta1_session cookie found")

                print(f"  [auth] ✓ Got {len(cookies)} cookies including okta1_session")
                return cookies

            finally:
                await browser.close()

    @classmethod
    def _save_cookies_to_file(cls, cookies: list):
        """Save cookies to cache file for reuse across pytest runs."""
        try:
            import json
            with open(cls._cookie_cache_file, 'w') as f:
                json.dump(cookies, f, indent=2)

            # Restrict permissions to owner-only (0600) for security
            # Prevents other users from reading authenticated session cookies
            os.chmod(cls._cookie_cache_file, 0o600)

            print(f"  [auth] ✓ Cached cookies to {cls._cookie_cache_file}")
        except Exception as e:
            print(f"  [auth] Warning: Failed to cache cookies: {e}")

    @classmethod
    def clear_cache(cls):
        """Clear cached cookies (both memory and file)."""
        cls._cached_cookies = None
        if cls._cookie_cache_file.exists():
            cls._cookie_cache_file.unlink()
        print("  [auth] ✓ Cleared cookie cache")


async def inject_authenticated_cookies(context: BrowserContext, cookies: list):
    """Inject authenticated cookies into a browser context.

    Args:
        context: Playwright browser context
        cookies: List of cookie dictionaries from get_authenticated_cookies()
    """
    await context.add_cookies(cookies)
    print(f"  [auth] ✓ Injected {len(cookies)} cookies into browser context")
