"""
RAG (MCP) client for the Studio "Test RAG" tab.

Studio reaches the RAG platform via its MCP server (FastMCP streamable-http,
stateless) — confirmed reachable cross-VPC from the studio-api pod. We call MCP
tools (`search_knowledge_base`, `ask_rag_agent`, `get_answer_sources`) over a
single stateless JSON-RPC `tools/call` POST and parse the SSE reply.

Access is a single group gate, enforced once at the router level (see rag_admin.py):
UDP_RAG_ADMIN_GROUP membership. There is no per-route tier and no flag to disable it —
the whole feature is admin-only. `require_rag_admin` below is the only authorization
decision.

Identity flow (secure — no forgeable headers):
  1. User's Okta ID token arrives as `Authorization: Bearer <token>`
  2. Studio API verifies it (JWKS) and enforces the dual gate
  3. User token forwarded directly as Bearer to RAG MCP
  4. RAG MCP validates via JWKS (org AS) and reads sub for FGA — no header trust
"""

import json
from typing import Any, Dict, List, Optional

import httpx
import jwt
from fastapi import Depends, HTTPException, Request
from jwt import PyJWKClient

from config import (
    OKTA_AUDIENCE,
    OKTA_ISSUER,
    UDP_RAG_SERVICE_URL,
)
from middleware.rbac import (
    Principal,
    is_udp_rag_admin,
    require_authenticated,
)
from observability import get_logger

logger = get_logger(__name__)


def _raw_token(request: Request) -> Optional[str]:
    """Extract the raw access token from the Authorization header (strips 'Bearer ')."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:]
    return auth or None


def _safe_log(value: Any) -> str:
    return str(value).replace("\r", "").replace("\n", "")


def _outbound_headers(
    accept: str, raw_user_token: Optional[str], agent_id: Optional[str]
) -> Dict[str, str]:
    """Headers for a call to the RAG service — the caller's own Bearer token, never ours.

    RAG derives the FGA subject from this token's signature, so an absent one silently
    downgrades the request rather than failing it; that is worth a log line.
    """
    headers = {"Content-Type": "application/json", "Accept": accept}
    if agent_id:
        headers["X-Verified-Agent-Id"] = agent_id
    if raw_user_token:
        headers["Authorization"] = f"Bearer {raw_user_token}"
    else:
        logger.warning("rag_call_no_user_token")
    return headers


# Reusable async HTTP client with connection pooling.
_http_client: Optional[httpx.AsyncClient] = None


def get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=120.0, write=30.0, pool=10.0),
            follow_redirects=True,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _http_client


# JWKS clients keyed by issuer URL.
_jwks_clients: Dict[str, PyJWKClient] = {}


def _jwks_for(issuer: str) -> PyJWKClient:
    """Return a cached PyJWKClient for the given issuer."""
    if issuer not in _jwks_clients:
        base = issuer.rstrip("/")
        jwks_url = f"{base}/v1/keys" if "/oauth2/" in base else f"{base}/oauth2/v1/keys"
        _jwks_clients[issuer] = PyJWKClient(jwks_url)
    return _jwks_clients[issuer]


def _trusted_issuer_pairs() -> List[tuple[str, str]]:
    """Return the configured issuer and audience pair."""
    pairs: List[tuple[str, str]] = []
    if OKTA_ISSUER and OKTA_AUDIENCE:
        pairs.append((OKTA_ISSUER, OKTA_AUDIENCE))
    return pairs


def extract_claims(authorization: Optional[str]) -> Optional[Dict[str, Any]]:
    """Verify the Okta JWT against the configured issuer and audience."""
    if not authorization:
        return None
    token = authorization[7:] if authorization.startswith("Bearer ") else authorization

    pairs = _trusted_issuer_pairs()
    if not pairs:
        logger.error("rag_jwt_verification_not_configured")
        return None

    last_err: Optional[str] = None
    for issuer, audience in pairs:
        try:
            signing_key = _jwks_for(issuer).get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=audience,
                issuer=issuer,
            )
            return claims
        except jwt.ExpiredSignatureError:
            logger.warning("rag_jwt_expired")
            return None  # expired is definitive — no point trying other issuers
        except jwt.InvalidTokenError as e:
            last_err = str(e)
            continue  # wrong issuer/audience — try next pair
        except Exception as e:  # noqa: BLE001 — JWKS fetch errors
            last_err = str(e)
            continue

    logger.warning("rag_jwt_no_trusted_issuer_matched", error=_safe_log(last_err))
    return None


# One module-level instance, reused by the router dependency below and by any route that
# also wants the Principal. require_authenticated() returns a NEW closure per call, and
# FastAPI keys its per-request dependency cache on the callable object — two instances
# would re-verify the token, re-provision the user, and re-query roles twice per request.
_authenticated = require_authenticated()


async def require_rag_admin(principal: Principal = Depends(_authenticated)) -> Principal:
    """Router-level gate for every Test-RAG route. 401 via `_authenticated`, else 403.

    Applied on the router rather than per route so a newly added route is gated by
    default — forgetting it is not possible, which is what let BTGAI-2787 happen.
    """
    if not is_udp_rag_admin(principal):
        logger.warning("rag_admin_access_denied")
        raise HTTPException(
            status_code=403,
            detail="Test UDP RAG requires UDP RAG Admin group membership.",
        )
    return principal


def _parse_sse_jsonrpc(raw: str) -> Dict[str, Any]:
    """Pull the JSON-RPC envelope out of an MCP streamable-http SSE reply."""
    for line in raw.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    # Some deployments answer plain JSON instead of SSE.
    return json.loads(raw)


def _unwrap_tool_result(envelope: Dict[str, Any]) -> Dict[str, Any]:
    """Turn an MCP tools/call result into the tool's dict payload, raising on tool error."""
    result = envelope.get("result")
    if result is None:
        err = envelope.get("error", {})
        raise HTTPException(
            status_code=502, detail=f"RAG MCP error: {err.get('message', err)}"
        )
    content = result.get("content") or []
    text = content[0].get("text", "") if content else ""
    if result.get("isError"):
        raise HTTPException(status_code=502, detail=f"RAG tool error: {text[:300]}")
    # Prefer structuredContent when present; else the tool's dict is JSON in content[0].text.
    if isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return {"text": text}


async def call_rag_tool(
    tool: str,
    arguments: Dict[str, Any],
    raw_user_token: Optional[str] = None,
    agent_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Invoke an MCP tool on the RAG server; identity is a signed Bearer JWT, not a header."""
    if not UDP_RAG_SERVICE_URL:
        raise HTTPException(status_code=503, detail="RAG service not configured")

    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }
    headers = _outbound_headers(
        "application/json, text/event-stream", raw_user_token, agent_id
    )
    client = get_http_client()
    try:
        resp = await client.post(UDP_RAG_SERVICE_URL, json=payload, headers=headers)
    except httpx.ConnectError:
        raise HTTPException(status_code=502, detail="Cannot connect to RAG MCP")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="RAG MCP timed out")

    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"RAG MCP HTTP {resp.status_code}")
    try:
        return _unwrap_tool_result(_parse_sse_jsonrpc(resp.text))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        logger.error("rag_mcp_parse_error", error=_safe_log(e))
        raise HTTPException(status_code=502, detail="Malformed RAG MCP response")


async def stream_rag(
    path: str,
    payload: Dict[str, Any],
    raw_user_token: Optional[str] = None,
    agent_id: Optional[str] = None,
):
    """Stream an SSE response from a RAG service HTTP route with signed Bearer JWT identity."""
    if not UDP_RAG_SERVICE_URL:
        yield b'data: {"type": "error", "message": "RAG service not configured"}\n\n'
        return
    base = (
        UDP_RAG_SERVICE_URL[:-4]
        if UDP_RAG_SERVICE_URL.endswith("/mcp")
        else UDP_RAG_SERVICE_URL
    )
    url = f"{base}{path}"
    headers = _outbound_headers("text/event-stream", raw_user_token, agent_id)
    client = get_http_client()
    try:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code >= 400:
                raw = await resp.aread()
                msg = raw.decode("utf-8", "ignore")[:200]
                yield (
                    f"data: {json.dumps({'type': 'error', 'message': f'RAG {resp.status_code}: {msg}'})}\n\n"
                ).encode()
                return
            async for chunk in resp.aiter_bytes():
                yield chunk
    except (httpx.ConnectError, httpx.TimeoutException) as e:
        yield (
            f"data: {json.dumps({'type': 'error', 'message': f'RAG stream unreachable: {_safe_log(e)}'})}\n\n"
        ).encode()
