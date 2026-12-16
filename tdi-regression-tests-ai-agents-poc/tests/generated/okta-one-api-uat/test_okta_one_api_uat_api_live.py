"""Generated from intake 'okta-one-api-uat' (drafted Ticket 1) by /tdi-test-gen:test-from-jira.

LIVE API tests against the deployed okta-one chat API in UAT. No credentials are sent.
Only run after confirming: they make real HTTP requests to UAT, and REQ-04
creates a short-lived (10 minute) login state in UAT's Redis.
Base URL: $OKTA_ONE_API_BASE_URL, default https://api.one.uat.atko.ai
Run with the command recorded in reports/test-gen/okta-one-api-uat/blueprint.md.
Edits are overwritten by the next run.
"""
import os
from urllib.parse import parse_qs, urlparse

import pytest
import requests

BASE_URL = os.environ.get("OKTA_ONE_API_BASE_URL", "https://api.one.uat.atko.ai").rstrip("/")
TIMEOUT = 15

# Expected values copied from the intake.
APP_NAME = "okta-one-api"
UAT_WEB_CALLBACK = "https://one.uat.atko.ai/api/auth/callback"
UNAUTHENTICATED_BODY = {"error": "not_authenticated", "redirect_url": "/api/v1/auth/login"}


def get(path, **params):
    """GET without credentials and without following redirects."""
    return requests.get(f"{BASE_URL}{path}", params=params or None, timeout=TIMEOUT, allow_redirects=False)


def describe(response):
    return f"GET {response.url} -> {response.status_code}: {response.text[:300]!r}"


# REQ-01 / REQ-02: health endpoints.
@pytest.mark.parametrize("path", ["/healthz", "/api/v1/health"], ids=["REQ-01-healthz", "REQ-02-api-v1-health"])
def test_req01_req02_health_is_ok(path):
    response = get(path)
    assert response.status_code == 200, describe(response)
    assert response.json() == {"status": "ok"}, describe(response)


# REQ-03: root returns app info, not a docs redirect.
def test_req03_root_returns_app_name_and_version():
    response = get("/")
    assert response.status_code == 200, describe(response)
    body = response.json()
    assert body.get("name") == APP_NAME, describe(response)
    assert isinstance(body.get("version"), str) and body["version"].strip(), describe(response)


# REQ-04: login returns an https authorize URL with the UAT web callback, plus a browser binding.
def test_req04_login_returns_uat_authorize_url():
    response = get("/api/v1/auth/login")
    assert response.status_code == 200, describe(response)
    body = response.json()
    url = urlparse(body.get("redirect_url", ""))
    assert url.scheme == "https" and url.netloc, f"not an https URL: {body.get('redirect_url')!r}"
    assert parse_qs(url.query).get("redirect_uri") == [UAT_WEB_CALLBACK], f"redirect_uri in {body['redirect_url']!r}"
    assert isinstance(body.get("browser_binding"), str) and body["browser_binding"], describe(response)


# REQ-05 / REQ-06: unknown prompt or app values are rejected.
@pytest.mark.parametrize(
    "params, detail",
    [({"prompt": "bogus"}, "Unsupported prompt value"), ({"app": "bogus"}, "Unsupported auth app")],
    ids=["REQ-05-unknown-prompt", "REQ-06-unknown-app"],
)
def test_req05_req06_login_rejects_unknown_values(params, detail):
    response = get("/api/v1/auth/login", **params)
    assert response.status_code == 400, describe(response)
    assert response.json().get("detail") == detail, describe(response)


# REQ-07: callback without code/state fails request validation.
def test_req07_callback_without_params_is_a_validation_error():
    response = get("/api/v1/auth/callback")
    assert response.status_code == 422, describe(response)
    assert response.json().get("error", {}).get("code") == "VALIDATION_ERROR", describe(response)


# REQ-08: callback with a made-up state is rejected.
def test_req08_callback_with_made_up_state_is_rejected():
    response = get("/api/v1/auth/callback", code="x", state="tdi-test-gen-made-up-state")
    assert response.status_code == 400, describe(response)
    assert response.json().get("detail") == "Invalid or expired OAuth state", describe(response)


# REQ-09: protected routes answer 401 with the not_authenticated body.
@pytest.mark.parametrize(
    "path",
    ["/api/v1/auth/me", "/api/v1/connectors", "/api/v1/langgraph/threads"],
    ids=["REQ-09-auth-me", "REQ-09-connectors", "REQ-09-langgraph-threads"],
)
def test_req09_protected_routes_need_login(path):
    response = get(path)
    assert response.status_code == 401, describe(response)
    assert response.json() == UNAUTHENTICATED_BODY, describe(response)
