"""Fixtures for the okta-one-web-ui-logged-in UI tests (shared test user, read-only).

The run loads only this conftest (--confcutdir). Run it from the QA repo root so that
`bot_tests` is importable. Credentials are read from AWS Secrets Manager only when a
test needs a logged-in session, and are never printed.
"""
import os
import re
from pathlib import Path

import pytest
import pytest_asyncio
from playwright.async_api import async_playwright

INTAKE_ID = "okta-one-web-ui-logged-in"
BASE_URL_ENV = "OKTA_ONE_WEB_BASE_URL"
DEFAULT_BASE_URL = "https://one.uat.atko.ai"
# SECRET_NAME_LOCATOR selects the credentials secret, as in the rest of this repo.
SECRET_ENV = "SECRET_NAME_LOCATOR"
DEFAULT_SECRET_NAME = "Okta_One_UAT_Credentials"
# Set UI_TESTS_NO_SANDBOX=1 only when running inside Okta's sbx0 sandbox.
NO_SANDBOX_ENV = "UI_TESTS_NO_SANDBOX"
DEFAULT_TIMEOUT_MS = 30_000
SESSION_COOKIE = "okta1_session"

# Cookies the app sets itself once the Welcome and Dex-on-Slack modals have been seen.
# Tests open pages with these by default so a modal never blocks a click.
MODALS_SEEN = {"isFirstTimeLoggingIn": "false", "hasSeenDexOnSlackModal": "true"}

# tests/generated/<intake_id>/conftest.py -> repo root is three levels up.
REPORT_DIR = Path(__file__).resolve().parents[3] / "reports" / "test-gen" / INTAKE_ID


@pytest.fixture(scope="session")
def app_url() -> str:
    return os.environ.get(BASE_URL_ENV, DEFAULT_BASE_URL).rstrip("/")


@pytest.fixture(scope="session")
def credentials() -> tuple[str, str]:
    """Load the shared test user's email and password from AWS Secrets Manager."""
    secret_name = os.environ.get(SECRET_ENV) or DEFAULT_SECRET_NAME
    try:
        from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

        SecretManagerHelper.load_secrets_to_env([secret_name])
    except Exception as exc:
        pytest.skip(
            f"Could not load secret '{secret_name}' from AWS Secrets Manager "
            f"({type(exc).__name__}: {str(exc)[:200]}). Run 'aws sso login' for your "
            "profile and check AWS_PROFILE / AwsSSOProfileName."
        )
    email = os.environ.get("TEST_USER_EMAIL", "")
    password = os.environ.get("TEST_USER_PASSWORD", "")
    if not email or not password:
        pytest.skip(f"Secret '{secret_name}' does not define TEST_USER_EMAIL and TEST_USER_PASSWORD.")
    return email, password


@pytest.fixture(scope="session")
def _no_self_healing():
    """Make the QA repo's login page object fail on a missing element instead of calling an LLM.

    login_page imports `resolve_locator` by name, so the name is replaced in that module
    with a wrapper that always passes heal=False, and restored at the end of the session.
    """
    from bot_tests.okta_one.ui_tests.pages import login_page

    original = login_page.resolve_locator

    def resolve_without_healing(*args, **kwargs):
        kwargs["heal"] = False
        return original(*args, **kwargs)

    login_page.resolve_locator = resolve_without_healing
    yield
    login_page.resolve_locator = original


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def session_cookie(credentials, app_url, _no_self_healing) -> dict:
    """Log in once with the QA repo's helper and return only the okta1_session cookie."""
    from bot_tests.okta_one.ui_tests.auto_login_helper import SessionCookieManager

    email, password = credentials
    cookies = await SessionCookieManager.get_authenticated_cookies(
        email=email, password=password, base_url=f"{app_url}/"
    )
    matches = [c for c in cookies if c["name"] == SESSION_COOKIE]
    assert matches, f"Login finished without a {SESSION_COOKIE} cookie"
    return matches[0]


# loop_scope="session": every async fixture and test shares one event loop, so the
# browser started here can be reused by the tests.
@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def browser():
    launch_args = ["--no-sandbox"] if os.environ.get(NO_SANDBOX_ENV) else []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True, args=launch_args)
        yield browser
        await browser.close()


@pytest_asyncio.fixture(loop_scope="session")
async def new_page(browser, session_cookie, app_url, request, record_property):
    """Return a function that opens a logged-in page, with the given extra cookies set.

    Each call uses its own browser context, so cookies never leak between tests.
    """
    opened = []

    async def open_page(extra_cookies: dict | None = None):
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        cookies = [session_cookie] + [
            {"name": name, "value": value, "url": app_url}
            for name, value in (extra_cookies or {}).items()
        ]
        await context.add_cookies(cookies)
        page = await context.new_page()
        page.set_default_timeout(DEFAULT_TIMEOUT_MS)
        opened.append((context, page))
        return page

    try:
        yield open_page
    finally:
        if opened:
            last_page = opened[-1][1]
            if last_page.url != "about:blank":
                name = re.sub(r"[^A-Za-z0-9_.-]+", "_", request.node.name)
                relative_path = f"screenshots/{name}.png"
                (REPORT_DIR / "screenshots").mkdir(parents=True, exist_ok=True)
                await last_page.screenshot(path=str(REPORT_DIR / relative_path), full_page=True)
                record_property("screenshot", relative_path)
        for context, _ in opened:
            await context.close()


@pytest_asyncio.fixture(loop_scope="session")
async def page(new_page):
    """A logged-in page with both modals already seen, so nothing covers the app."""
    return await new_page(MODALS_SEEN)
