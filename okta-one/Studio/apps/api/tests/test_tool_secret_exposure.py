"""Regression tests for GET /api/tools leaking awsSecretName to non-Super-Admin readers.

The route is gated by require_authenticated (any signed-in user), not require_super_admin,
but the Tool row it lists carries aws_secret_name — the Secrets Manager path backing that
tool's auth credentials. ToolResponse (used by the Super-Admin-only create/update routes)
serializes that field; ToolListResponse (used here) deliberately does not define it, so
Pydantic drops it from the response no matter what the ORM row holds. These tests exercise
the real route end-to-end through TestClient, over a Tool row with a secret name populated,
to prove the wire response — not just the schema — never carries it.

Follows the FakeSession-dispatches-on-SQL-text pattern from test_rbac_enforcement.py so the
real require_authenticated / resolve_principal / has_global_role path runs unmodified.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

import middleware.rbac as rbac
from database import get_db
from tests.sqlcapture import render
from tools import router as tools_router

AUTH = {"Authorization": "Bearer test-token"}
USER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
EMAIL = "builder@okta.com"
SUB = "00uBUILDER"
TOOL_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
SECRET_NAME = "oap/tool/kendra/deadbeef"


class _ToolRow:
    """Stand-in for the `Tool` ORM row get_all_tools reads — a secret name populated."""

    def __init__(self):
        self.tool_id = TOOL_ID
        self.tool_server_name = "kendra"
        self.tool_name = "search"
        self.tool_description = "Search the knowledge base"
        self.input_schema = {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        }
        self.tool_server_url = "https://mcp.example.com/mcp"
        self.aws_secret_name = SECRET_NAME
        self.status = "active"
        self.auth_method = "m2m_auth0"
        self.deleted_at = None
        self.last_modified_date = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.last_modified_user = "admin@okta.com"


class _Scalars:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeResult:
    def __init__(self, *, value=None, row=None, rows=None):
        self._value, self._row, self._rows = value, row, rows or []

    def scalar(self):
        return self._value

    def one_or_none(self):
        return self._row

    def scalars(self):
        return _Scalars(self._rows)


class FakeSession:
    """Dispatches on SQL text so tests configure state, not call order."""

    def __init__(self, *, super_admin: bool):
        self.super_admin = super_admin

    async def execute(self, stmt, params=None):
        sql, params = render(stmt, params)
        if "FROM studio_user" in sql:
            return FakeResult(row=(USER_ID, EMAIL, "active"))
        if "FROM studio_role_assignment" in sql and "entity_type IS NULL" in sql:
            return FakeResult(value=1 if self.super_admin else None)
        if "FROM agent_tools" in sql:
            return FakeResult(rows=[_ToolRow()])
        raise AssertionError(f"unexpected SQL: {sql[:160]}")

    async def commit(self):
        pass

    async def rollback(self):
        pass


def make_client(session: FakeSession) -> TestClient:
    app = FastAPI()
    app.include_router(tools_router)

    async def _get_test_db():
        return session

    app.dependency_overrides[get_db] = _get_test_db
    return TestClient(app, raise_server_exceptions=False)


def claims():
    return {"sub": SUB, "email": EMAIL}


@pytest.fixture(autouse=True)
def clear_cache():
    rbac._user_cache.clear()
    yield
    rbac._user_cache.clear()


def test_get_all_tools_omits_aws_secret_name_for_a_non_super_admin():
    session = FakeSession(super_admin=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/tools", headers=AUTH)

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    # Sanity that the row really carries a secret name server-side, so the assertion below
    # is the serializer dropping a known-present field, not an empty fixture passing by luck.
    assert body[0]["mcpServerName"] == "kendra"
    assert body[0]["description"] == "Search the knowledge base"
    assert body[0]["inputSchema"]["required"] == ["query"]
    assert "awsSecretName" not in body[0]


def test_get_all_tools_omits_aws_secret_name_even_for_a_super_admin():
    """The list route has no Super-Admin branch at all — same shape for every caller.

    A Super Admin who wants the secret name uses the per-tool create/update response
    (ToolResponse), not this list endpoint.
    """
    session = FakeSession(super_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/tools", headers=AUTH)

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert "awsSecretName" not in body[0]


def test_get_all_tools_requires_authentication():
    session = FakeSession(super_admin=False)
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = make_client(session).get("/api/tools")

    assert resp.status_code == 401


# ── Tool status vocabulary (BTGAI-3257) ─────────────────────────────────────


def test_get_all_tools_serializes_the_stored_status():
    session = FakeSession(super_admin=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).get("/api/tools", headers=AUTH)

    assert resp.json()[0]["status"] == "active"


@pytest.mark.parametrize("unknown", ["draft", "inactive"])
def test_put_tool_refuses_an_unknown_status_with_a_422(unknown):
    session = FakeSession(super_admin=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session).put(
            f"/api/tools/{TOOL_ID}", json={"status": unknown}, headers=AUTH
        )

    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["body", "status"]
