"""Test RAG — calls the RAG platform's MCP tools (search_knowledge_base / ask_rag_agent /
get_answer_sources). Forwards the end-user identity so RAG applies per-user FGA.

The whole feature is admin-only: every route below is gated by `require_rag_admin`
(UDP_RAG_ADMIN_GROUP membership) declared once on the router, so a route added
later inherits the gate instead of having to remember it. See rag_proxy.py.

`/api/rag/access` is the one exception and lives on its own ungated router: it is the
UI's capability probe, must answer an unauthenticated caller, and discloses only
booleans.

Distinct from rag/routes.py, which is a different UDP-RAG feature under a different tag
(rag-proxy here vs rag there) — same "rag" word, unrelated systems.
"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from config import UDP_RAG_SERVICE_URL
from database import get_db
from middleware.rbac import (
    Deactivated,
    NoEmailClaim,
    Principal,
    is_udp_rag_admin,
    resolve_principal,
)
from observability import get_logger
from rag_proxy import _raw_token, call_rag_tool, require_rag_admin, stream_rag
from schemas import (
    RagFgaCheckBody,
    RagFgaTuplesBody,
    RagPromptSaveBody,
    RagQueryBody,
    RagSourcesBody,
    RagStreamBody,
)

logger = get_logger(__name__)

# Every Test-RAG route. The gate is declared once here, not per route.
router = APIRouter(dependencies=[Depends(require_rag_admin)])

# The capability probe only. Deliberately ungated — see module docstring.
public_router = APIRouter()


async def _call(tool: str, arguments: Dict[str, Any], request: Request) -> Dict[str, Any]:
    """Invoke an MCP tool as the caller, forwarding their token and optional skill name."""
    return await call_rag_tool(
        tool,
        arguments,
        raw_user_token=_raw_token(request),
        agent_id=request.headers.get("x-skill-name"),
    )


async def _optional_principal(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Optional[Principal]:
    """Resolve the caller if they are signed in, else None. Never raises.

    `require_authenticated` cannot be reused here because it 401s anonymous callers,
    and this endpoint must answer them so the UI can render a signed-out state.

    Degrades to None on any failure rather than propagating. `resolve_principal` reads and
    provisions rows, so it can raise database errors; a 500 here would break the probe the
    UI needs to render at all. Failing closed is safe because None only ever removes
    capability — the gated routes re-check independently.

    The commit is required, not incidental: `resolve_principal` provisions a `studio_user`
    row on first sight and caches the identity for USER_CACHE_TTL_SECONDS. Without it
    `get_db` discards the insert while the cache keeps pointing at a user_id that no longer
    exists, so the caller's role lookups find nothing until the entry expires. Same reason
    `rbac_routes.get_access` commits on a read.
    """
    try:
        principal = await resolve_principal(db, request.headers.get("authorization"))
        await db.commit()
        return principal
    except (Deactivated, NoEmailClaim):
        return None
    except Exception as e:  # noqa: BLE001 — DB/provisioning errors must not break the probe
        logger.warning("rag_access_principal_unresolved", error_type=type(e).__name__)
        return None


@public_router.get("/api/rag/access", tags=["rag-proxy"])
async def rag_access(principal: Optional[Principal] = Depends(_optional_principal)):
    """Lets the frontend tailor the UI: is RAG configured, and is this user an admin?

    `isAdmin` reports the same group gate the routes enforce, so the UI cannot show a
    panel the API would refuse.
    """
    return {
        "enabled": bool(UDP_RAG_SERVICE_URL),
        "authenticated": principal is not None,
        "isAdmin": principal is not None and is_udp_rag_admin(principal),
    }


@router.post("/api/rag/search", tags=["rag-proxy"])
async def rag_search(body: RagQueryBody, request: Request):
    """Hybrid BM25+kNN search; returns ranked, FGA-filtered results for the caller."""
    return await _call(
        "search_knowledge_base",
        {"query": body.query, "k": body.k, "collection_ids": body.collection_ids},
        request,
    )


@router.post("/api/rag/ask", tags=["rag-proxy"])
async def rag_ask(body: RagQueryBody, request: Request):
    """Retrieve → synthesize → cite: a full answer for the caller's permissions."""
    return await _call(
        "ask_rag_agent",
        {"query": body.query, "k": body.k, "collection_ids": body.collection_ids},
        request,
    )


@router.post("/api/rag/sources", tags=["rag-proxy"])
async def rag_sources(body: RagSourcesBody, request: Request):
    """Exact chunks + FGA decisions behind a past query (audit/time-travel)."""
    return await _call("get_answer_sources", {"query_id": body.query_id}, request)


@router.post("/api/rag/fga-check", tags=["rag-proxy"])
async def rag_fga_check(body: RagFgaCheckBody, request: Request):
    """Check a subject's FGA relation on an object (fga_check)."""
    return await _call(
        "fga_check",
        {"subject": body.subject, "object": body.object, "relation": body.relation},
        request,
    )


@router.post("/api/rag/fga-tuples", tags=["rag-proxy"])
async def rag_fga_tuples(body: RagFgaTuplesBody, request: Request):
    """Browse FGA relationship tuples (fga_list_tuples)."""
    return await _call(
        "fga_list_tuples",
        {
            "object": body.object or "",
            "user": body.user or "",
            "relation": body.relation or "",
            "max_tuples": body.max_tuples,
        },
        request,
    )


@router.get("/api/rag/audit", tags=["rag-proxy"])
async def rag_audit(request: Request, limit: int = 20):
    """Recent RAG queries across all users (list_recent_queries)."""
    return await _call("list_recent_queries", {"limit": limit}, request)


@router.get("/api/rag/stats", tags=["rag-proxy"])
async def rag_stats(request: Request):
    """Ingestion overview — per-source + index chunk counts (ingestion_stats)."""
    return await _call("ingestion_stats", {}, request)


@router.post("/api/rag/ask-stream", tags=["rag-proxy"])
async def rag_ask_stream(body: RagStreamBody, request: Request):
    """Stream a RAG answer token-by-token (SSE). Optional system_prompt powers the
    Prompt Playground."""
    payload = {
        "query": body.query,
        "k": body.k,
        "collection_ids": body.collection_ids,
        "system_prompt": body.system_prompt,
        "prompt_name": body.prompt_name,
    }
    return StreamingResponse(
        stream_rag(
            "/ask-stream",
            payload,
            raw_user_token=_raw_token(request),
            agent_id=request.headers.get("x-skill-name"),
        ),
        media_type="text/event-stream",
    )


@router.get("/api/rag/prompts", tags=["rag-proxy"])
async def rag_prompts_list(request: Request):
    """Prompt Playground: list the caller's saved system prompts."""
    return await _call("list_user_prompts", {}, request)


@router.post("/api/rag/prompts", tags=["rag-proxy"])
async def rag_prompts_save(body: RagPromptSaveBody, request: Request):
    """Prompt Playground: save/update a named system prompt (guardrail-checked)."""
    return await _call("save_user_prompt", {"name": body.name, "body": body.body}, request)


@router.delete("/api/rag/prompts", tags=["rag-proxy"])
async def rag_prompts_delete(request: Request, name: str):
    """Prompt Playground: delete a named system prompt."""
    return await _call("delete_user_prompt", {"name": name}, request)
