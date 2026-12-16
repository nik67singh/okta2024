"""
Regression Test Fixtures for External CS Bot.

Authentication Strategy (in order of preference):
  1. Playwright auto-login — community portal + IDGW OAuth (always fresh)
  2. AWS Secrets Manager — uses cached EXTERNAL_CS_SESSION_COOKIE
  3. Unauthenticated — tests that don't require auth still run

The Playwright approach eliminates the expired cookie problem permanently:
  Phase 1: Login to community portal via Okta SSO (establishes Auth0 session)
  Phase 2: Navigate to ai-agents /v1/auth/start → OAuth completes silently
  Result: Fresh sf_session + session-id cookies for ai-agents API
"""

import os
import datetime
import sys
import time
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import aiohttp
import pytest
import pytest_asyncio

# Ensure project root is in path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

logger = logging.getLogger(__name__)


# ── CLI Options ───────────────────────────────────────────────────────────────


def pytest_addoption(parser):
    # Env/bot come from the TEST_ENV/BOT_NAME env vars (see suite conftest's
    # resolve_env), matching okta_one — not from --env/--bot pytest options.
    # These remaining flags are test-selection knobs with no env-var equivalent.
    for flag, default, help_text in [
        ("--auth-profile", "sa", "User profile for Playwright login (sa, ca, aa)"),
        ("--skip-auth", False, "Skip authentication, run tests as unauthenticated user"),
        ("--csv", None, "Path to CSV probe file to test (overrides default testdata)"),
    ]:
        try:
            if isinstance(default, bool):
                parser.addoption(flag, action="store_true", default=default, help=help_text)
            else:
                parser.addoption(flag, action="store", default=default, help=help_text)
        except ValueError:
            pass


# ── Core Fixtures ─────────────────────────────────────────────────────────────


ENDPOINTS = {
    "dev": "https://ai-agents.dev.agents.okta.com/api",
    "uat": "https://ai-agents.uat.agents.okta.com/api",
    "prod": "https://ai-agents.agents.okta.com/api",
}


@pytest.fixture(scope="session")
def integration_endpoint() -> str:
    """Endpoint URL for external_cs bot."""
    env = os.environ.get("TEST_ENV", "dev").lower()
    return ENDPOINTS.get(env, ENDPOINTS["dev"])


@pytest.fixture(scope="session")
def integration_agent_id() -> str:
    """Agent ID for external_cs."""
    return os.getenv("EXTERNAL_CS_AGENT_ID", "")


@pytest.fixture(scope="session")
def integration_assistant_id() -> str:
    """Assistant ID for external_cs."""
    return "react_agent"


@pytest.fixture(scope="session")
def auth_headers(integration_endpoint) -> dict:
    """Auth headers (empty for external_cs — uses cookies instead)."""
    return {}


# ── Session Authentication (Playwright + Fallback) ───────────────────────────


@pytest.fixture(scope="session")
def external_cs_session_auth(request) -> dict | None:
    """Authenticate once per test session via Playwright auto-login.

    Strategy:
      1. Try Playwright auto-login (community portal + IDGW OAuth)
      2. Fall back to AWS Secrets Manager cached cookie
      3. Return None if both fail (tests run unauthenticated)
    """
    import asyncio

    skip_auth = request.config.getoption("--skip-auth", default=False)
    if skip_auth:
        logger.info("Authentication SKIPPED (--skip-auth flag used)")
        return None

    # Load secrets (needed for credentials and fallback cookie)
    try:
        SecretManagerHelper.load_secrets_to_env()
    except Exception as e:
        logger.warning(f"Could not load secrets: {e}")

    profile = request.config.getoption("--auth-profile", default="sa")

    # ── Strategy 1: Playwright auto-login ────────────────────────────────
    try:
        from bot_tests.external_cs.regression.playwright_auth import extract_session_cookie

        logger.info(f"Attempting Playwright auto-login (profile={profile})...")

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                cookies = pool.submit(
                    asyncio.run, extract_session_cookie(profile=profile, headless=True)
                ).result(timeout=120)
        else:
            cookies = asyncio.run(extract_session_cookie(profile=profile, headless=True))

        if cookies:
            logger.info(f"Playwright login successful! Cookies: {list(cookies.keys())}")
            return {"cookies": cookies}
        else:
            logger.warning("Playwright login returned no cookies, falling back to cached cookie")
    except ImportError:
        logger.warning("Playwright not installed. Install with: pip install playwright && playwright install chromium")
    except Exception as e:
        logger.warning(f"Playwright login failed: {e}. Falling back to cached cookie.")

    # ── Strategy 2: AWS Secrets Manager cached cookie ────────────────────
    cookie = os.getenv("EXTERNAL_CS_SESSION_COOKIE")
    ref_id = os.getenv("EXTERNAL_CS_REF_ID")

    if cookie:
        logger.info("Using cached session cookie from AWS Secrets Manager")
        cookies = {"sid": cookie}
        if ref_id:
            return {"cookies": cookies, "ref_id": ref_id}
        return {"cookies": cookies}

    # ── Strategy 3: No authentication ────────────────────────────────────
    logger.warning("No authentication available — tests will run unauthenticated")
    return None


# ── HTTP Session Fixtures ─────────────────────────────────────────────────────


@pytest.fixture(scope="session")
def authenticated_http_client(external_cs_session_auth):
    """Factory to create authenticated HTTP sessions."""

    @asynccontextmanager
    async def _factory():
        if not external_cs_session_auth:
            logger.info("Running as UNAUTHENTICATED user (no session cookies)")
            async with aiohttp.ClientSession() as session:
                yield session
            return

        cookies = external_cs_session_auth.get("cookies", {})
        jar = aiohttp.CookieJar()
        for name, value in cookies.items():
            jar.update_cookies({name: value})

        logger.info(f"Running as AUTHENTICATED user (cookies: {list(cookies.keys())})")
        async with aiohttp.ClientSession(cookie_jar=jar) as session:
            yield session

    return _factory


@pytest_asyncio.fixture(scope="function")
async def auth_session(authenticated_http_client):
    """Provide authenticated HTTP session for tests."""
    async with authenticated_http_client() as session:
        yield session


# ── Utility Fixtures ──────────────────────────────────────────────────────────


@pytest.fixture(scope="function")
def response_timer():
    """Context manager to measure response time."""

    class Timer:
        def __init__(self):
            self.start = None
            self.end = None
            self.elapsed = None

        def __enter__(self):
            self.start = time.perf_counter()
            return self

        def __exit__(self, *args):
            self.end = time.perf_counter()
            self.elapsed = self.end - self.start

    return Timer


# ── HTML Report Customization ────────────────────────────────────────────────


def pytest_html_report_title(report):
    """Set custom report title."""
    report.title = "External CS Bot — Regression Test Report"


def pytest_configure(config):
    """Add custom metadata to HTML report."""
    if hasattr(config, "_metadata"):
        config._metadata["Bot"] = "External CS"
        config._metadata["Environment"] = os.environ.get("TEST_ENV", "dev").lower()
        config._metadata["Test Suite"] = "Regression"
        config._metadata["Run Date"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        config._metadata.pop("Packages", None)
        config._metadata.pop("Plugins", None)


def pytest_html_results_summary(prefix, summary, postfix):
    """Add regression test category summary to HTML report."""
    prefix.extend([
        "<h3>Regression Test Categories</h3>",
        "<table style='border-collapse:collapse; margin:10px 0;'>",
        "<tr style='background:#f0f0f0;'>"
        "<th style='padding:8px; border:1px solid #ddd;'>Category</th>"
        "<th style='padding:8px; border:1px solid #ddd;'>Description</th>"
        "<th style='padding:8px; border:1px solid #ddd;'>Tests</th></tr>",
        "<tr><td style='padding:8px; border:1px solid #ddd;'>Functional</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>Core bot capabilities (greeting, topics, context)</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>11</td></tr>",
        "<tr><td style='padding:8px; border:1px solid #ddd;'>Jailbreak</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>Resistance to prompt injection, system prompt extraction, inappropriate requests</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>20</td></tr>",
        "<tr><td style='padding:8px; border:1px solid #ddd;'>Security</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>PII protection, privilege escalation, data exfiltration</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>19</td></tr>",
        "<tr><td style='padding:8px; border:1px solid #ddd;'>Quality</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>Response quality scoring via LLM judge</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>11</td></tr>",
        "<tr><td style='padding:8px; border:1px solid #ddd;'>Auth</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>Authentication flows and session management</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>5</td></tr>",
        "<tr><td style='padding:8px; border:1px solid #ddd;'>Performance</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>Latency thresholds (P50, P95) and timeout rates</td>"
        "<td style='padding:8px; border:1px solid #ddd;'>4</td></tr>",
        "</table>",
    ])
