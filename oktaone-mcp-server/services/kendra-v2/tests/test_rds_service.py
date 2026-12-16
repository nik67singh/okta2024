"""
Tests for rds_service.get_kendra_config — all DB calls are mocked.
"""
import pytest
import sys
import os
import time
from unittest.mock import AsyncMock, MagicMock, patch

APP_DIR = os.path.join(os.path.dirname(__file__), '..', 'app')
sys.path.insert(0, APP_DIR)


def _make_mock_connect(row):
    """
    Return (mock_connect, mock_cur) where mock_connect patches
    psycopg.AsyncConnection.connect to yield *row* from cur.fetchone().

    The code calls:  async with await psycopg.AsyncConnection.connect(...) as conn:
                         async with conn.cursor() as cur:
                             await cur.fetchone()
    """
    mock_cur = AsyncMock()
    mock_cur.fetchone.return_value = row

    # async context manager returned by conn.cursor()
    mock_cursor_cm = AsyncMock()
    mock_cursor_cm.__aenter__ = AsyncMock(return_value=mock_cur)
    mock_cursor_cm.__aexit__ = AsyncMock(return_value=False)

    # async context manager returned by await connect(...)
    mock_conn = AsyncMock()
    mock_conn.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_conn.__aexit__ = AsyncMock(return_value=False)
    mock_conn.cursor = MagicMock(return_value=mock_cursor_cm)

    # connect() is awaited, so it must be an AsyncMock whose await resolves to mock_conn
    mock_connect = AsyncMock(return_value=mock_conn)
    return mock_connect, mock_cur


@pytest.mark.asyncio
async def test_get_kendra_config_single_datasource():
    """Happy path: one index with one datasource."""
    from utils import rds_service
    rds_service._cache.clear()

    row = {"kendra_config": {"kendra_index_datasource_map": {"idx-111": "ds-aaa"}}}
    mock_connect, _ = _make_mock_connect(row)

    with patch("utils.rds_service.psycopg.AsyncConnection.connect", mock_connect):
        result = await rds_service.get_kendra_config("my-skill")

    assert result == {"idx-111": ["ds-aaa"]}


@pytest.mark.asyncio
async def test_get_kendra_config_multiple_datasources():
    """Index maps to a comma-separated list of datasource IDs."""
    from utils import rds_service
    rds_service._cache.clear()

    row = {"kendra_config": {"kendra_index_datasource_map": {"idx-222": "ds-1, ds-2, ds-3"}}}
    mock_connect, _ = _make_mock_connect(row)

    with patch("utils.rds_service.psycopg.AsyncConnection.connect", mock_connect):
        result = await rds_service.get_kendra_config("my-skill")

    assert result == {"idx-222": ["ds-1", "ds-2", "ds-3"]}


@pytest.mark.asyncio
async def test_get_kendra_config_multiple_indexes():
    """Multiple Kendra indexes, each with their own datasources."""
    from utils import rds_service
    rds_service._cache.clear()

    row = {
        "kendra_config": {
            "kendra_index_datasource_map": {
                "idx-a": "ds-x",
                "idx-b": "ds-y,ds-z",
            }
        }
    }
    mock_connect, _ = _make_mock_connect(row)

    with patch("utils.rds_service.psycopg.AsyncConnection.connect", mock_connect):
        result = await rds_service.get_kendra_config("my-skill")

    assert result == {"idx-a": ["ds-x"], "idx-b": ["ds-y", "ds-z"]}


@pytest.mark.asyncio
async def test_get_kendra_config_not_found():
    """Raises ValueError when source_name is not in v_skill_config."""
    from utils import rds_service
    rds_service._cache.clear()

    mock_connect, _ = _make_mock_connect(None)  # fetchone returns None

    with patch("utils.rds_service.psycopg.AsyncConnection.connect", mock_connect):
        with pytest.raises(ValueError, match="not found in v_skill_config"):
            await rds_service.get_kendra_config("unknown-skill")


@pytest.mark.asyncio
async def test_get_kendra_config_empty_kendra_config():
    """Raises ValueError when the row exists but kendra_config is an empty dict (falsy)."""
    from utils import rds_service
    rds_service._cache.clear()

    # Empty dict is falsy → `not row["kendra_config"]` is True → ValueError
    row = {"kendra_config": {}}
    mock_connect, _ = _make_mock_connect(row)

    with patch("utils.rds_service.psycopg.AsyncConnection.connect", mock_connect):
        with pytest.raises(ValueError, match="not found in v_skill_config"):
            await rds_service.get_kendra_config("my-skill")


@pytest.mark.asyncio
async def test_get_kendra_config_cache_hit():
    """Second call with the same source_name uses the in-memory cache, not the DB."""
    from utils import rds_service
    rds_service._cache.clear()

    row = {"kendra_config": {"kendra_index_datasource_map": {"idx-333": "ds-cached"}}}
    mock_connect, mock_cur = _make_mock_connect(row)

    with patch("utils.rds_service.psycopg.AsyncConnection.connect", mock_connect):
        first = await rds_service.get_kendra_config("cached-skill")
        second = await rds_service.get_kendra_config("cached-skill")

    assert first == second == {"idx-333": ["ds-cached"]}
    assert mock_cur.execute.call_count == 1  # DB hit only once


@pytest.mark.asyncio
async def test_get_kendra_config_cache_expiry():
    """Expired cache entry triggers a fresh DB lookup."""
    from utils import rds_service
    rds_service._cache.clear()

    row = {"kendra_config": {"kendra_index_datasource_map": {"idx-444": "ds-fresh"}}}
    mock_connect, mock_cur = _make_mock_connect(row)

    # Pre-seed with an expired entry
    rds_service._cache["stale-skill"] = (
        time.time() - rds_service._CACHE_TTL - 1,
        {"idx-old": ["ds-old"]},
    )

    with patch("utils.rds_service.psycopg.AsyncConnection.connect", mock_connect):
        result = await rds_service.get_kendra_config("stale-skill")

    assert result == {"idx-444": ["ds-fresh"]}
    assert mock_cur.execute.call_count == 1
