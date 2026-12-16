"""
CollectionResolver — resolves data_collection_ids (UUIDs) to source_system slugs.

Given a list of data_collection_configs UUIDs, fetches their active data_source_configs
and returns the connector_types normalized to the source_system slugs used in OpenSearch
source_tags (e.g. "servicenow-kb" → "servicenow").

The resolved source slugs feed directly into the existing source_tags terms filter in
_os_search(), so no OpenSearch schema change or re-indexing is needed.

Cache: in-memory TTL dict per frozenset of collection IDs (default 3600s).
Falls back to Valkey when VALKEY_ENDPOINT is set, following the same pattern as
AgentConfigCache. On any DB or cache error, returns [] so the search degrades to
unfiltered rather than failing.
"""
import json
import logging
import os
import time
import psycopg2.extras
from ..db import get_conn

log = logging.getLogger(__name__)

_TTL = int(os.environ.get("COLLECTION_CACHE_TTL", "3600"))

# Connector type values in data_source_configs can diverge from the source_system
# slugs used in OpenSearch source_tags. Map the known divergences here.
_CONNECTOR_TYPE_TO_SOURCE: dict[str, str] = {
    "servicenow-kb": "servicenow",
    "salesforce-kb":  "salesforce",
}


def _normalize(connector_type: str) -> str:
    return _CONNECTOR_TYPE_TO_SOURCE.get(connector_type, connector_type)


class CollectionResolver:
    """Resolves data_collection_ids → list of source_system slugs for OS filtering."""

    def __init__(self):
        from . import _valkey_conn
        self._mem_cache: dict[frozenset, tuple[list[str], float]] = {}
        self._valkey = _valkey_conn.connect("CollectionResolver")
        if self._valkey is None and os.environ.get("VALKEY_ENDPOINT"):
            log.warning("CollectionResolver: using mem cache only")

    def get(self, collection_ids: list[str]) -> list[str]:
        """
        Return deduplicated source_system slugs for the given collection UUIDs.
        Empty list → no filter applied (unfiltered search).
        """
        if not collection_ids:
            return []
        key = frozenset(collection_ids)

        # 1. In-memory cache check
        entry = self._mem_cache.get(key)
        if entry and time.monotonic() < entry[1]:
            return entry[0]

        # 2. Valkey cache check
        if self._valkey:
            try:
                raw = self._valkey.get(self._cache_key(key))
                if raw:
                    sources = json.loads(raw)
                    self._mem_cache[key] = (sources, time.monotonic() + _TTL)
                    return sources
            except Exception as e:
                log.warning(f"CollectionResolver: Valkey read error: {e}")

        # 3. DB lookup
        sources = self._load_from_db(collection_ids)
        if sources is not None:
            self._mem_cache[key] = (sources, time.monotonic() + _TTL)
            if self._valkey:
                try:
                    self._valkey.setex(self._cache_key(key), _TTL, json.dumps(sources))
                except Exception as e:
                    log.warning(f"CollectionResolver: Valkey write error: {e}")
        return sources or []

    def invalidate(self, collection_ids: list[str]) -> None:
        key = frozenset(collection_ids)
        self._mem_cache.pop(key, None)
        if self._valkey:
            try:
                self._valkey.delete(self._cache_key(key))
            except Exception as e:
                log.warning(f"CollectionResolver: Valkey invalidate error: {e}")

    # ── private ──────────────────────────────────────────────────────

    @staticmethod
    def _cache_key(key: frozenset) -> str:
        return "collection:" + ":".join(sorted(key))

    def _load_from_db(self, collection_ids: list[str]) -> list[str] | None:
        try:
            with get_conn() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(
                        """SELECT DISTINCT ds.connector_type
                             FROM data_collection_configs dcc
                             JOIN data_source_configs ds ON ds.id = ANY(dcc.data_source_ids)
                            WHERE dcc.id = ANY(%s)
                              AND dcc.status = 'active'
                              AND ds.status  = 'active'""",
                        (collection_ids,),
                    )
                    rows = cur.fetchall()
            if not rows:
                log.debug(f"CollectionResolver: no active data sources for collections {collection_ids}")
                return []
            return list({_normalize(r["connector_type"]) for r in rows})
        except Exception as e:
            log.error(f"CollectionResolver: DB error for collections {collection_ids}: {e}")
            return None
