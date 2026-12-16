"""Tests for src/cache/query_result_cache.QueryResultCache — caches raw
OpenSearch hybrid RRF hits, keyed on everything that shapes the query
EXCEPT user_id, so that Gate 3 FGA BatchCheck always still runs fresh per
request and a cache hit can never leak access across users.

Business scenarios covered:
  1. The cache key is deterministic for identical inputs and changes when
     any query-shaping input changes (including order-independence for the
     list-valued inputs via sorting).
  2. get() gracefully returns None when Valkey is unavailable, on a cache
     miss, and on any read error (fail open -> caller re-queries OpenSearch).
  3. set() is a no-op when Valkey is unavailable and swallows write errors
     rather than raising (a cache-write failure must never break a query).
  4. is_available() reports Valkey reachability via ping(), including the
     no-client and ping-exception cases.
"""
from unittest.mock import MagicMock, patch

from src.cache.query_result_cache import QueryResultCache, _cache_key


def _cache(client):
    with patch("src.cache._valkey_conn.connect", return_value=client):
        return QueryResultCache()


# ---------------------------------------------------------------------------
# 1. Cache key determinism / sensitivity
# ---------------------------------------------------------------------------

class TestCacheKey:
    def _base_kwargs(self):
        return dict(
            query_text="how do I reset my password",
            k=10,
            source_systems=["servicenow", "workday"],
            allowed_spaces=["space-a", "space-b"],
            agent_source_tags=["kb"],
            is_employee=True,
            is_authorized_m2m_agent=False,
            use_kg_expansion=True,
        )

    def test_same_inputs_produce_same_key(self):
        kwargs = self._base_kwargs()
        assert _cache_key(**kwargs) == _cache_key(**kwargs)

    def test_list_order_does_not_affect_key(self):
        kwargs = self._base_kwargs()
        reordered = dict(kwargs, source_systems=["workday", "servicenow"],
                          allowed_spaces=["space-b", "space-a"])
        assert _cache_key(**kwargs) == _cache_key(**reordered)

    def test_different_query_text_changes_key(self):
        kwargs = self._base_kwargs()
        other = dict(kwargs, query_text="different query")
        assert _cache_key(**kwargs) != _cache_key(**other)

    def test_different_k_changes_key(self):
        kwargs = self._base_kwargs()
        other = dict(kwargs, k=20)
        assert _cache_key(**kwargs) != _cache_key(**other)

    def test_different_allowed_spaces_changes_key(self):
        kwargs = self._base_kwargs()
        other = dict(kwargs, allowed_spaces=["space-c"])
        assert _cache_key(**kwargs) != _cache_key(**other)

    def test_different_employee_flag_changes_key(self):
        kwargs = self._base_kwargs()
        other = dict(kwargs, is_employee=False)
        assert _cache_key(**kwargs) != _cache_key(**other)

    def test_different_kg_expansion_flag_changes_key(self):
        kwargs = self._base_kwargs()
        other = dict(kwargs, use_kg_expansion=False)
        assert _cache_key(**kwargs) != _cache_key(**other)

    def test_none_list_inputs_treated_as_empty(self):
        kwargs = self._base_kwargs()
        kwargs["source_systems"] = None
        kwargs["allowed_spaces"] = None
        kwargs["agent_source_tags"] = None
        other = dict(kwargs, source_systems=[], allowed_spaces=[], agent_source_tags=[])
        assert _cache_key(**kwargs) == _cache_key(**other)

    def test_key_has_expected_prefix(self):
        key = _cache_key(**self._base_kwargs())
        assert key.startswith("os_search:")


# ---------------------------------------------------------------------------
# 2. get() paths
# ---------------------------------------------------------------------------

class TestGet:
    def _args(self):
        return ("query", 10, ["servicenow"], ["space-a"], ["kb"], True, False, True)

    def test_get_no_client_returns_none(self):
        cache = _cache(None)
        assert cache.get(*self._args()) is None

    def test_get_cache_miss_returns_none(self):
        mock_client = MagicMock()
        mock_client.get.return_value = None
        cache = _cache(mock_client)
        assert cache.get(*self._args()) is None

    def test_get_cache_hit_returns_hits_and_expanded_query(self):
        mock_client = MagicMock()
        mock_client.get.return_value = (
            '{"hits": [{"id": "doc-1"}], "expanded_query": "query expanded"}'
        )
        cache = _cache(mock_client)
        result = cache.get(*self._args())
        assert result == ([{"id": "doc-1"}], "query expanded")

    def test_get_read_exception_returns_none(self):
        mock_client = MagicMock()
        mock_client.get.side_effect = Exception("connection refused")
        cache = _cache(mock_client)
        assert cache.get(*self._args()) is None


# ---------------------------------------------------------------------------
# 3. set() paths
# ---------------------------------------------------------------------------

class TestSet:
    def _args(self):
        return ("query", 10, ["servicenow"], ["space-a"], ["kb"], True, False, True)

    def test_set_no_client_is_noop(self):
        cache = _cache(None)
        # Should not raise even though there's no client to write to.
        cache.set(*self._args(), hits=[{"id": "doc-1"}], expanded_query="q")

    def test_set_success_calls_setex_with_ttl(self):
        mock_client = MagicMock()
        cache = _cache(mock_client)
        cache.set(*self._args(), hits=[{"id": "doc-1"}], expanded_query="q expanded")

        mock_client.setex.assert_called_once()
        key, ttl, payload = mock_client.setex.call_args[0]
        assert key.startswith("os_search:")
        assert ttl > 0
        assert '"expanded_query": "q expanded"' in payload

    def test_set_write_exception_swallowed(self):
        mock_client = MagicMock()
        mock_client.setex.side_effect = Exception("connection refused")
        cache = _cache(mock_client)
        # Should not raise even though the underlying write fails.
        cache.set(*self._args(), hits=[], expanded_query="q")


# ---------------------------------------------------------------------------
# 4. is_available()
# ---------------------------------------------------------------------------

class TestIsAvailable:
    def test_is_available_true_when_ping_succeeds(self):
        mock_client = MagicMock()
        mock_client.ping.return_value = True
        cache = _cache(mock_client)
        assert cache.is_available() is True

    def test_is_available_false_when_no_client(self):
        cache = _cache(None)
        assert cache.is_available() is False

    def test_is_available_false_when_ping_raises(self):
        mock_client = MagicMock()
        mock_client.ping.side_effect = Exception("connection refused")
        cache = _cache(mock_client)
        assert cache.is_available() is False
