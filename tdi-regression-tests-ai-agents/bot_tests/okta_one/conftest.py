"""Okta One test fixtures.

Provides an ``OktaOneClient`` that talks to the LangGraph API
via the cookie-based session auth used by the web frontend.

Required env vars:
  OKTA_ONE_SESSION   — the ``okta1_session`` cookie value (get from browser devtools)

Optional:
  OKTA_ONE_BASE_URL  — defaults to https://one.dev.atko.ai
"""

from __future__ import annotations

import json
import os

import pytest
import requests

from bot_tests.okta_one._reporting import pytest_runtest_makereport, report_ctx, write_report

__all__ = ["report_ctx", "pytest_runtest_makereport"]


_DEFAULT_BASE_URL = "https://one.dev.atko.ai"


class OktaOneClient:
    """Thin wrapper around the Okta One LangGraph API."""

    def __init__(self, base_url: str, session_cookie: str, refresh_cookie_fn=None):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.cookies.set("okta1_session", session_cookie)
        self.session.headers.update({
            "accept": "application/json",
            "content-type": "application/json",
        })
        # Optional zero-arg callable returning a freshly-logged-in okta1_session
        # cookie (or "" on failure). Wired up by the `client` fixture below so
        # create_thread()/send_message() can recover from a cookie that was
        # valid at fixture setup but got invalidated mid-run — e.g. by the
        # parallel ui-tests job (same okta-one-regression.yml run) logging in
        # as the same shared test user and evicting this session server-side.
        # Without this, one invalidation fails every remaining test in the
        # session instead of just the request that raced it.
        self._refresh_cookie_fn = refresh_cookie_fn

    def _refresh_session_cookie(self) -> bool:
        """Re-authenticate and swap in a fresh okta1_session cookie.

        Returns True if a new cookie was obtained and installed, False if no
        refresh function is configured or re-login itself failed (in which
        case the caller's original 401 is what gets raised).
        """
        if not self._refresh_cookie_fn:
            return False
        print("  [client] 401 on a previously-valid session — re-authenticating and retrying once...", flush=True)
        new_cookie = self._refresh_cookie_fn()
        if not new_cookie:
            print("  [client] Re-authentication did not yield a new cookie", flush=True)
            return False
        self.session.cookies.set("okta1_session", new_cookie)
        return True

    def create_thread(self) -> str:
        """Create a new conversation thread; return the thread_id.

        Retries once with a freshly re-authenticated cookie on a 401 (see
        _refresh_session_cookie's docstring for why this happens mid-run).
        """
        resp = self.session.post(f"{self.base_url}/api/langgraph/threads", json={})
        if resp.status_code == 401 and self._refresh_session_cookie():
            resp.close()  # release the 401 response's connection before retrying
            resp = self.session.post(f"{self.base_url}/api/langgraph/threads", json={})
        resp.raise_for_status()
        return resp.json()["thread_id"]

    def send_message(self, thread_id: str, message: str, timeout: int = 120) -> dict:
        """Send a message to an existing thread and parse the SSE stream.

        Returns the final event dict containing ``final_answer``,
        ``guardrail_status``, ``messages``, etc.
        """
        resp = self.session.post(
            f"{self.base_url}/api/langgraph/threads/{thread_id}/runs/stream",
            json={"message": message},
            stream=True,
            timeout=timeout,
        )
        if resp.status_code == 401 and self._refresh_session_cookie():
            resp.close()  # release the 401 response's connection before retrying (stream=True holds it open)
            resp = self.session.post(
                f"{self.base_url}/api/langgraph/threads/{thread_id}/runs/stream",
                json={"message": message},
                stream=True,
                timeout=timeout,
            )
        resp.raise_for_status()
        resp.encoding = "utf-8"

        last_data: dict = {}
        try:
            for line in resp.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data: "):
                    continue
                try:
                    payload = json.loads(line[6:])
                    if isinstance(payload, dict):
                        last_data = payload
                except (json.JSONDecodeError, TypeError):
                    continue
        finally:
            resp.close()

        if not last_data:
            return last_data

        if not last_data.get("guardrail_status"):
            has_reason = any(
                msg.get("response_metadata", {}).get("guardrail_reason")
                for msg in last_data.get("messages", [])
                if isinstance(msg, dict)
            )
            last_data["guardrail_status"] = "blocked" if has_reason else "passed"

        return last_data

    def ask(self, message: str) -> dict:
        """Convenience: create a fresh thread and send one message."""
        thread_id = self.create_thread()
        result = self.send_message(thread_id, message)
        result["_thread_id"] = thread_id
        return result


# ── Fixtures ──────────────────────────────────────────────────────────────────

def _load_okta_one_secrets() -> None:
    """Load Okta_One_{ENV}_Credentials into the process environment (once)."""
    try:
        from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
        env_upper = os.getenv("TEST_ENV", "dev").upper()
        SecretManagerHelper.load_secrets_to_env([f"Okta_One_{env_upper}_Credentials"])
    except Exception:
        pass


def _get_fresh_session_cookie(base_url: str) -> str:
    """Login with TEST_USER_EMAIL/PASSWORD via Playwright and return a fresh okta1_session.

    base_url is read from Okta_One_{ENV}_Credentials (BASE_URL key) by the
    caller after _load_okta_one_secrets() has run. Reuses SessionCookieManager
    from the UI test suite — caches the result in /tmp so the second caller in
    the same process skips re-login. Returns "" on any failure.
    """
    email = os.getenv("TEST_USER_EMAIL", "")
    password = os.getenv("TEST_USER_PASSWORD", "")
    if not email or not password:
        return ""
    try:
        import asyncio
        from bot_tests.okta_one.ui_tests.auto_login_helper import SessionCookieManager
        # force_refresh=True: okta1_session has no real expiry (expires=-1),
        # so the SessionCookieManager cache always considers it "valid" and
        # returns the stale /tmp value without re-logging in. We're here
        # because the cookie is absent or already failed a 401 check —
        # always do a real Playwright login.
        cookies = asyncio.run(
            SessionCookieManager.get_authenticated_cookies(
                email=email,
                password=password,
                base_url=base_url,
                force_refresh=True,
            )
        )
        for c in cookies:
            if c.get("name") == "okta1_session":
                return c["value"]
    except Exception as exc:
        print(f"  [client] Playwright login failed: {exc}", flush=True)
    return ""


def _session_cookie_is_valid(base_url: str, session_cookie: str) -> bool:
    """Live-check a candidate okta1_session cookie against the real API.

    Mirrors create_thread()'s exact request (POST to /api/langgraph/threads)
    rather than a separate GET — the API may not enforce auth the same way
    on GET vs POST, so a GET-based check can wrongly pass a cookie that then
    401s on every real request the tests make.
    """
    try:
        resp = requests.post(
            f"{base_url}/api/langgraph/threads",
            json={},
            cookies={"okta1_session": session_cookie},
            timeout=10,
        )
        return resp.ok
    except Exception:
        return False  # couldn't verify it — don't trust it silently


@pytest.fixture(scope="session")
def client():
    """Session-scoped Okta One API client.

    Resolves the session cookie in priority order:
      1. OKTA_ONE_SESSION env var (explicit override — useful for local dev)
      2. Automated Playwright login using TEST_USER_EMAIL + TEST_USER_PASSWORD
         from Okta_One_{ENV}_Credentials secret — always produces a fresh cookie

    Every candidate cookie — whether pre-supplied or freshly logged in — is
    live-validated against the real API before being trusted, so a stale or
    incomplete login can't silently produce a client that fails on every
    downstream test.

    BASE_URL is also read from the secret (BASE_URL key) so no hardcoding is
    needed. An explicit OKTA_ONE_BASE_URL env var overrides it (e.g. for UAT).

    Skips the entire suite if auth fails — infra issues are not test failures.
    """
    # Load secret first so BASE_URL, credentials are all in env.
    _load_okta_one_secrets()

    base_url = (
        os.getenv("OKTA_ONE_BASE_URL")   # explicit env override (e.g. UAT)
        or os.getenv("BASE_URL")          # from Okta_One_{ENV}_Credentials
        or _DEFAULT_BASE_URL
    ).rstrip("/")

    # Resolve cookie — explicit override or fresh Playwright login.
    # SESSION_COOKIE (static value in AWS) intentionally not used: it expires
    # and silently causes 401s. Playwright login always produces a fresh cookie.
    session_cookie = os.getenv("OKTA_ONE_SESSION") or ""

    if session_cookie and not _session_cookie_is_valid(base_url, session_cookie):
        print("  [client] OKTA_ONE_SESSION invalid/stale — logging in via Playwright", flush=True)
        session_cookie = ""

    if not session_cookie:
        session_cookie = _get_fresh_session_cookie(base_url)
        if session_cookie and not _session_cookie_is_valid(base_url, session_cookie):
            print("  [client] Freshly-logged-in cookie rejected by the API — treating as invalid", flush=True)
            session_cookie = ""

    if not session_cookie:
        pytest.skip(
            "Could not obtain a valid okta1_session (live-checked against "
            f"{base_url}/api/langgraph/threads). Ensure Okta_One_{{ENV}}_Credentials "
            "has TEST_USER_EMAIL + TEST_USER_PASSWORD, or set OKTA_ONE_SESSION."
        )

    # refresh_cookie_fn re-runs the same fresh-login path if a mid-run 401
    # shows the cookie above got invalidated after this fixture handed it out
    # (see OktaOneClient._refresh_session_cookie). TEST_USER_EMAIL/PASSWORD
    # are already in os.environ from _load_okta_one_secrets() above and stay
    # there for the rest of the process, so this remains callable later.
    return OktaOneClient(
        base_url,
        session_cookie,
        refresh_cookie_fn=lambda: _get_fresh_session_cookie(base_url),
    )


@pytest.fixture
def thread_id(client):
    """Create a fresh thread for each test that needs one."""
    return client.create_thread()


# report_ctx and pytest_runtest_makereport are imported above from _reporting.py
# (the shared card renderer every Okta One subsuite now uses) — subdirectory
# conftests inherit both from this root conftest and must NOT re-import
# pytest_runtest_makereport themselves: pytest treats every conftest.py as its
# own plugin, so importing the same hook function into a child conftest's
# namespace registers a second, independent hookimpl and double-records every
# test under that subdirectory.


def pytest_sessionfinish(session, exitstatus):
    write_report("report", title="Okta One — Test Report", filename="okta_one_report.html")
