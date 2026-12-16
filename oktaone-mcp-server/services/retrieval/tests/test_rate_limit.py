"""Tests for the rate-limiting, access-enforcement, and audit-logging
internals of src/mcp_server/access.py that aren't covered by
test_lookup_rule.py, test_tool_scope.py, or test_enforce_access.py.

Business scenarios covered:
  1. _check_and_increment sets a day-boundary expiry only on the first call
     of the day (Valkey TTL < 0), so the counter naturally resets at UTC
     midnight without a separate cron/cleanup job.
  2. Calls under the daily limit are allowed; calls at/over the limit are
     denied, with the actual count surfaced for the error message.
  3. Any Valkey error, or no Valkey client at all, fails OPEN (allowed=True)
     — availability of the tool takes priority over strict rate limiting.
  4. enforce_access denies M2M (is_delegated=True) callers that have no
     explicit row in mcp_access_rules (fail-closed allowlist for M2M).
  5. enforce_access raises when the per-user rate limit has been exceeded.
  6. log_tool_call writes an audit row on success and NEVER raises even if
     the DB write fails (fire-and-forget — a broken audit log must not
     break the tool call itself).
  7. _get_valkey lazily connects once and caches the client (or None) across
     subsequent calls within the process lifetime.
"""
from unittest.mock import MagicMock, patch

import pytest

from src.mcp_server import access


@pytest.fixture(autouse=True)
def _reset_valkey(monkeypatch):
    monkeypatch.setattr(access, "_valkey_client", None)
    monkeypatch.setattr(access, "_valkey_init", False)


class _ImmediateExecutor:
    """Runs submitted work synchronously so audit-log tests don't race a
    background thread."""

    def submit(self, fn, *args, **kwargs):
        fn(*args, **kwargs)
        return None


# ---------------------------------------------------------------------------
# 1 & 2. _check_and_increment
# ---------------------------------------------------------------------------

class TestCheckAndIncrement:
    def _pipe(self, count, ttl):
        pipe = MagicMock()
        pipe.execute.return_value = [count, ttl]
        return pipe

    def test_first_call_of_day_sets_midnight_expiry(self, monkeypatch):
        fake_client = MagicMock()
        fake_client.pipeline.return_value = self._pipe(1, -1)  # no TTL yet
        monkeypatch.setattr(access, "_get_valkey", lambda: fake_client)

        allowed, count = access._check_and_increment("00u_alice", daily_limit=100)

        assert allowed is True
        assert count == 1
        fake_client.expire.assert_called_once()
        key_arg = fake_client.expire.call_args[0][0]
        assert key_arg.startswith("mcp_rate:00u_alice:")

    def test_under_limit_allowed_no_new_expiry_set(self, monkeypatch):
        fake_client = MagicMock()
        fake_client.pipeline.return_value = self._pipe(5, 3600)  # TTL already set
        monkeypatch.setattr(access, "_get_valkey", lambda: fake_client)

        allowed, count = access._check_and_increment("00u_alice", daily_limit=100)

        assert allowed is True
        assert count == 5
        fake_client.expire.assert_not_called()

    def test_over_limit_denied(self, monkeypatch):
        fake_client = MagicMock()
        fake_client.pipeline.return_value = self._pipe(101, 3600)
        monkeypatch.setattr(access, "_get_valkey", lambda: fake_client)

        allowed, count = access._check_and_increment("00u_alice", daily_limit=100)

        assert allowed is False
        assert count == 101

    def test_at_exact_limit_allowed(self, monkeypatch):
        fake_client = MagicMock()
        fake_client.pipeline.return_value = self._pipe(100, 3600)
        monkeypatch.setattr(access, "_get_valkey", lambda: fake_client)

        allowed, count = access._check_and_increment("00u_alice", daily_limit=100)

        assert allowed is True

    def test_no_client_fails_open(self, monkeypatch):
        monkeypatch.setattr(access, "_get_valkey", lambda: None)

        allowed, count = access._check_and_increment("00u_alice", daily_limit=100)

        assert (allowed, count) == (True, 0)

    def test_valkey_exception_fails_open(self, monkeypatch):
        fake_client = MagicMock()
        fake_client.pipeline.side_effect = Exception("connection refused")
        monkeypatch.setattr(access, "_get_valkey", lambda: fake_client)

        allowed, count = access._check_and_increment("00u_alice", daily_limit=100)

        assert (allowed, count) == (True, 0)


# ---------------------------------------------------------------------------
# 4 & 5. enforce_access — M2M no-rule deny, rate-limit-exceeded
# ---------------------------------------------------------------------------

class TestEnforceAccess:
    def test_m2m_caller_without_rule_denied(self, monkeypatch):
        monkeypatch.setattr(access, "_lookup_rule", lambda user_id: None)

        with pytest.raises(ValueError, match="not in mcp_access_rules"):
            access.enforce_access("m2m-agent-1", is_delegated=True, verified=True)

    def test_rate_limit_exceeded_raises(self, monkeypatch):
        monkeypatch.setattr(access, "_lookup_rule", lambda user_id: {"daily_limit": 10})
        monkeypatch.setattr(access, "_check_and_increment", lambda identity, daily_limit: (False, 11))

        with pytest.raises(ValueError, match="Rate limit exceeded"):
            access.enforce_access("00u_alice", is_delegated=False, verified=True)

    def test_unverified_studio_caller_denied(self, monkeypatch):
        with pytest.raises(ValueError, match="unverified"):
            access.enforce_access("00u_alice", is_delegated=False, verified=False)

    def test_no_user_id_denied(self):
        with pytest.raises(ValueError, match="no caller identity"):
            access.enforce_access("", is_delegated=False, verified=True)

    def test_studio_caller_within_limit_allowed(self, monkeypatch):
        monkeypatch.setattr(access, "_lookup_rule", lambda user_id: None)
        monkeypatch.setattr(access, "_check_and_increment", lambda identity, daily_limit: (True, 3))

        # Should not raise.
        access.enforce_access("00u_alice", is_delegated=False, verified=True)

    def test_m2m_caller_with_rule_and_within_limit_allowed(self, monkeypatch):
        monkeypatch.setattr(access, "_lookup_rule", lambda user_id: {"daily_limit": 50})
        captured = {}

        def fake_check(identity, daily_limit):
            captured["daily_limit"] = daily_limit
            return True, 1

        monkeypatch.setattr(access, "_check_and_increment", fake_check)

        access.enforce_access("m2m-agent-1", is_delegated=True, verified=False)

        assert captured["daily_limit"] == 50


# ---------------------------------------------------------------------------
# 6. log_tool_call — fire-and-forget audit write
# ---------------------------------------------------------------------------

class TestLogToolCall:
    def test_successful_write_executes_insert_with_expected_params(self, monkeypatch):
        monkeypatch.setattr(access, "_audit_executor", _ImmediateExecutor())
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

        with patch("src.db.get_conn", return_value=mock_conn):
            access.log_tool_call(
                user_id="00u_alice",
                tool_name="search_knowledge_base",
                agent_id=None,
                query_id="q-1",
                duration_ms=42,
                status="ok",
                error_msg=None,
            )

        mock_cursor.execute.assert_called_once()
        sql, params = mock_cursor.execute.call_args[0]
        assert "INSERT INTO mcp_tool_calls" in sql
        assert params == ("00u_alice", None, "search_knowledge_base", "q-1", 42, "ok", None)

    def test_write_exception_is_swallowed_not_raised(self, monkeypatch):
        monkeypatch.setattr(access, "_audit_executor", _ImmediateExecutor())

        with patch("src.db.get_conn", side_effect=Exception("db down")):
            # Should not raise even though the underlying write fails.
            access.log_tool_call(
                user_id="00u_alice",
                tool_name="search_knowledge_base",
                status="error",
                error_msg="boom",
            )


# ---------------------------------------------------------------------------
# 7. _get_valkey — lazy singleton
# ---------------------------------------------------------------------------

class TestGetValkey:
    def test_get_valkey_delegates_to_valkey_conn_connect(self, monkeypatch):
        mock_client = MagicMock()
        with patch("src.cache._valkey_conn.connect", return_value=mock_client) as mock_connect:
            result = access._get_valkey()

        assert result is mock_client
        mock_connect.assert_called_once_with("RateLimit")

    def test_get_valkey_caches_result_across_calls(self, monkeypatch):
        mock_client = MagicMock()
        with patch("src.cache._valkey_conn.connect", return_value=mock_client) as mock_connect:
            first = access._get_valkey()
            second = access._get_valkey()

        assert first is second is mock_client
        mock_connect.assert_called_once()  # only connected once, not per call

    def test_get_valkey_caches_none_result_too(self):
        with patch("src.cache._valkey_conn.connect", return_value=None) as mock_connect:
            first = access._get_valkey()
            second = access._get_valkey()

        assert first is None
        assert second is None
        mock_connect.assert_called_once()
