"""
QueryResultCache — caches raw OpenSearch hybrid RRF hits (post-Gate-2,
pre-Gate-3, pre-rerank) so repeated identical queries skip re-querying
OpenSearch entirely.

Cache key is built from every input that shapes the OpenSearch query body —
query_text, k, source_systems, allowed_spaces (Gate 2), agent_source_tags,
is_employee, is_authorized_m2m_agent, use_kg_expansion — NOT user_id directly.
allowed_spaces already varies per user and is a search filter (not just a
post-filter), so keying on it rather than user_id lets two users with
identical access share a cache hit while two users with different access
never collide.

Gate 3 FGA BatchCheck is NOT cached here and always runs fresh against the
returned hits on every request (see query_handler.QueryHandler.run) — this
cache only replaces the OpenSearch round trip, never the permission check,
so a cache hit can never leak access across users.

Cache key:   os_search:{sha256(...)}
Value type:  JSON {"hits": [...], "expanded_query": str}
TTL:         60s (configurable via OS_RESULT_CACHE_TTL) — short because
             index content changes faster than permissions do.

Graceful degradation:
  If Valkey is unavailable, get() returns None and the caller runs
  _os_search() as before. No exception is raised.
"""
import hashlib
import json
import logging
import os

log = logging.getLogger(__name__)

_TTL    = int(os.environ.get("OS_RESULT_CACHE_TTL", "60"))
_PREFIX = "os_search"


def _cache_key(query_text: str, k: int, source_systems: list[str] | None,
                allowed_spaces: list[str] | None, agent_source_tags: list[str] | None,
                is_employee: bool, is_authorized_m2m_agent: bool,
                use_kg_expansion: bool) -> str:
    payload = json.dumps({
        "q":          query_text,
        "k":          k,
        "src":        sorted(source_systems or []),
        "spaces":     sorted(allowed_spaces or []),
        "agent_tags": sorted(agent_source_tags or []),
        "employee":   is_employee,
        "m2m":        is_authorized_m2m_agent,
        "kg":         use_kg_expansion,
    }, sort_keys=True)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    return f"{_PREFIX}:{digest}"


class QueryResultCache:
    """
    Valkey-backed cache of raw OpenSearch hits.

    Usage in query_handler.py:
        cache = QueryResultCache()                          # once in __init__
        cached = cache.get(query_text, k, source_systems, allowed_spaces,
                            agent_source_tags, is_employee,
                            is_authorized_m2m_agent, use_kg_expansion)
        if cached is not None:
            hits, expanded_query = cached
        else:
            hits, expanded_query = self._os_search(...)
            cache.set(query_text, k, source_systems, allowed_spaces,
                       agent_source_tags, is_employee, is_authorized_m2m_agent,
                       use_kg_expansion, hits, expanded_query)
    """

    def __init__(self):
        from . import _valkey_conn
        self._client = _valkey_conn.connect("QueryResultCache")

    def get(self, query_text: str, k: int, source_systems: list[str] | None,
            allowed_spaces: list[str] | None, agent_source_tags: list[str] | None,
            is_employee: bool, is_authorized_m2m_agent: bool,
            use_kg_expansion: bool) -> tuple[list[dict], str] | None:
        if not self._client:
            return None
        key = _cache_key(query_text, k, source_systems, allowed_spaces,
                          agent_source_tags, is_employee, is_authorized_m2m_agent,
                          use_kg_expansion)
        try:
            cached = self._client.get(key)
            if not cached:
                return None
            data = json.loads(cached)
            return data["hits"], data["expanded_query"]
        except Exception as e:
            log.warning(f"QueryResultCache: read error: {e}")
            return None

    def set(self, query_text: str, k: int, source_systems: list[str] | None,
            allowed_spaces: list[str] | None, agent_source_tags: list[str] | None,
            is_employee: bool, is_authorized_m2m_agent: bool, use_kg_expansion: bool,
            hits: list[dict], expanded_query: str) -> None:
        if not self._client:
            return
        key = _cache_key(query_text, k, source_systems, allowed_spaces,
                          agent_source_tags, is_employee, is_authorized_m2m_agent,
                          use_kg_expansion)
        try:
            self._client.setex(
                key, _TTL,
                json.dumps({"hits": hits, "expanded_query": expanded_query}),
            )
        except Exception as e:
            log.warning(f"QueryResultCache: write error: {e}")

    def is_available(self) -> bool:
        """True if Valkey is reachable."""
        if not self._client:
            return False
        try:
            return self._client.ping()
        except Exception:
            return False
