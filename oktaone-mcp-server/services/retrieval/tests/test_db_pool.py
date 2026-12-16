"""Tests for src/db/__init__ — the shared psycopg2 ThreadedConnectionPool
wrapper used by every module that talks to Postgres.

Business scenarios covered:
  1. _get_pool() lazily constructs a single pool (reads PG_CONN / PG_POOL_MAX
     from the environment) and reuses it across calls (module-level singleton).
  2. _checkout_live() returns a connection immediately when it passes the
     `SELECT 1` liveness probe.
  3. A connection that the pool believes is open but the DB actually closed
     (idle-timeout/NAT reset) fails the probe; it's discarded (closed) and a
     fresh one is retried rather than handing a dead connection to the caller.
  4. A connection already marked .closed is discarded without even probing it.
  5. If every connection in the pool is dead, the last psycopg2 error is
     raised (no infinite retry).
  6. get_conn() commits on success and puts the connection back in the pool;
     on an exception inside the `with` block it rolls back (not commits) and
     still returns the connection to the pool.
"""
from unittest.mock import MagicMock, patch

import psycopg2
import pytest

import src.db as db_module


@pytest.fixture(autouse=True)
def _reset_pool(monkeypatch):
    monkeypatch.setattr(db_module, "_pool", None)


# ---------------------------------------------------------------------------
# 1. _get_pool()
# ---------------------------------------------------------------------------

class TestGetPool:
    def test_get_pool_constructs_once_and_caches(self, monkeypatch):
        monkeypatch.setenv("PG_CONN", "postgresql://user:pass@host/db")
        monkeypatch.delenv("PG_POOL_MAX", raising=False)
        mock_pool_instance = MagicMock()

        with patch("src.db.psycopg2.pool.ThreadedConnectionPool", return_value=mock_pool_instance) as mock_ctor:
            first = db_module._get_pool()
            second = db_module._get_pool()

        assert first is second is mock_pool_instance
        mock_ctor.assert_called_once_with(minconn=2, maxconn=20, dsn="postgresql://user:pass@host/db")

    def test_get_pool_respects_pg_pool_max_env_var(self, monkeypatch):
        monkeypatch.setenv("PG_CONN", "postgresql://user:pass@host/db")
        monkeypatch.setenv("PG_POOL_MAX", "5")

        with patch("src.db.psycopg2.pool.ThreadedConnectionPool") as mock_ctor:
            db_module._get_pool()

        _, kwargs = mock_ctor.call_args
        assert kwargs["maxconn"] == 5


# ---------------------------------------------------------------------------
# 2, 3, 4, 5. _checkout_live()
# ---------------------------------------------------------------------------

class TestCheckoutLive:
    def _pool_with_conns(self, conns, maxconn=None):
        pool = MagicMock()
        pool.maxconn = maxconn if maxconn is not None else len(conns)
        pool.getconn.side_effect = conns
        return pool

    def test_healthy_connection_returned_immediately(self):
        good_conn = MagicMock()
        good_conn.closed = False
        cursor = MagicMock()
        good_conn.cursor.return_value.__enter__.return_value = cursor

        pool = self._pool_with_conns([good_conn])
        result = db_module._checkout_live(pool)

        assert result is good_conn
        cursor.execute.assert_called_once_with("SELECT 1")
        pool.putconn.assert_not_called()

    def test_already_closed_connection_discarded_without_probe(self):
        closed_conn = MagicMock()
        closed_conn.closed = True
        good_conn = MagicMock()
        good_conn.closed = False
        good_conn.cursor.return_value.__enter__.return_value = MagicMock()

        pool = self._pool_with_conns([closed_conn, good_conn])
        result = db_module._checkout_live(pool)

        assert result is good_conn
        pool.putconn.assert_called_once_with(closed_conn, close=True)
        closed_conn.cursor.assert_not_called()

    def test_dead_connection_fails_probe_and_is_retried(self):
        dead_conn = MagicMock()
        dead_conn.closed = False
        dead_conn.cursor.return_value.__enter__.side_effect = psycopg2.OperationalError("connection already closed")

        good_conn = MagicMock()
        good_conn.closed = False
        good_conn.cursor.return_value.__enter__.return_value = MagicMock()

        pool = self._pool_with_conns([dead_conn, good_conn])
        result = db_module._checkout_live(pool)

        assert result is good_conn
        pool.putconn.assert_called_once_with(dead_conn, close=True)

    def test_all_connections_dead_raises_last_error(self):
        dead_conn = MagicMock()
        dead_conn.closed = False
        error = psycopg2.OperationalError("connection already closed")
        dead_conn.cursor.return_value.__enter__.side_effect = error

        pool = self._pool_with_conns([dead_conn, dead_conn], maxconn=2)

        with pytest.raises(psycopg2.OperationalError):
            db_module._checkout_live(pool)


# ---------------------------------------------------------------------------
# 6. get_conn() — commit / rollback semantics
# ---------------------------------------------------------------------------

class TestGetConn:
    def test_commits_and_returns_conn_to_pool_on_success(self):
        mock_conn = MagicMock()
        mock_pool = MagicMock()

        with patch.object(db_module, "_get_pool", return_value=mock_pool), \
             patch.object(db_module, "_checkout_live", return_value=mock_conn):
            with db_module.get_conn() as conn:
                assert conn is mock_conn

        mock_conn.commit.assert_called_once()
        mock_conn.rollback.assert_not_called()
        mock_pool.putconn.assert_called_once_with(mock_conn)

    def test_rolls_back_and_still_returns_conn_to_pool_on_exception(self):
        mock_conn = MagicMock()
        mock_pool = MagicMock()

        with patch.object(db_module, "_get_pool", return_value=mock_pool), \
             patch.object(db_module, "_checkout_live", return_value=mock_conn):
            with pytest.raises(ValueError):
                with db_module.get_conn() as conn:
                    raise ValueError("query failed")

        mock_conn.rollback.assert_called_once()
        mock_conn.commit.assert_not_called()
        mock_pool.putconn.assert_called_once_with(mock_conn)
