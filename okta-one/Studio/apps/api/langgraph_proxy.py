"""
LangGraph Proxy Module

Forwards the LangGraph operations Studio's UI uses to the appropriate deployment,
handling auth and SSE streaming. Everything else is refused (see ALLOWED_OPERATIONS):
the proxy attaches the platform's LANGCHAIN_API_KEY, so it must not be a way to reach
crons, the store, or other assistant operations the UI never needs.
"""

import re
import httpx
from typing import Optional, Dict, Any, AsyncIterator
from fastapi import Request, HTTPException
from fastapi.responses import StreamingResponse
from config import get_langgraph_deployment, LANGCHAIN_API_KEY
from observability import get_logger

logger = get_logger(__name__)


def _safe_log(value: Any) -> str:
    """Strip CR/LF from values before logging to prevent log-injection."""
    return str(value).replace("\r", "").replace("\n", "")

# A single path segment holding an id (thread / run / assistant). Deliberately narrow so
# "..", "%2e" (already decoded by the time we see it), empty segments and "/" can never match.
_ID = r"[A-Za-z0-9_-]+"

# (method, path pattern) pairs the Studio UI needs, taken from what @langchain/langgraph-sdk's
# useStream and Client issue: thread create/search/read/update, run stream/join/cancel, state and
# history reads, and assistant reads plus create/update (ownership of assistant writes is
# enforced by the agent's auth handlers, not here). Anything not listed is refused — notably
# runs/crons, store, stateless runs, and thread and assistant delete (no UI path issues them).
ALLOWED_OPERATIONS = tuple(
    (method, re.compile(pattern))
    for method, pattern in (
        ("POST", r"threads"),
        ("POST", r"threads/search"),
        ("GET", rf"threads/{_ID}"),
        ("PATCH", rf"threads/{_ID}"),
        ("GET", rf"threads/{_ID}/state"),
        ("GET", rf"threads/{_ID}/history"),
        ("POST", rf"threads/{_ID}/history"),
        ("GET", rf"threads/{_ID}/runs"),
        ("GET", rf"threads/{_ID}/runs/{_ID}"),
        ("POST", rf"threads/{_ID}/runs/stream"),
        ("GET", rf"threads/{_ID}/stream"),
        ("GET", rf"threads/{_ID}/runs/{_ID}/stream"),
        ("GET", rf"threads/{_ID}/runs/{_ID}/join"),
        ("POST", rf"threads/{_ID}/runs/{_ID}/cancel"),
        ("POST", r"assistants"),
        ("POST", r"assistants/search"),
        ("GET", rf"assistants/{_ID}"),
        ("PATCH", rf"assistants/{_ID}"),
        ("GET", rf"assistants/{_ID}/schemas"),
        ("GET", rf"assistants/{_ID}/graph"),
    )
)


def is_allowed_operation(method: str, path: str) -> bool:
    """True if (method, path) is one of the LangGraph operations Studio's UI uses."""
    method = method.upper()
    return any(m == method and pattern.fullmatch(path) for m, pattern in ALLOWED_OPERATIONS)


# Reusable async HTTP client with connection pooling
_http_client: Optional[httpx.AsyncClient] = None


def get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=300.0, write=30.0, pool=10.0),
            follow_redirects=True,
            limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
        )
    return _http_client


def resolve_deployment(request: Request) -> Dict[str, Any]:
    deployment_id = request.headers.get("x-deployment-id")
    if not deployment_id:
        raise HTTPException(status_code=400, detail="Missing x-deployment-id header")

    deployment = get_langgraph_deployment(deployment_id)
    if not deployment:
        raise HTTPException(status_code=404, detail=f"Deployment '{deployment_id}' not found")

    return deployment


def build_upstream_headers(request: Request, deployment: Dict[str, Any]) -> Dict[str, str]:
    headers: Dict[str, str] = {}

    tenant_id = deployment.get("tenantId")
    if tenant_id:
        headers["x-tenant-id"] = tenant_id

    if deployment.get("requiresApiKeys") and LANGCHAIN_API_KEY:
        headers["x-api-key"] = LANGCHAIN_API_KEY

    auth = request.headers.get("authorization")
    if auth:
        headers["Authorization"] = auth

    headers["Content-Type"] = "application/json"
    headers["Accept"] = "application/json, text/event-stream"

    return headers


async def _stream_response(upstream: httpx.Response) -> AsyncIterator[bytes]:
    try:
        async for chunk in upstream.aiter_bytes():
            yield chunk
    except httpx.ReadError:
        logger.warning("langgraph_upstream_connection_closed")
    finally:
        await upstream.aclose()


async def proxy_langgraph_request(
    path: str,
    request: Request,
) -> StreamingResponse:
    method = request.method.upper()
    if not is_allowed_operation(method, path):
        logger.warning(
            "langgraph_proxy_operation_denied",
            method=_safe_log(method),
            path=_safe_log(path),
        )
        raise HTTPException(status_code=403, detail="Operation not permitted through the Studio proxy")

    deployment = resolve_deployment(request)
    base_url = deployment["url"].rstrip("/")
    upstream_url = f"{base_url}/{path}"
    upstream_headers = build_upstream_headers(request, deployment)

    body = await request.body() if method in ("POST", "PUT", "PATCH") else None

    query_string = str(request.url.query)
    if query_string:
        upstream_url = f"{upstream_url}?{query_string}"

    logger.info(
        "langgraph_proxy_request",
        method=_safe_log(method),
        path=_safe_log(path),
        upstream_url=_safe_log(upstream_url),
    )

    client = get_http_client()

    try:
        upstream_response = await client.stream(
            method,
            upstream_url,
            content=body,
            headers=upstream_headers,
        ).__aenter__()

        content_type = upstream_response.headers.get("content-type", "application/json")
        is_sse = "text/event-stream" in content_type

        response_headers = {}
        if is_sse:
            response_headers["Cache-Control"] = "no-cache"
            response_headers["Connection"] = "keep-alive"
            response_headers["X-Accel-Buffering"] = "no"

        return StreamingResponse(
            _stream_response(upstream_response),
            status_code=upstream_response.status_code,
            media_type=content_type,
            headers=response_headers,
        )

    except httpx.ConnectError:
        raise HTTPException(status_code=502, detail="Cannot connect to LangGraph deployment")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="LangGraph deployment timed out")
    except Exception as e:
        logger.error("langgraph_proxy_error", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))
