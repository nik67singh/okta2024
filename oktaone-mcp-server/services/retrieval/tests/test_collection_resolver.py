"""Tests for src/cache/collection_resolver.CollectionResolver — resolves
data_collection_ids (UUIDs) to source_system slugs used to filter OpenSearch
by source_tags.

Business scenarios covered:
  1. Empty collection_ids short-circuits to [] (no filter, no cache/DB hit).
  2. In-memory cache hit avoids Valkey and DB entirely.
  3. Valkey cache hit warms the in-memory cache and avoids DB.
  4. Valkey miss falls through to DB, then warms both cache layers.
  5. Valkey read errors degrade gracefully to a DB lookup (fail open).
  6. DB errors return [] (search degrades to unfiltered) rather than raising.
  7. connector_type -> source_system slug normalization (e.g. "servicenow-kb"
     -> "servicenow") for the known divergent connector types.
  8. invalidate() clears both the in-memory and Valkey cache entries.
"""
from unittest.mock import MagicMock, patch

from src.cache.collection_resolver import CollectionResolver, _normalize


def _resolver(valkey_client):
    with patch("src.cache._valkey_conn.connect", return_value=valkey_client):
        return CollectionResolver()


# ---------------------------------------------------------------------------
# 1. Empty input shortcut
# ---------------------------------------------------------------------------

def test_empty_collection_ids_returns_empty_without_touching_cache_or_db():
    mock_valkey = MagicMock()
    resolver = _resolver(mock_valkey)
    with patch.object(CollectionResolver, "_load_from_db") as mock_db:
        result = resolver.get([])
    assert result == []
    mock_valkey.get.assert_not_called()
    mock_db.assert_not_called()


# ---------------------------------------------------------------------------
# 2. In-memory cache hit
# ---------------------------------------------------------------------------

def test_mem_cache_hit_skips_valkey_and_db():
    resolver = _resolver(MagicMock())
    resolver._mem_cache[frozenset(["col-1"])] = (["servicenow"], __import__("time").monotonic() + 999)

    with patch.object(CollectionResolver, "_load_from_db") as mock_db:
        result = resolver.get(["col-1"])

    assert result == ["servicenow"]
    resolver._valkey.get.assert_not_called()
    mock_db.assert_not_called()


# ---------------------------------------------------------------------------
# 3. Valkey cache hit
# ---------------------------------------------------------------------------

def test_valkey_cache_hit_warms_mem_cache_and_skips_db():
    mock_valkey = MagicMock()
    mock_valkey.get.return_value = '["servicenow", "salesforce"]'
    resolver = _resolver(mock_valkey)

    with patch.object(CollectionResolver, "_load_from_db") as mock_db:
        result = resolver.get(["col-1"])

    assert result == ["servicenow", "salesforce"]
    mock_db.assert_not_called()
    assert frozenset(["col-1"]) in resolver._mem_cache


# ---------------------------------------------------------------------------
# 4. Valkey miss -> DB load -> both caches warmed
# ---------------------------------------------------------------------------

def test_valkey_miss_loads_from_db_and_warms_both_caches():
    mock_valkey = MagicMock()
    mock_valkey.get.return_value = None
    resolver = _resolver(mock_valkey)

    with patch.object(CollectionResolver, "_load_from_db", return_value=["workday"]) as mock_db:
        result = resolver.get(["col-1"])

    assert result == ["workday"]
    mock_db.assert_called_once_with(["col-1"])
    assert resolver._mem_cache[frozenset(["col-1"])][0] == ["workday"]
    mock_valkey.setex.assert_called_once()
    args, _ = mock_valkey.setex.call_args
    assert args[0] == "collection:col-1"
    assert args[1] > 0


# ---------------------------------------------------------------------------
# 5. Valkey read exception falls back to DB
# ---------------------------------------------------------------------------

def test_valkey_read_exception_falls_back_to_db():
    mock_valkey = MagicMock()
    mock_valkey.get.side_effect = Exception("connection refused")
    resolver = _resolver(mock_valkey)

    with patch.object(CollectionResolver, "_load_from_db", return_value=["kendra"]) as mock_db:
        result = resolver.get(["col-1"])

    assert result == ["kendra"]
    mock_db.assert_called_once()


# ---------------------------------------------------------------------------
# 6. DB error fails open to []
# ---------------------------------------------------------------------------

def test_db_error_returns_empty_list_not_raise():
    resolver = _resolver(None)

    with patch("src.cache.collection_resolver.get_conn", side_effect=Exception("db down")):
        result = resolver.get(["col-1"])

    assert result == []


def test_db_no_active_sources_returns_empty_list():
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = []
    mock_conn.__enter__.return_value.cursor.return_value.__enter__.return_value = mock_cursor

    resolver = _resolver(None)
    with patch("src.cache.collection_resolver.get_conn", return_value=mock_conn):
        result = resolver.get(["col-1"])

    assert result == []


# ---------------------------------------------------------------------------
# 7. _normalize() slug mapping
# ---------------------------------------------------------------------------

def test_normalize_maps_known_connector_types():
    assert _normalize("servicenow-kb") == "servicenow"
    assert _normalize("salesforce-kb") == "salesforce"


def test_normalize_passes_through_unmapped_connector_types():
    assert _normalize("workday") == "workday"
    assert _normalize("kendra-v2") == "kendra-v2"


# ---------------------------------------------------------------------------
# 8. invalidate() clears both cache layers
# ---------------------------------------------------------------------------

def test_invalidate_clears_mem_and_valkey_cache():
    mock_valkey = MagicMock()
    resolver = _resolver(mock_valkey)
    key = frozenset(["col-1"])
    resolver._mem_cache[key] = (["servicenow"], __import__("time").monotonic() + 999)

    resolver.invalidate(["col-1"])

    assert key not in resolver._mem_cache
    mock_valkey.delete.assert_called_once_with("collection:col-1")


def test_invalidate_swallows_valkey_exception():
    mock_valkey = MagicMock()
    mock_valkey.delete.side_effect = Exception("connection refused")
    resolver = _resolver(mock_valkey)

    # Should not raise even though the Valkey delete fails.
    resolver.invalidate(["col-1"])
