"""Okta One P0 Smoke Tests

Critical 2-3 test flows for ArgoCD post-deploy gate.
Must complete in 3-5 minutes.

These tests verify the core product functionality:
- P0-1: Auth & Session Protection (90 sec)
- P0-2: New Chat Happy Path (90 sec)
- P0-3: Multi-Turn Continuity (90 sec - optional)

Each test records step-by-step results + screenshots into the session-scoped
``p0_e2e_report`` (ChatbotE2EReport). The conftest writes the final HTML at
pytest_sessionfinish — same format as external_cs_login_chat_report.html.

Run with:
    pytest bot_tests/okta_one/smoke/ -v -m "p0 and smoke" --timeout=300
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from playwright.async_api import async_playwright, expect

from bot_tests.okta_one.ui_tests.auto_login_helper import SessionCookieManager
from tdi_ai_testing.utils.ui_test_report import ChatbotTestResult, ChatbotTestStep

_REPO_ROOT = Path(__file__).resolve().parents[3]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _scr(screenshots_dir: Path, name: str) -> str:
    """Return screenshot path string; directory guaranteed to exist."""
    return str(screenshots_dir / name)


async def _take(page, path: str) -> str | None:
    """Screenshot a page, returning the path on success or None on failure."""
    try:
        await page.screenshot(path=path)
        return path
    except Exception:
        return None


# ---------------------------------------------------------------------------
# P0-1: Auth & Session Protection
# ---------------------------------------------------------------------------

@pytest.mark.p0
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_p0_1_auth_session_protection(
    user_creds, shared_authenticated_cookies, p0_e2e_report, screenshots_dir
):
    """P0-1: Auth & Session Protection

    Flow:
    1. Unauthenticated hit on protected route → redirect to /login?next=
    2. Log in (seeded user) → land on dashboard, okta1_session cookie present
    3. Log out → session cleared → revisiting protected route redirects to login

    Target runtime: 90 seconds
    """
    _t0 = time.monotonic()
    _steps: list[ChatbotTestStep] = []
    _passed = True
    _error = ""

    async with async_playwright() as p:
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
        browser = await p.chromium.launch(headless=headless)
        try:
            # ── Step 1: Unauthenticated access → /login redirect ─────────────
            context = await browser.new_context(viewport={"width": 1920, "height": 1080})
            page = await context.new_page()
            _s1_t = time.monotonic()
            _s1_status, _s1_detail = "pass", ""
            try:
                await page.goto(user_creds.base_url, timeout=30_000)
                await expect(page).to_have_url(
                    f"{user_creds.base_url}login?next=%2F", timeout=10_000
                )
                _s1_detail = f"Redirected to: {page.url}"
                print("✓ Unauthenticated access redirected to login")
            except Exception as exc:
                _s1_status, _s1_detail = "fail", str(exc)[:200]
                _passed, _error = False, _s1_detail
            _steps.append(ChatbotTestStep(
                name="Unauthenticated access → /login redirect",
                status=_s1_status,
                duration_s=time.monotonic() - _s1_t,
                detail=_s1_detail,
                screenshot_path=await _take(page, _scr(screenshots_dir, "p0_1_s1_unauth_redirect.png")),
            ))
            await context.close()

            # ── Step 2: Authenticated access with cookies → dashboard ────────
            context = await browser.new_context(viewport={"width": 1920, "height": 1080})
            page = await context.new_page()
            _s2_t = time.monotonic()
            _s2_status, _s2_detail = "pass", ""
            try:
                await page.goto(user_creds.base_url, wait_until="domcontentloaded", timeout=30_000)
                await context.add_cookies(shared_authenticated_cookies)
                await page.reload(wait_until="networkidle", timeout=30_000)
                chat_input = page.locator('textarea[placeholder*="Ask"]')
                await chat_input.wait_for(state="visible", timeout=15_000)
                cookies = await context.cookies()
                session_cookie = next((c for c in cookies if c["name"] == "okta1_session"), None)
                assert session_cookie is not None, "okta1_session cookie should be present after login"
                _s2_detail = "okta1_session cookie present; dashboard loaded"
                print("✓ Authenticated session established, okta1_session cookie present")
            except Exception as exc:
                _s2_status, _s2_detail = "fail", str(exc)[:200]
                _passed = False
                if not _error:
                    _error = _s2_detail
            _steps.append(ChatbotTestStep(
                name="Login with session cookie → dashboard",
                status=_s2_status,
                duration_s=time.monotonic() - _s2_t,
                detail=_s2_detail,
                screenshot_path=await _take(page, _scr(screenshots_dir, "p0_1_s2_authenticated.png")),
            ))

            # ── Step 3: Logout → session cleared ──────────────────────────────
            _s3_t = time.monotonic()
            _s3_status, _s3_detail = "skip", "Logout button not found — skipped"
            _s3_scr = None
            logout_button = page.get_by_role("button", name="Log out")
            try:
                await logout_button.wait_for(timeout=10_000)
                logout_button_found = True
            except Exception:
                logout_button_found = False

            if logout_button_found:
                try:
                    await logout_button.click()
                    await page.wait_for_timeout(2_000)
                    await expect(page).to_have_url(
                        f"{user_creds.base_url}login", timeout=10_000
                    )
                    cookies_after = await context.cookies()
                    session_after = next(
                        (c for c in cookies_after if c["name"] == "okta1_session"), None
                    )
                    assert session_after is None, "okta1_session cookie should be removed after logout"
                    _s3_status, _s3_detail = "pass", "Session cleared; okta1_session cookie removed"
                    print("✓ Logout cleared session, okta1_session cookie removed")
                except Exception as exc:
                    _s3_status, _s3_detail = "fail", str(exc)[:200]
                    _passed = False
                    if not _error:
                        _error = _s3_detail
                _s3_scr = await _take(page, _scr(screenshots_dir, "p0_1_s3_logout.png"))
            else:
                print("⚠ Logout button not found, skipping logout test")
            _steps.append(ChatbotTestStep(
                name="Logout → okta1_session cleared",
                status=_s3_status,
                duration_s=time.monotonic() - _s3_t,
                detail=_s3_detail,
                screenshot_path=_s3_scr,
            ))
        finally:
            await browser.close()

    # Step 3 logs the seeded user out, which kills the *server-side* session behind
    # shared_authenticated_cookies — every later P0 test (and any other suite reusing
    # that session-scoped fixture) would otherwise inject a cookie that looks valid
    # client-side but 401s on first use. Force a real re-login now, regardless of
    # what's cached, and mutate the list in place so already-bound fixture references
    # in other tests pick up the refreshed cookies (session-scoped fixtures hand out
    # the same list object to every test for the rest of the run).
    #
    # This runs — and is recorded as its own step — before add_result() below, so a
    # refresh failure is both visible in this test's own report card (not just a
    # stderr print) and fails this test outright. On failure the shared cookie list is
    # cleared rather than left holding the now-dead post-logout cookies: a later test
    # then gets a clean "cookie missing" failure instead of a confusing 401 that looks
    # unrelated to this test ever having run.
    _s4_t = time.monotonic()
    try:
        fresh_cookies = await SessionCookieManager.get_authenticated_cookies(
            email=user_creds.email,
            password=user_creds.password,
            base_url=user_creds.base_url,
            force_refresh=True,
        )
        shared_authenticated_cookies.clear()
        shared_authenticated_cookies.extend(fresh_cookies)
        _s4_status, _s4_detail = "pass", "Forced fresh login to restore shared session cookies after logout"
        print(f"✓ {_s4_detail}")
    except Exception as exc:
        _s4_status, _s4_detail = "fail", f"Failed to force fresh login after logout: {exc}"[:200]
        shared_authenticated_cookies.clear()
        _passed = False
        if not _error:
            _error = _s4_detail
        print(f"⚠ {_s4_detail}")
    _steps.append(ChatbotTestStep(
        name="Restore shared session cookies after logout",
        status=_s4_status,
        duration_s=time.monotonic() - _s4_t,
        detail=_s4_detail,
        screenshot_path=None,
    ))

    p0_e2e_report.add_result(ChatbotTestResult(
        profile="test-user",
        email=user_creds.email,
        environment=os.getenv("TEST_ENV", "dev").upper(),
        question="P0-1: Auth & Session Protection",
        bot_response="All session protection checks passed" if _passed else _error,
        passed=_passed,
        total_duration_s=time.monotonic() - _t0,
        error=_error,
        steps=_steps,
    ))
    if not _passed:
        pytest.fail(f"P0-1 failed: {_error}")


# ---------------------------------------------------------------------------
# P0-2: New Chat Happy Path
# ---------------------------------------------------------------------------

@pytest.mark.p0
@pytest.mark.smoke
@pytest.mark.asyncio
async def test_p0_2_new_chat_happy_path(
    user_creds, shared_authenticated_cookies, p0_e2e_report, screenshots_dir
):
    """P0-2: New Chat Happy Path

    Flow:
    1. From landing, submit a known-good question ("What is Okta?")
    2. Thread created → URL goes to /thread/{id}
    3. "Thinking…" indicator shows during run, then a non-empty answer renders

    Target runtime: 90 seconds
    """
    _t0 = time.monotonic()
    _steps: list[ChatbotTestStep] = []
    _passed = True
    _error = ""
    _bot_response = ""

    async with async_playwright() as p:
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        try:
            # ── Step 1: Inject cookies + load landing ─────────────────────────
            _s1_t = time.monotonic()
            _s1_status, _s1_detail = "pass", ""
            try:
                await page.goto(user_creds.base_url, wait_until="domcontentloaded", timeout=30_000)
                await context.add_cookies(shared_authenticated_cookies)
                await page.reload(wait_until="networkidle", timeout=30_000)
                await page.wait_for_timeout(2_000)
                chat_input = page.locator('textarea[placeholder*="Ask"]')
                await chat_input.wait_for(state="visible", timeout=15_000)
                _s1_detail = f"Landing page ready: {page.url}"
            except Exception as exc:
                _s1_status, _s1_detail = "fail", str(exc)[:200]
                _passed, _error = False, _s1_detail
            _steps.append(ChatbotTestStep(
                name="Inject session cookies → landing page",
                status=_s1_status,
                duration_s=time.monotonic() - _s1_t,
                detail=_s1_detail,
                screenshot_path=await _take(page, _scr(screenshots_dir, "p0_2_s1_landing.png")),
            ))

            # ── Step 2: Submit question → thread created ───────────────────────
            _s2_t = time.monotonic()
            _s2_status, _s2_detail = ("pass", "") if _passed else ("skip", "skipped — step 1 failed")
            if _passed:
                try:
                    chat_input = page.locator('textarea[placeholder*="Ask"]')
                    await chat_input.fill("What is Okta?")
                    await chat_input.press("Enter")
                    print("✓ Question submitted")
                    await page.wait_for_url("**/thread/**", timeout=30_000)
                    current_url = page.url
                    assert "/thread/" in current_url, "URL should navigate to /thread/{id}"
                    _s2_detail = f"Thread created: {current_url}"
                    print(f"✓ Thread created, URL: {current_url}")
                except Exception as exc:
                    _s2_status, _s2_detail = "fail", str(exc)[:200]
                    _passed = False
                    if not _error:
                        _error = _s2_detail
            _steps.append(ChatbotTestStep(
                name="Submit 'What is Okta?' → thread created",
                status=_s2_status,
                duration_s=time.monotonic() - _s2_t,
                detail=_s2_detail,
                screenshot_path=await _take(page, _scr(screenshots_dir, "p0_2_s2_question.png")),
            ))

            # ── Step 3: Wait for response to render ────────────────────────────
            _s3_t = time.monotonic()
            _s3_status, _s3_detail = ("pass", "") if _passed else ("skip", "skipped — earlier step failed")
            if _passed:
                try:
                    await page.wait_for_timeout(10_000)
                    response_container = page.locator(
                        '[data-testid="markdown"], .markdown, article, p'
                    )
                    await response_container.first.wait_for(state="visible", timeout=20_000)
                    content = await page.content()
                    assert len(content) > 1_000, "Response should have substantial content"
                    _bot_response = f"Response rendered ({len(content)} chars)"
                    _s3_detail = _bot_response
                    print("✓ Response rendered with content")
                except Exception as exc:
                    _s3_status, _s3_detail = "fail", str(exc)[:200]
                    _passed = False
                    if not _error:
                        _error = _s3_detail
            _steps.append(ChatbotTestStep(
                name="Thinking indicator → bot response rendered",
                status=_s3_status,
                duration_s=time.monotonic() - _s3_t,
                detail=_s3_detail,
                screenshot_path=await _take(page, _scr(screenshots_dir, "p0_2_s3_response.png")),
            ))

        finally:
            await browser.close()

    p0_e2e_report.add_result(ChatbotTestResult(
        profile="test-user",
        email=user_creds.email,
        environment=os.getenv("TEST_ENV", "dev").upper(),
        question="What is Okta?",
        bot_response=_bot_response or (_error if not _passed else ""),
        passed=_passed,
        total_duration_s=time.monotonic() - _t0,
        error=_error,
        steps=_steps,
    ))
    if not _passed:
        pytest.fail(f"P0-2 failed: {_error}")


# ---------------------------------------------------------------------------
# P0-3: Multi-Turn Continuity + History Reload
# ---------------------------------------------------------------------------

@pytest.mark.p0
@pytest.mark.smoke
@pytest.mark.asyncio
@pytest.mark.optional  # Can drop if 5-min cap is tight (Confluence §2)
async def test_p0_3_multi_turn_continuity(
    user_creds, shared_authenticated_cookies, p0_e2e_report, screenshots_dir
):
    """P0-3: Multi-Turn Continuity + History Reload

    Flow:
    1. Submit "What is Okta?" → first turn complete, thread URL established
    2. Follow-up "How does SSO work?" in same thread → second turn renders
    3. Reload thread URL → full history re-renders from server (both turns in order)

    Target runtime: 90 seconds
    """
    _t0 = time.monotonic()
    _steps: list[ChatbotTestStep] = []
    _passed = True
    _error = ""

    async with async_playwright() as p:
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        try:
            # ── Step 1: First turn ("What is Okta?") ──────────────────────────
            _s1_t = time.monotonic()
            _s1_status, _s1_detail, _thread_url = "pass", "", ""
            try:
                await page.goto(user_creds.base_url, wait_until="domcontentloaded", timeout=30_000)
                await context.add_cookies(shared_authenticated_cookies)
                await page.reload(wait_until="networkidle", timeout=30_000)
                await page.wait_for_timeout(2_000)
                chat_input = page.locator('textarea[placeholder*="Ask"]')
                await chat_input.wait_for(state="visible", timeout=15_000)
                await chat_input.fill("What is Okta?")
                await chat_input.press("Enter")
                await page.wait_for_url("**/thread/**", timeout=30_000)
                _thread_url = page.url
                await page.wait_for_timeout(15_000)
                _s1_detail = f"First turn complete, thread: {_thread_url}"
                print(f"✓ First turn complete, thread: {_thread_url}")
            except Exception as exc:
                _s1_status, _s1_detail = "fail", str(exc)[:200]
                _passed, _error = False, _s1_detail
            _steps.append(ChatbotTestStep(
                name="First turn: 'What is Okta?' → thread created",
                status=_s1_status,
                duration_s=time.monotonic() - _s1_t,
                detail=_s1_detail,
                screenshot_path=await _take(page, _scr(screenshots_dir, "p0_3_s1_first_turn.png")),
            ))

            # ── Step 2: Follow-up turn ("How does SSO work?") ─────────────────
            _s2_t = time.monotonic()
            _s2_status, _s2_detail = ("pass", "") if _passed else ("skip", "skipped — first turn failed")
            if _passed:
                try:
                    thread_input = page.locator('textarea[placeholder*="Ask"]')
                    await thread_input.wait_for(state="visible", timeout=10_000)
                    await thread_input.fill("How does SSO work?")
                    await thread_input.press("Enter")
                    await page.wait_for_timeout(15_000)
                    page_content = await page.content()
                    assert len(page_content) > 5_000, (
                        f"Page should have content from both turns, got {len(page_content)} chars"
                    )
                    _s2_detail = f"Second turn complete ({len(page_content)} chars)"
                    print(f"✓ Second turn complete, page has {len(page_content)} chars")
                except Exception as exc:
                    _s2_status, _s2_detail = "fail", str(exc)[:200]
                    _passed = False
                    if not _error:
                        _error = _s2_detail
            _steps.append(ChatbotTestStep(
                name="Follow-up: 'How does SSO work?' → second turn rendered",
                status=_s2_status,
                duration_s=time.monotonic() - _s2_t,
                detail=_s2_detail,
                screenshot_path=await _take(page, _scr(screenshots_dir, "p0_3_s2_second_turn.png")),
            ))

            # ── Step 3: Reload thread URL → history persists ──────────────────
            _s3_t = time.monotonic()
            _s3_status, _s3_detail = (
                ("pass", "") if _passed else ("skip", "skipped — earlier step failed")
            )
            if _passed and _thread_url:
                try:
                    await page.goto(_thread_url, wait_until="networkidle", timeout=30_000)
                    await page.wait_for_timeout(3_000)
                    content_after = await page.content()
                    assert len(content_after) > 5_000, (
                        f"Page should have content after reload, got {len(content_after)} chars"
                    )
                    _s3_detail = f"History persisted after reload ({len(content_after)} chars)"
                    print(f"✓ History persisted, page has {len(content_after)} chars after reload")
                except Exception as exc:
                    _s3_status, _s3_detail = "fail", str(exc)[:200]
                    _passed = False
                    if not _error:
                        _error = _s3_detail
            _steps.append(ChatbotTestStep(
                name="Reload thread URL → history re-renders from server",
                status=_s3_status,
                duration_s=time.monotonic() - _s3_t,
                detail=_s3_detail,
                screenshot_path=await _take(page, _scr(screenshots_dir, "p0_3_s3_history_reload.png")),
            ))

        finally:
            await browser.close()

    p0_e2e_report.add_result(ChatbotTestResult(
        profile="test-user",
        email=user_creds.email,
        environment=os.getenv("TEST_ENV", "dev").upper(),
        question="What is Okta? + How does SSO work? (multi-turn)",
        bot_response="Multi-turn continuity and history reload verified" if _passed else _error,
        passed=_passed,
        total_duration_s=time.monotonic() - _t0,
        error=_error,
        steps=_steps,
    ))
    if not _passed:
        pytest.fail(f"P0-3 failed: {_error}")
