"""Path-scoped auth hydration after authentication succeeds.

Runs after ``AuthMiddleware`` has normalized the caller into ``AuthContext``.
It preloads the per-request auth state that some route families need so the
handlers can stay focused on route logic instead of token refresh plumbing.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from fastapi.responses import JSONResponse
from observability import get_logger

from app.middleware.auth_adapters.base import AuthContext
from app.services.auth_store import (
    RefreshTokenInvalidError,
    TokenStoreUnavailableError,
    UserStoreUnavailableError,
)
from app.services.okta_agent_delegation import AgentDelegationError
from app.services.session import RefIdRefreshError, refresh_ref_id_if_stale

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

logger = get_logger(__name__)

_REFRESH_FAILED_USER_MESSAGE = (
    "Your session could not be refreshed. Please sign in again to continue."
)


# LangGraph route family lives under both the v1 and v2 API prefixes (v2 adds
# the HITL form contract but shares the same auth-hydration preconditions).
_LANGGRAPH_PREFIXES = ("/api/v1/langgraph", "/api/v2/langgraph")
_LANGGRAPH_THREAD_PREFIXES = ("/api/v1/langgraph/threads/", "/api/v2/langgraph/threads/")


def _needs_okta_access_token(path: str) -> bool:
    """Return True when the request should carry a fresh Okta access token."""
    return path.startswith(_LANGGRAPH_PREFIXES)


def _needs_fresh_ref_id(path: str, method: str) -> bool:
    """Return True for LangGraph requests that hand ref_id to the agent."""
    if method.upper() != "POST":
        return False
    if path in {
        "/api/v1/langgraph/threads/runs/chat",
        "/api/v1/langgraph/threads/runs/eval",
    }:
        return True
    return path.startswith(_LANGGRAPH_THREAD_PREFIXES) and path.endswith("/runs/stream")


def _needs_agent_authorization(path: str, method: str) -> bool:
    """Return True only for requests that invoke or resume the Dex graph."""
    if method.upper() != "POST":
        return False
    if path in {
        "/api/v1/langgraph/threads/runs/chat",
        "/api/v1/langgraph/threads/runs/eval",
    }:
        return True
    return (
        path.startswith(_LANGGRAPH_THREAD_PREFIXES)
        and path.endswith("/runs/stream")
    )


# A single thread id. Excludes "search", so GET /threads/{id} does not also
# allow thread search.
_THREAD_ID = r"(?!search$)[^/]+"

# LangGraph routes an agent login may call: listing, creating, reading and
# deleting the user's threads, the chat run, the streaming run and the
# pending-interrupt read that follows it (v1, and v2 which Studio's Play
# uses), submitting feedback, plus the three Studio's eval api calls with the
# user's cookie (the batch eval run, and the thread-ownership and run-id
# lookups behind eval feedback). The feedback listing (GET /feedback) is left
# out: it returns every user's feedback and checks no Studio permission.
_AGENT_ROUTES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("GET", re.compile(r"/api/v1/langgraph/threads")),
    ("POST", re.compile(r"/api/v1/langgraph/threads")),
    ("GET", re.compile(rf"/api/v1/langgraph/threads/{_THREAD_ID}")),
    ("DELETE", re.compile(rf"/api/v1/langgraph/threads/{_THREAD_ID}")),
    ("POST", re.compile(r"/api/v1/langgraph/threads/[^/]+/feedback")),
    ("POST", re.compile(r"/api/v1/langgraph/threads/runs/chat")),
    ("POST", re.compile(r"/api/v[12]/langgraph/threads/[^/]+/runs/stream")),
    ("GET", re.compile(r"/api/v[12]/langgraph/threads/[^/]+/interrupt")),
    ("POST", re.compile(r"/api/v1/langgraph/threads/runs/eval")),
    ("GET", re.compile(r"/api/v1/langgraph/threads/[^/]+/history")),
    ("GET", re.compile(r"/api/v1/langgraph/threads/[^/]+/messages/[^/]+/run-id")),
)


def _agent_allows(path: str, method: str) -> bool:
    return any(
        method.upper() == allowed_method and pattern.fullmatch(path)
        for allowed_method, pattern in _AGENT_ROUTES
    )


def _is_agent_login(auth_context: AuthContext) -> bool:
    """True for a record created by the experimental agent login."""
    return auth_context.user_record.get("auth_mode") == "agent"


class AuthHydrationMiddleware:
    """Hydrate route-family auth preconditions onto the request context."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope["path"]
        method: str = scope.get("method", "")
        state = scope.get("state") or {}
        auth_context = state.get("auth_context")
        if not isinstance(auth_context, AuthContext):
            await self.app(scope, receive, send)
            return

        # NOTE: app.services.session.hydrate_agent_auth runs these same three
        # checks for channels that never reach this middleware (Slack arrives over
        # a Socket Mode WebSocket). It is a separate implementation because the
        # checks here are path-scoped and return ASGI responses. Any check added
        # here must be added there too, or the Slack path silently skips it.
        if _is_agent_login(auth_context):
            # Experimental agent login: the record has no okta-one app
            # tokens, so only the routes in _AGENT_ROUTES are supported,
            # carrying Dex's own access token. No connectors, so no ref_id
            # to refresh.
            if not _needs_okta_access_token(path):
                await self.app(scope, receive, send)
                return
            if not _agent_allows(path, method):
                await JSONResponse(
                    status_code=403,
                    content={"detail": "Not supported for an agent login"},
                )(scope, receive, send)
                return
            ok = await self._hydrate_agent_access_token(scope, receive, send, auth_context)
            if ok:
                await self.app(scope, receive, send)
            return

        if _needs_okta_access_token(path):
            ok = await self._hydrate_okta_access_token(scope, receive, send, auth_context)
            if not ok:
                return

        if _needs_agent_authorization(path, method):
            ok = await self._hydrate_agent_authorization(scope, receive, send, auth_context)
            if not ok:
                return

        if _needs_fresh_ref_id(path, method):
            ok = await self._hydrate_ref_id(scope, receive, send, auth_context)
            if not ok:
                return

        await self.app(scope, receive, send)

    async def _hydrate_okta_access_token(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        auth_context: AuthContext,
    ) -> bool:
        """Ensure the request carries a fresh Okta access token."""
        if auth_context.okta_access_token:
            return True

        app = scope.get("app")
        state = getattr(app, "state", None)
        okta_auth = getattr(state, "okta_auth", None)
        auth_store = getattr(state, "auth_store", None)
        if okta_auth is None or auth_store is None:
            logger.error(
                "Auth hydration misconfigured for access token preload",
                has_okta_auth=okta_auth is not None,
                has_auth_store=auth_store is not None,
            )
            await JSONResponse(
                status_code=500,
                content={"detail": "server_misconfigured"},
            )(scope, receive, send)
            return False

        try:
            access_token = await auth_store.okta_tokens.ensure_fresh(
                auth_context.user_sub,
                auth_context.user_record,
                okta_auth,
            )
        except RefreshTokenInvalidError as exc:
            logger.info(
                "Request blocked — refresh_token invalid",
                path=scope["path"],
                user_sub=auth_context.user_sub[:8],
                reason=str(exc),
            )
            await JSONResponse(
                status_code=401,
                content={"detail": "Access token refresh failed — please re-login"},
            )(scope, receive, send)
            return False
        except TokenStoreUnavailableError as exc:
            logger.error(
                "Request blocked — token store unavailable",
                path=scope["path"],
                user_sub=auth_context.user_sub[:8],
                error=str(exc),
            )
            await JSONResponse(
                status_code=503,
                content={"detail": "Token store temporarily unavailable"},
            )(scope, receive, send)
            return False

        scope.setdefault("state", {})
        scope["state"]["okta_access_token"] = access_token
        auth_context.okta_access_token = access_token
        return True

    async def _hydrate_agent_access_token(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        auth_context: AuthContext,
    ) -> bool:
        """Put a fresh Dex access token where the okta-one one normally goes."""
        app = scope.get("app")
        state = getattr(app, "state", None)
        delegation = getattr(state, "okta_agent_delegation", None)
        auth_store = getattr(state, "auth_store", None)
        settings = getattr(state, "settings", None)
        if delegation is None or auth_store is None or settings is None:
            logger.error("Auth hydration misconfigured for agent-login access token")
            await JSONResponse(status_code=500, content={"detail": "server_misconfigured"})(
                scope, receive, send,
            )
            return False
        if not settings.agent_auth_enabled or not delegation.enabled:
            # The agent login was turned off after this user signed in.
            await JSONResponse(
                status_code=401,
                content={"detail": "Agent login is disabled — please re-login"},
            )(scope, receive, send)
            return False

        try:
            access_token = await delegation.ensure_agent_access_token(
                user_sub=auth_context.user_sub,
                user_record=auth_context.user_record,
                user_store=auth_store.users,
            )
        except UserStoreUnavailableError as exc:
            logger.error(
                "Request blocked — user store unavailable for agent-login access token",
                user_sub=auth_context.user_sub[:8],
                error=str(exc),
            )
            await JSONResponse(
                status_code=503,
                content={"detail": "User store temporarily unavailable"},
            )(scope, receive, send)
            return False
        except AgentDelegationError as exc:
            logger.info(
                "Agent-login request blocked",
                user_sub=auth_context.user_sub[:8],
                reason=str(exc),
            )
            await JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})(
                scope, receive, send,
            )
            return False

        scope.setdefault("state", {})
        scope["state"]["okta_access_token"] = access_token
        auth_context.okta_access_token = access_token
        return True

    async def _hydrate_agent_authorization(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        auth_context: AuthContext,
    ) -> bool:
        """Ensure the user still has a fresh Dex-audience identity token."""
        app = scope.get("app")
        state = getattr(app, "state", None)
        delegation = getattr(state, "okta_agent_delegation", None)
        auth_store = getattr(state, "auth_store", None)
        if delegation is None:
            logger.error("Auth hydration missing Okta agent delegation service")
            await JSONResponse(status_code=500, content={"detail": "server_misconfigured"})(
                scope, receive, send,
            )
            return False
        if not delegation.enabled:
            return True
        if auth_store is None:
            logger.error("Auth hydration missing auth store for Dex authorization")
            await JSONResponse(status_code=500, content={"detail": "server_misconfigured"})(
                scope, receive, send,
            )
            return False

        previous_agent_id_token = auth_context.user_record.get("agent_id_token")
        try:
            await delegation.ensure_agent_id_token(
                user_sub=auth_context.user_sub,
                user_record=auth_context.user_record,
                user_store=auth_store.users,
            )
        except UserStoreUnavailableError as exc:
            # The refresh writes the new token into the record before it saves
            # the record. A changed token means only the save failed.
            if auth_context.user_record.get("agent_id_token") != previous_agent_id_token:
                logger.error(
                    "Could not persist refreshed Dex authorization — proceeding with the in-memory token",
                    user_sub=auth_context.user_sub[:8],
                    error=str(exc),
                )
                return True
            logger.error(
                "Request blocked — user store unavailable for Dex authorization",
                user_sub=auth_context.user_sub[:8],
                error=str(exc),
            )
            await JSONResponse(
                status_code=503,
                content={"detail": "User store temporarily unavailable"},
            )(scope, receive, send)
            return False
        except AgentDelegationError as exc:
            logger.info(
                "LangGraph request blocked by Dex authorization",
                user_sub=auth_context.user_sub[:8],
                reason=str(exc),
            )
            await JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})(
                scope, receive, send,
            )
            return False
        return True

    async def _hydrate_ref_id(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        auth_context: AuthContext,
    ) -> bool:
        """Refresh the ref_id before handing it to the LangGraph agent."""
        app = scope.get("app")
        state = getattr(app, "state", None)
        redis_client = getattr(state, "redis", None)
        auth_store = getattr(state, "auth_store", None)
        registry = getattr(state, "registry", None)
        settings = getattr(state, "settings", None)
        if any(
            value is None
            for value in (redis_client, auth_store, registry, settings)
        ):
            logger.error(
                "Auth hydration misconfigured for ref_id refresh",
                has_redis=redis_client is not None,
                has_auth_store=auth_store is not None,
                has_registry=registry is not None,
                has_settings=settings is not None,
            )
            await JSONResponse(
                status_code=500,
                content={"detail": "server_misconfigured"},
            )(scope, receive, send)
            return False

        session_id = auth_context.session_id or ""
        try:
            await refresh_ref_id_if_stale(
                redis_client=redis_client,
                session_id=session_id,
                session_data=auth_context.user_record,
                token_store=auth_store.connector_refs,
                registry=registry,
                settings=settings,
                buffer_seconds=settings.ref_id_refresh_buffer_seconds,
                user_store=auth_store.users,
                user_sub=auth_context.user_sub,
                delegation=getattr(state, "okta_agent_delegation", None),
            )
        except RefIdRefreshError as exc:
            # Proactive refresh failed — log but DO NOT block the stream.
            #
            # The pre-stream refresh is best-effort: it tries to hand the
            # agent a fresh ref_id before a potentially long run. When it
            # fails (transient Okta STS error, network blip, connector
            # consent lapsed) we must not 401 — that surfaces as "Something
            # went wrong" with no recovery path for the user.
            #
            # Security is maintained downstream: if the ref_id in
            # auth_context.user_record is expired, IDGW returns 4xx when the
            # agent calls /api/v1/auth/resolve-token, which the agent
            # converts to an MCPNotConnectedError and surfaces as
            # "connector not connected" rather than a hard failure. If the
            # ref_id is still alive (refresh was just a pre-emptive rotation
            # attempt), connector calls succeed as normal.
            logger.warning(
                "Proactive ref_id refresh failed — proceeding with existing ref_id",
                session_id=session_id[:8] if session_id else "",
                reason=str(exc),
            )

        return True