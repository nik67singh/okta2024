"""Okta One UDP (Studio) test fixtures.

Provides a ``StudioClient`` that talks to the Studio FastAPI RAG surface at
studio.one.dev.atko.ai. Studio authenticates with Auth.js / NextAuth v5 (Okta
OIDC provider), so the session cookie is ``__Secure-authjs.session-token`` —
NOT the okta_one app's ``okta1_session``. See auth.py for the login flow.

Required env vars:
  STUDIO_SESSION     — the ``__Secure-authjs.session-token`` cookie value for
                       Studio (get from browser devtools), OR
  TEST_USER_EMAIL /  — used by the browserless NextAuth login (auth.py) to mint
  TEST_USER_PASSWORD   a fresh cookie (loaded from the Studio credentials secret)

Optional:
  SECRET_NAME_LOCATOR — the credentials secret container (e.g.
                        Okta_One_UDP_DEV_Credentials); defaults per TEST_ENV
  STUDIO_BASE_URL    — defaults to https://studio.one.dev.atko.ai
  STUDIO_SKILL_NAME  — the x-skill-name header (defaults to the procurement skill)
"""

from __future__ import annotations

import os

import pytest
import requests

from bot_tests.okta_one._reporting import pytest_runtest_makereport, report_ctx, write_report
from bot_tests.okta_one_udp.auth import get_session_cookie

__all__ = ["report_ctx", "pytest_runtest_makereport"]


_DEFAULT_BASE_URL = "https://studio.one.dev.atko.ai"
_DEFAULT_SKILL_NAME = "2666dc05-24cd-4d91-8928-3417b58f71ef"
_RAG_SEARCH_PATH = "/api/fastapi/rag/search"
# NextAuth v5 session cookie name — used when STUDIO_SESSION is supplied directly.
_STUDIO_COOKIE_NAME = "__Secure-authjs.session-token"


class StudioClient:
    """Thin wrapper around the Studio FastAPI RAG API."""

    def __init__(self, base_url: str, cookie_name: str, cookie_value: str, skill_name: str, refresh_cookie_fn=None):
        self.base_url = base_url.rstrip("/")
        self.cookie_name = cookie_name
        self.skill_name = skill_name
        self.session = requests.Session()
        self.session.cookies.set(cookie_name, cookie_value)
        self.session.headers.update({
            "accept": "application/json",
            "content-type": "application/json",
            "x-skill-name": skill_name,
        })
        # Zero-arg callable returning a fresh (cookie_name, cookie_value) tuple
        # (or ("", "") on failure) so requests can recover from a cookie that
        # was valid at fixture setup but got invalidated mid-run. See
        # okta_one/conftest.py OktaOneClient._refresh_session_cookie for the rationale.
        self._refresh_cookie_fn = refresh_cookie_fn

    def _refresh_session_cookie(self) -> bool:
        """Re-authenticate and swap in a fresh Studio session cookie."""
        if not self._refresh_cookie_fn:
            return False
        print("  [studio] 401 on a previously-valid session — re-authenticating and retrying once...", flush=True)
        name, value = self._refresh_cookie_fn()
        if not value:
            print("  [studio] Re-authentication did not yield a new cookie", flush=True)
            return False
        self.cookie_name = name
        self.session.cookies.set(name, value)
        return True

    def rag_search(self, query: str, k: int = 5, collection_ids=None, timeout: int = 60) -> dict:
        """POST a RAG search and return the parsed JSON response.

        Retries once with a freshly re-authenticated cookie on a 401.
        """
        url = f"{self.base_url}{_RAG_SEARCH_PATH}"
        payload = {"query": query, "k": k, "collection_ids": collection_ids}
        resp = self.session.post(url, json=payload, timeout=timeout)
        if resp.status_code == 401 and self._refresh_session_cookie():
            resp.close()  # release the 401 response's connection before retrying
            resp = self.session.post(url, json=payload, timeout=timeout)
        resp.raise_for_status()
        return resp.json()


# ── Fixtures ──────────────────────────────────────────────────────────────────

def _load_okta_one_secrets() -> None:
    """Load the Studio credentials secret into the process environment (once).

    Honors an explicit ``SECRET_NAME_LOCATOR`` env var (e.g.
    ``Okta_One_UDP_DEV_Credentials``) so the Studio suite can point at its own
    secret container. Falls back to the ``Okta_One_UDP_{ENV}_Credentials``
    convention derived from TEST_ENV.
    """
    try:
        from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
        env_upper = os.getenv("TEST_ENV", "dev").upper()
        secret_name = os.getenv("SECRET_NAME_LOCATOR") or f"Okta_One_UDP_{env_upper}_Credentials"
        SecretManagerHelper.load_secrets_to_env([secret_name])
    except Exception:
        pass


def _get_fresh_session_cookie() -> tuple[str, str]:
    """Mint a fresh Studio session cookie via the browserless login (auth.py).

    No browser — a pure ``requests`` NextAuth + Okta OIDC flow. Credentials come
    from TEST_USER_EMAIL / TEST_USER_PASSWORD (loaded from the Studio
    credentials secret). Returns ``(cookie_name, cookie_value)``, or ``("", "")``
    on failure.
    """
    return get_session_cookie()


def _session_cookie_is_valid(base_url: str, cookie_name: str, cookie_value: str, skill_name: str) -> bool:
    """Live-check a candidate Studio session cookie against the real RAG API.

    "Valid" here means *authenticated*: the cookie is not bounced to /signin and
    doesn't 401. A 403 (e.g. "requires Super Admin and UDP RAG Admin group
    membership") still counts as a valid, authenticated session — that's an
    authorization matter for the test to assert on, not a dead cookie.
    """
    try:
        resp = requests.post(
            f"{base_url}{_RAG_SEARCH_PATH}",
            json={"query": "ping", "k": 1, "collection_ids": None},
            cookies={cookie_name: cookie_value},
            headers={"x-skill-name": skill_name, "content-type": "application/json"},
            timeout=15,
            allow_redirects=False,
        )
        # A redirect (to /signin) or a 401 means the cookie didn't authenticate.
        return resp.status_code not in (301, 302, 303, 307, 308, 401)
    except Exception:
        return False  # couldn't verify it — don't trust it silently


@pytest.fixture(scope="session")
def client():
    """Session-scoped Studio RAG client.

    Resolves the session cookie in priority order:
      1. STUDIO_SESSION env var (explicit override — the __Secure-authjs.session-token
         value; useful for local dev)
      2. Browserless NextAuth+Okta login (auth.py) using TEST_USER_EMAIL +
         TEST_USER_PASSWORD from the Studio credentials secret — always fresh

    Every candidate cookie is live-validated (authenticated, not bounced to
    /signin) against the real RAG API before being trusted. Fails the suite if
    auth fails — a broken login must not be hidden as a skip.
    """
    _load_okta_one_secrets()

    base_url = (
        os.getenv("STUDIO_BASE_URL")   # explicit env override
        or os.getenv("BASE_URL")        # from the Studio credentials secret
        or _DEFAULT_BASE_URL
    ).rstrip("/")
    skill_name = os.getenv("STUDIO_SKILL_NAME") or _DEFAULT_SKILL_NAME

    # Explicit override — assumed to be the __Secure-authjs.session-token value.
    cookie_name, cookie_value = "", ""
    if override := os.getenv("STUDIO_SESSION"):
        cookie_name, cookie_value = _STUDIO_COOKIE_NAME, override
        if not _session_cookie_is_valid(base_url, cookie_name, cookie_value, skill_name):
            print("  [studio] STUDIO_SESSION invalid/stale — logging in via browserless NextAuth", flush=True)
            cookie_name, cookie_value = "", ""

    if not cookie_value:
        cookie_name, cookie_value = _get_fresh_session_cookie()
        if cookie_value and not _session_cookie_is_valid(base_url, cookie_name, cookie_value, skill_name):
            print("  [studio] Freshly-logged-in cookie rejected by the API — treating as invalid", flush=True)
            cookie_name, cookie_value = "", ""

    if not cookie_value:
        pytest.fail(
            "Could not obtain a valid Studio session cookie (live-checked against "
            f"{base_url}{_RAG_SEARCH_PATH}). Ensure the Studio credentials secret "
            "(SECRET_NAME_LOCATOR) has TEST_USER_EMAIL + TEST_USER_PASSWORD, or set STUDIO_SESSION.",
            pytrace=False,
        )

    return StudioClient(
        base_url,
        cookie_name,
        cookie_value,
        skill_name,
        refresh_cookie_fn=_get_fresh_session_cookie,
    )


# report_ctx and pytest_runtest_makereport are imported above from okta_one's
# shared _reporting module — same card-report layout as every other subsuite.


def pytest_sessionfinish(session, exitstatus):
    write_report(
        "udp_smoke",
        title="Okta One UDP — Studio RAG Smoke Report",
        filename=f"{os.environ.get('TEST_REPORT_NAME', 'okta_one_udp_smoke_report')}.html",
    )
