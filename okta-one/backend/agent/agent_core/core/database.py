"""
Database Manager - PostgreSQL RDS connectivity and skill config retrieval.

Responsibilities:
- Manage DB connections (psycopg3, connection pooling)
- Fetch skill summaries from v_skill_router   (lightweight - for routing)
- Fetch full skill config from v_skill_config  (heavy - after routing)
- LRU cache with TTL to avoid hammering DB
- Runtime app paths are mostly read-only; this module also includes
    write helpers used by ingestion/management scripts.
"""
import json
from observability import get_logger, emit_metric
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout, TooManyRequests
from contextlib import contextmanager
from typing import Optional, List, Dict, Any

from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.secrets import SecretsManager
from agent_core.utils.cache import LRUCache

logger = get_logger(__name__)


def _parse_json(val: Any, default: Any) -> Any:
    if not val:
        return default
    if isinstance(val, str):
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            return default
    return val


class DatabaseManager:
    """
    Manages PostgreSQL RDS connections and skill configuration retrieval.

    Uses two database views:
      v_skill_router  – lightweight rows for the router (no tool details)
      v_skill_config  – full rows for skill execution (tools, prompts, llm config)
    """

    def __init__(
        self,
        secrets_manager: Optional[SecretsManager] = None,
        cache_ttl: int = 300,
        cache_max_size: int = 1000,
    ):
        self.secrets_manager = secrets_manager or SecretsManager()
        self.db_config = self.secrets_manager.get_database_credentials()
        conninfo = psycopg.conninfo.make_conninfo(
            **{k: v for k, v in self.db_config.items() if v is not None}
        )
        self._pool = ConnectionPool(
            conninfo,
            min_size=1,
            max_size=10,
            check=ConnectionPool.check_connection,
            max_idle=300.0,
            max_lifetime=3600.0,
            reconnect_timeout=30.0,
        )
        self._closed = False
        self._cache = LRUCache(max_size=cache_max_size, ttl=cache_ttl)
        logger.info(f"DatabaseManager initialized (pool=1-10, cache TTL: {cache_ttl}s)")

    # ── Lifecycle ──────────────────────────────────────────────────────────
    def close(self) -> None:
        """Close the connection pool and release all DB connections."""
        if self._closed:
            return
        self._closed = True
        try:
            self._pool.close()
            logger.info("DatabaseManager pool closed")
        except Exception as e:
            logger.warning(f"Error closing database pool: {e}")

    # ── Connection helper ──────────────────────────────────────────────────
    @contextmanager
    def get_connection(self):
        try:
            with self._pool.connection() as conn:
                conn.autocommit = False
                yield conn
        except (PoolTimeout, TooManyRequests) as e:
            logger.exception("Database pool exhausted", **error_log_fields(e, default_code=ErrorCode.DB_POOL_EXHAUSTED))
            emit_metric("DatabaseError", 1, unit="Count", dimensions={"error_class": type(e).__name__})
            raise
        except psycopg.OperationalError as e:
            logger.exception("Database connection error", **error_log_fields(e, default_code=ErrorCode.DB_POOL_EXHAUSTED))
            emit_metric("DatabaseError", 1, unit="Count", dimensions={"error_class": "OperationalError"})
            raise
        except Exception as e:
            logger.exception("Database error", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            emit_metric("DatabaseError", 1, unit="Count", dimensions={"error_class": type(e).__name__})
            raise

    # ── Skill Router (query v_skill_router) ────────────────────────
    def get_enabled_skills(self) -> List[Dict[str, Any]]:
        """
        Fetch enabled skills from v_skill_router for skill routing.
        Returns lightweight skill metadata (no tools/prompts).

        Returns: [{ skill_id, skill_name, skill_description, skill_type, category_name }]
        """
        cache_key = "__enabled_skills__"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug("Using cached enabled_skills")
            return cached

        query = """
            SELECT
                skill_id,
                skill_name,
                skill_description,
                skill_type,
                category_name
            FROM v_skill_router
            ORDER BY skill_name
        """
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query)
                    rows = [dict(r) for r in cur.fetchall()]

                    self._cache.set(cache_key, rows)
                    logger.info(f"Fetched {len(rows)} enabled skills from v_skill_router")
                    return rows
        except Exception as e:
            logger.exception("Failed to fetch enabled skills", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise
    def get_skills_by_ids(self, skill_ids: List[str]) -> List[Dict[str, Any]]:
        """
        Fetch skill routing metadata for a specific list of skill IDs.
        Bypasses the status = 'active' filter — for pinned-skill testing only.
        Returns the enabled-skill shape plus category_id for pin validation.
        Not cached.
        """
        if not skill_ids:
            return []

        query = """
            SELECT
                s.skill_id,
                s.category_id,
                s.skill_name,
                s.skill_description,
                CASE
                    WHEN to_jsonb(s)->>'a2a_config' IS NOT NULL THEN 'a2a'
                    WHEN s.collection_id IS NOT NULL AND EXISTS (
                        SELECT 1 FROM skill_tool_config stc
                        WHERE stc.skill_id = s.skill_id AND stc.deleted_at IS NULL
                    ) THEN 'hybrid'
                    WHEN s.collection_id IS NOT NULL THEN 'rag'
                    ELSE 'action'
                END AS skill_type,
                COALESCE(sc.category_name, '') AS category_name
            FROM skill s
            LEFT JOIN skill_category sc ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
            WHERE s.skill_id = ANY(%s) AND s.deleted_at IS NULL
        """
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, (skill_ids,))
                    rows = [dict(r) for r in cur.fetchall()]
                    logger.info(f"Fetched {len(rows)} pinned skills (requested {len(skill_ids)})")
                    return rows
        except Exception as e:
            logger.exception("Failed to fetch skills by IDs", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    def get_active_skills_by_category_ids(
        self,
        category_ids: List[str],
    ) -> List[Dict[str, Any]]:
        """Return routing metadata for active skills in live categories only.

        Category pinning never opts drafts into routing. The active router view
        is the source of truth, while the category join rejects soft deletions.
        """
        if not category_ids:
            return []

        query = """
            SELECT v.skill_id, v.skill_name, v.skill_description,
                   v.skill_type, v.category_name
            FROM v_skill_router v
            JOIN skill s ON s.skill_id = v.skill_id
            JOIN skill_category sc ON sc.category_id = s.category_id
            WHERE sc.category_id = ANY(%s::uuid[])
              AND sc.deleted_at IS NULL
            ORDER BY v.skill_name
        """
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, (category_ids,))
                    return [dict(row) for row in cur.fetchall()]
        except Exception as e:
            logger.exception(
                "Failed to fetch skills by category IDs",
                **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED),
            )
            raise

    # ── Skill Config (query v_skill_config) ────────────────────────────
    def get_skill_config(self, skill_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch full skill config from v_skill_config.
        Returns dict matching the shape that load_skill node expects.
        """
        cache_key = f"skill_config:{skill_id}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug(f"Using cached skill_config for {skill_id}")
            return cached

        query = "SELECT * FROM v_skill_config WHERE skill_id = %s AND status = 'active'"
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, (skill_id,))
                    row = cur.fetchone()
                    if not row:
                        logger.warning(f"No config found for skill {skill_id}")
                        return None

                    raw = dict(row)
                    config = self._reshape_skill_config(raw)
                    self._cache.set(cache_key, config)
                    logger.info(f"Fetched full config for skill {skill_id} (via v_skill_config)")
                    return config
        except Exception as e:
            logger.exception("Failed to fetch skill config", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    def get_skill_config_pinned(self, skill_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch full skill config without status = 'active' filter.
        Used for pinned-skill testing to allow non-active skills to execute.
        Not cached.
        """
        query = "SELECT * FROM v_skill_config WHERE skill_id = %s"
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, (skill_id,))
                    row = cur.fetchone()
                    if not row:
                        logger.warning(f"No config found for pinned skill {skill_id}")
                        return None
                    raw = dict(row)
                    config = self._reshape_skill_config(raw)
                    logger.info(f"Fetched pinned skill config for {skill_id} (status filter bypassed)")
                    return config
        except Exception as e:
            logger.exception("Failed to fetch pinned skill config", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    # ── Agent tool lookup (for escalation rules) ───────────────────────────
    def get_agent_tool(self, tool_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a single agent_tools row by tool_id.

        Used by escalation rules: ``skill.escalation_rule.rules[*].tool_id`` is
        a FK into ``agent_tools``. We resolve it at runtime so MCP server URL,
        auth method, and secret name reflect the latest config.

        Returns None if the tool doesn't exist or has been soft-deleted.
        """
        if not tool_id:
            return None
        cache_key = f"agent_tool:{tool_id}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        query = (
            "SELECT tool_id, tool_server_name, tool_name, tool_server_url, "
            "       aws_secret_name, ref_id_name, auth_method, hitl_rules "
            "FROM agent_tools "
            "WHERE tool_id = %s AND deleted_at IS NULL"
        )
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, (tool_id,))
                    row = cur.fetchone()
                    if not row:
                        logger.warning(f"No agent_tool found for tool_id={tool_id}")
                        return None
                    record = dict(row)
                    # Match the shape used in v_skill_config tools_json so
                    # downstream code (execute_mcp_tool, MCPClient) reads the
                    # same fields whether the tool came from a skill config or
                    # an escalation rule.
                    tool = {
                        "tool_id": str(record.get("tool_id", "")),
                        "tool_server_name": record.get("tool_server_name") or "",
                        "tool_name": record.get("tool_name") or "",
                        "tool_server_url": record.get("tool_server_url") or "",
                        "aws_secret_name": record.get("aws_secret_name") or "",
                        "ref_id_name": record.get("ref_id_name") or "",
                        "auth_method": record.get("auth_method") or "none",
                        "hitl_rules": _parse_json(record.get("hitl_rules"), []),
                        # Escalation rules don't carry skill-tool-config fields;
                        # default to safe values so callers don't NPE.
                        "injected_params": {},
                    }
                    self._cache.set(cache_key, tool)
                    return tool
        except Exception as e:
            logger.exception("Failed to fetch agent_tool", tool_id=tool_id, **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    def _reshape_skill_config(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        """Transform a v_skill_config row into the skill config shape."""
        guardrail_config = _parse_json(raw.get("guardrail_config"), {})

        return {
            "skill_id": raw.get("skill_id", ""),
            "skill_name": raw.get("skill_name", ""),
            "skill_description": raw.get("skill_description", ""),
            "category_name": raw.get("category_name", ""),
            "system_prompt_name": raw.get("system_prompt_name") or "default-system-prompt",
            "question_prompt_name": "query-generator", # Default for Kendra
            "is_fga": raw.get("is_fga", False),
            "tools": _parse_json(raw.get("tools"), []),
            "kendra_config": _parse_json(raw.get("kendra_config"), None),
            "skill_type": raw.get("skill_type", "hybrid"),
            "a2a_config": _parse_json(raw.get("a2a_config"), None),
            "escalation_rule": _parse_json(raw.get("escalation_rule"), None),
            "pii_policy": guardrail_config.get("pii_policy", "allow"),  # Extract from guardrail_config
            "guardrail_config": guardrail_config,
        }

    # ── Agent name ──────────────────────────────────────────────────────────
    def get_agent_name(self, agent_id: str) -> Optional[str]:
        """
        Get agent display name from DB (v_skill_router).
        Mirrors react_agent's DatabaseManager.get_agent_name() pattern.
        """
        cache_key = f"agent_name:{agent_id}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        query = "SELECT skill_name FROM v_skill_router WHERE skill_id = %s"
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, (agent_id,))
                    row = cur.fetchone()
                    name = dict(row).get("skill_name") if row else None
                    if name:
                        self._cache.set(cache_key, name)
                    logger.info(f"Agent name for {agent_id}: {name}")
                    return name
        except Exception as e:
            logger.warning(f"Could not fetch agent_name for {agent_id}: {e}")
            return None

    # ── Guardrail config ───────────────────────────────────────────────────
    def get_guardrail_config(self) -> Dict[str, Optional[str]]:
        """Get global guardrail configuration from env vars (or DB)."""
        import os

        return {
            "guardrail_id": os.getenv("GUARDRAIL_IDENTIFIER"),
            "guardrail_version": os.getenv("GUARDRAIL_VERSION"),
        }

    # ── Utterance-based Skill Search (pgvector) ──────────────────────────
    def search_topics_by_embedding(
        self,
        query_embedding: List[float],
        limit: int = 5,
        min_similarity: float = 0.3,
        category_id: Optional[str] = None,
        candidate_skill_ids: Optional[List[str]] = None,
        excluded_skill_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Search only ``utterance_type='topic'`` rows (topic-to-topic routing).

        Thin wrapper over ``search_utterances_by_embedding`` so the router's
        pluggable ``search_fn(query_embedding, limit, min_similarity)`` contract
        is preserved for both paths.
        """
        return self.search_utterances_by_embedding(
            query_embedding,
            limit=limit,
            min_similarity=min_similarity,
            category_id=category_id,
            utterance_type="topic",
            candidate_skill_ids=candidate_skill_ids,
            excluded_skill_ids=excluded_skill_ids,
        )

    def search_utterances_by_embedding(
        self,
        query_embedding: List[float],
        limit: int = 5,
        min_similarity: float = 0.3,
        category_id: Optional[str] = None,
        utterance_type: str = "utterance",
        candidate_skill_ids: Optional[List[str]] = None,
        excluded_skill_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Search skill_utterance by embedding similarity, one row per skill.

        Returns skills ranked by their best-matching row of the given
        ``utterance_type`` ('utterance' or 'topic'). Each result contains:
          - skill_id, skill_name, skill_description, skill_type
          - category_name
          - similarity (best match)
          - matched_utterance (the text that matched)
          - match_count (number of rows above threshold)

        This query is the single place routing visibility is decided. Callers
        must NOT re-filter its rows against a separately fetched skill list:
        ``get_enabled_skills`` is LRU-cached for 300s while this query is live,
        so a just-activated skill is returned here but absent from that cache.
        Every field needed to score a row is carried on the row for that reason.

        ``candidate_skill_ids`` RESTRICTS the search to exactly those IDs
        regardless of status. An empty list matches nothing; None (production)
        means active skills only. Category pins are first resolved to active
        skill IDs by get_active_skills_by_category_ids().

        ``excluded_skill_ids`` (from a dissatisfaction reroute) subtracts from
        whichever set the above selects. Applied here, not by the caller, so an
        excluded skill never consumes a slot it was only going to be dropped from.
        """
        embedding_str = "[" + ", ".join(f"{x:.10f}" for x in query_embedding) + "]"

        # Param order must track the %s placeholders in `query` below:
        #   embedding_str (q CTE) → [candidate IDs] → [excluded IDs]
        #   → [category_id] → utterance_type → min_similarity → limit
        params: list = [embedding_str]

        if candidate_skill_ids is not None:
            # Restricts, never widens. The historical
            # "status='active' OR skill_id = ANY(...)" form let active skills
            # compete for the same slots as pinned ones — fatal with a clone,
            # whose utterance text is identical to its source's, so the two tie
            # and fill the slots as duplicate pairs.
            status_filter = "AND s.skill_id = ANY(%s::uuid[])"
            params.append(candidate_skill_ids)
        else:
            status_filter = "AND s.status = 'active'"

        if excluded_skill_ids:
            exclude_filter = "AND NOT (s.skill_id = ANY(%s::uuid[]))"
            params.append(excluded_skill_ids)
        else:
            exclude_filter = ""

        # category_id filter uses skill.category_id (skill_utterance.category_id was dropped in migration)
        if category_id:
            category_filter = "AND (s.category_id = %s OR s.category_id IS NULL)"
            params.append(category_id)
        else:
            category_filter = ""

        params.extend([utterance_type, min_similarity])
        params.append(limit)

        # One LATERAL best-match lookup per candidate, not a single shared cut
        # over raw utterance rows. The old shared `LIMIT 50` ran BEFORE
        # aggregating to one row per skill, making rank partly a function of
        # utterance COUNT: at ~20-30 utterances each, two skills could exhaust
        # the budget and starve every other candidate. COUNT(*) OVER () is
        # evaluated before LIMIT 1, so match_count still counts every row above
        # the threshold.
        #
        # Tiebreaks at both levels are load-bearing: a clone ties its source at
        # exactly identical cosine, so similarity alone leaves the winner to
        # whatever order Postgres emits.
        query = f"""
            WITH q AS (SELECT %s::vector AS vec),
            candidates AS (
                SELECT
                    s.skill_id,
                    s.skill_name,
                    s.skill_description,
                    CASE
                        WHEN to_jsonb(s)->>'a2a_config' IS NOT NULL THEN 'a2a'
                        WHEN s.collection_id IS NOT NULL AND EXISTS (
                            SELECT 1 FROM skill_tool_config stc
                            WHERE stc.skill_id = s.skill_id AND stc.deleted_at IS NULL
                        ) THEN 'hybrid'
                        WHEN s.collection_id IS NOT NULL THEN 'rag'
                        ELSE 'action'
                    END AS skill_type,
                    sc.category_name,
                    s.updated_at
                FROM skill s
                LEFT JOIN skill_category sc
                    ON sc.category_id = s.category_id AND sc.deleted_at IS NULL
                WHERE s.deleted_at IS NULL
                  {status_filter}
                  {exclude_filter}
                  {category_filter}
            )
            SELECT
                c.skill_id,
                c.skill_name,
                c.skill_description,
                c.skill_type,
                c.category_name,
                c.updated_at,
                m.similarity,
                m.utterance_text AS matched_utterance,
                m.match_count
            FROM candidates c
            CROSS JOIN q
            CROSS JOIN LATERAL (
                SELECT
                    su.utterance_text,
                    1 - (su.embedding <=> q.vec) AS similarity,
                    COUNT(*) OVER () AS match_count
                FROM skill_utterance su
                WHERE su.skill_id = c.skill_id
                  AND su.utterance_type = %s
                  AND su.embedding IS NOT NULL
                  AND 1 - (su.embedding <=> q.vec) >= %s
                ORDER BY su.embedding <=> q.vec, su.utterance_text
                LIMIT 1
            ) m
            ORDER BY m.similarity DESC, m.match_count DESC, c.updated_at DESC, c.skill_id
            LIMIT %s;
        """

        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, tuple(params))
                    rows = [dict(r) for r in cur.fetchall()]
                    logger.info(
                        f"{utterance_type.capitalize()} search: {len(rows)} skills found "
                        f"(min_sim={min_similarity}, limit={limit})"
                    )
                    return rows
        except Exception as e:
            logger.exception("Utterance search failed", utterance_type=utterance_type, **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            return []

    # ── Skill CRUD (for CLI ingestion) ─────────────────────────────────────
    def get_skill_id_by_name(self, skill_name: str) -> Optional[str]:
        """Look up skill_id by skill_name. Returns None if not found."""
        query = "SELECT skill_id FROM skill WHERE skill_name = %s AND deleted_at IS NULL"
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, (skill_name,))
                    row = cur.fetchone()
                    return str(row["skill_id"]) if row else None
        except Exception as e:
            logger.exception("get_skill_id_by_name failed", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            return None

    def insert_skill(self, skill_data: Dict[str, Any]) -> str:
        """
        Insert a new skill row. Returns the generated skill_id (UUID string).

        skill_data keys: skill_name, skill_description,
        system_prompt_name, category_id (required — NOT NULL FK to skill_category),
        guardrail_config (includes pii_policy),
        escalation_rule, collection_id, embedding

        Note: skill_type is inferred from collection_id and tools, not stored.
        """
        category_id = skill_data.get("category_id")
        if not category_id:
            raise ValueError("insert_skill requires 'category_id' — resolve via upsert_category() first")

        embedding = skill_data.get("embedding")
        embedding_str = (
            "[" + ", ".join(f"{x:.10f}" for x in embedding) + "]"
            if embedding else None
        )

        # Merge pii_policy into guardrail_config if provided separately
        guardrail_config = skill_data.get("guardrail_config") or {}
        if "pii_policy" in skill_data and isinstance(guardrail_config, dict):
            guardrail_config["pii_policy"] = skill_data["pii_policy"]

        query = """
            INSERT INTO skill (
                skill_name, skill_description, system_prompt_name,
                category_id,
                guardrail_config,
                escalation_rule, collection_id, embedding,
                created_by, last_updated_by
            ) VALUES (
                %s, %s, %s, %s,
                %s::jsonb, %s::jsonb, %s, %s::vector,
                %s, %s
            ) RETURNING skill_id
        """
        actor = skill_data.get("created_by") or skill_data.get("last_updated_by") or "system"
        params = (
            skill_data["skill_name"],
            skill_data["skill_description"],
            skill_data.get("system_prompt_name"),
            category_id,
            json.dumps(guardrail_config) if guardrail_config else None,
            skill_data.get("escalation_rule"),
            skill_data.get("collection_id"),
            embedding_str,
            actor,
            actor,
        )
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, params)
                    row = cur.fetchone()
                    skill_id = str(row["skill_id"])
                    logger.info(f"Inserted skill '{skill_data['skill_name']}' {skill_id}")
                    return skill_id
        except Exception as e:
            logger.exception("insert_skill failed", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    def update_skill(self, skill_id: str, skill_data: Dict[str, Any]) -> None:
        """
        Update an existing skill row (for --force updates).
        Note: skill_type is inferred from collection_id and tools, not stored.
        """
        embedding = skill_data.get("embedding")
        embedding_str = (
            "[" + ", ".join(f"{x:.10f}" for x in embedding) + "]"
            if embedding else None
        )

        # Merge pii_policy into guardrail_config if provided separately
        guardrail_config = skill_data.get("guardrail_config") or {}
        if "pii_policy" in skill_data and isinstance(guardrail_config, dict):
            guardrail_config["pii_policy"] = skill_data["pii_policy"]

        actor = skill_data.get("last_updated_by") or skill_data.get("created_by") or "system"
        query = """
            UPDATE skill SET
                skill_name = %s, skill_description = %s,
                system_prompt_name = %s,
                guardrail_config = %s::jsonb,
                escalation_rule = %s::jsonb, collection_id = %s,
                embedding = %s::vector, updated_at = NOW(),
                last_updated_by = %s
            WHERE skill_id = %s
        """
        params = (
            skill_data["skill_name"],
            skill_data["skill_description"],
            skill_data.get("system_prompt_name"),
            json.dumps(guardrail_config) if guardrail_config else None,
            skill_data.get("escalation_rule"),
            skill_data.get("collection_id"),
            embedding_str,
            actor,
            skill_id,
        )
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, params)
                    logger.info(f"Updated skill {skill_id}")
        except Exception as e:
            logger.exception("update_skill failed", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    # ── Utterance CRUD ─────────────────────────────────────────────────────
    def insert_utterances_batch(self, utterances: List[Dict[str, Any]]) -> int:
        """
        Batch insert utterances. Returns count of inserted rows.

        Each dict: { skill_id, utterance_text, embedding (list[float]),
                     utterance_type (optional, 'utterance' | 'topic') }
        Note: category_id removed from skill_utterance table.

        Uses psycopg3's executemany() for efficient batch insert.
        """
        if not utterances:
            return 0

        values = []
        for u in utterances:
            emb = u.get("embedding")
            emb_str = (
                "[" + ", ".join(f"{x:.10f}" for x in emb) + "]"
                if emb else None
            )
            values.append((
                u["skill_id"],
                u["utterance_text"],
                emb_str,
                u.get("utterance_type", "utterance"),
            ))

        query = """
            INSERT INTO skill_utterance
                (skill_id, utterance_text, embedding, utterance_type)
            VALUES (%s, %s, %s::vector, %s)
        """

        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.executemany(query, values)
                    count = cur.rowcount
                    logger.info(f"Inserted {count} utterances")
                    return count
        except Exception as e:
            logger.exception("insert_utterances_batch failed", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    def delete_utterances_for_skill(
        self, skill_id: str, utterance_type: Optional[str] = None
    ) -> int:
        """Delete rows for a skill. Returns count deleted.

        When ``utterance_type`` is given ('utterance' or 'topic'), only rows of
        that type are removed (used by the topic backfill for idempotent
        re-runs); otherwise all rows for the skill are deleted.
        """
        params: list = [skill_id]
        type_filter = ""
        if utterance_type is not None:
            type_filter = "AND utterance_type = %s"
            params.append(utterance_type)
        query = f"DELETE FROM skill_utterance WHERE skill_id = %s {type_filter}"
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, tuple(params))
                    count = cur.rowcount
                    logger.info(f"Deleted {count} utterances for skill {skill_id}")
                    return count
        except Exception as e:
            logger.exception("delete_utterances_for_skill failed", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    def get_utterances_for_skill(
        self, skill_id: str, utterance_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Fetch utterances for a skill (for recompute-embeddings / backfill).

        Args:
            skill_id: skill to fetch rows for.
            utterance_type: optional filter — 'utterance' or 'topic'. When None,
                returns rows of both types. ``utterance_type`` is included in the
                result so callers can re-embed per type.
        """
        params: list = [skill_id]
        type_filter = ""
        if utterance_type is not None:
            type_filter = "AND utterance_type = %s"
            params.append(utterance_type)

        query = f"""
            SELECT utterance_id, utterance_text, utterance_type, embedding
            FROM skill_utterance
            WHERE skill_id = %s
              {type_filter}
            ORDER BY created_at
        """
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(query, tuple(params))
                    return [dict(r) for r in cur.fetchall()]
        except Exception as e:
            logger.exception("get_utterances_for_skill failed", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            return []

    def update_utterance_embeddings(
        self, skill_id: str, utterance_updates: List[Dict[str, Any]]
    ) -> int:
        """Update embeddings for existing utterances (for --recompute-embeddings)."""
        if not utterance_updates:
            return 0

        updated = 0
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    for u in utterance_updates:
                        emb = u["embedding"]
                        emb_str = "[" + ", ".join(f"{x:.10f}" for x in emb) + "]"
                        cur.execute(
                            "UPDATE skill_utterance SET embedding = %s::vector WHERE utterance_id = %s",
                            (emb_str, u["utterance_id"]),
                        )
                        updated += 1
                    logger.info(f"Updated {updated} utterance embeddings for skill {skill_id}")
                    return updated
        except Exception as e:
            logger.exception("update_utterance_embeddings failed", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    # ── Category CRUD ──────────────────────────────────────────────────────
    def upsert_category(
        self, category_name: str, category_description: Optional[str] = None
    ) -> str:
        """
        Insert category if not exists, return category_id.
        Uses INSERT ... ON CONFLICT DO NOTHING, falling back to SELECT.
        """
        try:
            with self.get_connection() as conn:
                with conn.cursor(row_factory=dict_row) as cur:
                    # Try insert
                    cur.execute(
                        """
                        INSERT INTO skill_category (category_name, category_description, created_by, last_updated_by)
                        VALUES (%s, %s, 'system', 'system')
                        ON CONFLICT (category_name) DO NOTHING
                        RETURNING category_id
                        """,
                        (category_name, category_description),
                    )
                    row = cur.fetchone()
                    if row:
                        cat_id = str(row["category_id"])
                        logger.info(f"Created category '{category_name}' {cat_id}")
                        return cat_id

                    # Already existed — fetch
                    cur.execute(
                        "SELECT category_id FROM skill_category WHERE category_name = %s",
                        (category_name,),
                    )
                    row = cur.fetchone()
                    cat_id = str(row["category_id"])
                    logger.info(f"Category '{category_name}' already exists {cat_id}")
                    return cat_id
        except Exception as e:
            logger.exception("upsert_category failed", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    def update_skill_category(self, skill_id: str, category_id: str) -> None:
        """
        Update skill's category via direct FK.
        Replaces insert_category_mapping (skill_category_mapping table removed).
        """
        query = "UPDATE skill SET category_id = %s, updated_at = NOW() WHERE skill_id = %s"
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, (category_id, skill_id))
                    logger.info(f"Updated skill {skill_id} category to {category_id}")
        except Exception as e:
            logger.exception("update_skill_category failed", **error_log_fields(e, default_code=ErrorCode.DB_QUERY_FAILED))
            raise

    # ── Cache management ───────────────────────────────────────────────────
    def invalidate_cache(self, skill_id: Optional[str] = None):
        if skill_id:
            self._cache.clear(f"skill_config:{skill_id}")
            logger.info(f"Invalidated cache for skill {skill_id}")
        else:
            self._cache.clear()
            logger.info("Invalidated all DB cache")
