"""Authentication middleware — pure ASGI guard with pluggable adapters.

Written as a raw ASGI middleware instead of ``BaseHTTPMiddleware`` to avoid
the known issues with ``request.stream()`` and response body buffering.

Each adapter owns how a request is authenticated and how it resolves the
request into an ``AuthContext``. The middleware owns binding that context
into scope state. This keeps the middleware agnostic to storage
details such as cookie-session pointers, bearer-token claims, or future
channel-specific lookups.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi.responses import JSONResponse, RedirectResponse
from observability import get_logger
from app.middleware.auth_adapters import okta_bearer_token_adapter, web_ui_adapter
from app.services.session import COOKIE_NAME

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

logger = get_logger(__name__)

# Paths that are always public — checked by exact match or prefix.
# `/healthz` is the kubelet liveness/readiness probe path (the platform's
# ai-agent chart defaults `probes.healthPath: /healthz`). Must bypass auth
# so probes don't get 401'd.
PUBLIC_EXACT: frozenset[str] = frozenset({"/", "/api/v1/health", "/healthz"})
PUBLIC_PREFIXES: tuple[str, ...] = (
    "/api/v1/auth/login",
    "/api/v1/auth/callback",
    "/api/v1/auth/exchange-code",
    "/api/v1/auth/agent/login",
    "/api/v1/auth/agent/callback",
)

# Doc paths — only accessible when docs are enabled, but still require auth.
# Kept separate so _is_public never accidentally exposes them.
DOC_PREFIXES: tuple[str, ...] = ("/docs", "/redoc", "/openapi.json")

# The MCP endpoint does its own OAuth check (``app.mcp.auth``). A web session
# cookie must never authenticate it, so the session guard does not run here.
MCP_PATHS: frozenset[str] = frozenset({"/mcp", "/.well-known/oauth-protected-resource/mcp"})


def _is_public(path: str, method: str) -> bool:
    """Return True if the request should bypass auth."""
    # Always allow CORS preflight — CORS middleware handles it, not us
    if method.upper() == "OPTIONS":
        return True
    if path in PUBLIC_EXACT or path in MCP_PATHS:
        return True
    return any(path == p or path.startswith(p + "/") for p in PUBLIC_PREFIXES)


def _get_cookie(scope: Scope, name: str) -> str | None:
    """Extract a cookie value from raw ASGI headers."""
    for header_name, header_value in scope.get("headers", []):
        if header_name == b"cookie":
            for part in header_value.decode("latin-1").split(";"):
                part = part.strip()
                if part.startswith(f"{name}="):
                    return part[len(name) + 1:]
    return None


def _select_auth_adapter(scope: Scope):
    """Pick the auth adapter that should validate this request."""
    if okta_bearer_token_adapter.matches_request(scope):
        return okta_bearer_token_adapter
    if web_ui_adapter.matches_request(scope):
        return web_ui_adapter
    return None


class AuthMiddleware:
    """Pure ASGI auth guard that dispatches to request-specific adapters."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope["path"]
        method: str = scope.get("method", "")
        if _is_public(path, method):
            await self.app(scope, receive, send)
            return

        # Doc paths need auth — redirect browsers to login instead of JSON 401
        if any(path == p or path.startswith(p + "/") for p in DOC_PREFIXES):
            if not _get_cookie(scope, COOKIE_NAME):
                await RedirectResponse(url="/api/v1/auth/login", status_code=302)(scope, receive, send)
                return
            await self.app(scope, receive, send)
            return

        adapter = _select_auth_adapter(scope)
        if adapter is None:
            logger.info("No auth adapter matched request", path=path)
            await JSONResponse(
                status_code=401,
                content={"error": "not_authenticated", "redirect_url": "/api/v1/auth/login"},
            )(scope, receive, send)
            return

        logger.debug("Auth adapter selected", adapter=adapter.__class__.__name__, path=path)
        auth_context = await adapter._authenticate(scope, receive, send)
        if auth_context is None:
            return

        scope.setdefault("state", {})
        scope["state"]["auth_context"] = auth_context
        scope["state"]["session"] = auth_context.session
        scope["state"]["session_id"] = auth_context.session_id
        if auth_context.bearer_claims is not None:
            scope["state"]["bearer_claims"] = auth_context.bearer_claims

        await self.app(scope, receive, send)
