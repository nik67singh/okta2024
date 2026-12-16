"""Tests for src/cache/_valkey_conn.connect — shared Valkey client
construction used by SpaceCache / AgentConfigCache / CollectionResolver /
RateLimit.

Business scenarios covered:
  1. When VALKEY_ENDPOINT is unset, connect() returns None so callers operate
     cache-less rather than failing (documented fail-open behavior).
  2. A bare host endpoint connects on the default port (6379).
  3. An endpoint embedding "host:port" is parsed so the port isn't glued onto
     the hostname a second time (the bug this parsing exists to avoid).
  4. VALKEY_TLS=true adds the expected TLS kwargs.
  5. VALKEY_AUTH_TOKEN is passed through as the password.
  6. Any exception during connect/ping (e.g. handshake failure) returns None
     rather than raising, so a Valkey outage never breaks the caller.
  7. _tighten_timeout lowers the pool's reconnect timeout and every live
     connection's socket timeout, so a cold-start-tolerant connect doesn't
     leave the steady-state path with an overly long timeout.
"""
from unittest.mock import MagicMock, patch

from src.cache import _valkey_conn


def _clear_valkey_env(monkeypatch):
    for var in ("VALKEY_ENDPOINT", "VALKEY_PORT", "VALKEY_TLS", "VALKEY_AUTH_TOKEN"):
        monkeypatch.delenv(var, raising=False)


# ---------------------------------------------------------------------------
# 1. No endpoint configured
# ---------------------------------------------------------------------------

def test_connect_returns_none_when_endpoint_unset(monkeypatch):
    _clear_valkey_env(monkeypatch)
    assert _valkey_conn.connect("TestComponent") is None


# ---------------------------------------------------------------------------
# 2 & 3. Host/port parsing
# ---------------------------------------------------------------------------

def test_connect_uses_default_port_for_bare_host(monkeypatch):
    _clear_valkey_env(monkeypatch)
    monkeypatch.setenv("VALKEY_ENDPOINT", "cache.example.internal")
    mock_client = MagicMock()

    with patch("valkey.Valkey", return_value=mock_client) as mock_ctor:
        result = _valkey_conn.connect("TestComponent")

    assert result is mock_client
    _, kwargs = mock_ctor.call_args
    assert kwargs["host"] == "cache.example.internal"
    assert kwargs["port"] == 6379
    mock_client.ping.assert_called_once()


def test_connect_parses_embedded_host_port(monkeypatch):
    _clear_valkey_env(monkeypatch)
    monkeypatch.setenv("VALKEY_ENDPOINT", "cache.example.internal:6380")
    mock_client = MagicMock()

    with patch("valkey.Valkey", return_value=mock_client) as mock_ctor:
        _valkey_conn.connect("TestComponent")

    _, kwargs = mock_ctor.call_args
    assert kwargs["host"] == "cache.example.internal"
    assert kwargs["port"] == 6380


def test_connect_explicit_port_env_var_used_when_no_embedded_port(monkeypatch):
    _clear_valkey_env(monkeypatch)
    monkeypatch.setenv("VALKEY_ENDPOINT", "cache.example.internal")
    monkeypatch.setenv("VALKEY_PORT", "7000")
    mock_client = MagicMock()

    with patch("valkey.Valkey", return_value=mock_client) as mock_ctor:
        _valkey_conn.connect("TestComponent")

    _, kwargs = mock_ctor.call_args
    assert kwargs["port"] == 7000


# ---------------------------------------------------------------------------
# 4 & 5. TLS + auth kwargs
# ---------------------------------------------------------------------------

def test_connect_tls_enabled_adds_ssl_kwargs(monkeypatch):
    _clear_valkey_env(monkeypatch)
    monkeypatch.setenv("VALKEY_ENDPOINT", "cache.example.internal")
    monkeypatch.setenv("VALKEY_TLS", "true")
    mock_client = MagicMock()

    with patch("valkey.Valkey", return_value=mock_client) as mock_ctor:
        _valkey_conn.connect("TestComponent")

    _, kwargs = mock_ctor.call_args
    assert kwargs["ssl"] is True
    assert kwargs["ssl_cert_reqs"] == "none"


def test_connect_tls_disabled_by_default(monkeypatch):
    _clear_valkey_env(monkeypatch)
    monkeypatch.setenv("VALKEY_ENDPOINT", "cache.example.internal")
    mock_client = MagicMock()

    with patch("valkey.Valkey", return_value=mock_client) as mock_ctor:
        _valkey_conn.connect("TestComponent")

    _, kwargs = mock_ctor.call_args
    assert "ssl" not in kwargs


def test_connect_auth_token_passed_as_password(monkeypatch):
    _clear_valkey_env(monkeypatch)
    monkeypatch.setenv("VALKEY_ENDPOINT", "cache.example.internal")
    monkeypatch.setenv("VALKEY_AUTH_TOKEN", "s3cr3t")
    mock_client = MagicMock()

    with patch("valkey.Valkey", return_value=mock_client) as mock_ctor:
        _valkey_conn.connect("TestComponent")

    _, kwargs = mock_ctor.call_args
    assert kwargs["password"] == "s3cr3t"


def test_connect_no_auth_token_passes_none_password(monkeypatch):
    _clear_valkey_env(monkeypatch)
    monkeypatch.setenv("VALKEY_ENDPOINT", "cache.example.internal")
    mock_client = MagicMock()

    with patch("valkey.Valkey", return_value=mock_client) as mock_ctor:
        _valkey_conn.connect("TestComponent")

    _, kwargs = mock_ctor.call_args
    assert kwargs["password"] is None


# ---------------------------------------------------------------------------
# 6. Failure fails open to None
# ---------------------------------------------------------------------------

def test_connect_ping_exception_returns_none(monkeypatch):
    _clear_valkey_env(monkeypatch)
    monkeypatch.setenv("VALKEY_ENDPOINT", "cache.example.internal")
    mock_client = MagicMock()
    mock_client.ping.side_effect = Exception("handshake timeout")

    with patch("valkey.Valkey", return_value=mock_client):
        result = _valkey_conn.connect("TestComponent")

    assert result is None


def test_connect_constructor_exception_returns_none(monkeypatch):
    _clear_valkey_env(monkeypatch)
    monkeypatch.setenv("VALKEY_ENDPOINT", "cache.example.internal")

    with patch("valkey.Valkey", side_effect=Exception("dns resolution failed")):
        result = _valkey_conn.connect("TestComponent")

    assert result is None


# ---------------------------------------------------------------------------
# 7. _tighten_timeout
# ---------------------------------------------------------------------------

def test_tighten_timeout_lowers_pool_and_live_connections():
    mock_client = MagicMock()
    pool = MagicMock()
    pool.connection_kwargs = {"socket_timeout": 8}

    live_conn = MagicMock()
    live_conn._sock = MagicMock()
    idle_conn = MagicMock()
    idle_conn._sock = None  # not yet connected — must not raise on settimeout

    pool._available_connections = [idle_conn]
    pool._in_use_connections = [live_conn]
    mock_client.connection_pool = pool

    _valkey_conn._tighten_timeout(mock_client, 2)

    assert pool.connection_kwargs["socket_timeout"] == 2
    live_conn._sock.settimeout.assert_called_once_with(2)
    assert live_conn.socket_timeout == 2
    assert idle_conn.socket_timeout == 2
