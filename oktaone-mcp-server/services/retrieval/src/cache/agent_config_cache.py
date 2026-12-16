"""
AgentConfigCache — Valkey-backed cache for agent allowed_sources configuration.

Stores the list of {source, scope, data_source_id} entries per agent so
QueryHandler can scope retrieval without a DB round-trip on every query.
Each entry contributes a data_source_id used in the source_tags terms filter
on OpenSearch documents.

Cache key:   agent:{agent_id}:config
Value type:  JSON string (serialized list[dict])
TTL:         3600s (1 hour) — configurable via AGENT_CONFIG_CACHE_TTL env var

On cache miss: reads from agent_configs table in RDS, then caches.
On Valkey unavailable: reads from RDS directly (no caching).
"""
import json
import logging
import os
import psycopg2.extras
from ..db import get_conn

log = logging.getLogger(__name__)

_TTL    = int(os.environ.get("AGENT_CONFIG_CACHE_TTL", "3600"))
_PREFIX = "agent"
_SUFFIX = "config"


def _cache_key(agent_id: str) -> str:
    return f"{_PREFIX}:{agent_id}:{_SUFFIX}"


class AgentConfigCache:
    """
    Valkey-backed cache for agent configuration (allowed_sources).

    Usage in query_handler.py:
        cache = AgentConfigCache()               # once in __init__
        sources = cache.get(agent_id)            # per query
    """

    def __init__(self):
        from . import _valkey_conn
        self._client = _valkey_conn.connect("AgentConfigCache")
        if self._client is None and os.environ.get("VALKEY_ENDPOINT"):
            log.warning("AgentConfigCache: will read from DB per query")

    # ── public API ───────────────────────────────────────────────────

    def get(self, agent_id: str) -> list[dict] | None:
        """
        Return allowed_sources for agent_id: [{source, scope, data_source_id}, ...]
        Returns None if agent not found in DB.

        Reads from Valkey on hit; falls back to RDS on miss (then warms cache).
        """
        if self._client:
            try:
                raw = self._client.get(_cache_key(agent_id))
                if raw:
                    return json.loads(raw)
            except Exception as e:
                log.warning(f"AgentConfigCache: Valkey read error: {e}")

        # Cache miss or Valkey unavailable — read from DB
        sources = self._load_from_db(agent_id)
        if sources is not None and self._client:
            self._set_cache(agent_id, sources)
        return sources

    def set(self, agent_id: str, sources: list[dict]) -> None:
        """Explicitly warm or refresh cache — called by admin UI on config save."""
        if self._client:
            self._set_cache(agent_id, sources)

    def invalidate(self, agent_id: str) -> None:
        """Delete cached config — call after updating agent_configs in DB."""
        if self._client:
            try:
                self._client.delete(_cache_key(agent_id))
            except Exception as e:
                log.warning(f"AgentConfigCache: invalidate error: {e}")

    # ── private ──────────────────────────────────────────────────────

    def _set_cache(self, agent_id: str, sources: list[dict]) -> None:
        try:
            self._client.setex(_cache_key(agent_id), _TTL, json.dumps(sources))
        except Exception as e:
            log.warning(f"AgentConfigCache: cache write error: {e}")

    def _load_from_db(self, agent_id: str) -> list[dict] | None:
        """Resolve a consumer's allowed sources under the v2 config schema
        (rev 027+).

        `agent_id` here is the caller-supplied external identifier
        (`consumer_external_id`) and may point at ANY consumer_kind —
        currently 'agent' and 'skill', but by design also any future kinds
        (workflow, app, service_account, ...). Retrieval scopes purely by
        external_id; the kind is intentionally *not* filtered so new
        consumer types work end-to-end the moment they're added to
        consumer_collection_bindings, without a retrieval-side code change.

        Assumption: consumer_external_id is globally unique across kinds.
        If the same id ever binds under multiple kinds, this query UNIONs
        their sources — which is the intended fan-in semantics (a caller
        identified by a single id gets the union of all its scoped
        collections). Enforce id uniqueness in the config layer if that
        assumption must hold strictly:
            CREATE UNIQUE INDEX consumer_external_id_uniq
                ON consumer_collection_bindings (consumer_external_id);

        Mapping:
            consumer_collection_bindings (consumer_external_id=agent_id, any kind)
              → data_collection_configs.data_source_ids[]
              → data_source_configs (one row per data source)

        NOTE: `sources` is derived from source_items actually produced by
        this data source (grouped DISTINCT source_system, via the existing
        GIN index on source_items.data_source_ids — see migration 031),
        NOT from data_source_configs.connector_type. connector_type is a
        connector-config label (e.g. 'webcrawler', 'servicenow-kb') and can
        diverge from the real per-document source_system tags used for
        retrieval scoping/indexing ('rewards-okta', 'servicenow', ...) —
        most visibly for the web crawler, where one connector_type fans out
        into many distinct source_systems depending on which sites a given
        data source's sitemaps cover. Reading it from source_items is
        ground truth: it reflects whatever was actually indexed, with no
        separate mapping table to keep in sync. Falls back to
        connector_type when a data source has no source_items yet (nothing
        crawled/indexed so far).

        source_items columns vary by environment (see _ingestion_stats_impl
        in mcp_server/server.py for the same pattern) — data_source_ids
        (migration 031) may not exist yet on a deployment that hasn't
        applied it. That's checked explicitly and the query degrades to the
        plain connector_type lookup rather than letting a missing-column
        error propagate: QueryHandler treats a DB-read failure here (any
        exception → None) exactly the same as "no active binding at all"
        and runs the request unscoped, so a foreseeable, avoidable schema
        mismatch must not be allowed to silently disable an active agent's
        source scoping.

        Returns None when the id has no active binding under any kind
        (→ QueryHandler runs unscoped)."""
        try:
            with get_conn() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(
                        "SELECT 1 FROM information_schema.columns "
                        "WHERE table_name = 'source_items' AND column_name = 'data_source_ids'"
                    )
                    has_data_source_ids = cur.fetchone() is not None

                    if has_data_source_ids:
                        cur.execute(
                            """SELECT COALESCE(src.sources, ARRAY[ds.connector_type]) AS sources,
                                      ds.scope            AS scope,
                                      ds.id::text         AS data_source_id
                                 FROM consumer_collection_bindings ccb
                                 JOIN data_collection_configs dcc ON dcc.id = ccb.collection_id
                                 JOIN data_source_configs     ds  ON ds.id = ANY(dcc.data_source_ids)
                                 LEFT JOIN LATERAL (
                                     SELECT array_agg(DISTINCT si.source_system) AS sources
                                       FROM source_items si
                                      WHERE si.data_source_ids @> ARRAY[ds.id]
                                        AND si.source_system IS NOT NULL
                                 ) src ON true
                                WHERE ccb.consumer_external_id = %s
                                  AND ds.status                = 'active'""",
                            (agent_id,),
                        )
                    else:
                        log.warning(
                            "AgentConfigCache: source_items.data_source_ids missing in "
                            "this environment (migration 031 not applied) — falling back "
                            "to connector_type; multi-source data sources (e.g. the web "
                            "crawler) will resolve incorrectly until this environment is "
                            "migrated"
                        )
                        cur.execute(
                            """SELECT ARRAY[ds.connector_type] AS sources,
                                      ds.scope            AS scope,
                                      ds.id::text         AS data_source_id
                                 FROM consumer_collection_bindings ccb
                                 JOIN data_collection_configs dcc ON dcc.id = ccb.collection_id
                                 JOIN data_source_configs     ds  ON ds.id = ANY(dcc.data_source_ids)
                                WHERE ccb.consumer_external_id = %s
                                  AND ds.status                = 'active'""",
                            (agent_id,),
                        )
                    rows = cur.fetchall()
            if not rows:
                log.warning(
                    f"AgentConfigCache: no active data sources bound to "
                    f"agent-or-skill '{agent_id}'"
                )
                return None

            entries: list[dict] = []
            for r in rows:
                row = dict(r)
                sources = row.pop("sources", None) or []
                # Defensive: a NULL/empty source_system slipping through would
                # otherwise route straight to _resolve_index() and search a
                # literal "knowledge-None" index instead of failing loudly.
                entries.extend({**row, "source": s} for s in sources if s)
            return entries
        except Exception as e:
            log.error(
                f"AgentConfigCache: DB read error for agent-or-skill "
                f"'{agent_id}': {e}"
            )
            return None
