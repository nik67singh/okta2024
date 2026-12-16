"""Fixtures for the okta-one-web-ui-logged-out UI tests.

The run loads only this conftest (--confcutdir), so nothing here reads secrets or
touches anything except the app under test.
"""
import os
import re
from pathlib import Path

import pytest
import pytest_asyncio
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

INTAKE_ID = "okta-one-web-ui-logged-out"
BASE_URL_ENV = "OKTA_ONE_WEB_BASE_URL"
DEFAULT_BASE_URL = "https://one.uat.atko.ai"
# Set UI_TESTS_NO_SANDBOX=1 only when running inside Okta's sbx0 sandbox.
NO_SANDBOX_ENV = "UI_TESTS_NO_SANDBOX"
DEFAULT_TIMEOUT_MS = 30_000

# tests/generated/<intake_id>/conftest.py -> repo root is three levels up.
REPORT_DIR = Path(__file__).resolve().parents[3] / "reports" / "test-gen" / INTAKE_ID


@pytest.fixture(scope="session")
def app_url() -> str:
    return os.environ.get(BASE_URL_ENV, DEFAULT_BASE_URL).rstrip("/")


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
async def page(browser, request, record_property):
    # A fresh context per test means no cookies or storage carry over between tests.
    context = await browser.new_context()
    page = await context.new_page()
    page.set_default_timeout(DEFAULT_TIMEOUT_MS)
    try:
        yield page
    finally:
        # Tests that only use the request API never open a page, so there is nothing to capture.
        if page.url != "about:blank":
            name = re.sub(r"[^A-Za-z0-9_.-]+", "_", request.node.name)
            relative_path = f"screenshots/{name}.png"
            (REPORT_DIR / "screenshots").mkdir(parents=True, exist_ok=True)
            try:
                await page.screenshot(path=str(REPORT_DIR / relative_path), full_page=True, timeout=10_000)
                record_property("screenshot", relative_path)
            except PlaywrightError:
                # A screenshot problem (a raw SVG document can hang one) must not fail the test.
                pass
        await context.close()
