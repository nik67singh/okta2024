"""The LangGraph proxy forwards only the operations Studio's UI uses (BTGAI-3833).

The proxy attaches the platform's LANGCHAIN_API_KEY, so it must not be a way to reach crons,
the store, stateless runs or other assistant/thread operations the UI never issues.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

import langgraph_proxy
from langgraph_proxy import is_allowed_operation, proxy_langgraph_request

ALLOWED = [
    ("POST", "threads"),
    ("POST", "threads/search"),
    ("GET", "threads/abc-123"),
    ("PATCH", "threads/abc-123"),
    ("GET", "threads/abc-123/state"),
    ("GET", "threads/abc-123/history"),
    ("POST", "threads/abc-123/history"),
    ("POST", "threads/abc-123/runs/stream"),
    ("GET", "threads/abc-123/stream"),
    ("GET", "threads/abc-123/runs/run_1/stream"),
    ("GET", "threads/abc-123/runs/run_1/join"),
    ("POST", "threads/abc-123/runs/run_1/cancel"),
    ("GET", "assistants/okta-one-orchestrator"),
    ("POST", "assistants/search"),
    ("POST", "assistants"),
    ("PATCH", "assistants/abc-123"),
    ("get", "threads/abc-123"),  # method matching is case-insensitive
]

DENIED = [
    # crons
    ("POST", "runs/crons"),
    ("POST", "runs/crons/search"),
    ("POST", "threads/abc-123/runs/crons"),
    ("DELETE", "runs/crons/abc-123"),
    # store
    ("PUT", "store/items"),
    ("GET", "store/items"),
    ("DELETE", "store/items"),
    ("POST", "store/namespaces"),
    # stateless runs
    ("POST", "runs"),
    ("POST", "runs/stream"),
    ("POST", "runs/wait"),
    # thread operations the UI never issues
    ("DELETE", "threads/abc-123"),
    ("DELETE", "assistants/abc-123"),
    ("POST", "threads/abc-123/copy"),
    ("POST", "threads/abc-123/state"),
    ("POST", "threads/abc-123/runs"),
    ("POST", "threads/abc-123/runs/wait"),
    # assistant operations the UI never issues
    ("POST", "assistants/abc-123/latest"),
    ("POST", "assistants/abc-123/versions"),
    # wrong method on an allowed path
    ("PUT", "threads/abc-123"),
    ("DELETE", "assistants"),
    # traversal / malformed paths
    ("GET", "threads/../store/items"),
    ("GET", "threads/%2e%2e/store/items"),
    ("GET", "threads/./state"),
    ("GET", "threads//state"),
    ("GET", "threads/abc-123/state/"),
    ("GET", "threads/abc.123"),
    ("GET", "assistants/abc/../../store/items"),
    ("GET", ""),
    ("GET", "ok"),
]


@pytest.mark.parametrize("method,path", ALLOWED)
def test_ui_operations_are_allowed(method, path):
    assert is_allowed_operation(method, path)


@pytest.mark.parametrize("method,path", DENIED)
def test_everything_else_is_denied(method, path):
    assert not is_allowed_operation(method, path)


def _request(method: str, headers: dict | None = None):
    request = MagicMock()
    request.method = method
    request.headers = headers or {}
    request.url.query = ""
    request.body = AsyncMock(return_value=b"")
    return request


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path", [("PUT", "store/items"), ("POST", "runs/crons")])
async def test_denied_operation_returns_403_without_contacting_upstream(method, path):
    request = _request(method, {"x-deployment-id": "okta-one"})
    with patch.object(langgraph_proxy, "get_http_client") as get_client:
        with pytest.raises(HTTPException) as exc:
            await proxy_langgraph_request(path, request)
    assert exc.value.status_code == 403
    get_client.assert_not_called()


@pytest.mark.asyncio
async def test_denied_operation_is_refused_before_deployment_lookup():
    """A forbidden operation must 403 even for an unknown deployment, never reach resolve_deployment."""
    request = _request("PUT", {"x-deployment-id": "does-not-exist"})
    with pytest.raises(HTTPException) as exc:
        await proxy_langgraph_request("store/items", request)
    assert exc.value.status_code == 403
