"""Tests for src/mcp_server/email_resolver.resolve().

Covers the okta_users hit path and the _safe_id(email) fallback added for
symmetry with the connector identity resolver:
  1. hit                      — email in okta_users → okta_user_id
  2. miss + fallback enabled  — email absent → user:{_safe_id(email)}
  3. miss + fallback disabled — email absent → None
  4. case-normalization       — header casing must not change the resolved id

The DB is never touched: we seed the module's in-process map and a fresh
_loaded_at so resolve() skips its _load() refresh.
"""
from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest


def _resolver():
    from src.mcp_server import email_resolver
    return email_resolver


@pytest.fixture
def seeded(monkeypatch):
    """Seed the resolver map (no DB) and return the module."""
    er = _resolver()
    monkeypatch.setattr(er, "_map", {"known@okta.com": "00ualice1"}, raising=False)
    monkeypatch.setattr(er, "_loaded_at", time.monotonic(), raising=False)
    return er


def test_hit_returns_okta_user_id(seeded):
    assert seeded.resolve("known@okta.com") == "00ualice1"


def test_hit_is_case_insensitive(seeded):
    # Mixed-case header must resolve to the same okta_user_id.
    assert seeded.resolve("Known@OKTA.com") == "00ualice1"


def test_miss_falls_back_to_safe_id(seeded, monkeypatch):
    monkeypatch.setattr(seeded, "_SAFE_ID_FALLBACK", True, raising=False)
    # Mirrors the connector tuple format: alex.kirchner@okta.com -> alex-kirchner-at-okta-com
    assert seeded.resolve("alex.kirchner@okta.com") == "alex-kirchner-at-okta-com"


def test_miss_fallback_normalizes_casing(seeded, monkeypatch):
    monkeypatch.setattr(seeded, "_SAFE_ID_FALLBACK", True, raising=False)
    # Header casing must not change the derived id (case-insensitive emails).
    assert seeded.resolve("Alex.Kirchner@Okta.com") == "alex-kirchner-at-okta-com"


def test_miss_fallback_disabled_returns_none(seeded, monkeypatch):
    monkeypatch.setattr(seeded, "_SAFE_ID_FALLBACK", False, raising=False)
    assert seeded.resolve("nobody@okta.com") is None


def test_empty_email_returns_none(seeded):
    assert seeded.resolve("") is None


def test_safe_id_matches_connector_sanitizer(seeded):
    # Must stay identical to rag-connectors base_fga_sync._safe_id (max_len=36).
    assert seeded._safe_id("a.b@okta.com") == "a-b-at-okta-com"
    assert len(seeded._safe_id("x" * 50)) == 36


# ---------------------------------------------------------------------------
# _load() — the actual DB query, never exercised by the `seeded` fixture
# above (it pre-populates _map directly to avoid the DB).
# ---------------------------------------------------------------------------

def _mock_conn(cursor):
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = cursor
    return mock_conn


class TestLoad:
    def test_load_builds_lowercased_email_to_okta_id_map(self):
        er = _resolver()
        cursor = MagicMock()
        cursor.fetchall.return_value = [
            ("Alice@Okta.com", "00ualice1"),
            ("bob@okta.com", "00ubob2"),
        ]
        with patch("src.mcp_server.email_resolver.get_conn", return_value=_mock_conn(cursor)):
            result = er._load()

        assert result == {"alice@okta.com": "00ualice1", "bob@okta.com": "00ubob2"}

    def test_load_db_error_returns_empty_dict_not_raise(self):
        er = _resolver()
        with patch("src.mcp_server.email_resolver.get_conn", side_effect=Exception("db down")):
            result = er._load()

        assert result == {}


# ---------------------------------------------------------------------------
# resolve() refresh-trigger path — forces _load() when the map is empty or
# stale, without ever hitting the real DB.
# ---------------------------------------------------------------------------

class TestResolveRefreshTrigger:
    def test_empty_map_triggers_load(self, monkeypatch):
        er = _resolver()
        monkeypatch.setattr(er, "_map", {}, raising=False)
        monkeypatch.setattr(er, "_loaded_at", 0.0, raising=False)

        mock_load = MagicMock(return_value={"known@okta.com": "00ualice1"})
        monkeypatch.setattr(er, "_load", mock_load, raising=False)

        result = er.resolve("known@okta.com")

        mock_load.assert_called_once()
        assert result == "00ualice1"
        assert er._map == {"known@okta.com": "00ualice1"}

    def test_stale_map_triggers_reload(self, monkeypatch):
        er = _resolver()
        # Populate a map that would otherwise resolve, but mark it as expired.
        monkeypatch.setattr(er, "_map", {"stale@okta.com": "00ustale"}, raising=False)
        monkeypatch.setattr(er, "_loaded_at", 0.0, raising=False)  # far in the past

        mock_load = MagicMock(return_value={"known@okta.com": "00ualice1"})
        monkeypatch.setattr(er, "_load", mock_load, raising=False)

        result = er.resolve("known@okta.com")

        mock_load.assert_called_once()
        assert result == "00ualice1"

    def test_fresh_map_does_not_trigger_reload(self, seeded, monkeypatch):
        mock_load = MagicMock()
        monkeypatch.setattr(seeded, "_load", mock_load, raising=False)

        seeded.resolve("known@okta.com")

        mock_load.assert_not_called()
