"""Okta One Studio UI test fixtures.

Bridges this suite's browserless NextAuth login into a Playwright browser context, so
the UI tests never drive the sign-in form themselves.

Auth flow
---------
Studio authenticates with Auth.js / NextAuth v5 (Okta OIDC provider). The
session lives in ``__Secure-authjs.session-token`` — NOT the okta_one app's
``okta1_session``. This suite's own ``auth.py`` ``get_session_cookie()``
performs that whole handshake with ``requests`` alone; this module calls it once
per session and injects the cookie into the browser context. Doing the login
browserlessly and injecting the cookie is much cheaper than driving Chromium
through the sign-in form on every test.

``bot_tests/okta_one_udp/auth.py`` is a near-identical implementation against the same
Studio NextAuth endpoint. That is deliberate — each bot folder owns its own auth so a
change in one suite cannot break another (see this package's ``__init__`` and
``auth.py``) — but it does mean a login fix here should be checked against that copy.

Because ``__Secure-authjs.session-token`` is a ``__Secure-``-prefixed httpOnly
cookie, the browser only accepts it over HTTPS with matching attributes. The
``authenticated_page`` fixture therefore *verifies* the injected session actually
authenticated (no bounce to /signin) and skips with an actionable message if not,
instead of letting every downstream test fail with a confusing "nav not found".

Auth/infra failures ``skip`` rather than ``fail`` — this suite runs as an hourly
canary, and an IdP blip is not a Studio regression.

Required env (normally supplied by the credentials secret):
  TEST_USER_EMAIL / TEST_USER_PASSWORD — the Studio login

Optional:
  SECRET_NAME_LOCATOR — credentials secret container; defaults to
                        Okta_One_Studio_{ENV}_Credentials per TEST_ENV
  STUDIO_BASE_URL     — overrides the per-TEST_ENV Studio base URL
  STUDIO_SESSION      — a ready-made __Secure-authjs.session-token value, to
                        skip the login entirely (handy for local dev)
  PLAYWRIGHT_HEADLESS — "0" to watch the browser
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

import pytest
import pytest_asyncio

# Reporting comes straight from the installed tdi-ai-testing package (declared in
# requirements.txt), not via another bot's wrapper. bot_tests/okta_one/_reporting.py is a
# 67-line re-export of exactly these names that only pre-binds an "Okta One" footer label —
# importing it would couple this suite to okta_one for nothing.
from tdi_ai_testing.reporting.pytest_card_report import (  # noqa: F401  (re-exported for pytest)
    pytest_runtest_makereport,
    report_ctx,
)
from tdi_ai_testing.reporting.pytest_card_report import write_report as _write_report
from bot_tests.okta_one_studio.auth import get_session_cookie

__all__ = ["report_ctx", "pytest_runtest_makereport"]


# NextAuth v5 issues the Studio session under this host-prefixed cookie name.
_STUDIO_COOKIE_NAME = "__Secure-authjs.session-token"

# Studio base per environment. Mirrors this suite's auth.py _STUDIO_URL_BY_ENV —
# the UI lives on the same hosts as the FastAPI surface.
_STUDIO_URL_BY_ENV = {
    "dev": "https://studio.one.dev.atko.ai",
    "uat": "https://studio.one.uat.atko.ai",
    "prod": "https://studio.one.atko.ai",
}

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCREENSHOT_DIR = _REPO_ROOT / "reports" / "screenshots" / "studio"


def _load_studio_secrets() -> None:
    """Load the Studio credentials secret into the process environment.

    Honors an explicit ``SECRET_NAME_LOCATOR`` (what CI sets via
    setup-python-tests' ``secret-name-pattern``), else falls back to the
    ``Okta_One_Studio_{ENV}_Credentials`` convention. Best-effort: running
    locally with TEST_USER_EMAIL/PASSWORD already exported is a valid setup, so
    a failure here is not fatal — the fixtures below report what's missing.
    """
    try:
        from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

        env_upper = os.getenv("TEST_ENV", "dev").upper()
        secret_name = (
            os.getenv("SECRET_NAME_LOCATOR")
            or f"Okta_One_Studio_{env_upper}_Credentials"
        )
        SecretManagerHelper.load_secrets_to_env([secret_name])
    except Exception as exc:  # pragma: no cover - depends on AWS availability
        print(f"  [studio] Could not load credentials secret ({exc})", flush=True)


@pytest.fixture(scope="session", autouse=True)
def _studio_secrets() -> None:
    """Load credentials once per session, before any other fixture needs them."""
    _load_studio_secrets()


@pytest.fixture(scope="session")
def studio_base_url() -> str:
    """Resolve the Studio base URL: explicit override, else per-TEST_ENV default."""
    override = os.getenv("STUDIO_BASE_URL") or os.getenv("BASE_URL")
    if override:
        return override.rstrip("/")
    env = os.getenv("TEST_ENV", "dev").lower()
    return _STUDIO_URL_BY_ENV.get(env, _STUDIO_URL_BY_ENV["dev"]).rstrip("/")


@pytest.fixture(scope="session")
def studio_session_cookie(_studio_secrets) -> tuple[str, str]:
    """A valid Studio session cookie as ``(name, value)``.

    Prefers an explicit ``STUDIO_SESSION`` override, else performs the
    browserless NextAuth+Okta login. Skips the suite when no cookie can be
    obtained — an auth failure is an infra problem, not a test failure.
    """
    if override := os.getenv("STUDIO_SESSION"):
        print("  [studio] Using STUDIO_SESSION override for the session cookie", flush=True)
        return _STUDIO_COOKIE_NAME, override

    name, value = get_session_cookie()
    if not value:
        pytest.skip(
            "Could not obtain a Studio session cookie via the browserless "
            "NextAuth+Okta login.\n"
            "  • Ensure the credentials secret (SECRET_NAME_LOCATOR, default "
            "Okta_One_Studio_{ENV}_Credentials) defines TEST_USER_EMAIL and "
            "TEST_USER_PASSWORD, or\n"
            "  • export STUDIO_SESSION=<__Secure-authjs.session-token value>\n"
            "See bot_tests/okta_one_studio/auth.py for the login steps and their logs."
        )
    return name, value


def _cookie_payload(name: str, value: str, base_url: str) -> dict:
    """Build the Playwright cookie dict for the Studio session cookie.

    ``__Secure-``-prefixed cookies are only accepted over HTTPS, and NextAuth
    sets this one httpOnly, so the attributes have to match what the server
    originally issued or the browser silently drops it.
    """
    return {
        "name": name,
        "value": value,
        "domain": urlparse(base_url).netloc,
        "path": "/",
        "httpOnly": True,
        "secure": True,
        "sameSite": "Lax",
    }


@pytest_asyncio.fixture
async def authenticated_page(studio_session_cookie, studio_base_url):
    """One authenticated browser + context + page per test.

    Yields ``(context, page)`` already signed in to Studio and sitting on the
    base URL. Verifies the injected cookie really authenticated before handing
    the page over, so a rejected cookie surfaces as one clear skip rather than
    as a pile of confusing selector failures.
    """
    from playwright.async_api import async_playwright

    cookie_name, cookie_value = studio_session_cookie
    headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless, args=["--start-maximized"])
        context = (
            await browser.new_context(viewport={"width": 1920, "height": 1080})
            if headless
            else await browser.new_context(no_viewport=True)
        )
        try:
            await context.add_cookies([_cookie_payload(cookie_name, cookie_value, studio_base_url)])
            page = await context.new_page()

            await page.goto(studio_base_url, wait_until="domcontentloaded", timeout=60_000)
            # Studio 307s every unauthenticated request to /signin?returnTo=...,
            # so landing there means the cookie was not accepted.
            if "/signin" in page.url:
                pytest.skip(
                    "Studio bounced the injected session cookie to /signin — the "
                    f"{cookie_name!r} cookie was rejected or has expired.\n"
                    "The cookie itself was obtained successfully, so this is a cookie-"
                    "injection/attribute problem rather than a login failure. Fall back "
                    "to driving the Okta sign-in through Playwright if this persists."
                )
            print(f"  [studio] authenticated → {page.url}", flush=True)

            yield context, page
        finally:
            await browser.close()


# ── Reporting ─────────────────────────────────────────────────────────────────
# report_ctx and pytest_runtest_makereport come from the installed tdi-ai-testing
# package (imported above), so Studio cards render with the same layout as every
# other suite without depending on another bot's folder. This suite ships its own
# pytest.ini, which makes it the nearest ini file — so pytest pins rootdir/confcutdir
# here and loads no parent conftest. That means this module must wire the hooks
# itself; the same is true of okta_one/ui_tests/ and servicenow_tests/.

# Node ID of the test currently running, so the browser-close hook below can tell
# which report row to attach its screenshot to.
_current_test_node_id: str | None = None

# Maps node ID → the report row record_result() already appended for that test.
_rows_by_nodeid: dict[str, dict] = {}

from playwright.async_api import Browser as _AsyncBrowser  # noqa: E402

_original_browser_close = _AsyncBrowser.close


async def _patched_browser_close(self):
    """Screenshot the final page state before the browser goes away, and attach
    it to this test's already-recorded report row.

    Ported from bot_tests/okta_one/ui_tests/conftest.py, which explains the
    ordering constraint: record_result() runs at pytest's "call" phase, but the
    browser (and therefore the screenshot) only closes during the fixture's
    "teardown" phase — after that. So the row cannot carry the screenshot when
    it is first built; instead we mutate the row in place. write_report() does
    not read the results list until pytest_sessionfinish, long after every
    teardown, so the late mutation is still picked up.
    """
    if _current_test_node_id:
        row = _rows_by_nodeid.get(_current_test_node_id)
        if row is not None and "screenshots" not in row:
            for context in self.contexts:
                for page in context.pages:
                    if page.is_closed():
                        continue
                    try:
                        safe_name = (
                            _current_test_node_id.split("::")[-1]
                            .replace("[", "_")
                            .replace("]", "")
                        )
                        _SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
                        ss_path = _SCREENSHOT_DIR / f"{safe_name}_final.png"
                        await page.screenshot(path=str(ss_path), full_page=True, timeout=10_000)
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
    """Expose the running test's node ID to the browser-close screenshot hook."""
    global _current_test_node_id
    _current_test_node_id = request.node.nodeid
    yield
    _current_test_node_id = None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):  # noqa: F811  (overrides the import)
    """Record each test's report row, and remember which row belongs to which
    test so _patched_browser_close can attach a screenshot to it at teardown."""
    from tdi_ai_testing.reporting import pytest_card_report as _reporting
    from tdi_ai_testing.reporting.pytest_card_report import record_result

    outcome = yield
    rep = outcome.get_result()
    record_result(item, rep)
    if rep.when == "call":
        _rows_by_nodeid[item.nodeid] = _reporting._RESULTS[-1]


def pytest_sessionfinish(session, exitstatus):
    # Footer label passed explicitly — this is what okta_one/_reporting.py used to
    # pre-bind for its own suites.
    _write_report(
        "studio_ui",
        title="Okta One Studio — UI Report",
        filename="okta_one_studio_ui_report.html",
        footer_label="Okta One Studio",
    )
