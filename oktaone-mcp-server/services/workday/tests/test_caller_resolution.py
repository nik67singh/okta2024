"""Tests for resolve_caller() — derives identity from the inbound Okta JWT.

The MCP is HTTP-only after removing outbound OAuth; every tool call must
arrive through `InboundAuthMiddleware`, so resolve_caller() always reads
the JWT and never falls back to env vars.
"""

import base64
import json
from unittest.mock import MagicMock

import pytest

from app.auth.context import RequestAuth, request_auth, resolve_caller


def _fake_jwt(claims: dict) -> str:
    """Build an unsigned JWT just for `get_unverified_claims` to read.

    Signature verification happens in middleware in the real flow;
    resolve_caller() only needs to decode claims.
    """
    header = base64.urlsafe_b64encode(b'{"alg":"none"}').rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"{header}.{payload}."


def _mock_client(workday_employee_id: str | None = None) -> MagicMock:
    client = MagicMock()
    client.get_current_employee_id.return_value = workday_employee_id
    return client


def test_resolve_caller_uses_workday_employee_id_claim():
    jwt_token = _fake_jwt({"sub": "alice@example.com", "employeeNumber": "E100001"})
    tok = request_auth.set(RequestAuth(app_token="x", okta_token=jwt_token))
    try:
        employee_id, email = resolve_caller(_mock_client())
    finally:
        request_auth.reset(tok)

    assert email == "alice@example.com"
    assert employee_id == "E100001"


def test_resolve_caller_prefers_override_over_jwt_claim():
    jwt_token = _fake_jwt({"sub": "alice@example.com", "employeeNumber": "E100001"})
    tok = request_auth.set(RequestAuth(app_token="x", okta_token=jwt_token, employee_id_override="E999"))
    try:
        employee_id, _ = resolve_caller(_mock_client())
    finally:
        request_auth.reset(tok)

    assert employee_id == "E999"


def test_resolve_caller_falls_back_to_workday_when_claim_missing():
    jwt_token = _fake_jwt({"sub": "alice@example.com"})
    client = _mock_client(workday_employee_id="E100001")
    tok = request_auth.set(RequestAuth(app_token="x", okta_token=jwt_token))
    try:
        employee_id, email = resolve_caller(client)
    finally:
        request_auth.reset(tok)

    client.get_current_employee_id.assert_called_once_with("alice@example.com")
    assert email == "alice@example.com"
    assert employee_id == "E100001"


def test_resolve_caller_raises_when_workday_lookup_returns_empty():
    jwt_token = _fake_jwt({"sub": "alice@example.com"})
    client = _mock_client(workday_employee_id=None)
    tok = request_auth.set(RequestAuth(app_token="x", okta_token=jwt_token))
    try:
        with pytest.raises(ValueError, match="Cannot resolve Employee_ID"):
            resolve_caller(client)
    finally:
        request_auth.reset(tok)


def test_resolve_caller_raises_when_jwt_missing_sub():
    jwt_token = _fake_jwt({"iss": "https://example.okta.com"})
    tok = request_auth.set(RequestAuth(app_token="x", okta_token=jwt_token))
    try:
        with pytest.raises(ValueError, match="missing 'sub'"):
            resolve_caller(_mock_client())
    finally:
        request_auth.reset(tok)


def test_resolve_caller_raises_when_no_context():
    with pytest.raises(ValueError, match="No authentication context"):
        resolve_caller(_mock_client())
