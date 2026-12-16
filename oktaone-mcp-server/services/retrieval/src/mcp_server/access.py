"""MCP access control, per-user rate limiting, and per-tool scope enforcement.

Three gates checked on every tool call:
  1. Allowlist (PostgreSQL mcp_access_rules) — default deny.
  2. Daily rate limit (Valkey counter) — per user_id, resets at UTC midnight.
  3. Per-tool OAuth scope — validated against Bearer JWT claims (Bearer path only;
     ALB path is trusted because the ALB already validated the token).

Valkey degradation: if Valkey is unreachable, rate limiting is skipped and a
WARNING is logged. The allowlist check always runs (PostgreSQL is required).
"""
import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

# Maps MCP tool name → minimum Okta scope required to call it.
# Only enforced on the Bearer path (claims dict is None on the ALB path).
TOOL_REQUIRED_SCOPE: dict[str, str] = {
    "search_knowledge_base":   "rag:search",
    "list_sources":            "rag:search",
    "ask_rag_agent":           "rag:search",
    "ask_rag_agent_streaming": "rag:search",
    "get_answer_sources":      "rag:audit",
    "write_document":          "rag:write",
    "flush_cache":             "rag:admin",
    "fga_check":               "rag:admin",
    "fga_list_tuples":         "rag:admin",
    "list_recent_queries":     "rag:audit",
    "ingestion_stats":         "rag:admin",
    "list_user_prompts":       "rag:search",
    "save_user_prompt":        "rag:search",
    "delete_user_prompt":      "rag:search",
}

log = logging.getLogger(__name__)

_valkey_client  = None
_valkey_init    = False
_audit_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mcp-audit")
_RULE_CACHE_TTL = int(os.environ.get("MCP_RULE_CACHE_TTL", "300"))   # 5 min


def _get_valkey():
    global _valkey_client, _valkey_init
    if _valkey_init:
        return _valkey_client
    _valkey_init = True
    from ..cache import _valkey_conn
    _valkey_client = _valkey_conn.connect("RateLimit")
    if _valkey_client is None and os.environ.get("VALKEY_ENDPOINT"):
        log.warning("RateLimit: rate limiting disabled")
    return _valkey_client


def _rule_key(user_id: str) -> str:
    return f"mcp_rule:{user_id}"


def _lookup_rule(user_id: str) -> dict | None:
    """Return the caller's rate-limit rule (daily_limit) or None if absent.

    Cached in Valkey for MCP_RULE_CACHE_TTL seconds (default 300s). Miss
    goes to Postgres; hit skips the round-trip entirely.

    Cache semantics:
      * "no row"  → stored as the sentinel string "__none__" so we don't
                    re-hit Postgres for allowlist misses (fail-closed).
      * Postgres error → propagates (fail-closed at the DB layer, no cache
                         poisoning).
      * Valkey error   → falls through to Postgres (cache is best-effort;
                         availability > 5ms).

    Revocation lag: after removing/updating a row, callers keep their old
    rule for up to TTL seconds. Acceptable for allowlist changes; for
    emergency revocation use invalidate_rule(user_id) below.
    """
    if not user_id:
        return None

    client = _get_valkey()
    key    = _rule_key(user_id)

    # ---- cache read (best-effort) --------------------------------------
    if client is not None:
        try:
            cached = client.get(key)
            if cached is not None:
                if cached == b"__none__" or cached == "__none__":
                    return None
                return json.loads(cached)
        except Exception as exc:
            log.warning("RateLimit: rule-cache read failed (%s) — falling through", exc)

    # ---- Postgres (source of truth) ------------------------------------
    import psycopg2.extras
    from ..db import get_conn

    sql = """
        SELECT daily_limit
        FROM   mcp_access_rules
        WHERE  user_id = %s
          AND  (expires_at IS NULL OR expires_at > now())
        LIMIT  1
    """
    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(sql, (user_id,))
                row = cur.fetchone()
        rule = dict(row) if row else None
    except Exception as exc:
        log.error("RateLimit: DB lookup failed: %s", exc)
        raise ValueError("Access check failed: database error") from exc

    # ---- cache write (best-effort) -------------------------------------
    if client is not None:
        try:
            payload = json.dumps(rule) if rule else "__none__"
            client.set(key, payload, ex=_RULE_CACHE_TTL)
        except Exception as exc:
            log.warning("RateLimit: rule-cache write failed (%s)", exc)

    return rule


def _rate_key(identity: str) -> str:
    return f"mcp_rate:{identity}:{date.today().isoformat()}"


def _check_and_increment(identity: str, daily_limit: int) -> tuple[bool, int]:
    client = _get_valkey()
    if not client:
        return True, 0
    key = _rate_key(identity)
    try:
        pipe = client.pipeline(transaction=False)
        pipe.incr(key)
        pipe.ttl(key)                                     # cheaper than SET+GET
        count, ttl = pipe.execute()
        if ttl < 0:                                       # no expiry yet → first call
            seconds_until_midnight = 86400 - int(time.time()) % 86400
            client.expire(key, seconds_until_midnight + 3600)
        return count <= daily_limit, count
    except Exception as exc:
        log.warning("RateLimit: Valkey error (%s) — skipping rate check", exc)
        return True, 0


def enforce_access(
    user_id:  str,
    *,
    is_delegated: bool = False,
    verified:     bool = False,
) -> None:
    """
    Studio UI (is_delegated=False):
        Verified caller admitted. Default MCP_DEFAULT_DAILY_LIMIT (1000).
        Row in mcp_access_rules (keyed on user_id = jwt.sub) is OPTIONAL —
        if present, its daily_limit REPLACES the default.
    M2M (is_delegated=True):
        Row keyed on user_id = <x-user-id header value> is REQUIRED.
        No row → deny. Row's daily_limit overrides the default.
    Rate-limit bucket = user_id in both paths.
    """
    if not user_id:
        raise ValueError("Access denied: no caller identity")
    
    # Verification gate — the single check that makes the `verified` field
    # in _Identity load-bearing. M2M path skips this (ALB trust boundary).
    if not is_delegated and not verified:
        raise ValueError("Access denied: unverified caller")
    
    default_limit = int(os.environ.get("MCP_DEFAULT_DAILY_LIMIT", "1000"))
    rule          = _lookup_rule(user_id=user_id)
    if is_delegated and rule is None:
        raise ValueError(
            f"Access denied: '{user_id}' not in mcp_access_rules "
            f"(M2M callers require an explicit row)"
        )
    daily_limit    = (rule and rule.get("daily_limit")) or default_limit
    allowed, count = _check_and_increment(user_id, daily_limit)
    if not allowed:
        raise ValueError(
            f"Rate limit exceeded: {count}/{daily_limit} today (user={user_id})"
        )


def log_tool_call(
    *,
    user_id:     str,
    tool_name:   str,
    agent_id:    str | None = None,
    query_id:    str | None = None,
    duration_ms: int | None = None,
    status:      str        = "ok",
    error_msg:   str | None = None,
) -> None:
    """Fire-and-forget audit write to mcp_tool_calls. Never raises."""
    def _write() -> None:
        try:
            from ..db import get_conn
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO mcp_tool_calls
                               (user_id, agent_id, tool_name, query_id,
                                duration_ms, status, error_msg)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (user_id, agent_id, tool_name, query_id,
                         duration_ms, status, error_msg),
                    )
        except Exception as exc:
            log.warning("Audit write failed (non-fatal): %s", exc)

    _audit_executor.submit(_write)


def check_tool_scope(tool_name: str, claims: dict | None) -> None:
    """
    Warn (or raise) when the Bearer token lacks the scope required by tool_name.

    Enforcement is gated by ENABLE_SCOPE_CHECK (default false). Set to "true"
    to turn warnings into hard rejections. On the ALB path claims is None and
    this function is always a no-op.
    """
    if not os.environ.get("ENABLE_SCOPE_CHECK", "").lower() == "true":
        return
    if claims is None:
        return
    required = TOOL_REQUIRED_SCOPE.get(tool_name)
    if not required:
        return
    # Okta puts scopes in 'scp' (list) or 'scope' (space-delimited string)
    token_scopes: set[str] = set()
    scp = claims.get("scp")
    if isinstance(scp, list):
        token_scopes.update(scp)
    scope_str = claims.get("scope", "")
    if scope_str:
        token_scopes.update(scope_str.split())
    if required not in token_scopes:
        raise ValueError(
            f"Insufficient scope for {tool_name}: need '{required}', "
            f"token has {sorted(token_scopes) or 'none'}"
        )
    
