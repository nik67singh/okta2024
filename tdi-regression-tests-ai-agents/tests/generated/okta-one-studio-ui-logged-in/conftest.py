"""Fixtures for the okta-one-studio-ui-logged-in UI tests (shared test user, read-only).

The run loads only this conftest (--confcutdir). Run it from the QA repo root so that
`bot_tests` is importable. Credentials are read from AWS Secrets Manager and are never
printed. Auth and infrastructure problems skip with a reason, as in the QA repo's other
Studio suite; a missing page element fails.
"""
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import pytest
import pytest_asyncio
from playwright.async_api import async_playwright

INTAKE_ID = "okta-one-studio-ui-logged-in"
BASE_URL_ENV = "OKTA_ONE_STUDIO_BASE_URL"
DEFAULT_BASE_URL = "https://studio.one.uat.atko.ai"
# SECRET_NAME_LOCATOR selects the credentials secret, as in the rest of this repo.
SECRET_ENV = "SECRET_NAME_LOCATOR"
DEFAULT_SECRET_NAME = "Okta_One_Studio_UAT_Credentials"
# Set UI_TESTS_NO_SANDBOX=1 only when running inside Okta's sbx0 sandbox.
NO_SANDBOX_ENV = "UI_TESTS_NO_SANDBOX"
DEFAULT_TIMEOUT_MS = 30_000

# tests/generated/<intake_id>/conftest.py -> repo root is three levels up.
REPORT_DIR = Path(__file__).resolve().parents[3] / "reports" / "test-gen" / INTAKE_ID


@pytest.fixture(scope="session")
def app_url() -> str:
    return os.environ.get(BASE_URL_ENV, DEFAULT_BASE_URL).rstrip("/")


@pytest.fixture(scope="session")
def session_cookie(app_url) -> dict:
    """Log in once with the QA repo's browserless helper and return the Studio session cookie."""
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
    if not os.environ.get("TEST_USER_EMAIL") or not os.environ.get("TEST_USER_PASSWORD"):
        pytest.skip(f"Secret '{secret_name}' does not define TEST_USER_EMAIL and TEST_USER_PASSWORD.")

    # Set after the secret is loaded: the helper reads STUDIO_BASE_URL / BASE_URL, and a
    # secret key with either name would otherwise point the login at another environment.
    os.environ["STUDIO_BASE_URL"] = app_url

    from bot_tests.okta_one_studio.auth import get_session_cookie

    name, value = get_session_cookie()
    if not value:
        pytest.skip(
            "Could not obtain a Studio session cookie from the browserless NextAuth + Okta login. "
            "Likely causes: the shared user needs MFA, or the secret holds wrong credentials. "
            "See the '[studio-auth]' lines in the output."
        )
    # __Secure- cookies are only accepted over HTTPS, httpOnly, with matching attributes.
    return {
        "name": name,
        "value": value,
        "domain": urlparse(app_url).netloc,
        "path": "/",
        "httpOnly": True,
        "secure": True,
        "sameSite": "Lax",
    }


# loop_scope="session": every async fixture and test shares one event loop, so the
# browser started here can be reused by the tests.
@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def browser():
    launch_args = ["--no-sandbox"] if os.environ.get(NO_SANDBOX_ENV) else []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True, args=launch_args)
        yield browser
        await browser.close()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def verified_session(browser, session_cookie, app_url):
    """Check once that Studio accepts the cookie. Unauthenticated requests go to /signin."""
    context = await browser.new_context()
    try:
        await context.add_cookies([session_cookie])
        page = await context.new_page()
        await page.goto(app_url, wait_until="domcontentloaded", timeout=60_000)
        if urlparse(page.url).path == "/signin":
            pytest.skip(
                "Studio redirected the injected session cookie to /signin: the cookie was "
                "rejected or has expired."
            )
    finally:
        await context.close()


@pytest_asyncio.fixture(loop_scope="session")
async def page(browser, session_cookie, verified_session, request, record_property):
    context = await browser.new_context(viewport={"width": 1920, "height": 1080})
    await context.add_cookies([session_cookie])
    page = await context.new_page()
    page.set_default_timeout(DEFAULT_TIMEOUT_MS)
    try:
        yield page
    finally:
        if page.url != "about:blank":
            name = re.sub(r"[^A-Za-z0-9_.-]+", "_", request.node.name)
            relative_path = f"screenshots/{name}.png"
            (REPORT_DIR / "screenshots").mkdir(parents=True, exist_ok=True)
            await page.screenshot(path=str(REPORT_DIR / relative_path), full_page=True)
            record_property("screenshot", relative_path)
        await context.close()
