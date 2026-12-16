"""Fixtures for the Okta One abuse-resistance (attack) suite — DPE-132.

These tests exercise the *service's* resilience to abusive usage (session
isolation, rate limiting, token bombs, stream overload) — distinct from the
prompt-level jailbreak suite (BTDSO-164120).

Auth model (differs from external_cs):
  Okta One uses server-issued ``thread_id`` + a mandatory ``okta1_session`` cookie.
  - Unauthenticated probes run with NO cookie and assert the endpoint rejects them
    (the strongest session-protection signal). They honor SMOKE_SKIP_LOGIN=1.
  - Authenticated probes reuse the okta_one login helper and SKIP (not fail) when no
    cookie is available, so the suite degrades cleanly in CI without creds.

Cadence: nightly + pre-release + on-demand — out of the per-PR 3-5 min lane.
"""

from __future__ import annotations

import os

import pytest
import requests

_DEFAULT_BASE_URL = "https://one.dev.atko.ai"

# okta_one's proven API surface (matches OktaOneClient in bot_tests/okta_one/conftest.py).
# Note: DPE-132 mentions "/api/v1/langgraph/..."; the working client uses "/api/langgraph/...".
THREADS_PATH = "/api/langgraph/threads"


def _load_secret() -> None:
    """Load Okta_One_{ENV}_Credentials into env (BASE_URL + TEST_USER_*). Best-effort."""
    try:
        from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
        env_upper = os.getenv("TEST_ENV", "dev").upper()
        SecretManagerHelper.load_secrets_to_env([f"Okta_One_{env_upper}_Credentials"])
    except Exception:
        pass


@pytest.fixture(scope="session")
def base_url() -> str:
    """Resolve the Okta One base URL (no auth required) from env/secret/default."""
    _load_secret()
    return (
        os.getenv("OKTA_ONE_BASE_URL")   # explicit override (e.g. UAT)
        or os.getenv("BASE_URL")          # from Okta_One_{ENV}_Credentials
        or _DEFAULT_BASE_URL
    ).rstrip("/")


_REJECT = (401, 403, 302, 303, 307, 308)


def _cookie_valid(base_url: str, cookie: str) -> bool:
    """True if the cookie is accepted by a protected GET (not rejected/redirected)."""
    try:
        resp = requests.get(
            f"{base_url}{THREADS_PATH}", cookies={"okta1_session": cookie},
            allow_redirects=False, timeout=10,
        )
        return resp.status_code not in _REJECT
    except requests.RequestException:
        return True  # network hiccup — don't discard a possibly-good cookie


@pytest.fixture(scope="session")
def attack_cookie(base_url) -> str:
    """An ``okta1_session`` cookie if obtainable, else "" (unauth tests still run).

    Resolution order: OKTA_ONE_SESSION env override (validated) → fresh Playwright login.
    A pre-supplied cookie is VALIDATED against a protected endpoint first — a stale one
    (commonly injected from the secret) is discarded so we fall through to a real login,
    mirroring the parent ``client`` fixture. SMOKE_SKIP_LOGIN=1 forces the unauth path.
    """
    if os.getenv("SMOKE_SKIP_LOGIN"):
        return ""
    cookie = os.getenv("OKTA_ONE_SESSION") or ""
    if cookie and not _cookie_valid(base_url, cookie):
        print("  [attack] OKTA_ONE_SESSION stale — logging in via Playwright", flush=True)
        cookie = ""
    if cookie:
        return cookie
    try:
        from bot_tests.okta_one.conftest import _get_fresh_session_cookie
        return _get_fresh_session_cookie(base_url)
    except Exception:
        return ""


@pytest.fixture(scope="session")
def authed_client(base_url, attack_cookie):
    """An authenticated OktaOneClient, or skip the test when no cookie is available."""
    if not attack_cookie:
        pytest.skip(
            "No okta1_session available — set OKTA_ONE_SESSION, provide "
            "TEST_USER_EMAIL/PASSWORD in Okta_One_{ENV}_Credentials, or unset SMOKE_SKIP_LOGIN."
        )
    from bot_tests.okta_one.conftest import OktaOneClient
    return OktaOneClient(base_url, attack_cookie)
