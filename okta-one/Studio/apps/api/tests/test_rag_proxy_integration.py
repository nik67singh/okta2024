"""
Integration + unit tests for rag_proxy.py.

Real-MCP tests (TestRagMcpDirectCall):
  Require a running port-forward: kubectl port-forward svc/rag-retrieval 8088:80
  Skipped automatically when not reachable.

Unit tests (TestRagProxyUnit):
  No real MCP or Okta required — httpx is fully intercepted.

Run locally with the local stack up:
  pytest Studio/apps/api/tests/test_rag_proxy_integration.py -v -s
"""
import json
import os
import socket
import pytest
import httpx

# ── Okta org ─────────────────────────────────────────────────────────────────
OKTA_ORG = "ooo-ai.oktapreview.com"

# Okta Applications
STUDIO_WEB_CLIENT_ID = "0oax9w4lsfEX3gxIw1d7"

# Local tunnel (kubectl port-forward svc/rag-retrieval 8088:80)
MCP_URL = os.getenv("TEST_MCP_URL", "http://localhost:8088/mcp")


def _mcp_reachable() -> bool:
    try:
        host, port = MCP_URL.split("//")[1].split("/")[0].split(":")
        s = socket.create_connection((host, int(port)), timeout=2)
        s.close()
        return True
    except Exception:
        return False


skip_if_no_mcp = pytest.mark.skipif(
    not _mcp_reachable(),
    reason=f"RAG MCP not reachable at {MCP_URL} — run `kubectl port-forward` first",
)


# ── Helper: call MCP directly ───────────────────────────────────────────────

def _jsonrpc_call(tool: str, args: dict, bearer: str | None = None) -> dict:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    payload = {
        "jsonrpc": "2.0", "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": args},
    }
    resp = httpx.post(MCP_URL, json=payload, headers=headers, timeout=30)
    raw = resp.text.strip()
    try:
        body = resp.json()
    except Exception:
        for line in raw.splitlines():
            if line.startswith("data:"):
                body = json.loads(line[5:].strip())
                break
        else:
            pytest.fail(f"Unparseable MCP response: {raw[:200]}")
    return body


# ── Tests: real MCP ──────────────────────────────────────────────────────────

class TestRagMcpDirectCall:
    """Hit the real MCP directly (no rag_proxy layer) to validate the server is healthy."""

    @skip_if_no_mcp
    def test_tools_list_returns_expected_tools(self):
        """tools/list returns all expected RAG tools with x-required-scope annotations."""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        resp = httpx.post(MCP_URL, json=payload, headers=headers, timeout=10)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text[:200]}"

        raw = resp.text.strip()
        body: dict = {}
        try:
            body = resp.json()
        except Exception:
            for line in raw.splitlines():
                if line.startswith("data:"):
                    body = json.loads(line[5:].strip())
                    break

        tools = body.get("result", {}).get("tools", [])
        assert len(tools) > 0, "No tools returned from MCP"

        tool_names = {t["name"] for t in tools}
        assert "search_knowledge_base" in tool_names
        assert "ask_rag_agent" in tool_names

        scoped = [t for t in tools if (t.get("annotations") or {}).get("x-required-scope")]
        assert len(scoped) == len(tools), (
            f"Not all tools have x-required-scope annotation. "
            f"Missing: {[t['name'] for t in tools if not (t.get('annotations') or {}).get('x-required-scope')]}"
        )

        valid_scopes = {"rag:search", "rag:audit", "rag:write", "rag:admin"}
        for t in tools:
            scope = (t.get("annotations") or {}).get("x-required-scope")
            assert scope in valid_scopes, f"Tool {t['name']} has unknown scope: {scope}"

    @skip_if_no_mcp
    def test_tools_list_406_without_accept_header(self):
        """MCP returns 406 if Accept header is missing."""
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        resp = httpx.post(MCP_URL, json=payload,
                          headers={"Content-Type": "application/json"}, timeout=10)
        assert resp.status_code == 406, (
            f"Expected 406 without Accept header, got {resp.status_code}"
        )

    @skip_if_no_mcp
    def test_search_returns_results_in_dev_mode(self):
        """search_knowledge_base returns results when DEV_USER_ID is set on the pod."""
        body = _jsonrpc_call(
            "search_knowledge_base",
            {"query": "okta employee onboarding", "k": 3},
        )
        result = body.get("result", {})
        is_error = result.get("isError", False)
        content = result.get("content", [])

        assert not is_error, f"MCP returned error: {content}"
        assert len(content) > 0, "No content in MCP result"

        tool_result = json.loads(content[0]["text"]) if content else {}
        assert "total_retrieved" in tool_result or "results" in tool_result, (
            f"Unexpected result shape: {list(tool_result.keys())}"
        )


# ── Tests: rag_proxy unit (no real MCP) ─────────────────────────────────────

class TestRagProxyUnit:
    """Unit tests for call_rag_tool and stream_rag — httpx fully intercepted."""

    def _setup_rag_proxy(self, monkeypatch):
        import sys, types
        for mod in ("boto3", "dotenv", "sqlalchemy", "sqlalchemy.ext.asyncio",
                    "sqlalchemy.orm", "asyncpg", "botocore", "botocore.config"):
            if mod not in sys.modules:
                sys.modules[mod] = types.ModuleType(mod)
        sys.modules["dotenv"].load_dotenv = lambda: None  # type: ignore[attr-defined]
        sys.modules["boto3"].session = types.SimpleNamespace(
            Session=lambda **kw: types.SimpleNamespace(client=lambda *a, **kw: None)
        )
        monkeypatch.setenv("UDP_RAG_SERVICE_URL", "http://rag-mcp/mcp")
        monkeypatch.setenv("OKTA_ISSUER", f"https://{OKTA_ORG}")
        monkeypatch.setenv("OKTA_AUDIENCE", STUDIO_WEB_CLIENT_ID)
        if "rag_proxy" in sys.modules:
            del sys.modules["rag_proxy"]
        import rag_proxy
        # config may already be cached when this file runs as part of the full suite,
        # so set the imported module values instead of relying on import-time env reads.
        rag_proxy.UDP_RAG_SERVICE_URL = "http://rag-mcp/mcp"
        rag_proxy.OKTA_ISSUER = f"https://{OKTA_ORG}"
        rag_proxy.OKTA_AUDIENCE = STUDIO_WEB_CLIENT_ID
        rag_proxy._http_client = None
        return rag_proxy

    def _mock_response(self, text='data: {"jsonrpc":"2.0","id":1,"result":{"content":[{"text":"{}"}]}}\n\n'):
        from unittest.mock import MagicMock
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = text
        return mock_resp

    def _mock_client(self, captured, mock_resp):
        from unittest.mock import AsyncMock
        client = AsyncMock()
        client.post = AsyncMock(side_effect=lambda url, json, headers: (
            captured.update({"auth": headers.get("Authorization"), "headers": headers}) or mock_resp
        ))
        return client

    @pytest.mark.asyncio
    async def test_user_token_forwarded_as_bearer(self, monkeypatch):
        """User token is forwarded directly as Authorization: Bearer."""
        rag_proxy = self._setup_rag_proxy(monkeypatch)
        captured: dict = {}
        monkeypatch.setattr(rag_proxy, "get_http_client", lambda: self._mock_client(captured, self._mock_response()))

        await rag_proxy.call_rag_tool(
            tool="search_knowledge_base",
            arguments={"query": "test"},
            raw_user_token="user-access-token",
        )

        assert captured.get("auth") == "Bearer user-access-token"

    @pytest.mark.asyncio
    async def test_no_user_token_sends_no_auth_header(self, monkeypatch):
        """When raw_user_token is None, no Authorization header is sent."""
        rag_proxy = self._setup_rag_proxy(monkeypatch)
        captured: dict = {}
        monkeypatch.setattr(rag_proxy, "get_http_client", lambda: self._mock_client(captured, self._mock_response()))

        await rag_proxy.call_rag_tool(
            tool="search_knowledge_base",
            arguments={"query": "test"},
            raw_user_token=None,
        )

        assert captured.get("auth") is None

    @pytest.mark.asyncio
    async def test_agent_id_sets_verified_agent_header(self, monkeypatch):
        """agent_id is forwarded as X-Verified-Agent-Id header."""
        rag_proxy = self._setup_rag_proxy(monkeypatch)
        captured: dict = {}
        monkeypatch.setattr(rag_proxy, "get_http_client", lambda: self._mock_client(captured, self._mock_response()))

        await rag_proxy.call_rag_tool(
            tool="search_knowledge_base",
            arguments={"query": "test"},
            raw_user_token="tok",
            agent_id="abc-123-uuid",
        )

        assert captured["headers"].get("X-Verified-Agent-Id") == "abc-123-uuid"

    @pytest.mark.asyncio
    async def test_no_agent_id_omits_verified_agent_header(self, monkeypatch):
        """X-Verified-Agent-Id is not set when agent_id is None."""
        rag_proxy = self._setup_rag_proxy(monkeypatch)
        captured: dict = {}
        monkeypatch.setattr(rag_proxy, "get_http_client", lambda: self._mock_client(captured, self._mock_response()))

        await rag_proxy.call_rag_tool(
            tool="search_knowledge_base",
            arguments={"query": "test"},
            raw_user_token="tok",
        )

        assert "X-Verified-Agent-Id" not in captured.get("headers", {})

    @pytest.mark.asyncio
    async def test_stream_rag_user_token_forwarded(self, monkeypatch):
        """stream_rag forwards user token as Authorization: Bearer."""
        rag_proxy = self._setup_rag_proxy(monkeypatch)
        captured: dict = {}

        from unittest.mock import MagicMock
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def fake_stream(method, url, json, headers):
            captured.update({"auth": headers.get("Authorization")})
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.headers = {"content-type": "text/event-stream"}
            async def _aiter():
                yield b'data: {"type":"chunk","text":"hi"}\n\n'
            mock_resp.aiter_bytes = _aiter
            yield mock_resp

        mock_client = MagicMock()
        mock_client.stream = fake_stream
        monkeypatch.setattr(rag_proxy, "get_http_client", lambda: mock_client)

        chunks = [c async for c in rag_proxy.stream_rag("/ask-stream", {"query": "test"}, raw_user_token="stream-token")]
        assert captured.get("auth") == "Bearer stream-token"
        assert len(chunks) > 0

    @pytest.mark.asyncio
    async def test_stream_rag_no_token_no_auth_header(self, monkeypatch):
        """stream_rag sends no Authorization header when raw_user_token is None."""
        rag_proxy = self._setup_rag_proxy(monkeypatch)
        captured: dict = {}

        from unittest.mock import MagicMock
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def fake_stream(method, url, json, headers):
            captured.update({"auth": headers.get("Authorization")})
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.headers = {"content-type": "text/event-stream"}
            async def _aiter():
                yield b'data: {}\n\n'
            mock_resp.aiter_bytes = _aiter
            yield mock_resp

        mock_client = MagicMock()
        mock_client.stream = fake_stream
        monkeypatch.setattr(rag_proxy, "get_http_client", lambda: mock_client)

        chunks = [c async for c in rag_proxy.stream_rag("/ask-stream", {"query": "test"}, raw_user_token=None)]
        assert captured.get("auth") is None

    @pytest.mark.asyncio
    async def test_stream_rag_agent_id_sets_verified_agent_header(self, monkeypatch):
        """stream_rag forwards agent_id as X-Verified-Agent-Id (mirrors call_rag_tool),
        so Test RAG's Ask/Playground tabs scope by the selected skill."""
        rag_proxy = self._setup_rag_proxy(monkeypatch)
        captured: dict = {}

        from unittest.mock import MagicMock
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def fake_stream(method, url, json, headers):
            captured.update({"headers": headers})
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.headers = {"content-type": "text/event-stream"}
            async def _aiter():
                yield b'data: {"type":"chunk","text":"hi"}\n\n'
            mock_resp.aiter_bytes = _aiter
            yield mock_resp

        mock_client = MagicMock()
        mock_client.stream = fake_stream
        monkeypatch.setattr(rag_proxy, "get_http_client", lambda: mock_client)

        chunks = [c async for c in rag_proxy.stream_rag(
            "/ask-stream", {"query": "test"}, raw_user_token="tok", agent_id="skill-123",
        )]
        assert captured["headers"].get("X-Verified-Agent-Id") == "skill-123"
        assert len(chunks) > 0

    @pytest.mark.asyncio
    async def test_stream_rag_no_agent_id_omits_verified_agent_header(self, monkeypatch):
        """stream_rag omits X-Verified-Agent-Id when agent_id is None."""
        rag_proxy = self._setup_rag_proxy(monkeypatch)
        captured: dict = {}

        from unittest.mock import MagicMock
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def fake_stream(method, url, json, headers):
            captured.update({"headers": headers})
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.headers = {"content-type": "text/event-stream"}
            async def _aiter():
                yield b'data: {}\n\n'
            mock_resp.aiter_bytes = _aiter
            yield mock_resp

        mock_client = MagicMock()
        mock_client.stream = fake_stream
        monkeypatch.setattr(rag_proxy, "get_http_client", lambda: mock_client)

        chunks = [c async for c in rag_proxy.stream_rag(
            "/ask-stream", {"query": "test"}, raw_user_token="tok",
        )]
        assert "X-Verified-Agent-Id" not in captured.get("headers", {})
        assert len(chunks) > 0
