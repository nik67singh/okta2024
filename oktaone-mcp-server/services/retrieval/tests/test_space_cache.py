"""Tests for src/cache/space_cache.py — the Gate 2 user-space-membership
cache. Focuses on the simple/deterministic pieces (key formatting, config
construction, cache init, and the public get/warm/invalidate API) rather
than the full FGA ListObjects integration.

Business scenarios covered:
  1. Cache/reverse-index key formatting matches the documented format the
     rag-permission-worker invalidator depends on.
  2. _fga_config() builds the OpenFGA client configuration from env vars.
  3. SpaceCache initializes with or without a Valkey client, following the
     same pattern as the other cache classes.
  4. get_allowed_spaces(): Valkey hit returns cached members without calling
     FGA; Valkey read error and "no client" both fall back to FGA directly
     (never silently return [] — that would disable Gate 2 for everyone);
     a Valkey cache miss warms the cache after a successful FGA lookup.
  5. warm()/invalidate()/is_available() mirror the other cache classes'
     fail-open behavior on Valkey errors.
"""
from unittest.mock import MagicMock, patch

from src.cache.space_cache import SpaceCache, _cache_key, _fga_config, _reverse_key


def _cache(client):
    with patch("src.cache._valkey_conn.connect", return_value=client):
        return SpaceCache()


# ---------------------------------------------------------------------------
# 1. Key formatting
# ---------------------------------------------------------------------------

def test_cache_key_format():
    assert _cache_key("00u_alice") == "user:00u_alice:allowed_spaces"


def test_reverse_key_strips_space_prefix():
    assert _reverse_key("space:confluence-eng") == "space:confluence-eng:cached_for_users"


def test_reverse_key_accepts_bare_id():
    assert _reverse_key("confluence-eng") == "space:confluence-eng:cached_for_users"


# ---------------------------------------------------------------------------
# 2. _fga_config()
# ---------------------------------------------------------------------------

def test_fga_config_reads_env_vars(monkeypatch):
    monkeypatch.setenv("AUTH0_FGA_STORE_ID", "store-1")
    monkeypatch.setenv("AUTH0_FGA_MODEL_ID", "model-1")
    monkeypatch.setenv("AUTH0_FGA_CLIENT_ID", "client-1")
    monkeypatch.setenv("AUTH0_FGA_CLIENT_SECRET", "secret-1")

    cfg = _fga_config()

    assert cfg.store_id == "store-1"
    assert cfg.authorization_model_id == "model-1"


# ---------------------------------------------------------------------------
# 3. Init
# ---------------------------------------------------------------------------

def test_init_with_valkey_client():
    mock_client = MagicMock()
    cache = _cache(mock_client)
    assert cache._client is mock_client


def test_init_without_valkey_client():
    cache = _cache(None)
    assert cache._client is None


# ---------------------------------------------------------------------------
# 4. get_allowed_spaces()
# ---------------------------------------------------------------------------

class TestGetAllowedSpaces:
    def test_valkey_hit_returns_members_without_fga_call(self):
        mock_client = MagicMock()
        mock_client.smembers.return_value = {"space:eng", "space:hr"}
        cache = _cache(mock_client)

        with patch("src.cache.space_cache.SpaceCache._run_fga_list") as mock_fga:
            result = cache.get_allowed_spaces("00u_alice")

        assert set(result) == {"space:eng", "space:hr"}
        mock_fga.assert_not_called()

    def test_no_client_falls_back_to_fga_directly(self):
        cache = _cache(None)

        with patch("src.cache.space_cache.SpaceCache._run_fga_list", return_value=["space:eng"]) as mock_fga:
            result = cache.get_allowed_spaces("00u_alice")

        assert result == ["space:eng"]
        mock_fga.assert_called_once_with("00u_alice")

    def test_valkey_read_exception_falls_back_to_fga(self):
        mock_client = MagicMock()
        mock_client.smembers.side_effect = Exception("connection refused")
        cache = _cache(mock_client)

        with patch("src.cache.space_cache.SpaceCache._run_fga_list", return_value=["space:eng"]) as mock_fga:
            result = cache.get_allowed_spaces("00u_alice")

        assert result == ["space:eng"]
        mock_fga.assert_called_once()

    def test_valkey_miss_warms_cache_from_fga(self):
        mock_client = MagicMock()
        mock_client.smembers.return_value = set()
        cache = _cache(mock_client)

        with patch("src.cache.space_cache.SpaceCache._run_fga_list", return_value=["space:eng"]), \
             patch.object(SpaceCache, "_warm") as mock_warm:
            result = cache.get_allowed_spaces("00u_alice")

        assert result == ["space:eng"]
        mock_warm.assert_called_once_with("00u_alice", ["space:eng"])

    def test_valkey_miss_and_fga_empty_does_not_warm(self):
        mock_client = MagicMock()
        mock_client.smembers.return_value = set()
        cache = _cache(mock_client)

        with patch("src.cache.space_cache.SpaceCache._run_fga_list", return_value=[]), \
             patch.object(SpaceCache, "_warm") as mock_warm:
            result = cache.get_allowed_spaces("00u_anon")

        assert result == []
        mock_warm.assert_not_called()


# ---------------------------------------------------------------------------
# 5. warm() / invalidate() / is_available()
# ---------------------------------------------------------------------------

class TestWarmInvalidateAvailable:
    def test_warm_noop_without_client(self):
        cache = _cache(None)
        with patch.object(SpaceCache, "_warm") as mock_warm:
            cache.warm("00u_alice", ["space:eng"])
        mock_warm.assert_not_called()

    def test_warm_noop_with_empty_spaces(self):
        cache = _cache(MagicMock())
        with patch.object(SpaceCache, "_warm") as mock_warm:
            cache.warm("00u_alice", [])
        mock_warm.assert_not_called()

    def test_warm_delegates_to_private_warm(self):
        cache = _cache(MagicMock())
        with patch.object(SpaceCache, "_warm") as mock_warm:
            cache.warm("00u_alice", ["space:eng"])
        mock_warm.assert_called_once_with("00u_alice", ["space:eng"])

    def test_invalidate_deletes_key(self):
        mock_client = MagicMock()
        cache = _cache(mock_client)
        cache.invalidate("00u_alice")
        mock_client.delete.assert_called_once_with("user:00u_alice:allowed_spaces")

    def test_invalidate_swallows_exception(self):
        mock_client = MagicMock()
        mock_client.delete.side_effect = Exception("connection refused")
        cache = _cache(mock_client)
        cache.invalidate("00u_alice")  # must not raise

    def test_invalidate_noop_without_client(self):
        cache = _cache(None)
        cache.invalidate("00u_alice")  # must not raise

    def test_is_available_true(self):
        mock_client = MagicMock()
        mock_client.ping.return_value = True
        cache = _cache(mock_client)
        assert cache.is_available() is True

    def test_is_available_false_without_client(self):
        cache = _cache(None)
        assert cache.is_available() is False

    def test_is_available_false_on_exception(self):
        mock_client = MagicMock()
        mock_client.ping.side_effect = Exception("timeout")
        cache = _cache(mock_client)
        assert cache.is_available() is False
