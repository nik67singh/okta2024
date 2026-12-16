"""RAG Knowledge Base MCP server.
   Exposes search, agent answer (buffered + streaming), audit, and stub write/admin tools.
   Runs as streamable-http behind ALB at /udp/rag/mcp (port 8080).
   Also supports stdio for local Claude Desktop testing.

   Identity resolution order:
     1. x-user-id header                     (ALB OIDC-injected or gateway-injected)
     2. Authorization: Bearer JWT sub claim  (direct Okta agent calls — requires OKTA_ISSUER env)
     3. X-Litellm-User-Token JWT sub claim   (LiteLLM gateway, allowlisted servers — token
                                              is the renamed Authorization header per
                                              litellm-mcp-patch.py)
     4. X-Litellm-User-Email → Okta UUID     (LiteLLM gateway fallback when the bearer is a
                                              LiteLLM virtual key, not an Okta JWT)
     5. DEV_USER_ID env var                  (local dev fallback only)

   Scope enforcement (Bearer / LiteLLM-JWT paths only — ALB and LiteLLM-email paths are
   pre-validated upstream): check_tool_scope() validates the JWT's scp/scope claim against
   TOOL_REQUIRED_SCOPE before any tool does work.
"""
import asyncio
import functools
import logging
import os
from concurrent.futures import ThreadPoolExecutor

from mcp.server.fastmcp import FastMCP, Context
from dotenv import load_dotenv
load_dotenv()

from ..agent.rag_agent import RAGAgent, generate_flowchart
from ..query.query_handler import QueryHandler
import time as _time
from mcp.types import ToolAnnotations as _ToolAnnotations
from .access import enforce_access, check_tool_scope, log_tool_call, TOOL_REQUIRED_SCOPE
from .bearer import extract_claims as _extract_bearer_claims, extract_sub as _extract_bearer_sub
from .email_resolver import resolve as _resolve_email

if os.environ.get("ENABLE_DEBUGPY") == "1":
    import debugpy
    _dbg_port = int(os.environ.get("DEBUGPY_PORT", "5688"))
    debugpy.listen(("0.0.0.0", _dbg_port))
    if os.environ.get("DEBUGPY_WAIT") == "1":
        debugpy.wait_for_client()


# Get your module-level logger
logger = logging.getLogger(__name__)


# Well-known M2M actor identities. Comma-separated env override so new M2M
# services can be added without a code change. When x-user-id matches one of
# these values, enforce_access requires a row in mcp_access_rules keyed on
# that same value. Everything else that comes in via x-user-id is treated as
# an ALB-forwarded end-user identity and must satisfy the `verified` check.
_M2M_ACTOR_IDS: frozenset[str] = frozenset(
    a.strip() for a in os.environ.get(
        "M2M_ACTOR_IDS", "langgraph-m2m-agent"
    ).split(",") if a.strip()
)

from dataclasses import dataclass

@dataclass(frozen=True)
class _Identity:
    """Single-pass identity resolution result. Built once per request.

    Fields:
      user_id      — caller identity (ALB header, JWT sub, or DEV_USER_ID fallback)
      claims       — validated JWT claims dict when a JWT was actually present
                     and verified in-proc. None on the ALB path (by design —
                     the ALB validated upstream; nothing to check locally) and
                     None on unauthenticated paths. Feed to check_tool_scope().
      verified     — True when identity came from a trusted source: an in-proc
                     JWT (any path) OR x-user-id set (trust boundary = ingress).
                     NOTE: verified != bool(claims) — the ALB path has
                     verified=True with claims=None. That's the whole point.
      is_delegated — True when x-user-id matches a well-known M2M actor id.
                     Triggers the row-required gate in enforce_access.
      agent_id     — x-verified-agent-id, or act.sub / cid from JWT claims.
    """
    user_id:      str
    claims:       dict | None
    verified:     bool
    is_delegated: bool
    agent_id:     str | None
    email:        str | None


def _resolve_identity_from_headers(h) -> _Identity:
    """Header-only variant so Starlette custom routes (ask_stream) share the
    exact same identity rules as MCP tools.

    Precedence (highest → lowest):
      1. ALB x-user-id                — trust boundary terminated upstream.
                                         Skips JWT verify (5–50ms hot-path win).
                                         email='' — prompt tools are JWT-only
                                         and degrade cleanly.
      2. Bearer / X-Litellm-User-Token JWT — validated in-proc, email from claim.
      3. DEV_USER_ID env               — local dev only, verified=False.
    """
    
    x_uid = (h.get("x-user-id", "") or "").strip()
    x_agent_id = h.get("x-verified-agent-id") or None

    # Log incoming core headers for raw visibility - temporary
    logger.info(
        "Identity Resolution initiated. Headers preview - "
        "x-user-id: %s, x-verified-agent-id: %s", 
        x_uid, x_agent_id
    )

    # ── ALB fast path ────────────────────────────────────────────────
    # No JWT work when ALB already authenticated. Prompt tools (JWT-only)
    # see email='' here and self-guard with 'no caller email'.
    if x_uid:
        is_delegated = x_uid in _M2M_ACTOR_IDS
        #  temporary logs
        logger.info(
            "Resolved via ALB Fast Path -> user_id: %s, is_delegated: %s, "
            "agent_id (header): %s, email: ''",
            x_uid, is_delegated, x_agent_id
        )
        return _Identity(
            user_id      = x_uid,
            claims       = None,
            verified     = True,
            is_delegated = is_delegated,
            agent_id     = x_agent_id,
            email        = "",
        )

    # ── Bearer / LiteLLM JWT path ────────────────────────────────────
    claims: dict | None = None
    auth_source = None

    if auth := h.get("authorization"):
        claims = _extract_bearer_claims(auth)
        auth_source = "Authorization Header"
    if claims is None and (lt := h.get("x-litellm-user-token", "")):
        claims = _extract_bearer_claims(f"Bearer {lt}")
        auth_source = "X-Litellm-User-Token"

    if claims:
        # Extract JWT claims safely
        sub = claims.get("sub") or ""
        email = claims.get("email") or ""
        cid = claims.get("cid") or None
        act = claims.get("act")
        act_sub = act.get("sub") if isinstance(act, dict) else None

        # If we pass an access token instead of an ID token, `sub` may be an email and `uid` the user id.
        # Fall back to treating `sub` as the caller email when the `email` claim is missing.
        if not email and sub and "@" in sub:
            email = sub 
            sub = claims.get("uid") or _resolve_email(sub) or sub  # fallback to sub if uid not present

        # Resolve agent identity
        agent_id = x_agent_id
        agent_source = "header (x-verified-agent-id)"
        
        if not agent_id:
            if act_sub:
                agent_id = act_sub
                agent_source = "JWT act.sub (delegated)"
            else:
                agent_id = cid
                agent_source = "JWT cid (pure M2M fallback)"

        # Detailed info log showcasing all key JWT details - temporary
        logger.info(
            "Resolved via JWT (%s) -> user_id (sub): %s, email: %s. "
            "Agent Resolution -> agent_id: %s (resolved via %s). "
            "Raw Claims Metadata -> cid: %s, act: %s",
            auth_source, sub, email, agent_id, agent_source, cid, act
        )

        return _Identity(
            user_id      = sub,
            claims       = claims,
            verified     = True,
            is_delegated = False,
            agent_id     = agent_id,
            email        = email,
        )

    # ── Dev fallback ─────────────────────────────────────────────────
    dev_uid = os.environ.get("DEV_USER_ID", "")
    logger.warning(
        "No ALB header or valid JWT found. Falling back to Dev Env Config -> "
        "DEV_USER_ID: %s", dev_uid
    )
    return _Identity(
        user_id      = dev_uid,
        claims       = None,
        verified     = False,
        is_delegated = False,
        agent_id     = None,
        email        = "",
    )


def _resolve_identity(ctx: Context) -> _Identity:
    """Context-based resolve — delegates to the headers variant."""
    if not (ctx and ctx.request_context):
        return _Identity(
            user_id=os.environ.get("DEV_USER_ID", ""),
            claims=None, verified=False, is_delegated=False,
            agent_id=None, email="",
        )
    return _resolve_identity_from_headers(ctx.request_context.request.headers)


# Old helpers preserved as thin wrappers so tests and any external callers
# don't break. Each does the single-pass resolve internally.
def _user_id(ctx: Context) -> str:      return _resolve_identity(ctx).user_id
def _agent_id(ctx: Context) -> str|None: return _resolve_identity(ctx).agent_id
def _is_delegated(ctx: Context) -> bool: return _resolve_identity(ctx).is_delegated
def _is_verified(ctx: Context) -> bool:  return _resolve_identity(ctx).verified
def _token_claims(ctx: Context) -> dict|None: return _resolve_identity(ctx).claims
def _user_email(ctx: Context) -> str|None: return _resolve_identity(ctx).email


def _scope(s: str) -> _ToolAnnotations:
    """Return a ToolAnnotations carrying the x-required-scope hint."""
    return _ToolAnnotations(**{"x-required-scope": s})

mcp     = FastMCP("rag-knowledge-base",
                  host=os.environ.get("MCP_HOST", "0.0.0.0"),
                  port=int(os.environ.get("MCP_PORT", "8085")),
                  stateless_http=True)
handler = QueryHandler()

_MAX_CHUNK_LEN = int(os.environ.get("CHUNK_TEXT_MAX_LEN", "1800"))

# Shared, bounded pool for the synchronous tool bodies below. FastMCP calls sync
# `def` tools directly on the event loop (unlike FastAPI, it does NOT offload them
# to a thread) — every tool starts with enforce_access(), which does a blocking
# Postgres + Valkey round trip, and the heavy tools (search/ask) add blocking
# Bedrock/OpenSearch calls on top. Left unfixed, one in-flight request blocks
# everything else on the process, including the /health liveness probe, causing
# pod restarts under any real concurrency. Sized independent of CPU count because
# the work is I/O-bound and releases the GIL while blocked on the socket — bound
# it to protect downstream services (Postgres pool is PG_POOL_MAX=20, FGA
# free-tier rate limits, Bedrock throttling), not to match core count.
_TOOL_EXECUTOR = ThreadPoolExecutor(
    max_workers=int(os.environ.get("MCP_TOOL_WORKERS", "16")),
    thread_name_prefix="mcp-tool",
)


async def _run_blocking(fn, *args, **kwargs):
    """Run a synchronous, blocking tool body off the event loop."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_TOOL_EXECUTOR, functools.partial(fn, *args, **kwargs))


def _auth_header(ctx: Context) -> str | None:
    if ctx and ctx.request_context:
        return ctx.request_context.request.headers.get("authorization")
    return None


# Email domains whose authenticated callers are treated as internal Okta employees.
# Comma-separated; default "okta.com". An employee gets the all-employee internal
# source bypass in query_handler (_EMPLOYEE_INDICES) without needing an FGA
# group:okta-employees#member grant. Non-matching callers still go through FGA.
_EMPLOYEE_EMAIL_DOMAINS: tuple[str, ...] = tuple(
    d.strip().lstrip("@").lower()
    for d in os.environ.get("EMPLOYEE_EMAIL_DOMAINS", "okta.com").split(",")
    if d.strip()
)


def _is_employee_from(email: str) -> bool:
    """Domain-based employee check, factored out so callers with an already-
    resolved _Identity don't have to re-parse the JWT to answer the question."""
    e = email.strip().lower()
    return bool(e) and e.endswith(tuple("@" + d for d in _EMPLOYEE_EMAIL_DOMAINS))


def _is_employee(ctx: Context) -> bool:              # backwards-compat shim
    return _is_employee_from(_resolve_identity(ctx).email)


@mcp.tool(annotations=_scope("rag:search"))
async def list_sources(ctx: Context = None) -> dict:
    """List the searchable knowledge sources callers may pass as `source_systems`
    to search/ask. Returns each source's key, human display name, and OpenSearch
    index. Only sources confirmed populated (>0 docs) are returned. Powers the UI
    source picker; the order of `source_systems` in a query expresses preference."""
    return await _run_blocking(_list_sources_impl, ctx)


def _list_sources_impl(ctx: Context = None) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("list_sources", ident.claims)
        from ..query.query_handler import (
            POPULATED_SOURCES, SOURCE_DISPLAY_NAMES, SOURCE_INDEX_MAP,
        )
        sources = [
            {
                "source":       s,
                "display_name": SOURCE_DISPLAY_NAMES.get(s, s),
                "index":        SOURCE_INDEX_MAP.get(s, f"knowledge-{s}"),
            }
            for s in SOURCE_INDEX_MAP
            if s in POPULATED_SOURCES
        ]
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="list_sources",
                      duration_ms=int((_time.monotonic()-t0)*1000))
        return {"sources": sources}
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="list_sources",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.tool(annotations=_scope("rag:search"))
async def search_knowledge_base(
    query: str,
    k: int = 5,
    source_systems: list[str] | None = None,
    data_collection_ids: list[str] | None = None,
    enable_reranking: bool = True,
    ctx: Context = None,
) -> dict:
    """
    Search the internal knowledge base using hybrid BM25 + kNN (RRF) search.
    Covers Confluence, ServiceNow, Google Drive, Salesforce KB, and Okta Docs.
    Enforces document-level permissions via Auth0 FGA for the calling user.

    Args:
        query:               Natural language question.
        k:                   Number of results to return (default 5).
        source_systems:      Optional list to restrict search, e.g. ["confluence","servicenow"].
                             Leave null/empty to search all sources.
        data_collection_ids: Optional list of data_collection_configs UUIDs to scope the
                             search to a specific configured collection of data sources.
                             Resolved to source slugs at query time; stacks with
                             source_systems when both are provided.
        enable_reranking: Defaults True. Applies Cohere Rerank v3.5 (Bedrock) as a second
                          stage after RRF. Increases latency ~100-300ms but materially
                          improves relevance on ambiguous queries (e.g. "auth vault", where
                          RRF alone surfaced HashiCorp Vault docs over the intended Auth0
                          Token Vault content). Pass False to get raw RRF ordering.
    """
    return await _run_blocking(
        _search_knowledge_base_impl, query, k, source_systems,
        data_collection_ids, enable_reranking, ctx,
    )


def _search_knowledge_base_impl(
    query: str,
    k: int = 5,
    source_systems: list[str] | None = None,
    data_collection_ids: list[str] | None = None,
    enable_reranking: bool = True,
    ctx: Context = None,
) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("search_knowledge_base", ident.claims)
        resp = handler.run(
            user_id              = ident.user_id,
            query_text           = query,
            k                    = k,
            source_systems       = source_systems or None,
            data_collection_ids  = data_collection_ids or None,
            agent_id             = ident.agent_id,
            enable_reranking     = enable_reranking,
            is_employee          = _is_employee_from(ident.email),
            is_delegated         = ident.is_delegated,
        )
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="search_knowledge_base",
                      query_id=resp.query_id, duration_ms=int((_time.monotonic()-t0)*1000))
        return {
            "query_id": resp.query_id,
            "results": [
                {
                    "rank":          r.rank,
                    "title":         r.title,
                    "uri":           r.content_url,
                    "text":          r.chunk_text[:_MAX_CHUNK_LEN],
                    "source_system": r.source_system,
                }
                for r in resp.results
            ],
        }
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="search_knowledge_base",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="search_knowledge_base",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.tool(annotations=_scope("rag:search"))
async def ask_rag_agent(
    query: str,
    k: int = 5,
    source_systems: list[str] | None = None,
    data_collection_ids: list[str] | None = None,
    ctx: Context = None,
) -> dict:
    """
    Answer a question using the RAG agent (retrieve → synthesize → cite).
    Returns the full answer with inline source citations when synthesis is complete.

    Args:
        query:               Natural language question.
        k:                   Number of source chunks to retrieve (default 5).
        source_systems:      Optional list to restrict search, e.g. ["confluence","servicenow"].
        data_collection_ids: Optional list of data_collection_configs UUIDs to scope the
                             search to a specific configured collection of data sources.
    """
    return await _run_blocking(
        _ask_rag_agent_impl, query, k, source_systems, data_collection_ids, ctx,
    )


def _ask_rag_agent_impl(
    query: str,
    k: int = 5,
    source_systems: list[str] | None = None,
    data_collection_ids: list[str] | None = None,
    ctx: Context = None,
) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated,
               verified=ident.verified)
        check_tool_scope("ask_rag_agent", ident.claims)
        result = RAGAgent().answer(query, ident.user_id, source_systems=source_systems,
                                   data_collection_ids=data_collection_ids,
                                   k=k, agent_id=ident.agent_id)
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="ask_rag_agent",
                      query_id=result.get("query_id"), duration_ms=int((_time.monotonic()-t0)*1000))
        return result
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="ask_rag_agent",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="ask_rag_agent",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.tool(annotations=_scope("rag:search"))
async def ask_rag_agent_streaming(
    query: str,
    k: int = 5,
    source_systems: list[str] | None = None,
    data_collection_ids: list[str] | None = None,
    ctx: Context = None,
):
    """
    Stream a RAG agent answer token by token.
    Yields text as synthesis proceeds; useful for real-time UI rendering.

    Args:
        query:               Natural language question.
        k:                   Number of source chunks to retrieve (default 5).
        source_systems:      Optional list to restrict search, e.g. ["confluence","servicenow"].
        data_collection_ids: Optional list of data_collection_configs UUIDs to scope the
                             search to a specific configured collection of data sources.
    """
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        await _run_blocking(enforce_access, ident.user_id,
                            is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("ask_rag_agent_streaming", ident.claims)
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="ask_rag_agent_streaming",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise

    agent    = RAGAgent()
    loop: asyncio.AbstractEventLoop = asyncio.get_event_loop()
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    def _run() -> None:
        try:
            prep = agent.prepare(query, ident.user_id, source_systems=source_systems,
                                 data_collection_ids=data_collection_ids,
                                 k=k, agent_id=ident.agent_id)
            if not prep:
                loop.call_soon_threadsafe(queue.put_nowait, "[no results found]")
                return
            for token in agent.stream_answer(prep):
                if token.startswith("\x00MEDIA_MAP:"):
                    continue
                loop.call_soon_threadsafe(queue.put_nowait, token)
        except Exception as exc:
            loop.call_soon_threadsafe(queue.put_nowait, f"[error: {exc}]")
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    loop.run_in_executor(_TOOL_EXECUTOR, _run)
    tokens_yielded = 0
    while True:
        token = await queue.get()
        if token is None:
            break
        tokens_yielded += 1
        yield token
    log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="ask_rag_agent_streaming",
                  duration_ms=int((_time.monotonic()-t0)*1000))


@mcp.tool(annotations=_scope("rag:audit"))
async def get_answer_sources(query_id: str, ctx: Context = None) -> dict:
    """
    Return the exact chunks, scores, and FGA decisions used to answer a past query.
    Enables time-travel explainability: 'why did the agent say X on date Y?'
    Requires rag:audit scope when called via the MCP gateway.
    """
    return await _run_blocking(_get_answer_sources_impl, query_id, ctx)


def _get_answer_sources_impl(query_id: str, ctx: Context = None) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("get_answer_sources", ident.claims)
        import psycopg2.extras
        from ..db import get_conn
        with get_conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    "SELECT * FROM rag_query_sources WHERE query_id=%s ORDER BY rank",
                    (query_id,)
                )
                rows = [dict(r) for r in cur.fetchall()]
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="get_answer_sources",
                      query_id=query_id, duration_ms=int((_time.monotonic()-t0)*1000))
        return {"query_id": query_id, "sources": rows}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="get_answer_sources",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="get_answer_sources",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.tool(annotations=_scope("rag:write"))
async def write_document(
    title: str,
    content: str,
    space_id: str,
    ctx: Context = None,
) -> dict:
    """
    Write or update a document in the knowledge base.
    Requires rag:write scope when called via the MCP gateway.
    Not yet implemented — returns 501.
    """
    return await _run_blocking(_write_document_impl, title, content, space_id, ctx)


def _write_document_impl(
    title: str,
    content: str,
    space_id: str,
    ctx: Context = None,
) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("write_document", ident.claims)
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="write_document",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="ok")
        return {"status": "not_implemented", "code": 501,
                "message": "write_document is not yet implemented", "agent_id": ident.agent_id}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="write_document",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise


@mcp.tool(annotations=_scope("rag:admin"))
async def flush_cache(
    scope: str = "all",
    ctx: Context = None,
) -> dict:
    """
    Flush the Valkey space cache for all users or a specific user.
    scope: 'all' | 'user:{okta_uuid}' | 'agent:{client_id}'
    Requires rag:admin scope when called via the MCP gateway.
    Not yet implemented — returns 501.
    """
    return await _run_blocking(_flush_cache_impl, scope, ctx)


def _flush_cache_impl(
    scope: str = "all",
    ctx: Context = None,
) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("flush_cache", ident.claims)
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="flush_cache",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="ok")
        return {"status": "not_implemented", "code": 501,
                "message": "flush_cache is not yet implemented",
                "scope": scope, "agent_id": ident.agent_id}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="flush_cache",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise


# ── Admin tools: FGA explorer, query audit, ingestion stats ─────────────────
# Admin authorization is enforced at the Studio API layer (require_access
# admin=True) plus the mcp_access_rules allowlist. The rag:admin/rag:audit
# scopes registered for these tools are informational on the Studio path:
# Studio reaches the gateway via X-Litellm-User-Email (no Bearer), so
# _token_claims() is None and check_tool_scope() is a no-op. The scopes still
# apply to any direct Bearer/agent caller.

async def _fga_check(subject: str, relation: str, obj: str) -> bool:
    from ..query.query_handler import _fga_config
    from openfga_sdk import OpenFgaClient
    from openfga_sdk.client.models import ClientCheckRequest
    async with OpenFgaClient(_fga_config()) as c:
        r = await c.check(ClientCheckRequest(user=subject, relation=relation, object=obj))
        return bool(r.allowed)


async def _fga_read_tuples(filter_object: str = "", filter_user: str = "",
                           filter_relation: str = "", max_tuples: int = 500) -> list[dict]:
    """Read FGA tuples. `object` filters server-side (fast); user/relation are
    client-side substring filters. Mirrors demo/streamlit_app.py."""
    from ..query.query_handler import _fga_config
    from openfga_sdk import OpenFgaClient
    from openfga_sdk.models import ReadRequestTupleKey
    body = ReadRequestTupleKey(object=filter_object) if filter_object else None
    rows, token = [], None
    async with OpenFgaClient(_fga_config()) as c:
        while len(rows) < max_tuples:
            opts = {"continuation_token": token} if token else None
            resp = await c.read(body=body, options=opts)
            for t in (resp.tuples or []):
                key = t.key
                u, rel, obj = key.user or "", key.relation or "", key.object or ""
                if filter_user and filter_user.lower() not in u.lower():
                    continue
                if filter_relation and filter_relation.lower() not in rel.lower():
                    continue
                rows.append({"user": u, "relation": rel, "object": obj})
            token = resp.continuation_token or ""
            if not token or not resp.tuples:
                break
    return rows


@mcp.tool(annotations=_scope("rag:admin"))
async def fga_check(subject: str, object: str, relation: str = "can_read",
                    ctx: Context = None) -> dict:
    """
    Admin: check whether `subject` has `relation` on `object` in Auth0 FGA.

    Args:
        subject:  'user:<okta_uuid>' or a bare uuid (auto-prefixed 'user:'),
                  or a userset like 'group:<g>#member'.
        object:   FGA object id, e.g. 'space:confluence-ENG' or 'document:confluence-123'.
        relation: relation to check (default 'can_read').
    """
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        await _run_blocking(enforce_access, ident.user_id,
                            is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("fga_check", ident.claims)
        subj = subject if ":" in subject else f"user:{subject}"
        allowed = await _fga_check(subj, relation, object)
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="fga_check",
                      duration_ms=int((_time.monotonic()-t0)*1000))
        return {"subject": subj, "relation": relation, "object": object, "allowed": allowed}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="fga_check",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="fga_check",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.tool(annotations=_scope("rag:admin"))
async def fga_list_tuples(object: str = "", user: str = "", relation: str = "",
                          max_tuples: int = 500, ctx: Context = None) -> dict:
    """
    Admin: browse Auth0 FGA relationship tuples.

    Args:
        object:     server-side filter by exact object id (fast), e.g. 'space:confluence-ENG'.
        user:       client-side substring filter on the tuple user (e.g. 'group:eng').
        relation:   client-side substring filter on the relation (e.g. 'member', 'viewer').
        max_tuples: cap on returned rows (default 500, hard max 1000).
    """
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        await _run_blocking(enforce_access, ident.user_id,
                            is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("fga_list_tuples", ident.claims)
        rows = await _fga_read_tuples(object, user, relation, min(max_tuples, 1000))
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="fga_list_tuples",
                      duration_ms=int((_time.monotonic()-t0)*1000))
        return {"tuples": rows, "count": len(rows)}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="fga_list_tuples",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="fga_list_tuples",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.tool(annotations=_scope("rag:audit"))
async def list_recent_queries(limit: int = 20, ctx: Context = None) -> dict:
    """
    Admin audit: the most recent RAG queries (all users) with FGA counts and
    latency. Drill into a row's chunks via get_answer_sources(query_id).
    """
    return await _run_blocking(_list_recent_queries_impl, limit, ctx)


def _list_recent_queries_impl(limit: int = 20, ctx: Context = None) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("list_recent_queries", ident.claims)
        import psycopg2.extras
        from ..db import get_conn
        with get_conn() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """SELECT id, user_id, query_text, chunks_before_fga, chunks_after_fga,
                              retrieval_latency_ms, fga_check_latency_ms, total_latency_ms, created_at
                       FROM rag_queries ORDER BY created_at DESC LIMIT %s""",
                    (max(1, min(limit, 100)),),
                )
                rows = []
                for r in cur.fetchall():
                    d = dict(r)
                    d["id"] = str(d.get("id"))
                    if d.get("created_at") is not None:
                        d["created_at"] = d["created_at"].isoformat()
                    rows.append(d)
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="list_recent_queries",
                      duration_ms=int((_time.monotonic()-t0)*1000))
        return {"queries": rows, "count": len(rows)}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="list_recent_queries",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="list_recent_queries",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.tool(annotations=_scope("rag:admin"))
async def ingestion_stats(ctx: Context = None) -> dict:
    """
    Admin: ingestion overview — per-source document counts (PostgreSQL
    source_items), OpenSearch chunk counts per index (best-effort), and key
    table totals.
    """
    return await _run_blocking(_ingestion_stats_impl, ctx)


def _ingestion_stats_impl(ctx: Context = None) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("ingestion_stats", ident.claims)
        import psycopg2.extras
        from ..db import get_conn
        sources: list[dict] = []
        totals: dict = {}
        # Per-source counts. source_items columns vary by env, so discover which
        # optional columns exist before referencing them. Own connection so a
        # failure here doesn't abort the totals queries below.
        try:
            with get_conn() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name='source_items'")
                    cols = {r["column_name"] for r in cur.fetchall()}
                    sel = ["source_system", "COUNT(*) AS items"]
                    status_col = ("status" if "status" in cols
                                  else "ingestion_status" if "ingestion_status" in cols
                                  else None)
                    if status_col:
                        sel.append(
                            f"SUM(CASE WHEN {status_col}='ingested' THEN 1 ELSE 0 END) AS ingested")
                    if "last_synced_at" in cols:
                        sel.append("MAX(last_synced_at) AS last_synced_at")
                    cur.execute(
                        f"SELECT {', '.join(sel)} FROM source_items "
                        "GROUP BY source_system ORDER BY source_system")
                    for r in cur.fetchall():
                        d = dict(r)
                        d["items"] = int(d.get("items") or 0)
                        if "ingested" in d:
                            d["ingested"] = int(d.get("ingested") or 0)
                        if d.get("last_synced_at") is not None:
                            d["last_synced_at"] = d["last_synced_at"].isoformat()
                        sources.append(d)
        except Exception:
            sources = []
        for tbl in ("source_items", "rag_queries", "rag_query_sources"):
            try:
                with get_conn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(f"SELECT COUNT(*) FROM {tbl}")
                        totals[tbl] = int(cur.fetchone()[0])
            except Exception:
                totals[tbl] = None
        # Live index names/counts via one GET _cat/indices call — not the
        # hardcoded SOURCE_INDEX_MAP, so an index that's renamed, missing, or
        # not yet in the map still shows up. A per-index client.count() loop
        # here previously issued one blocking POST per configured source
        # (25s timeout each); any two slow/unreachable indices in a row blew
        # past the sidecar's 40s route timeout and 503'd the caller.
        indices: list[dict] = []
        indices_error: str | None = None
        try:
            from ..query.query_handler import _INDEX_TO_SOURCE, _os_client
            client = _os_client()
            rows = client.cat.indices(index="knowledge-*", format="json",
                                       h="index,docs.count", request_timeout=5)
            for row in rows:
                name = row.get("index", "")
                try:
                    chunks = int(row.get("docs.count") or 0)
                except (TypeError, ValueError):
                    chunks = 0
                indices.append({
                    "source_system": _INDEX_TO_SOURCE.get(name, name),
                    "index":         name,
                    "chunks":        chunks,
                })
        except Exception as exc:
            indices_error = str(exc)[:300]
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="ingestion_stats",
                      duration_ms=int((_time.monotonic()-t0)*1000))
        return {"sources": sources, "indices": indices, "indices_error": indices_error, "totals": totals}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="ingestion_stats",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="ingestion_stats",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


# ── Prompt Playground: per-user named system prompts ────────────────────────
@mcp.tool(annotations=_scope("rag:search"))
async def list_user_prompts(ctx: Context = None) -> dict:
    """List the caller's saved RAG system prompts (Prompt Playground). Keyed by
    the caller's email (X-Litellm-User-Email / Bearer email claim)."""
    return await _run_blocking(_list_user_prompts_impl, ctx)


def _list_user_prompts_impl(ctx: Context = None) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("list_user_prompts", ident.claims)
        rows: list[dict] = []
        if ident.email:
            from ..db.user_prompts import list_prompts
            for r in list_prompts(ident.email):
                d = dict(r)
                if d.get("updated_at") is not None:
                    try:
                        d["updated_at"] = d["updated_at"].isoformat()
                    except Exception:
                        d["updated_at"] = str(d["updated_at"])
                rows.append(d)
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="list_user_prompts",
                      duration_ms=int((_time.monotonic()-t0)*1000))
        return {"prompts": rows}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="list_user_prompts",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="list_user_prompts",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.tool(annotations=_scope("rag:search"))
async def save_user_prompt(name: str, body: str, ctx: Context = None) -> dict:
    """Save/update one of the caller's named system prompts. Runs the prompt
    guardrail; returns {ok, reason}. ok=False (with reason) if the guard rejects it."""
    return await _run_blocking(_save_user_prompt_impl, name, body, ctx)


def _save_user_prompt_impl(name: str, body: str, ctx: Context = None) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("save_user_prompt", ident.claims)
        if not ident.email:
            return {"ok": False, "reason": "no caller email", "name": name}
        from ..db.user_prompts import upsert_prompt
        ok, reason = upsert_prompt(ident.email, name, body)
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="save_user_prompt",
                      duration_ms=int((_time.monotonic()-t0)*1000))
        return {"ok": bool(ok), "reason": reason, "name": name}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="save_user_prompt",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="save_user_prompt",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.tool(annotations=_scope("rag:search"))
async def delete_user_prompt(name: str, ctx: Context = None) -> dict:
    """Delete one of the caller's named system prompts."""
    return await _run_blocking(_delete_user_prompt_impl, name, ctx)


def _delete_user_prompt_impl(name: str, ctx: Context = None) -> dict:
    ident = _resolve_identity(ctx)
    t0 = _time.monotonic()
    try:
        enforce_access(ident.user_id, is_delegated=ident.is_delegated, verified=ident.verified)
        check_tool_scope("delete_user_prompt", ident.claims)
        deleted = False
        if ident.email:
            from ..db.user_prompts import delete_prompt
            deleted = delete_prompt(ident.email, name)
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="delete_user_prompt",
                      duration_ms=int((_time.monotonic()-t0)*1000))
        return {"deleted": bool(deleted), "name": name}
    except ValueError as exc:
        status = "rate_limited" if "Rate limit" in str(exc) else "access_denied"
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="delete_user_prompt",
                      duration_ms=int((_time.monotonic()-t0)*1000), status=status, error_msg=str(exc))
        raise
    except Exception as exc:
        log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id, tool_name="delete_user_prompt",
                      duration_ms=int((_time.monotonic()-t0)*1000), status="error", error_msg=str(exc)[:500])
        raise


@mcp.custom_route("/ask-stream", methods=["POST"])
async def ask_stream(request):
    """Real token streaming for the RAG agent (the MCP ask_rag_agent_streaming
    tool can't stream over the gateway). Resolves identity from headers, runs
    RAGAgent.prepare + stream_answer in a threadpool (sync generator), and
    emits SSE frames: {type:"token",text} … then {type:"done",query_id}.
    Supports an optional custom system_prompt (Prompt Playground)."""
    import json as _json
    from starlette.responses import StreamingResponse, JSONResponse

    ident = _resolve_identity_from_headers(request.headers)   # ← one call
    try:
        enforce_access(ident.user_id,
                       is_delegated=ident.is_delegated,
                       verified=ident.verified)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=403)

    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "invalid json body"}, status_code=400)
    query = (body.get("query") or "").strip()
    if not query:
        return JSONResponse({"error": "query is required"}, status_code=400)
    k              = int(body.get("k") or 5)
    source_systems = body.get("source_systems") or None
    system_prompt  = body.get("system_prompt") or None
    prompt_name    = body.get("prompt_name") or None

    def gen():
        t0 = _time.monotonic()
        try:
            agent = RAGAgent()
            ctx = agent.prepare(query, ident.user_id,                          # ← ident.user_id
                                source_systems=source_systems, k=k, agent_id=ident.agent_id, is_delegated=ident.is_delegated,
                                system_prompt=system_prompt, prompt_name=prompt_name)
            if not ctx:
                yield f"data: {_json.dumps({'type': 'error', 'message': 'no results or access denied'})}\n\n"
                return
            answer_buf = []
            for token in agent.stream_answer(ctx):
                if token.startswith("\x00MEDIA_MAP:"):
                    continue
                answer_buf.append(token)
                yield f"data: {_json.dumps({'type': 'token', 'text': token})}\n\n"
            mermaid = generate_flowchart("".join(answer_buf), query)
            if mermaid:
                yield f"data: {_json.dumps({'type': 'ui', 'component': 'flowchart', 'props': {'mermaid': mermaid}})}\n\n"
            sources = [
                {
                    "rank":          r.rank,
                    "title":         r.title,
                    "uri":           r.content_url,
                    "text":          r.chunk_text,
                    "source_system": r.source_system,
                    "space_key":     r.space_key,
                    "scores": {"bm25": r.bm25_score, "ann": r.ann_score, "rrf": r.combined_score},
                }
                for r in ctx["results"]
            ]
            if sources:
                yield f"data: {_json.dumps({'type': 'ui', 'component': 'answer_sources', 'props': {'sources': sources}})}\n\n"
            qid = ctx.get("query_id") if isinstance(ctx, dict) else None
            yield f"data: {_json.dumps({'type': 'done', 'query_id': qid})}\n\n"
            log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id,      # ← ident.*
                          tool_name="ask_stream",
                          duration_ms=int((_time.monotonic()-t0)*1000))
        except Exception as exc:  # noqa: BLE001
            yield f"data: {_json.dumps({'type': 'error', 'message': str(exc)[:300]})}\n\n"
            log_tool_call(user_id=ident.user_id, agent_id=ident.agent_id,
                          tool_name="ask_stream",
                          duration_ms=int((_time.monotonic()-t0)*1000),
                          status="error", error_msg=str(exc)[:300])

    return StreamingResponse(gen(), media_type="text/event-stream")


@mcp.custom_route("/health", methods=["GET"])
async def health_check(request):
    from starlette.responses import JSONResponse
    return JSONResponse({"status": "ok"})


@mcp.custom_route("/.well-known/mcp-metadata", methods=["GET"])
async def mcp_metadata(request):
    """
    Tool discovery endpoint for Okta agent registration and MCP gateway integration.
    Returns the resource audience, required scopes, and per-tool scope mapping.
    """
    from starlette.responses import JSONResponse
    issuer   = os.environ.get("OKTA_ISSUER", "")
    audience = os.environ.get("OKTA_AUDIENCE", "")
    tools = [
        {
            "name":           name,
            "required_scope": scope,
            "description":    _TOOL_DESCRIPTIONS.get(name, ""),
        }
        for name, scope in TOOL_REQUIRED_SCOPE.items()
    ]
    return JSONResponse({
        "resource":    audience,
        "issuer":      issuer,
        "mcp_version": "2024-11-05",
        "tools":       tools,
        "scopes_supported": sorted(set(TOOL_REQUIRED_SCOPE.values())),
    })


@mcp.custom_route("/.well-known/oauth-protected-resource", methods=["GET"])
async def oauth_protected_resource(request):
    """
    RFC 9728 OAuth 2.0 Protected Resource Metadata.
    Required by Okta's MCP registration flow so it can discover how to
    mint tokens (audience + AS) for this resource before calling tools.
    """
    from starlette.responses import JSONResponse
    issuer   = os.environ.get("OKTA_ISSUER", "")
    audience = os.environ.get("OKTA_AUDIENCE", "")
    return JSONResponse({
        "resource":                    audience,
        "authorization_servers":       [issuer] if issuer else [],
        "bearer_methods_supported":    ["header"],
        "scopes_supported":            sorted(set(TOOL_REQUIRED_SCOPE.values())),
        "resource_documentation":      "https://mcp.rag.demo/docs",
    })


_TOOL_DESCRIPTIONS = {
    "search_knowledge_base":   "Hybrid BM25+kNN search over Confluence, ServiceNow, GDrive",
    "ask_rag_agent":           "RAG agent: retrieve → synthesize → cite (buffered)",
    "ask_rag_agent_streaming": "RAG agent answer streamed token by token",
    "get_answer_sources":      "Audit: chunks + FGA decisions for a past query_id",
    "write_document":          "Write/update a document (not yet implemented)",
    "flush_cache":             "Flush Valkey space cache (not yet implemented)",
    "fga_check":               "Admin: check a subject's FGA relation on an object",
    "fga_list_tuples":         "Admin: browse FGA relationship tuples",
    "list_recent_queries":     "Admin audit: recent RAG queries with FGA + latency",
    "ingestion_stats":         "Admin: per-source doc counts + index chunk counts",
    "list_user_prompts":       "Playground: list the caller's saved system prompts",
    "save_user_prompt":        "Playground: save/update a named system prompt (guardrailed)",
    "delete_user_prompt":      "Playground: delete a named system prompt",
}


if __name__ == "__main__":
    transport = os.environ.get("MCP_TRANSPORT", "streamable-http")
    if transport == "stdio":
        mcp.run(transport="stdio")
    else:
        # ALB routes /udp/rag/* to this container, but FastMCP handles requests at /mcp.
        # Strip the /udp/rag prefix so /udp/rag/mcp → /mcp, /udp/rag/ask-stream → /ask-stream, etc.
        path_prefix = os.environ.get("MCP_PATH_PREFIX", "/udp/rag").rstrip("/")
        if path_prefix:
            from starlette.middleware.base import BaseHTTPMiddleware
            from starlette.applications import Starlette

            class _StripPrefix(BaseHTTPMiddleware):
                async def dispatch(self, request, call_next):
                    if request.url.path.startswith(path_prefix):
                        request.scope["path"] = request.url.path[len(path_prefix):] or "/"
                        request.scope["raw_path"] = request.scope["path"].encode()
                    return await call_next(request)

            import uvicorn
            app = _StripPrefix(mcp.streamable_http_app())
            uvicorn.run(app,
                        host=os.environ.get("MCP_HOST", "0.0.0.0"),
                        port=int(os.environ.get("MCP_PORT", "8085")))
        else:
            mcp.run(transport="streamable-http")
