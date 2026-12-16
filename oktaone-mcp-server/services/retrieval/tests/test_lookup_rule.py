"""_lookup_rule caches allowlist rows in Valkey. These tests lock the
three cache states (hit, miss, none-sentinel) and the fail-through
behavior when Valkey is unavailable."""

from unittest.mock import MagicMock, patch
import json
import pytest
from src.mcp_server import access


@pytest.fixture(autouse=True)
def _reset_valkey(monkeypatch):
    monkeypatch.setattr(access, "_valkey_client", None)
    monkeypatch.setattr(access, "_valkey_init",   False)


def test_cache_hit_skips_postgres(monkeypatch):
    fake = MagicMock()
    fake.get.return_value = json.dumps({"daily_limit": 500}).encode()
    monkeypatch.setattr(access, "_get_valkey", lambda: fake)

    with patch("src.db.get_conn") as pg:                        # ← real location
        rule = access._lookup_rule("00u_alice")

    assert rule == {"daily_limit": 500}
    pg.assert_not_called()


def test_none_sentinel_prevents_repeat_postgres_hits(monkeypatch):
    fake = MagicMock()
    fake.get.return_value = b"__none__"
    monkeypatch.setattr(access, "_get_valkey", lambda: fake)

    with patch("src.db.get_conn") as pg:
        assert access._lookup_rule("ghost_user") is None
    pg.assert_not_called()


def test_postgres_error_does_not_poison_cache(monkeypatch):
    fake = MagicMock()
    fake.get.return_value = None
    monkeypatch.setattr(access, "_get_valkey", lambda: fake)
    with patch("src.db.get_conn", side_effect=RuntimeError("db")):
        with pytest.raises(ValueError, match="database"):
            access._lookup_rule("00u_alice")
    fake.set.assert_not_called()

def test_cache_miss_populates(monkeypatch):
    """Cache miss → Postgres hit → cache write with TTL. The write is
    what turns the next request from a 5–20ms DB round-trip into a 1ms
    Valkey GET, so we lock the SET call shape."""
    fake = MagicMock()
    fake.get.return_value = None
    monkeypatch.setattr(access, "_get_valkey", lambda: fake)

    fake_cur = MagicMock()
    fake_cur.fetchone.return_value = {"daily_limit": 1000}
    fake_conn = MagicMock()
    fake_conn.__enter__.return_value.cursor.return_value.__enter__.return_value = fake_cur
    with patch("src.db.get_conn", return_value=fake_conn):
        rule = access._lookup_rule("00u_alice")

    assert rule == {"daily_limit": 1000}
    # SET was called with TTL — the shape we care about
    assert fake.set.called
    args, kwargs = fake.set.call_args
    assert args[0] == "mcp_rule:00u_alice"
    assert json.loads(args[1]) == {"daily_limit": 1000}
    assert kwargs.get("ex") == access._RULE_CACHE_TTL

def test_valkey_down_falls_through_to_postgres(monkeypatch):
    """Valkey outage must NOT block auth. Postgres remains the source of
    truth — we just pay the extra round-trip until Valkey recovers."""
    monkeypatch.setattr(access, "_get_valkey", lambda: None)

    fake_cur = MagicMock()
    fake_cur.fetchone.return_value = {"daily_limit": 500}
    fake_conn = MagicMock()
    fake_conn.__enter__.return_value.cursor.return_value.__enter__.return_value = fake_cur
    with patch("src.db.get_conn", return_value=fake_conn):
        assert access._lookup_rule("00u_alice") == {"daily_limit": 500}

def test_valkey_read_error_falls_through(monkeypatch):
    """Valkey UP but transient read error (network blip, timeout) —
    must fall through to Postgres, not fail-closed the auth path."""
    fake = MagicMock()
    fake.get.side_effect = RuntimeError("valkey timeout")
    monkeypatch.setattr(access, "_get_valkey", lambda: fake)

    fake_cur = MagicMock()
    fake_cur.fetchone.return_value = {"daily_limit": 500}
    fake_conn = MagicMock()
    fake_conn.__enter__.return_value.cursor.return_value.__enter__.return_value = fake_cur
    with patch("src.db.get_conn", return_value=fake_conn):
        assert access._lookup_rule("00u_alice") == {"daily_limit": 500}