"""Every route defined in rag_admin.py carries the Test-RAG admin gate; only /api/rag/access is public.

The unit tests in test_rag_proxy.py prove `require_rag_admin` itself. These prove it is the guard
on each route of the real app, so dropping it from the router (or adding an ungated route) fails.
"""
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import main
import rag_admin
import rag_proxy
from database import get_db
from middleware.rbac import Principal
from tests.test_rbac_policy import _iter_api_routes

PUBLIC_RAG_ROUTES = {("GET", "/api/rag/access")}


def _rag_routes():
    routes = {}
    for route in _iter_api_routes(main.app.routes):
        if route.endpoint.__module__ == rag_admin.__name__:
            for method in route.methods - {"HEAD", "OPTIONS"}:
                routes[(method, route.path)] = route
    return routes


def _dependency_calls(dependant):
    calls = []
    for dep in dependant.dependencies:
        calls.append(dep.call)
        calls.extend(_dependency_calls(dep))
    return calls


def _principal(*, super_admin, groups):
    return Principal(user_id=uuid4(), email="u@example.com", is_super_admin=super_admin, groups=groups)


@pytest.fixture
def client():
    app = main.app
    app.dependency_overrides[get_db] = lambda: None
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def test_the_rag_surface_is_the_expected_size():
    assert len(_rag_routes()) == 12


def test_every_rag_route_except_access_carries_require_rag_admin():
    for key, route in _rag_routes().items():
        carries_gate = rag_proxy.require_rag_admin in _dependency_calls(route.dependant)
        assert carries_gate is (key not in PUBLIC_RAG_ROUTES), key


@pytest.mark.parametrize("key", sorted(k for k in _rag_routes() if k not in PUBLIC_RAG_ROUTES))
def test_anonymous_caller_gets_401(client, key):
    method, path = key
    with patch.object(rag_admin, "call_rag_tool", new=AsyncMock(return_value={})) as call:
        response = client.request(method, path, json={})
    assert response.status_code == 401
    call.assert_not_called()


@pytest.mark.parametrize("key", sorted(k for k in _rag_routes() if k not in PUBLIC_RAG_ROUTES))
@pytest.mark.parametrize(
    "principal",
    [
        _principal(super_admin=False, groups=["some-other-group"]),
        _principal(super_admin=True, groups=["udp-rag-test-users"]),
    ],
    ids=["no-admin-group", "trial-cohort-group-only"],
)
def test_non_admin_group_member_gets_403_and_never_reaches_the_tool(client, key, principal):
    method, path = key
    main.app.dependency_overrides[rag_proxy._authenticated] = lambda: principal
    with patch.object(rag_admin, "call_rag_tool", new=AsyncMock(return_value={})) as call:
        response = client.request(method, path, json={})
    assert response.status_code == 403
    call.assert_not_called()


@pytest.mark.parametrize("key", sorted(k for k in _rag_routes() if k not in PUBLIC_RAG_ROUTES))
def test_full_admin_passes_the_gate(client, key):
    method, path = key
    admin = _principal(super_admin=False, groups=["udp-rag-test-admins"])
    main.app.dependency_overrides[rag_proxy._authenticated] = lambda: admin
    with patch.object(rag_admin, "call_rag_tool", new=AsyncMock(return_value={})):
        response = client.request(method, path, json={})
    assert response.status_code not in (401, 403)
