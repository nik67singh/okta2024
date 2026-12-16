"""Tests for src/api/main.py — the FastAPI REST surface over QueryHandler and
the page-chat pipeline. Uses TestClient without triggering the app's lifespan
(the MCP session-manager startup), so only the plain HTTP routes are
exercised — matching the existing test_ask_stream.py convention of testing
routes directly against a constructed app.

Business scenarios covered:
  1. GET /health reports ok status and the configured index name.
  2. POST /query: local-dev path uses the request body's user_id; the OKTA
     path requires an x-user-id header and 401s without one; a handler
     exception is surfaced as a 500 with the error message (never a raw
     traceback/crash).
  3. POST /chat/page: same OKTA-header precedence as /query; delegates to
     run_page_chat with the resolved user_id.
  4. GET /query/{query_id}/sources returns the stored chunks for a past
     query, and 500s (rather than crashing) on a DB error.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from starlette.testclient import TestClient

from src.api import main


client = TestClient(main.app)


def _fake_query_response(query_id="q-1", user_id="00u_alice"):
    return SimpleNamespace(
        query_id=query_id, query_text="how do I reset my password",
        user_id=user_id, total_retrieved=5, total_permitted=3,
        fga_filtered_count=2, retrieval_ms=10, fga_ms=5, total_ms=15,
        results=[],
    )


# ---------------------------------------------------------------------------
# 1. /health
# ---------------------------------------------------------------------------

def test_health_returns_ok():
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "index" in body


# ---------------------------------------------------------------------------
# 2. /query
# ---------------------------------------------------------------------------

class TestQuery:
    def test_local_dev_uses_body_user_id(self, monkeypatch):
        monkeypatch.delenv("OKTA_ENABLED", raising=False)
        stub_handler = MagicMock()
        stub_handler.run.return_value = _fake_query_response(user_id="00u_alice")
        monkeypatch.setattr(main, "handler", stub_handler)

        resp = client.post("/query", json={"user_id": "00u_alice", "query_text": "reset password"})

        assert resp.status_code == 200
        body = resp.json()
        assert body["user_id"] == "00u_alice"
        assert body["total_retrieved"] == 5
        stub_handler.run.assert_called_once_with("00u_alice", "reset password", 5)

    def test_okta_enabled_requires_x_user_id_header(self, monkeypatch):
        monkeypatch.setenv("OKTA_ENABLED", "true")

        resp = client.post("/query", json={"user_id": "00u_alice", "query_text": "reset password"})

        assert resp.status_code == 401
        monkeypatch.delenv("OKTA_ENABLED", raising=False)

    def test_okta_enabled_uses_header_over_body_user_id(self, monkeypatch):
        monkeypatch.setenv("OKTA_ENABLED", "true")
        stub_handler = MagicMock()
        stub_handler.run.return_value = _fake_query_response(user_id="header-user")
        monkeypatch.setattr(main, "handler", stub_handler)

        resp = client.post(
            "/query",
            json={"user_id": "body-user", "query_text": "reset password"},
            headers={"x-user-id": "header-user"},
        )

        assert resp.status_code == 200
        stub_handler.run.assert_called_once_with("header-user", "reset password", 5)
        monkeypatch.delenv("OKTA_ENABLED", raising=False)

    def test_handler_exception_returns_500(self, monkeypatch):
        monkeypatch.delenv("OKTA_ENABLED", raising=False)
        stub_handler = MagicMock()
        stub_handler.run.side_effect = Exception("opensearch unreachable")
        monkeypatch.setattr(main, "handler", stub_handler)

        resp = client.post("/query", json={"user_id": "00u_alice", "query_text": "reset password"})

        assert resp.status_code == 500
        assert "opensearch unreachable" in resp.json()["detail"]


# ---------------------------------------------------------------------------
# 3. /chat/page
# ---------------------------------------------------------------------------

class TestChatPage:
    def _payload(self, user_id="00u_alice"):
        return {
            "page_text": "body", "page_title": "Title", "page_url": "https://x/y",
            "question": "what is this?", "user_id": user_id,
        }

    def test_okta_enabled_requires_x_user_id_header(self, monkeypatch):
        monkeypatch.setenv("OKTA_ENABLED", "true")

        resp = client.post("/chat/page", json=self._payload())

        assert resp.status_code == 401
        monkeypatch.delenv("OKTA_ENABLED", raising=False)

    def test_local_dev_delegates_to_run_page_chat_with_body_user_id(self, monkeypatch):
        monkeypatch.delenv("OKTA_ENABLED", raising=False)
        captured = {}

        async def fake_run_page_chat(req):
            captured["user_id"] = req.user_id
            return {"ok": True}

        with patch("src.api.main.run_page_chat", fake_run_page_chat):
            resp = client.post("/chat/page", json=self._payload(user_id="00u_alice"))

        assert resp.status_code == 200
        assert captured["user_id"] == "00u_alice"

    def test_okta_enabled_overrides_body_user_id_with_header(self, monkeypatch):
        monkeypatch.setenv("OKTA_ENABLED", "true")
        captured = {}

        async def fake_run_page_chat(req):
            captured["user_id"] = req.user_id
            return {"ok": True}

        with patch("src.api.main.run_page_chat", fake_run_page_chat):
            resp = client.post(
                "/chat/page", json=self._payload(user_id="body-user"),
                headers={"x-user-id": "header-user"},
            )

        assert resp.status_code == 200
        assert captured["user_id"] == "header-user"
        monkeypatch.delenv("OKTA_ENABLED", raising=False)


# ---------------------------------------------------------------------------
# 4. /query/{query_id}/sources
# ---------------------------------------------------------------------------

class TestQuerySources:
    def test_returns_stored_sources(self):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [{"rank": 1, "title": "Doc A"}]
        mock_conn.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

        with patch("src.api.main.get_conn", return_value=mock_conn):
            resp = client.get("/query/q-1/sources")

        assert resp.status_code == 200
        body = resp.json()
        assert body["query_id"] == "q-1"
        assert body["sources"] == [{"rank": 1, "title": "Doc A"}]

    def test_db_error_returns_500(self):
        with patch("src.api.main.get_conn", side_effect=Exception("db down")):
            resp = client.get("/query/q-1/sources")

        assert resp.status_code == 500
        assert "db down" in resp.json()["detail"]
