from __future__ import annotations

from typing import TYPE_CHECKING, Any

import jwt
from observability import emit_counter, get_logger

from app.mcp.session import McpSessionStore, McpSessionUnavailableError
from app.middleware.auth_adapters.base import AuthAdapter, AuthContext, AuthRejected
from app.services.okta_agent_delegation import AgentDelegationError

if TYPE_CHECKING:
    from starlette.types import Receive, Scope, Send

    from app.services.auth_store import AuthStore

logger = get_logger(__name__)

# The agent token that Dex mints for an MCP caller is accepted only where the
# agent fetches connector and category tokens, not on the chat or logout routes.
AGENT_TOKEN_PATHS = frozenset({"/api/v1/auth/resolve-token", "/api/v1/auth/resolve-agent-token"})

# The agent calls back with the user's bearer token to mint category tokens.
# For an agent-login user that token is Dex's own, accepted on this path only.
_AGENT_BEARER_PATHS = frozenset({"/api/v1/auth/resolve-agent-token"})


def _agent_auth_on(state: Any, path: str) -> bool:
    settings = getattr(state, "settings", None)
    return bool(settings is not None and settings.agent_auth_enabled and path in _AGENT_BEARER_PATHS)


def _verify_agent_bearer(state: Any, access_token: str, path: str) -> dict[str, Any] | None:
    delegation = getattr(state, "okta_agent_delegation", None)
    if delegation is None or not delegation.enabled:
        return None
    try:
        return delegation.verify_agent_access_token(access_token)
    except AgentDelegationError as exc:
        logger.info("Agent-login bearer token rejected", path=path, error=str(exc))
        return None


class OktaBearerTokenAdapter(AuthAdapter):
    """Bearer-token adapter for REST/MCP clients."""

    def matches_request(self, scope: Scope) -> bool:
        """Match requests carrying a Bearer token."""
        for name, value in scope.get("headers", []):
            if name == b"authorization":
                return value.decode("latin-1").strip().lower().startswith("bearer ")
        return False

    async def authenticate(self, scope: Scope, receive: Receive, send: Send) -> AuthContext:
        path = scope["path"]
        app = scope.get("app")
        state = getattr(app, "state", None)
        auth_store = getattr(state, "auth_store", None)
        okta_auth = getattr(state, "okta_auth", None)

        if auth_store is None or okta_auth is None:
            logger.error("OktaBearerTokenAdapter misconfigured", has_auth_store=auth_store is not None, has_okta_auth=okta_auth is not None)
            raise AuthRejected(500, {"error": "server_misconfigured"})

        access_token = None
        for name, value in scope.get("headers", []):
            if name == b"authorization":
                raw = value.decode("latin-1").strip()
                if raw.lower().startswith("bearer "):
                    access_token = raw.split(" ", 1)[1].strip()
                break

        if not access_token:
            emit_counter("AuthFailure", dimensions={"reason": "missing_bearer", "channel": "bearer"}, namespace="OktaOne/API")
            raise AuthRejected(401, {"error": "not_authenticated", "detail": "Missing Bearer token"})

        if path in AGENT_TOKEN_PATHS and _is_agent_token(state, access_token):
            return await _authenticate_agent_token(state, auth_store, access_token, path)

        agent_bearer = False
        try:
            claims = okta_auth.verify_access_token(access_token)
        except ValueError as exc:
            claims = _verify_agent_bearer(state, access_token, path) if _agent_auth_on(state, path) else None
            if claims is None:
                logger.info("Bearer token rejected", path=path, error=str(exc))
                emit_counter("AuthFailure", dimensions={"reason": "invalid_bearer", "channel": "bearer"}, namespace="OktaOne/API")
                raise AuthRejected(401, {"error": "invalid_bearer", "detail": "Invalid access token"})
            agent_bearer = True

        user_sub = claims.get("uid") or claims.get("sub")
        if not user_sub:
            emit_counter("AuthFailure", dimensions={"reason": "missing_sub", "channel": "bearer"}, namespace="OktaOne/API")
            raise AuthRejected(401, {"error": "invalid_bearer", "detail": "Access token missing sub claim"})

        user_record = await auth_store.users.get(user_sub)
        if not user_record:
            logger.info("Bearer user record not found", user_sub=user_sub[:8], path=path)
            emit_counter("AuthFailure", dimensions={"reason": "user_not_linked", "channel": "bearer"}, namespace="OktaOne/API")
            raise AuthRejected(401, {"error": "user_not_linked", "detail": "User has not linked this API yet"})
        if agent_bearer and user_record.get("auth_mode") != "agent":
            # A Dex token only stands in for okta-one's for users who signed in that way.
            emit_counter("AuthFailure", dimensions={"reason": "dex_token_not_agent_login", "channel": "bearer"}, namespace="OktaOne/API")
            raise AuthRejected(401, {"error": "invalid_bearer", "detail": "Invalid access token"})

        emit_counter("AuthSuccess", dimensions={"channel": "bearer"}, namespace="OktaOne/API")
        return AuthContext(
            channel="bearer",
            user_sub=user_sub,
            user_record=user_record,
            bearer_claims=claims,
        )


def _is_agent_token(state: object, token: str) -> bool:
    settings = getattr(state, "settings", None)
    if settings is None or not settings.mcp_xaa_delegation_active:
        return False
    try:
        issuer = jwt.decode(token, options={"verify_signature": False}).get("iss")
    except jwt.PyJWTError:
        return False
    return issuer == settings.okta_agent_custom_as_issuer.rstrip("/")


async def _authenticate_agent_token(state: object, auth_store: AuthStore, token: str, path: str) -> AuthContext:
    """Authenticate the agent token and attach the caller's XAA subject.

    Dex exchanges the XAA subject, not the agent token: Okta has no delegation
    link that authorizes the agent token itself.
    """
    delegation = getattr(state, "okta_agent_delegation", None)
    settings = getattr(state, "settings", None)
    try:
        claims = delegation.verify_agent_token(token)
    except AgentDelegationError as exc:
        logger.info("Agent bearer token rejected", path=path, error=str(exc))
        emit_counter("AuthFailure", dimensions={"reason": "invalid_agent_bearer", "channel": "bearer"}, namespace="OktaOne/API")
        raise AuthRejected(401, {"error": "invalid_bearer", "detail": "Invalid access token"}) from exc

    user_sub = str(claims["uid"])
    store = McpSessionStore(getattr(state, "async_redis", None), settings.token_secret)
    try:
        binding = await store.get_agent_binding(token)
    except McpSessionUnavailableError as exc:
        logger.error("Agent token binding store unavailable", user_sub=user_sub[:8], path=path)
        raise AuthRejected(503, {"error": "service_unavailable", "detail": "Try again shortly"}) from exc
    if binding is None or binding.user_sub != user_sub:
        logger.info("Agent bearer token has no live binding", user_sub=user_sub[:8], path=path)
        emit_counter("AuthFailure", dimensions={"reason": "mcp_session_missing", "channel": "bearer"}, namespace="OktaOne/API")
        raise AuthRejected(401, {"error": "invalid_bearer", "detail": "Ask Dex again to refresh access"})

    web_record = await auth_store.users.get(user_sub) or {}
    user = dict(web_record.get("user") or {})
    user["sub"] = user_sub
    user["email"] = user.get("email") or binding.email
    emit_counter("AuthSuccess", dimensions={"channel": "bearer_agent"}, namespace="OktaOne/API")
    return AuthContext(
        channel="bearer",
        user_sub=user_sub,
        # Built per request and never persisted, so the web record is not overwritten.
        user_record={"user": user, "token_ref_id": binding.ref_id, "connector_statuses": {}},
        bearer_claims=claims,
        xaa_subject=binding.xaa_token,
    )


okta_bearer_token_adapter = OktaBearerTokenAdapter()
