"""Tests for the Okta people-directory lookup route — GET /api/users/search
(user_routes.py). Lives in its own file since test_user_sync.py is scoped to /sync.

Mocks at the module's own client-getter boundary with unittest.mock, following
test_rag_proxy_integration.py's convention (no request-matching library).
"""
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

import user_routes
from database import get_db
from okta_directory_client import OktaDirectoryNotConfigured

RAW_USER = {
    "id": "00u1abc",
    "status": "ACTIVE",
    "profile": {
        "firstName": "Jane",
        "lastName": "Doe",
        "email": "jane.doe@okta.com",
        "login": "jane.doe@okta.com",
    },
}


def make_client():
    app = FastAPI()
    app.include_router(user_routes.router)
    app.dependency_overrides[user_routes._authenticated_only] = lambda: object()
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app, raise_server_exceptions=False)


def test_search_by_q_returns_mapped_summary():
    fake_client = AsyncMock()
    fake_client.search_users = AsyncMock(return_value=[RAW_USER])
    with patch.object(user_routes, "get_okta_directory_client", return_value=fake_client):
        resp = make_client().get("/api/users/search", params={"q": "jane"})

    assert resp.status_code == 200
    assert resp.json()["users"] == [
        {"fullName": "Jane Doe", "email": "jane.doe@okta.com"}
    ]
    fake_client.search_users.assert_awaited_once_with(q="jane", search=None, limit=20)


def test_search_by_search_expression():
    fake_client = AsyncMock()
    fake_client.search_users = AsyncMock(return_value=[RAW_USER])
    with patch.object(user_routes, "get_okta_directory_client", return_value=fake_client):
        resp = make_client().get(
            "/api/users/search", params={"search": 'profile.department eq "Engineering"'}
        )

    assert resp.status_code == 200
    assert len(resp.json()["users"]) == 1


def test_requires_q_or_search():
    resp = make_client().get("/api/users/search")
    assert resp.status_code == 400


def test_whitespace_only_q_is_rejected_not_treated_as_present():
    """A bare space is truthy in Python — must not sail past the 'required' guard into an
    unintended broad/unfiltered Okta lookup.
    """
    resp = make_client().get("/api/users/search", params={"q": "   "})
    assert resp.status_code == 400


def test_whitespace_only_search_is_rejected():
    resp = make_client().get("/api/users/search", params={"search": "   "})
    assert resp.status_code == 400


def test_q_is_stripped_before_being_sent_to_okta():
    fake_client = AsyncMock()
    fake_client.search_users = AsyncMock(return_value=[])
    with patch.object(user_routes, "get_okta_directory_client", return_value=fake_client):
        resp = make_client().get("/api/users/search", params={"q": "  jane  "})

    assert resp.status_code == 200
    fake_client.search_users.assert_awaited_once_with(q="jane", search=None, limit=20)


def test_503_when_not_configured():
    with patch.object(
        user_routes, "get_okta_directory_client", side_effect=OktaDirectoryNotConfigured()
    ):
        resp = make_client().get("/api/users/search", params={"q": "jane"})
    assert resp.status_code == 503


def test_502_on_connect_error():
    fake_client = AsyncMock()
    fake_client.search_users = AsyncMock(side_effect=httpx.ConnectError("boom"))
    with patch.object(user_routes, "get_okta_directory_client", return_value=fake_client):
        resp = make_client().get("/api/users/search", params={"q": "jane"})
    assert resp.status_code == 502


def test_504_on_timeout():
    fake_client = AsyncMock()
    fake_client.search_users = AsyncMock(side_effect=httpx.TimeoutException("boom"))
    with patch.object(user_routes, "get_okta_directory_client", return_value=fake_client):
        resp = make_client().get("/api/users/search", params={"q": "jane"})
    assert resp.status_code == 504


def test_400_when_okta_rejects_search_expression():
    request = httpx.Request("GET", "https://example.okta.com/api/v1/users")
    response = httpx.Response(400, request=request, text="Invalid search expression")
    fake_client = AsyncMock()
    fake_client.search_users = AsyncMock(
        side_effect=httpx.HTTPStatusError("bad", request=request, response=response)
    )
    with patch.object(user_routes, "get_okta_directory_client", return_value=fake_client):
        resp = make_client().get("/api/users/search", params={"search": "not valid scim"})
    assert resp.status_code == 400


def test_502_on_okta_non_200():
    request = httpx.Request("GET", "https://example.okta.com/api/v1/users")
    response = httpx.Response(500, request=request, text="upstream error")
    fake_client = AsyncMock()
    fake_client.search_users = AsyncMock(
        side_effect=httpx.HTTPStatusError("bad", request=request, response=response)
    )
    with patch.object(user_routes, "get_okta_directory_client", return_value=fake_client):
        resp = make_client().get("/api/users/search", params={"q": "jane"})
    assert resp.status_code == 502


def test_401_when_unauthenticated():
    app = FastAPI()
    app.include_router(user_routes.router)
    app.dependency_overrides[get_db] = lambda: None
    # No override for _authenticated_only — the real require_authenticated() guard runs.
    resp = TestClient(app, raise_server_exceptions=False).get(
        "/api/users/search", params={"q": "jane"}
    )
    assert resp.status_code == 401
