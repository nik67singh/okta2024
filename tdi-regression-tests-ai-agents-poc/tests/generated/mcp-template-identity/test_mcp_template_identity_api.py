"""Generated from intake 'mcp-template-identity' by /tdi-test-gen:test-from-jira.

In-process API tests: the real template MCP app runs inside the test through
Starlette's TestClient. No network, no credentials.
Run with the command recorded in reports/test-gen/mcp-template-identity/blueprint.md
(from the _template service directory). Edits are overwritten by the next run.
"""
import importlib
import json

import pytest
from starlette.testclient import TestClient

# Expected values copied from the intake.
SERVICE_NAME = "__SERVICE__"
MCP_PATH = "/mcp"
TOOL_NAME = "hello"

# 127.0.0.1 is an allowed host for the SDK's DNS-rebinding protection.
BASE_URL = "http://127.0.0.1:8080"
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def client():
    """One client for the module: the streamable-HTTP session manager can only start once per app."""
    import dotenv

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)
        server = importlib.import_module("src.mcp_server.server")
    app = server.mcp.streamable_http_app()
    with TestClient(app, base_url=BASE_URL) as test_client:  # runs the app lifespan
        yield test_client


def rpc(client, method, params=None, headers=None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return client.post(MCP_PATH, content=json.dumps(body), headers={**MCP_HEADERS, **(headers or {})})


def rpc_result(response):
    """The JSON-RPC result from a JSON or server-sent-events response body."""
    if response.headers.get("content-type", "").startswith("application/json"):
        message = response.json()
    else:
        data_lines = [line[len("data:"):].strip() for line in response.text.splitlines() if line.startswith("data:")]
        assert data_lines, f"no SSE data line in response: {response.text[:300]!r}"
        message = json.loads(data_lines[-1])
    assert "error" not in message, f"JSON-RPC error: {message.get('error')}"
    return message["result"]


# REQ-05: tools/list lists the hello tool.
def test_req05_tools_list_includes_hello(client):
    response = rpc(client, "tools/list")
    assert response.status_code == 200, response.text[:300]
    names = [tool["name"] for tool in rpc_result(response)["tools"]]
    assert TOOL_NAME in names


# REQ-06: tools/call hello with x-user-id greets that user.
def test_req06_hello_greets_the_header_user(client, monkeypatch):
    monkeypatch.delenv("DEV_USER_ID", raising=False)
    response = rpc(client, "tools/call", {"name": TOOL_NAME, "arguments": {}}, headers={"x-user-id": "alice"})
    assert response.status_code == 200, response.text[:300]
    result = rpc_result(response)
    assert result.get("isError") is False
    assert [c["text"] for c in result["content"]] == [f"Hello from {SERVICE_NAME}, alice"]


# REQ-07: no identity -> MCP error result, not an HTTP error.
def test_req07_hello_without_identity_is_an_error_result(client, monkeypatch):
    monkeypatch.delenv("DEV_USER_ID", raising=False)
    response = rpc(client, "tools/call", {"name": TOOL_NAME, "arguments": {}})
    assert response.status_code == 200, response.text[:300]
    result = rpc_result(response)
    assert result.get("isError") is True
    assert any("No user identity found" in c.get("text", "") for c in result["content"])


# REQ-08: a request addressed to another host is refused (DNS-rebinding protection).
def test_req08_unknown_host_is_refused(client):
    response = rpc(client, "tools/list", headers={"Host": "evil.example.com"})
    assert response.status_code == 421
    assert response.text == "Invalid Host header"


# REQ-09: the client must accept both JSON and server-sent events.
def test_req09_json_only_accept_header_is_refused(client):
    response = rpc(client, "tools/list", headers={"Accept": "application/json"})
    assert response.status_code == 406
