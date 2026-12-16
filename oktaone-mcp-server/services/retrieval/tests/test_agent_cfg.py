# python -m tests.test_agent_cfg
from unittest.mock import MagicMock, patch
from src.query.query_handler import QueryHandler
import os
import pytest

from src.cache.agent_config_cache import AgentConfigCache, _cache_key, _TTL

# ===========================================================================
# 1. Cache Key & Initialization Tests
# ===========================================================================

def test_cache_key_formatting():
    """Verifies that the Valkey cache key follows the agent:{id}:config format."""
    key = _cache_key("agent_123")
    assert key == "agent:agent_123:config"


def test_init_with_valkey_client():
    """Verifies normal initialization when Valkey connects successfully."""
    mock_valkey = MagicMock()
    with patch("src.cache._valkey_conn.connect", return_value=mock_valkey):
        cache = AgentConfigCache()
        assert cache._client is mock_valkey


def test_init_without_valkey_endpoint():
    """Verifies initialization behavior when Valkey is unavailable."""
    with patch("src.cache._valkey_conn.connect", return_value=None):
        cache = AgentConfigCache()
        assert cache._client is None


# ===========================================================================
# 2. Public API: get() — Cache Hit, Miss, and Error Paths
# ===========================================================================

def test_get_cache_hit():
    """Verifies Valkey hit returns deserialized JSON without hitting DB."""
    mock_client = MagicMock()
    cached_data = [{"source": "confluence", "scope": "internal", "data_source_id": "ds-1"}]
    mock_client.get.return_value = '[{"source": "confluence", "scope": "internal", "data_source_id": "ds-1"}]'

    with patch("src.cache._valkey_conn.connect", return_value=mock_client), \
         patch.object(AgentConfigCache, "_load_from_db") as mock_db:

        cache = AgentConfigCache()
        result = cache.get("agent_123")

        assert result == cached_data
        mock_client.get.assert_called_once_with("agent:agent_123:config")
        mock_db.assert_not_called()


def test_get_cache_miss_populates_cache():
    """Verifies Valkey miss loads from DB and warms Valkey cache."""
    mock_client = MagicMock()
    mock_client.get.return_value = None  # Cache miss
    db_data = [{"source": "servicenow", "scope": "okta-internal", "data_source_id": "ds-2"}]

    with patch("src.cache._valkey_conn.connect", return_value=mock_client), \
         patch.object(AgentConfigCache, "_load_from_db", return_value=db_data) as mock_db:

        cache = AgentConfigCache()
        result = cache.get("agent_123")

        assert result == db_data
        mock_db.assert_called_once_with("agent_123")
        mock_client.setex.assert_called_once_with(
            "agent:agent_123:config",
            _TTL,
            '[{"source": "servicenow", "scope": "okta-internal", "data_source_id": "ds-2"}]',
        )


def test_get_cache_read_exception_falls_back_to_db():
    """Verifies Valkey exception falls back gracefully to DB read."""
    mock_client = MagicMock()
    mock_client.get.side_effect = Exception("Valkey connection refused")
    db_data = [{"source": "jira", "scope": "dev", "data_source_id": "ds-3"}]

    with patch("src.cache._valkey_conn.connect", return_value=mock_client), \
         patch.object(AgentConfigCache, "_load_from_db", return_value=db_data) as mock_db:

        cache = AgentConfigCache()
        result = cache.get("agent_123")

        assert result == db_data
        mock_db.assert_called_once_with("agent_123")


def test_get_without_valkey_client():
    """Verifies get() works cleanly when Valkey client is None."""
    db_data = [{"source": "github", "scope": "public", "data_source_id": "ds-4"}]

    with patch("src.cache._valkey_conn.connect", return_value=None), \
         patch.object(AgentConfigCache, "_load_from_db", return_value=db_data):

        cache = AgentConfigCache()
        result = cache.get("agent_123")

        assert result == db_data


# ===========================================================================
# 3. Public API: set() and invalidate()
# ===========================================================================

def test_set_cache():
    """Verifies explicit cache warming via set()."""
    mock_client = MagicMock()
    sources = [{"source": "confluence", "scope": "internal", "data_source_id": "ds-1"}]

    with patch("src.cache._valkey_conn.connect", return_value=mock_client):
        cache = AgentConfigCache()
        cache.set("agent_123", sources)

        mock_client.setex.assert_called_once_with(
            "agent:agent_123:config",
            _TTL,
            '[{"source": "confluence", "scope": "internal", "data_source_id": "ds-1"}]',
        )


def test_set_cache_exception_handled():
    """Verifies set() handles write errors gracefully without throwing."""
    mock_client = MagicMock()
    mock_client.setex.side_effect = Exception("Write error")

    with patch("src.cache._valkey_conn.connect", return_value=mock_client):
        cache = AgentConfigCache()
        # Must not raise exception
        cache.set("agent_123", [{"source": "confluence"}])


def test_invalidate():
    """Verifies invalidate() deletes the key from Valkey."""
    mock_client = MagicMock()

    with patch("src.cache._valkey_conn.connect", return_value=mock_client):
        cache = AgentConfigCache()
        cache.invalidate("agent_123")

        mock_client.delete.assert_called_once_with("agent:agent_123:config")


def test_invalidate_exception_handled():
    """Verifies invalidate() swallows delete errors gracefully."""
    mock_client = MagicMock()
    mock_client.delete.side_effect = Exception("Delete error")

    with patch("src.cache._valkey_conn.connect", return_value=mock_client):
        cache = AgentConfigCache()
        # Must not raise exception
        cache.invalidate("agent_123")


# ===========================================================================
# 4. Private: _load_from_db() — Database Queries
# ===========================================================================

def _mock_conn_with_cursor(mock_cursor):
    """Shared helper: wire up the nested context managers
    `with get_conn() as conn: with conn.cursor() as cur:` around a
    pre-configured mock cursor."""
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value.cursor.return_value.__enter__.return_value = mock_cursor
    return mock_conn


def test_load_from_db_returns_rows():
    """Verifies SQL query execution and dictionary mapping for active data sources.

    `sources` comes back as an array (one distinct source_system per row, as
    resolved by the source_items LATERAL join) — a single-source data source
    still produces exactly one fanned-out entry. `fetchone` returning a truthy
    row simulates source_items.data_source_ids existing in this environment
    (migration 031 applied), so the LATERAL-join query path is taken.
    """
    mock_rows = [
        {"sources": ["servicenow"], "scope": "okta-internal", "data_source_id": "ds-100"},
        {"sources": ["simpplr"], "scope": "public", "data_source_id": "ds-200"},
    ]

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = (1,)   # column-existence check: column found
    mock_cursor.fetchall.return_value = mock_rows

    with patch("src.cache._valkey_conn.connect", return_value=None), \
         patch("src.cache.agent_config_cache.get_conn", return_value=_mock_conn_with_cursor(mock_cursor)):

        cache = AgentConfigCache()
        result = cache._load_from_db("agent_123")

        assert result == [
            {"source": "servicenow", "scope": "okta-internal", "data_source_id": "ds-100"},
            {"source": "simpplr", "scope": "public", "data_source_id": "ds-200"},
        ]
        # Two execute() calls: the column-existence check, then the main query.
        assert mock_cursor.execute.call_count == 2
        # The main (most recent) query passes agent_id correctly.
        assert mock_cursor.execute.call_args[0][1] == ("agent_123",)


def test_load_from_db_fans_out_multi_source_row():
    """A single data_source_configs row whose source_items span multiple
    source_systems (e.g. a web-crawler data source covering several sites)
    must fan out into one entry per resolved source_system, all sharing the
    same data_source_id — this is exactly the webcrawler-vs-rewards-okta
    scenario the LATERAL join against source_items exists to fix."""
    mock_rows = [
        {"sources": ["auth0-blog", "auth0-docs"], "scope": {"sitemapUrls": []}, "data_source_id": "ds-300"},
    ]

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = (1,)
    mock_cursor.fetchall.return_value = mock_rows

    with patch("src.cache._valkey_conn.connect", return_value=None), \
         patch("src.cache.agent_config_cache.get_conn", return_value=_mock_conn_with_cursor(mock_cursor)):

        cache = AgentConfigCache()
        result = cache._load_from_db("agent_multi")

        assert result == [
            {"source": "auth0-blog", "scope": {"sitemapUrls": []}, "data_source_id": "ds-300"},
            {"source": "auth0-docs", "scope": {"sitemapUrls": []}, "data_source_id": "ds-300"},
        ]


def test_load_from_db_no_source_items_yet_falls_back_to_connector_type():
    """A brand-new data source with nothing crawled/indexed yet has no
    matching source_items, so array_agg() in the LATERAL join returns SQL
    NULL — not an empty array. COALESCE(src.sources, ARRAY[ds.connector_type])
    then substitutes a one-element array containing connector_type *before*
    the row ever reaches Python. So the row this test mocks is exactly what
    the real query produces for that case: {"sources": ["webcrawler"]}, not
    {"sources": []} — an active data source with no items yet should still
    produce its connector-type entry, not silently vanish."""
    mock_rows = [
        {"sources": ["webcrawler"], "scope": {}, "data_source_id": "ds-400"},
    ]

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = (1,)
    mock_cursor.fetchall.return_value = mock_rows

    with patch("src.cache._valkey_conn.connect", return_value=None), \
         patch("src.cache.agent_config_cache.get_conn", return_value=_mock_conn_with_cursor(mock_cursor)):

        cache = AgentConfigCache()
        result = cache._load_from_db("agent_empty")

        assert result == [
            {"source": "webcrawler", "scope": {}, "data_source_id": "ds-400"},
        ]


def test_load_from_db_null_sources_drops_row():
    """Defensive case at the Python layer only: if `sources` were ever
    literally missing/None from a row (shouldn't happen given the SQL's
    own COALESCE, but the code must not blow up if it did), the row
    contributes no entries rather than raising."""
    mock_rows = [
        {"sources": None, "scope": {}, "data_source_id": "ds-500"},
    ]

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = (1,)
    mock_cursor.fetchall.return_value = mock_rows

    with patch("src.cache._valkey_conn.connect", return_value=None), \
         patch("src.cache.agent_config_cache.get_conn", return_value=_mock_conn_with_cursor(mock_cursor)):

        cache = AgentConfigCache()
        result = cache._load_from_db("agent_null_sources")

        assert result == []


def test_load_from_db_source_with_falsy_value_filtered_out():
    """If sources ever contained a genuinely falsy-but-present value (empty
    string), it must be filtered rather than producing a malformed
    source="" entry that _resolve_index() would turn into "knowledge-"."""
    mock_rows = [
        {"sources": ["simpplr", ""], "scope": {}, "data_source_id": "ds-600"},
    ]

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = (1,)
    mock_cursor.fetchall.return_value = mock_rows

    with patch("src.cache._valkey_conn.connect", return_value=None), \
         patch("src.cache.agent_config_cache.get_conn", return_value=_mock_conn_with_cursor(mock_cursor)):

        cache = AgentConfigCache()
        result = cache._load_from_db("agent_falsy")

        assert result == [
            {"source": "simpplr", "scope": {}, "data_source_id": "ds-600"},
        ]


def test_load_from_db_falls_back_when_data_source_ids_column_missing():
    """On a deployment that hasn't applied migration 031 yet,
    source_items.data_source_ids doesn't exist. The column-existence check
    must detect that (fetchone() returns None — no matching row in
    information_schema.columns) and run the plain connector_type-only
    query instead of the LATERAL-join query, so a foreseeable schema
    mismatch degrades gracefully instead of raising and getting silently
    swallowed into "unscoped" by QueryHandler."""
    mock_rows = [
        {"sources": ["confluence"], "scope": "internal", "data_source_id": "ds-700"},
    ]

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None   # column-existence check: column NOT found
    mock_cursor.fetchall.return_value = mock_rows

    with patch("src.cache._valkey_conn.connect", return_value=None), \
         patch("src.cache.agent_config_cache.get_conn", return_value=_mock_conn_with_cursor(mock_cursor)):

        cache = AgentConfigCache()
        result = cache._load_from_db("agent_no_migration")

        assert result == [
            {"source": "confluence", "scope": "internal", "data_source_id": "ds-700"},
        ]
        # Second (main) query must not reference source_items/LATERAL at all.
        main_query_sql = mock_cursor.execute.call_args_list[1][0][0]
        assert "source_items" not in main_query_sql
        assert "LATERAL" not in main_query_sql


def test_load_from_db_no_rows_returns_none():
    """Verifies _load_from_db returns None when agent has no active bindings."""
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = (1,)
    mock_cursor.fetchall.return_value = []

    with patch("src.cache._valkey_conn.connect", return_value=None), \
         patch("src.cache.agent_config_cache.get_conn", return_value=_mock_conn_with_cursor(mock_cursor)):

        cache = AgentConfigCache()
        result = cache._load_from_db("unbound_agent")

        assert result is None


def test_load_from_db_exception_returns_none():
    """Verifies DB exceptions are caught and return None without propagating."""
    with patch("src.cache._valkey_conn.connect", return_value=None), \
         patch("src.cache.agent_config_cache.get_conn", side_effect=Exception("Database connection error")):

        cache = AgentConfigCache()
        result = cache._load_from_db("agent_err")

        assert result is None

# ---------------------------------------------------------------------------
# TEST Scenario 1: Agent ID passed with active data source configurations
# ---------------------------------------------------------------------------
def test_agent_cfg_source_tags_and_ids():
    mock_agent_cfg = [
        {
            "source": "confluence",
            "scope": "okta-internal",
            "data_source_id": "11111111-1111-1111-1111-111111111111"
        },
        {
            "source": "servicenow",
            "scope": "okta-internal",
            "data_source_id": "22222222-2222-2222-2222-222222222222"
        }
    ]

    handler = QueryHandler()
    handler.agent_config_cache = MagicMock()
    handler.agent_config_cache.get.return_value = mock_agent_cfg

    handler.space_cache = MagicMock()
    handler.space_cache.get_allowed_spaces.return_value = []
    handler._os_search = MagicMock(return_value=([], ""))

    with patch("src.query.query_handler._embed", return_value=[0.0]):
         handler.run(
             user_id="user-123",
             query_text="test query",
             agent_id="agent-xyz"
         )

    expected_source_names = {"confluence", "servicenow"}
    expected_datasource_ids = {"11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"}

    called_args, _ = handler._os_search.call_args
    actual_source_systems_list = called_args[-3]
    actual_combined_tags_list   = called_args[-1]

    assert set(actual_source_systems_list) == expected_source_names, "❌ Bug: Separate source systems list is broken!"
    assert set(actual_combined_tags_list) == expected_datasource_ids, "❌ Bug: Combined agent tags array should only contain data_source_ids!"
    print("✅ Scenario 1 Passed: Valid data_source_ids filter applied perfectly.")


# ---------------------------------------------------------------------------
# TEST Scenario 2: No Agent ID is passed to handler.run()
# ---------------------------------------------------------------------------
def test_agent_cfg_no_agent_id():
    handler = QueryHandler()
    
    # Cache should return None or never be hit
    handler.agent_config_cache = MagicMock()
    handler.agent_config_cache.get.return_value = None

    handler.space_cache = MagicMock()
    handler.space_cache.get_allowed_spaces.return_value = []
    handler._os_search = MagicMock(return_value=([], ""))

    with patch("src.query.query_handler._embed", return_value=[0.0]):
         handler.run(
             user_id="user-123",
             query_text="test query",
             agent_id=None
         )

    called_args, _ = handler._os_search.call_args
    actual_combined_tags_list = called_args[-1]

    # Verify that the filter is completely empty or defaults out gracefully
    # If your method signature defaults to None or an empty list when inactive:
    assert actual_combined_tags_list is None or actual_combined_tags_list == [], \
        f"❌ Bug: Source tags filter was applied when agent_id was None! Found: {actual_combined_tags_list}"
    
    print("✅ Scenario 2 Passed: No agent filter applied when agent_id is None.")


# ---------------------------------------------------------------------------
# TEST Scenario 3: Agent ID exists, but has NO data_source_ids mapped
# ---------------------------------------------------------------------------
def test_agent_cfg_empty_datasource_ids():
    # 🎯 Mock an agent configuration that completely lacks the "data_source_id" keys
    mock_empty_agent_cfg = [
        {
            "source": "confluence",
            "scope": "okta-internal"
            # "data_source_id" is missing/empty
        }
    ]

    handler = QueryHandler()
    handler.agent_config_cache = MagicMock()
    handler.agent_config_cache.get.side_effect = [mock_empty_agent_cfg, mock_empty_agent_cfg]

    handler.space_cache = MagicMock()
    handler.space_cache.get_allowed_spaces.return_value = []
    handler._os_search = MagicMock(return_value=([], ""))

    with patch("src.query.query_handler._embed", return_value=[0.0]):
         handler.run(
             user_id="user-123",
             query_text="test query",
             agent_id="agent-empty-sources"
         )

    called_args, _ = handler._os_search.call_args
    actual_source_systems_list = called_args[-3]
    actual_combined_tags_list = called_args[-1]

    assert actual_source_systems_list == [], \
        f"❌ Bug: Query should fail closed for stale agent config. source_systems should be [] but found: {actual_source_systems_list}"
    assert actual_combined_tags_list == ["__deny_all_agent_scope__"], \
        f"❌ Bug: Query should fail closed with deny token when no data_source_ids exist! Found: {actual_combined_tags_list}"
    assert handler.agent_config_cache.invalidate.call_count == 1, \
        "❌ Bug: stale agent config should trigger cache invalidation before fail-closed."
        
    print("✅ Scenario 3 Passed: stale agent config fails closed and invalidates cache.")


# ---------------------------------------------------------------------------
# TEST Scenario 4: Stale cache refreshes to no bindings (unscoped behavior)
# ---------------------------------------------------------------------------
def test_agent_cfg_stale_then_unbound_after_refresh():
    stale_cfg = [
        {
            "source": "confluence",
            "scope": "okta-internal"
            # missing data_source_id in stale cache payload
        }
    ]

    handler = QueryHandler()
    handler.agent_config_cache = MagicMock()
    handler.agent_config_cache.get.side_effect = [stale_cfg, None]

    handler.space_cache = MagicMock()
    handler.space_cache.get_allowed_spaces.return_value = []
    handler._os_search = MagicMock(return_value=([], ""))

    with patch("src.query.query_handler._embed", return_value=[0.0]):
         handler.run(
             user_id="user-123",
             query_text="test query",
             agent_id="agent-unbound-after-refresh"
         )

    called_args, _ = handler._os_search.call_args
    actual_source_systems_list = called_args[-3]
    actual_combined_tags_list = called_args[-1]

    assert actual_source_systems_list is None, \
        f"❌ Bug: when refresh returns no bindings, source_systems should stay unscoped (None). Found: {actual_source_systems_list}"
    assert actual_combined_tags_list is None, \
        f"❌ Bug: when refresh returns no bindings, agent_source_tags should be None (no deny token). Found: {actual_combined_tags_list}"
    assert handler.agent_config_cache.invalidate.call_count == 1, \
        "❌ Bug: stale agent config should trigger one cache invalidation before unscoped fallback."

    print("✅ Scenario 4 Passed: stale cache refresh to no bindings falls back to unscoped behavior.")


# ---------------------------------------------------------------------------
# TEST Scenario 5: Two agents with overlapping source_system, distinct
#                  data_source_ids — the core isolation invariant.
# ---------------------------------------------------------------------------
def test_two_agents_with_overlapping_source_isolate_by_data_source_id():
    """Agent1 = {gdrive:ds-gd-A, highspot:ds-hs-A}
       Agent2 = {gdrive:ds-gd-B, simplrr:ds-sim-B}

    Both agents share the 'gdrive' source_system, but each has its own
    data_source_id. The tag filter must key on data_source_id — otherwise
    agent1 could surface agent2's gdrive content just by sharing the
    source_system name. This is the whole point of source_tags: the
    scope boundary is per-data-source, not per-source-system.

    Locks two things at once:
      1. Agent1 search → tags = {ds-gd-A, ds-hs-A}, sources = {gdrive, highspot}
         (no ds-gd-B leak, no simplrr routing)
      2. Agent2 search → tags = {ds-gd-B, ds-sim-B}, sources = {gdrive, simplrr}
         (no ds-gd-A leak, no highspot routing)

    Regression signal: if either agent's search picks up the OTHER agent's
    data_source_id in its tags, or routes to the other's source_system,
    cross-agent scope has leaked and this test fails."""

    agent1_cfg = [
        {"source": "gdrive",   "scope": "okta-internal", "data_source_id": "ds-gd-A"},
        {"source": "highspot", "scope": "okta-internal", "data_source_id": "ds-hs-A"},
    ]
    agent2_cfg = [
        {"source": "gdrive",  "scope": "okta-internal", "data_source_id": "ds-gd-B"},
        {"source": "simplrr", "scope": "okta-internal", "data_source_id": "ds-sim-B"},
    ]

    def _make_handler(cfg):
        h = QueryHandler()
        h.agent_config_cache = MagicMock()
        h.agent_config_cache.get.return_value = cfg
        h.space_cache = MagicMock()
        h.space_cache.get_allowed_spaces.return_value = []
        h._os_search = MagicMock(return_value=([], ""))
        return h

    # ── Search as agent1 ────────────────────────────────────────────────
    h1 = _make_handler(agent1_cfg)
    with patch("src.query.query_handler._embed", return_value=[0.0]):
        h1.run(user_id="user-123", query_text="q", agent_id="agent-1")

    args1, _ = h1._os_search.call_args
    a1_sources = set(args1[-3])
    a1_tags    = set(args1[-1])

    assert a1_sources == {"gdrive", "highspot"}, (
        f"❌ agent1 routed to wrong source_systems: {a1_sources}"
    )
    assert a1_tags == {"ds-gd-A", "ds-hs-A"}, (
        f"❌ agent1 tag leak — expected only its own data_source_ids, got {a1_tags}"
    )
    # Belt-and-braces: agent2's ids must NOT appear in agent1's filter
    assert "ds-gd-B"  not in a1_tags, "❌ agent1 leaked agent2's gdrive tag"
    assert "ds-sim-B" not in a1_tags, "❌ agent1 leaked agent2's simplrr tag"
    assert "simplrr"  not in a1_sources, "❌ agent1 routed to agent2's simplrr source"

    # ── Search as agent2 ────────────────────────────────────────────────
    h2 = _make_handler(agent2_cfg)
    with patch("src.query.query_handler._embed", return_value=[0.0]):
        h2.run(user_id="user-123", query_text="q", agent_id="agent-2")

    args2, _ = h2._os_search.call_args
    a2_sources = set(args2[-3])
    a2_tags    = set(args2[-1])

    assert a2_sources == {"gdrive", "simplrr"}, (
        f"❌ agent2 routed to wrong source_systems: {a2_sources}"
    )
    assert a2_tags == {"ds-gd-B", "ds-sim-B"}, (
        f"❌ agent2 tag leak — expected only its own data_source_ids, got {a2_tags}"
    )
    assert "ds-gd-A"  not in a2_tags, "❌ agent2 leaked agent1's gdrive tag"
    assert "ds-hs-A"  not in a2_tags, "❌ agent2 leaked agent1's highspot tag"
    assert "highspot" not in a2_sources, "❌ agent2 routed to agent1's highspot source"

    # ── Cross-check: the shared source_system 'gdrive' appears in BOTH
    #    routings, but tags differ — this is the invariant that proves
    #    isolation is keyed on data_source_id, not source_system.
    assert "gdrive" in a1_sources and "gdrive" in a2_sources
    assert a1_tags.isdisjoint(a2_tags), (
        "❌ tag sets must be fully disjoint between agents"
    )

    print("✅ Scenario 5 Passed: overlapping source_system isolated by data_source_id.")


# ---------------------------------------------------------------------------
# Test Runner Execution Block
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("\n🚀 Running RAG Retrieval Agent Configuration Test Suite...\n")
    test_agent_cfg_source_tags_and_ids()
    test_agent_cfg_no_agent_id()
    test_agent_cfg_empty_datasource_ids()
    test_agent_cfg_stale_then_unbound_after_refresh()
    test_two_agents_with_overlapping_source_isolate_by_data_source_id()
    print("\n🎉 ALL SCENARIOS PASSED SUCCESSFULLY!\n")