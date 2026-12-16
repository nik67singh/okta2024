"""UI test configuration for Okta One bot.

Screenshots and errors are reported via the shared card layout in
bot_tests/okta_one/_reporting.py (the same one security/servicenow_tests/the
root integration suite use) — see the pytest_runtest_makereport hook below for
how the auto-captured screenshot gets attached to each test's card.

Unlike security/conftest.py (which just relies on bot_tests/okta_one/conftest.py's
copy of that hook via conftest inheritance), this suite calls
_reporting.record_result() directly: this directory's own pytest.ini makes it the
nearest ini file, so pytest pins rootdir/confcutdir here and never loads the
parent conftest at all — confirmed by checking sys.modules after a scoped
collection run. servicenow_tests has the same local-pytest.ini situation.

Usage:
    pytest bot_tests/okta_one/ui_tests/ -v -s
    PLAYWRIGHT_HEADLESS=0 pytest bot_tests/okta_one/ui_tests/ -v -s
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
import pytest_asyncio

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
from bot_tests.okta_one import _reporting
from bot_tests.okta_one._reporting import record_result, write_report


_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots"
_SUCCESS_SCREENSHOT_DIR = _SCREENSHOT_DIR / "success"
_FAILURE_SCREENSHOT_DIR = _SCREENSHOT_DIR / "failures"

_ENV = os.getenv("TEST_ENV", "dev").upper()
_SECRET_NAME = f"Okta_One_{_ENV}_Credentials"


@dataclass
class OktaOneCredentials:
    email: str
    password: str
    base_url: str

    @classmethod
    def from_env(cls) -> "OktaOneCredentials":
        return cls(
            email=os.getenv("TEST_USER_EMAIL", ""),
            password=os.getenv("TEST_USER_PASSWORD", ""),
            base_url=os.getenv("BASE_URL", "https://one.dev.atko.ai/"),
        )


@pytest.fixture(scope="session", autouse=True)
def _load_secrets():
    """Load Okta One credentials into env from AWS Secrets Manager."""
    SecretManagerHelper.load_secrets_to_env([_SECRET_NAME])


@pytest.fixture(scope="session")
def user_creds() -> OktaOneCredentials:
    """Okta One test account credentials (session-scoped for shared auth).

    Skips tests if credentials are unavailable rather than failing with KeyError.
    This ensures CI output is actionable when secrets are missing.
    """
    creds = OktaOneCredentials.from_env()

    missing_vars = []
    if not creds.email:
        missing_vars.append("TEST_USER_EMAIL")
    if not creds.password:
        missing_vars.append("TEST_USER_PASSWORD")

    if missing_vars:
        pytest.skip(
            f"❌ Missing credentials: {', '.join(missing_vars)}\n"
            f"\n"
            f"Options to fix:\n"
            f"  1. Set environment variables directly:\n"
            f"     export TEST_USER_EMAIL='your-email@okta.com'\n"
            f"     export TEST_USER_PASSWORD='your-password'\n"
            f"\n"
            f"  2. Ensure AWS Secrets Manager secret '{_SECRET_NAME}' exists with:\n"
            f"     - Key: TEST_USER_EMAIL\n"
            f"     - Key: TEST_USER_PASSWORD\n"
            f"\n"
            f"  3. Verify AWS profile has SecretsManager:GetSecretValue permission\n"
            f"     Current profile: {os.getenv('AWS_PROFILE', 'default')}"
        )

    return creds


@pytest.fixture(scope="session")
def base_url() -> str:
    return os.getenv("BASE_URL", "https://one.dev.atko.ai/")


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def shared_authenticated_cookies(user_creds):
    """Session-scoped fixture: Performs login ONCE and caches cookies for all tests.

    This fixture:
    - Performs automated login at the start of the test session
    - Caches cookies in memory and on disk
    - Provides cookies to all tests that request it
    - Skips if credentials are missing

    Use this for tests that DON'T need to test the login flow.
    """
    from bot_tests.okta_one.ui_tests.auto_login_helper import SessionCookieManager

    print("\n" + "=" * 70)
    print("🔐 Performing one-time login for session cookie sharing")
    print("=" * 70)

    cookies = await SessionCookieManager.get_authenticated_cookies(
        email=user_creds.email,
        password=user_creds.password,
        base_url=user_creds.base_url,
        force_refresh=False  # Use cache if available
    )

    print("=" * 70)
    print(f"✓ Session cookies ready - {len(cookies)} cookies available")
    print("=" * 70 + "\n")

    return cookies


@pytest_asyncio.fixture
async def browser_page(request):
    """One browser + context + page per test.

    Yields (context, page) — most tests only need `page`; tests that manage
    cookies directly (add_cookies/clear_cookies) use `context`.

    Usage:
        async def test_something(browser_page):
            context, page = browser_page
            await page.goto(base_url)
    """
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
        browser = await p.chromium.launch(headless=headless, slow_mo=int(os.getenv("PLAYWRIGHT_SLOW_MO", "0") or 0), args=["--start-maximized"])
        context = (
            await browser.new_context(viewport={"width": 1920, "height": 1080})
            if headless
            else await browser.new_context(no_viewport=True)
        )
        page = await context.new_page()
        try:
            yield context, page
        finally:
            await browser.close()


# Track current test node ID for auto-registration
_current_test_node_id = None

# Maps a test's node ID to the report row record_result() already appended to
# _reporting._RESULTS for it. Populated below in pytest_runtest_makereport at
# "call" time and read by _patched_browser_close at teardown time (see that
# function's docstring for why the screenshot has to be attached after the
# fact instead of before).
_rows_by_nodeid: dict[str, dict] = {}

# Monkey-patch Playwright's Browser.close to snapshot final page state before
# the browser goes away — this is what lets every test's report card get a
# screenshot without every test taking one itself.
from playwright.async_api import Browser as _AsyncBrowser
_original_browser_close = _AsyncBrowser.close


async def _patched_browser_close(self):
    """Save a final-state screenshot to disk before the browser closes, and
    attach it directly to this test's already-recorded report row. Also
    captures a Thread ID from the page's final URL the same way — the UI flow
    navigates to ".../thread/<id>" URLs (same shape the API-based OktaOneClient
    and the Playwright-driven servicenow_tests both key off), but nothing in
    this suite previously captured it, so UI test cards never got the "Thread
    ID" pill that security/integration/servicenow rows already show.

    This runs during the `browser_page` fixture's teardown, i.e. pytest's
    "teardown" phase. pytest_runtest_makereport's "call" phase — which is when
    record_result() builds and appends this test's row — always fires *before*
    teardown, so the screenshot doesn't exist yet at that point; trying to
    attach it there (the previous approach) meant it never got attached.
    Instead we mutate the row already sitting in _reporting._RESULTS in place —
    write_report() doesn't read that list until pytest_sessionfinish, well
    after every test's teardown (and this screenshot) has happened.
    """
    if _current_test_node_id:
        row = _rows_by_nodeid.get(_current_test_node_id)
        if row is not None and "screenshots" not in row:
            for context in self.contexts:
                for page in context.pages:
                    if not page.is_closed():
                        if "thread_id" not in row:
                            url = page.url
                            if "/thread/" in url:
                                # Strip query string, fragment, and a trailing
                                # slash so the same thread isn't recorded under
                                # several different-looking IDs depending on
                                # which page state got captured (see
                                # catalog_test_runner._thread_id_from_url,
                                # which has the same normalization for the
                                # other Playwright-driven suites).
                                tail = url.rsplit("/thread/", 1)[-1]
                                tail = tail.split("?", 1)[0].split("#", 1)[0].rstrip("/")
                                if tail:
                                    row["thread_id"] = tail
                        try:
                            safe_name = _current_test_node_id.split("::")[-1].replace("[", "_").replace("]", "")
                            ss_dir = _SCREENSHOT_DIR / "ui_tests"
                            ss_dir.mkdir(parents=True, exist_ok=True)
                            ss_path = ss_dir / f"{safe_name}_final.png"
                            await page.screenshot(path=str(ss_path), full_page=True, timeout=10000)
                            row["screenshots"] = [str(ss_path)]
                            break
                        except Exception:
                            pass
                if "screenshots" in row:
                    break
    return await _original_browser_close(self)


_AsyncBrowser.close = _patched_browser_close


@pytest_asyncio.fixture(scope="function", autouse=True)
async def _track_current_test(request):
    """Track the current test node ID so monkey-patched browser.close() can associate screenshots."""
    global _current_test_node_id
    _current_test_node_id = request.node.nodeid
    yield
    _current_test_node_id = None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Record this test's report row for the shared _reporting.py card report
    — see the module docstring for why this suite calls record_result() itself
    instead of relying on conftest inheritance — and remember which row is
    "this test's" so _patched_browser_close can attach a screenshot to it later.
    """
    outcome = yield
    rep = outcome.get_result()
    record_result(item, rep)
    if rep.when == "call":
        _rows_by_nodeid[item.nodeid] = _reporting._RESULTS[-1]


def pytest_addoption(parser):
    # A CLI option can't be clobbered by SecretManagerHelper.load_secrets_to_env(), which
    # overwrites os.environ["TEST_REPORT_NAME"] with the AWS secret's value mid-run.
    parser.addoption(
        "--report-name",
        default=None,
        help="Report basename (no .html) for the UI and accessibility reports; "
             "falls back to $TEST_REPORT_NAME, then okta_one_ui_report.",
    )


def pytest_sessionfinish(session, exitstatus):
    name = session.config.getoption("--report-name") or os.environ.get("TEST_REPORT_NAME", "okta_one_ui_report")
    write_report(
        "ui",
        title="Okta One — UI Test Report",
        filename=f"{name}.html",
    )
