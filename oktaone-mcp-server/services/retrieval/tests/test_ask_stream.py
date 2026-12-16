"""End-to-end: /ask-stream must honor the same identity precedence as
tools. Regression against future drift between MCP tools and the custom route."""

from unittest.mock import MagicMock
from starlette.testclient import TestClient

from src.mcp_server.server import mcp

app = mcp.streamable_http_app()


class _StubAgent:
    """Minimal RAGAgent stand-in — enough for ask_stream to reach 200 without
    touching OpenSearch/Bedrock. Adjust method names to whatever ask_stream
    actually calls on the agent."""
    def prepare(self, *a, **kw):
        return {"query_id": "q-test", "results": []}
    def stream_answer(self, *a, **kw):
        yield "hello"


def test_ask_stream_denies_no_identity(monkeypatch):
    monkeypatch.delenv("DEV_USER_ID", raising=False)
    client = TestClient(app)
    r = client.post("/ask-stream", json={"query": "hi"})
    assert r.status_code in (401, 403)


def test_ask_stream_accepts_m2m_x_user_id(monkeypatch):
    monkeypatch.setattr("src.mcp_server.server.RAGAgent", lambda: _StubAgent())
    monkeypatch.setattr("src.mcp_server.access._lookup_rule",
                        lambda *, user_id: {"daily_limit": 10_000})
    monkeypatch.setattr("src.mcp_server.access._check_and_increment",
                        lambda identity, daily_limit: (True, 1))
    monkeypatch.setattr("src.mcp_server.server.log_tool_call",
                        lambda *a, **kw: None)      # ← module-local binding
    # QueryHandler._write_audit hits Postgres — best-effort in prod, noise in tests.
    monkeypatch.setattr("src.query.query_handler.QueryHandler._write_audit",
                        lambda self, *a, **kw: None)

    client = TestClient(app)
    r = client.post(
        "/ask-stream",
        headers={"x-user-id": "langgraph_m2m_agent"},
        json={"query": "hi"},
    )
    assert r.status_code == 200
    assert "text/event-stream" in r.headers["content-type"]