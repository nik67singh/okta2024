"""Unauthenticated API smoke for the ArgoCD post-deploy gate.

Confluence "Beta - Okta_one Test Plan" §2 calls for the per-PR smoke to include an
"unauth API smoke" alongside the P0 Playwright flows. This file is that check at the
API layer: an unauthenticated caller must NOT be able to act on a protected endpoint.

Why a separate file (not smoke/test_smoke.py::test_auth_required):
    test_smoke.py::test_auth_required pulls the cookie-authed ``client`` fixture, which
    triggers a Playwright SSO login. The gate needs a login-INDEPENDENT probe so it adds
    ~no time and runs in parallel with the authenticated P0 UI step (no MFA collision).
    These tests deliberately request no fixtures and build their own bare requests call.

BASE_URL is read inside each test (the orchestrator sets it in the subprocess env per
TEST_ENV), so flipping TEST_ENV alone retargets the probe with no code change.
"""

from __future__ import annotations

import os

import pytest
import requests

# Endpoint path matches the one the working OktaOneClient uses
# (bot_tests/okta_one/conftest.py::OktaOneClient.create_thread). Confluence §6a separately
# lists "/api/v1/langgraph/..." — confirm the live path before treating this as a hard gate.
_THREADS_PATH = "/api/langgraph/threads"

# Status codes that correctly signal "you are not authenticated" — a reject or a
# redirect to the login page. A 200 that hands back a thread_id is the failure we guard.
_AUTH_REJECT_CODES = (401, 403, 302, 303, 307, 308)


def _base_url() -> str:
    return os.getenv("BASE_URL", "https://one.dev.atko.ai").rstrip("/")


@pytest.mark.p0
@pytest.mark.smoke
@pytest.mark.api
def test_protected_thread_create_requires_auth():
    """Unauthenticated POST to thread-create must be rejected — never create a thread.

    This is the API-layer mirror of P0-1 (session protection): without the
    ``okta1_session`` cookie the backend must not mint a thread.
    """
    url = f"{_base_url()}{_THREADS_PATH}"
    resp = requests.post(
        url,
        json={},
        headers={"content-type": "application/json"},
        # Do not follow redirects: a 302 to /login is itself the pass signal.
        allow_redirects=False,
        timeout=30,
    )
    print(f"  [api-smoke] POST {url} (no cookie) → HTTP {resp.status_code}")

    rejected = resp.status_code in _AUTH_REJECT_CODES or (
        resp.status_code == 200 and "thread_id" not in resp.text
    )
    assert rejected, (
        f"Unauthenticated thread-create was NOT rejected: HTTP {resp.status_code} "
        f"body[:200]={resp.text[:200]!r}"
    )
