"""pytest fixtures for testing Okta One chat and Okta One Studio (UI + API).

Auto-loaded wherever tdi-ai-testing is installed (pytest11 entry point ``tdi_fixtures``).
With ``PYTEST_DISABLE_PLUGIN_AUTOLOAD=1``, load it explicitly: ``-p tdi_ai_testing.pytest_fixtures``.

Environment (names only):
  TEST_ENV                 dev | uat | prod (default dev) — picks hosts and secrets
  OKTA_ONE_SECRET_NAME     override for Okta_One_<ENV>_Credentials
  STUDIO_SECRET_NAME       override for Okta_One_Studio_<ENV>_Credentials
  OKTA_ONE_WEB_BASE_URL / STUDIO_WEB_BASE_URL   override the app hosts
  PLAYWRIGHT_HEADLESS=0    show the browser
  TDI_SESSION_CACHE_DIR    reuse logged-in sessions across runs (see ui/session_cookies.py)

Async fixtures use the session event loop: run tests with
``-o asyncio_default_fixture_loop_scope=session -o asyncio_default_test_loop_scope=session``
(or ``pytestmark = pytest.mark.asyncio(loop_scope="session")``).

Fixtures:
  tdi_env, tdi_browser, tdi_context, tdi_page, tdi_screenshot
  okta_one_app, okta_one_credentials, okta_one_session, okta_one_session_cookies, okta_one_page,
  okta_one_client, okta_one_thread (creates a thread: data!)
  studio_app, studio_credentials, studio_session, studio_session_cookies, studio_page, studio_client

Missing credentials (no AWS session, no access) skip the test with the reason;
a failed login with valid credentials fails it.
"""

from __future__ import annotations

import asyncio
import os

import pytest
import pytest_asyncio

from tdi_ai_testing.aws.credentials import CredentialsUnavailable, load_test_credentials, project_secret_name
from tdi_ai_testing.sandbox import chromium_launch_args

_VIEWPORT = {"width": 1440, "height": 900}


# ── environment + credentials ──────────────────────────────────────────────────

@pytest.fixture(scope="session")
def tdi_env() -> str:
    return os.environ.get("TEST_ENV", "dev").lower()


def _login_credentials(project: str, env: str, override_var: str):
    from tdi_ai_testing.ui.okta_login import LoginCredentials

    secret = os.environ.get(override_var) or project_secret_name(project, env)
    try:
        values = load_test_credentials(secret)
    except CredentialsUnavailable as exc:
        pytest.skip(f"test credentials unavailable: {exc}")
    return LoginCredentials(values["TEST_USER_EMAIL"], values["TEST_USER_PASSWORD"])


@pytest.fixture(scope="session")
def okta_one_credentials(tdi_env):
    """LoginCredentials for the shared Okta One test user (secret Okta_One_<ENV>_Credentials)."""
    return _login_credentials("Okta_One", tdi_env, "OKTA_ONE_SECRET_NAME")


@pytest.fixture(scope="session")
def studio_credentials(tdi_env):
    """LoginCredentials for the Studio test user (secret Okta_One_Studio_<ENV>_Credentials)."""
    return _login_credentials("Okta_One_Studio", tdi_env, "STUDIO_SECRET_NAME")


@pytest.fixture(scope="session")
def okta_one_app(tdi_env):
    from tdi_ai_testing.ui.web_login import okta_one_chat
    return okta_one_chat(tdi_env)


@pytest.fixture(scope="session")
def studio_app(tdi_env):
    from tdi_ai_testing.ui.web_login import okta_one_studio
    return okta_one_studio(tdi_env)


@pytest.fixture
def tdi_screenshot(record_property, request):
    """``await tdi_screenshot(page, name)`` saves and records a screenshot (see reporting/playwright_capture.py)."""
    from tdi_ai_testing.reporting.playwright_capture import capture

    async def take(page, name: str, full_page: bool = True):
        return await capture(page, name, record_property=record_property, item=request.node, full_page=full_page)
    return take


# ── browser ────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def tdi_browser():
    """One headless Chromium for the session (``--no-sandbox`` added inside sbx0)."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=os.environ.get("PLAYWRIGHT_HEADLESS", "1") != "0",
                                          args=chromium_launch_args())
        try:
            yield browser
        finally:
            await browser.close()


@pytest_asyncio.fixture(loop_scope="session")
async def tdi_context(tdi_browser):
    """A fresh, logged-out browser context per test."""
    context = await tdi_browser.new_context(viewport=_VIEWPORT)
    try:
        yield context
    finally:
        await context.close()


@pytest_asyncio.fixture(loop_scope="session")
async def tdi_page(tdi_context):
    return await tdi_context.new_page()


def _browser_login(browser, app, credentials):
    async def login() -> list:
        from tdi_ai_testing.ui.web_login import okta_web_login

        context = await browser.new_context(viewport=_VIEWPORT)
        try:
            await okta_web_login(await context.new_page(), app, credentials)
            return await context.cookies()
        finally:
            await context.close()
    return login


async def _logged_in_page(browser, app, cookies):
    from tdi_ai_testing.ui.session_cookies import inject_cookies

    context = await browser.new_context(viewport=_VIEWPORT)
    try:
        await inject_cookies(context, cookies)
        page = await context.new_page()
        await page.goto(app.url("/"), wait_until="domcontentloaded", timeout=60_000)
    except Exception:
        await context.close()  # don't leak a browser context when setup fails
        raise
    return context, page


# ── Okta One chat ──────────────────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def okta_one_session(tdi_browser, okta_one_app, okta_one_credentials):
    """SessionCookieManager for the shared Okta One user: one real login per run, re-login if evicted."""
    from tdi_ai_testing.clients.okta_one import SESSION_COOKIE, OktaOneClient
    from tdi_ai_testing.ui.session_cookies import SessionCookieManager

    async def still_valid(cookies: list) -> bool:
        value = next((c["value"] for c in cookies if c["name"] == SESSION_COOKIE), "")
        return await asyncio.to_thread(OktaOneClient(okta_one_app.base_url, value).is_authenticated)

    return SessionCookieManager(okta_one_app, _browser_login(tdi_browser, okta_one_app, okta_one_credentials),
                                is_valid=still_valid)


@pytest_asyncio.fixture(loop_scope="session")
async def okta_one_session_cookies(okta_one_session):
    return await okta_one_session.get_cookies()


@pytest_asyncio.fixture(loop_scope="session")
async def okta_one_page(tdi_browser, okta_one_app, okta_one_session_cookies):
    """A fresh context logged in as the shared Okta One user, opened on the landing page. Never logs out."""
    context, page = await _logged_in_page(tdi_browser, okta_one_app, okta_one_session_cookies)
    try:
        yield page
    finally:
        await context.close()


@pytest.fixture(scope="session")
def okta_one_client(okta_one_app, okta_one_credentials):
    """OktaOneClient with a browserless session (re-logs in once on a 401)."""
    from tdi_ai_testing.auth.okta_oidc_cookie import BrowserlessLoginError, redirect_flow_session_cookie
    from tdi_ai_testing.clients.okta_one import SESSION_COOKIE, OktaOneClient

    def fresh_cookie() -> dict:
        return redirect_flow_session_cookie(okta_one_app.url("/api/auth/login"), SESSION_COOKIE,
                                            okta_one_credentials.email, okta_one_credentials.password)

    def refresh() -> dict:
        try:
            return fresh_cookie()
        except BrowserlessLoginError:
            return {}

    try:
        cookie = fresh_cookie()
    except BrowserlessLoginError as exc:
        pytest.fail(f"Okta One browserless login failed: {exc}")
    return OktaOneClient(okta_one_app.base_url, cookie, refresh_cookie_fn=refresh)


@pytest.fixture
def okta_one_thread(okta_one_client) -> str:
    """A new conversation thread id. Creates data in the environment: use only where a test needs it."""
    return okta_one_client.create_thread()


# ── Studio ─────────────────────────────────────────────────────────────────────

def _studio_cookie(app, credentials) -> dict:
    from tdi_ai_testing.auth.okta_oidc_cookie import authjs_session_cookie
    return authjs_session_cookie(app.base_url, credentials.email, credentials.password,
                                 cookie_name=app.session_cookie)


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def studio_session(tdi_browser, studio_app, studio_credentials):
    """SessionCookieManager for Studio: browserless NextAuth login, falling back to a browser login."""
    from tdi_ai_testing.auth.okta_oidc_cookie import BrowserlessLoginError
    from tdi_ai_testing.ui.session_cookies import SessionCookieManager, cookie_dict

    browser_login = _browser_login(tdi_browser, studio_app, studio_credentials)

    async def login() -> list:
        try:
            parts = await asyncio.to_thread(_studio_cookie, studio_app, studio_credentials)
            return [cookie_dict(name, value, studio_app.base_url) for name, value in parts.items()]
        except BrowserlessLoginError:
            return await browser_login()

    async def still_valid(cookies: list) -> bool:
        from tdi_ai_testing.clients.studio import StudioClient

        parts = {c["name"]: c["value"] for c in cookies
                 if c["name"] == studio_app.session_cookie
                 or c["name"].startswith(studio_app.session_cookie + ".")}
        client = StudioClient(studio_app.base_url, parts, cookie_name=studio_app.session_cookie)
        try:
            return await asyncio.to_thread(client.is_authenticated)
        finally:
            client.session.close()

    return SessionCookieManager(studio_app, login, is_valid=still_valid)


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def studio_session_cookies(studio_session):
    return await studio_session.get_cookies()


@pytest_asyncio.fixture(loop_scope="session")
async def studio_page(tdi_browser, studio_app, studio_session_cookies):
    """A fresh context logged in to Studio, opened on its home page."""
    context, page = await _logged_in_page(tdi_browser, studio_app, studio_session_cookies)
    try:
        yield page
    finally:
        await context.close()


@pytest.fixture(scope="session")
def studio_client(studio_app, studio_credentials):
    """StudioClient with a browserless NextAuth session (re-logs in once on a 401)."""
    from tdi_ai_testing.auth.okta_oidc_cookie import BrowserlessLoginError
    from tdi_ai_testing.clients.studio import StudioClient

    def refresh() -> dict:
        try:
            return _studio_cookie(studio_app, studio_credentials)
        except BrowserlessLoginError:
            return {}

    try:
        cookie = _studio_cookie(studio_app, studio_credentials)
    except BrowserlessLoginError as exc:
        pytest.fail(f"Studio browserless login failed: {exc}")
    return StudioClient(studio_app.base_url, cookie, refresh_cookie_fn=refresh,
                        cookie_name=studio_app.session_cookie)
