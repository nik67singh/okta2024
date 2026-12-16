"""Test setup.

Prevents `load_dotenv` from polluting tests with the developer's local
`.env`, scrubs Workday-related env vars, and provides a shared `caller`
fixture that simulates the inbound HTTP middleware by parking a fake
`RequestAuth` on the ContextVar.
"""

import base64
import json
import os
from unittest.mock import patch

import pytest

from app.auth.context import RequestAuth, request_auth


@pytest.fixture(autouse=True)
def _block_dotenv():
    # Patch the local import inside `app.utils.config` rather than the
    # source `dotenv.load_dotenv` — `from dotenv import load_dotenv`
    # binds a name at import time, so patching the source has no effect
    # on the already-imported reference.
    with patch("app.utils.config.load_dotenv", lambda *a, **kw: False):
        yield


@pytest.fixture(autouse=True)
def _clear_workday_env(monkeypatch):
    for key in list(os.environ):
        if key.startswith("WORKDAY_") or key.startswith("INBOUND_AUTH_") or key.startswith("MCP_TRANSPORT_"):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture
def caller():
    """Simulate `InboundAuthMiddleware` for tool tests.

    Parks a `RequestAuth` on the ContextVar with an unsigned JWT whose
    `sub` claim is `alice@example.com` and `employeeNumber` is `E100001`.
    `resolve_caller()` will then return ("E100001", "alice@example.com").
    """
    header = base64.urlsafe_b64encode(b'{"alg":"none"}').rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": "alice@example.com", "employeeNumber": "E100001"}).encode()
    ).rstrip(b"=").decode()
    fake_jwt = f"{header}.{payload}."

    tok = request_auth.set(RequestAuth(app_token="wd-test", okta_token=fake_jwt))
    try:
        yield
    finally:
        request_auth.reset(tok)
