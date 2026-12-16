from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from observability import emit_counter, get_logger

from app.core.crypto import verify_session_cookie
from app.middleware.auth_adapters.base import AuthAdapter, AuthContext, AuthRejected
from app.services.session import COOKIE_NAME, SESSION_PREFIX

if TYPE_CHECKING:
    from starlette.types import Receive, Scope, Send

logger = get_logger(__name__)


class WebUiAdapter(AuthAdapter):
    """Cookie-session adapter for browser requests."""

    def matches_request(self, scope: Scope) -> bool:
        """Match requests that already carry the configured session cookie."""
        for name, value in scope.get("headers", []):
            if name == b"cookie":
                for part in value.decode("latin-1").split(";"):
                    if part.strip().startswith(f"{COOKIE_NAME}="):
                        return True
        return False

    async def authenticate(self, scope: Scope, receive: Receive, send: Send) -> AuthContext:
        """Validate the cookie-backed browser session and return normalized auth state."""
        path = scope["path"]
        app = scope.get("app")
        state = getattr(app, "state", None)
        auth_store = getattr(state, "auth_store", None)
        settings = getattr(state, "settings", None)
        async_redis = getattr(state, "async_redis", None)

        if auth_store is None or settings is None or async_redis is None:
            missing = [n for n, v in (("auth_store", auth_store), ("settings", settings), ("async_redis", async_redis)) if v is None]
            logger.error("WebUiAdapter misconfigured", missing=missing)
            raise AuthRejected(500, {"error": "server_misconfigured"})

        raw_cookie = None
        for name, value in scope.get("headers", []):
            if name == b"cookie":
                for part in value.decode("latin-1").split(";"):
                    part = part.strip()
                    if part.startswith(f"{COOKIE_NAME}="):
                        raw_cookie = part[len(COOKIE_NAME) + 1:]
                        break

        if raw_cookie is None:
            logger.error("Web UI adapter selected without session cookie", path=path)
            emit_counter("AuthFailure", dimensions={"reason": "no_cookie"}, namespace="OktaOne/API")
            raise AuthRejected(401, {"error": "not_authenticated", "redirect_url": "/api/v1/auth/login"})

        claims = verify_session_cookie(raw_cookie, settings.session_secret)
        if claims is None:
            logger.warning("Session cookie failed HMAC verification", path=path)
            emit_counter("AuthFailure", dimensions={"reason": "invalid_cookie"}, namespace="OktaOne/API")
            raise AuthRejected(401, {"error": "invalid_cookie", "redirect_url": "/api/v1/auth/login"})

        session_id = claims["sid"]

        raw = await async_redis.get(f"{SESSION_PREFIX}{session_id}")
        if not raw:
            logger.info("Session not found in Redis — likely expired", session_id=session_id[:8], path=path)
            emit_counter("AuthFailure", dimensions={"reason": "session_expired"}, namespace="OktaOne/API")
            raise AuthRejected(401, {"error": "session_expired", "redirect_url": "/api/v1/auth/login"})

        try:
            session_payload = json.loads(raw)
            if not isinstance(session_payload, dict) or not session_payload.get("user_sub"):
                raise ValueError("invalid session payload")
        except (json.JSONDecodeError, ValueError):
            logger.error("Session data in Redis is corrupt", session_id=session_id[:8])
            emit_counter("AuthFailure", dimensions={"reason": "corrupt_session"}, namespace="OktaOne/API")
            raise AuthRejected(401, {"error": "invalid_session", "redirect_url": "/api/v1/auth/login"})

        user_sub = session_payload["user_sub"]

        user_record = await auth_store.users.get(user_sub)
        if not user_record:
            logger.info("User record not found for session", session_id=session_id[:8], user_sub=user_sub[:8], path=path)
            emit_counter("AuthFailure", dimensions={"reason": "user_record_expired", "channel": "web"}, namespace="OktaOne/API")
            raise AuthRejected(401, {"error": "session_expired", "redirect_url": "/api/v1/auth/login"})

        await async_redis.expire(f"{SESSION_PREFIX}{session_id}", settings.session_ttl_seconds)

        emit_counter("AuthSuccess", dimensions={"channel": "web"}, namespace="OktaOne/API")
        return AuthContext(
            channel="web",
            user_sub=user_sub,
            user_record=user_record,
            session_id=session_id,
        )


web_ui_adapter = WebUiAdapter()
