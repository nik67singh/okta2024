"""Generated from intake 'okta-one-api-uat' (drafted Ticket 1) by /tdi-test-gen:generate-tests.

LIVE UI tests against the okta-one chat web app in UAT (Playwright, headless).
Only run after confirming. Logged-out tests (REQ-12..15) need no credentials.
Logged-in tests (REQ-16..20) use the shared UAT test user through the
tdi-ai-testing fixtures and need your own `aws sso login` first. REQ-20 does one extra
fresh login and logs that session out. It runs last, and never in parallel.
Expected strings are transcribed from the okta-one frontend source (main).
Run with the command recorded in reports/test-gen/okta-one-api-uat/blueprint.md.
Edits are overwritten by the next run.
"""
import re
from urllib.parse import parse_qs, urlparse

import pytest

from tdi_ai_testing.ui import okta_one_chat, okta_web_login

pytestmark = pytest.mark.asyncio(loop_scope="session")

APP = okta_one_chat("uat")  # host from OKTA_ONE_WEB_BASE_URL if set, else one.uat.atko.ai
BASE_URL = APP.base_url
APP_HOST = APP.host
SESSION_COOKIE = APP.session_cookie

TIMEOUT = 30_000

# Expected values copied from the intake.
LOGIN_ERRORS = {
    "server_error": "We're having a little trouble on our end. Mind giving it another shot?",
    "missing_params": "Oops! Something went wrong during login. Please try starting over.",
    "tdi-test-gen-unknown": "We hit an unexpected snag. Please try again or contact support if it keeps happening.",
}
HEADING = re.compile(r"^Good (morning|afternoon|evening), \S+")
TAGLINE = "I'm Dex. Ready when you are!"
PLACEHOLDER = "Ask anything across IT, People, Travel, Expense…"
SUGGESTIONS = ["What are my options for live IT support?", "What is the Okta Voice survey?", "Help with 2027 Open Enrollment"]
FOOTER = "Okta One is AI-powered."


def path_of(pg):
    return urlparse(pg.url).path


async def session_cookie(ctx):
    return [c for c in await ctx.cookies() if c["name"] == SESSION_COOKIE and c["value"]]


async def wait_for_login_page(pg):
    await pg.wait_for_url(lambda url: urlparse(url).hostname == APP_HOST and urlparse(url).path == "/login", timeout=TIMEOUT)


# ---------------------------------------------------------------- logged out


# REQ-12: login error messages.
@pytest.mark.parametrize(
    "error, message",
    list(LOGIN_ERRORS.items()),
    ids=["REQ-12-server_error", "REQ-12-missing_params", "REQ-12-unknown"],
)
async def test_req12_login_error_message(tdi_page, tdi_screenshot, error, message):
    try:
        await tdi_page.goto(f"{BASE_URL}/login?error={error}", wait_until="domcontentloaded", timeout=60_000)
        await tdi_page.get_by_text(message, exact=True).wait_for(state="visible", timeout=TIMEOUT)
        await tdi_page.get_by_role("button", name="Continue with Okta").wait_for(state="visible", timeout=TIMEOUT)
    finally:
        await tdi_screenshot(tdi_page, f"REQ-12-{error}")


# REQ-13: callback without params ends on the missing_params error.
async def test_req13_callback_without_params(tdi_page, tdi_screenshot):
    try:
        await tdi_page.goto(f"{BASE_URL}/api/auth/callback", wait_until="domcontentloaded", timeout=60_000)
        await wait_for_login_page(tdi_page)
        assert parse_qs(urlparse(tdi_page.url).query).get("error") == ["missing_params"], tdi_page.url
        await tdi_page.get_by_text(LOGIN_ERRORS["missing_params"], exact=True).wait_for(state="visible", timeout=TIMEOUT)
    finally:
        await tdi_screenshot(tdi_page, "REQ-13-callback")


# REQ-14: 'Continue with Okta' hands off to the Okta-hosted sign-in page.
async def test_req14_continue_with_okta_reaches_okta_sign_in(tdi_page, tdi_screenshot):
    try:
        await tdi_page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded", timeout=60_000)
        button = tdi_page.get_by_role("button", name="Continue with Okta")
        await button.wait_for(state="visible", timeout=TIMEOUT)  # missing button -> TimeoutError -> fail
        await button.click()
        await tdi_page.wait_for_url(lambda url: urlparse(url).hostname not in (APP_HOST, None), timeout=TIMEOUT)
        host = urlparse(tdi_page.url).hostname or ""
        assert host.endswith((".okta.com", ".oktapreview.com")), f"not an Okta host: {host}"
        await tdi_page.locator("input[name='identifier']").wait_for(state="visible", timeout=TIMEOUT)
    finally:
        await tdi_screenshot(tdi_page, "REQ-14-okta-hand-off")


# REQ-15: a tampered session cookie sends the user back to /login and is cleared.
async def test_req15_tampered_session_returns_to_login(tdi_context, tdi_page, tdi_screenshot):
    await tdi_context.add_cookies([{
        "name": SESSION_COOKIE, "value": "tdi-test-gen-tampered", "domain": APP_HOST, "path": "/",
        "secure": True, "httpOnly": True, "sameSite": "Lax",
    }])
    try:
        await tdi_page.goto(f"{BASE_URL}/", wait_until="domcontentloaded", timeout=60_000)
        await wait_for_login_page(tdi_page)
        assert await session_cookie(tdi_context) == [], "okta1_session cookie still present after the 401"
    finally:
        await tdi_screenshot(tdi_page, "REQ-15-tampered-session")


# ---------------------------------------------------------------- logged in (shared session)


# REQ-16: landing page content after login.
async def test_req16_landing_page_after_login(authed_page, tdi_screenshot):
    pg = authed_page
    try:
        await pg.get_by_role("heading", name=HEADING).wait_for(state="visible", timeout=TIMEOUT)
        await pg.get_by_text(TAGLINE, exact=True).wait_for(state="visible", timeout=TIMEOUT)
        prompt = pg.get_by_placeholder(PLACEHOLDER)
        await prompt.wait_for(state="visible", timeout=TIMEOUT)
        for suggestion in SUGGESTIONS:
            await pg.get_by_role("button", name=suggestion).wait_for(state="visible", timeout=TIMEOUT)
        await pg.get_by_text(FOOTER, exact=True).wait_for(state="visible", timeout=TIMEOUT)
        await pg.get_by_role("link", name="Learn more").wait_for(state="visible", timeout=TIMEOUT)

        submit = pg.locator("button[type='submit']")
        assert await submit.count() == 0, "a submit button is shown before any text is typed"
        await prompt.fill("hello")  # typed, never submitted
        await submit.first.wait_for(state="visible", timeout=TIMEOUT)
        await prompt.fill("")
    finally:
        await tdi_screenshot(pg, "REQ-16-landing")


# REQ-17: the account menu opens and offers 'Log out' (not clicked).
async def test_req17_account_menu_offers_log_out(authed_page, tdi_screenshot):
    pg = authed_page
    try:
        menu_button = pg.get_by_role("button", name="Account options")
        await menu_button.wait_for(state="visible", timeout=TIMEOUT)
        assert await menu_button.get_attribute("aria-expanded") == "false"
        await menu_button.click()
        await pg.get_by_role("menu").get_by_role("menuitem", name="Log out").wait_for(state="visible", timeout=TIMEOUT)
        assert await menu_button.get_attribute("aria-expanded") == "true"
    finally:
        await tdi_screenshot(pg, "REQ-17-account-menu")
        await pg.keyboard.press("Escape")


# REQ-18: sidebar navigation to Connect Tools and My Tickets.
@pytest.mark.parametrize(
    "label, path",
    [("Connect Tools", "/connectors"), ("My Tickets", "/tickets")],
    ids=["REQ-18-connect-tools", "REQ-18-my-tickets"],
)
async def test_req18_sidebar_navigation(authed_page, tdi_screenshot, label, path):
    pg = authed_page
    try:
        await pg.get_by_text(label, exact=True).filter(visible=True).first.click()
        await pg.wait_for_url(lambda url: urlparse(url).path == path, timeout=TIMEOUT)
        if path == "/connectors":
            await pg.get_by_text(re.compile(r"^Your apps \(\d+\)$")).wait_for(state="visible", timeout=TIMEOUT)
        else:
            await pg.get_by_role("heading", name="My Tickets").wait_for(state="visible", timeout=TIMEOUT)
    finally:
        await tdi_screenshot(pg, f"REQ-18-{path.strip('/')}")


# REQ-19: the sidebar shows the logged-in user's email.
async def test_req19_sidebar_shows_user_email(authed_page, tdi_screenshot, okta_one_credentials):
    pg = authed_page
    email = okta_one_credentials.email
    try:
        found = await pg.get_by_text(email, exact=True).filter(visible=True).count()
        assert found >= 1, "the test user's email is not shown in the sidebar"
    finally:
        await tdi_screenshot(pg, "REQ-19-sidebar-email")


# ---------------------------------------------------------------- logout (dedicated login, runs last)


# REQ-20: log out from a dedicated session; the old cookie stops working.
async def test_req20_logout_revokes_the_session(tdi_browser, okta_one_app, okta_one_credentials, tdi_screenshot, dismiss_welcome_modals):
    ctx = await tdi_browser.new_context(viewport={"width": 1440, "height": 900})
    pg = await ctx.new_page()
    reuse_ctx = None
    try:
        await okta_web_login(pg, okta_one_app, okta_one_credentials)
        await dismiss_welcome_modals(pg)
        old_cookies = await session_cookie(ctx)
        assert old_cookies, "no okta1_session cookie after the dedicated login"

        await pg.get_by_role("button", name="Account options").click()
        await pg.get_by_role("menuitem", name="Log out").click()
        await wait_for_login_page(pg)
        assert await session_cookie(ctx) == [], "okta1_session cookie still present after Log out"

        reuse_ctx = await tdi_browser.new_context()
        await reuse_ctx.add_cookies(old_cookies)
        reuse_page = await reuse_ctx.new_page()
        await reuse_page.goto(f"{BASE_URL}/", wait_until="domcontentloaded", timeout=60_000)
        await wait_for_login_page(reuse_page)
    finally:
        await tdi_screenshot(pg, "REQ-20-after-logout")
        if reuse_ctx:
            await reuse_ctx.close()
        await ctx.close()
