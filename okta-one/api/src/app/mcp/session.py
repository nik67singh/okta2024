"""Per-user state for an MCP caller that reached Dex through XAA.

It lives in its own Redis key, not in the web user record. A web sign-in
rewrites the whole user record, and an MCP write must never overwrite a web
refresh token. The key expires with the caller's XAA access token.

Each agent token also has its own binding, keyed by the token hash. A newer
call can replace the user session while an earlier run still uses its token.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from observability import get_logger
from redis.exceptions import RedisError

from app.core.crypto import decrypt_token, encrypt_token

if TYPE_CHECKING:
    from redis.asyncio import Redis as AsyncRedis

logger = get_logger(__name__)

MCP_SESSION_PREFIX = "okta1:mcp:"
MCP_AGENT_BINDING_PREFIX = "okta1:mcp:agent:"


class McpSessionUnavailableError(Exception):
    """Redis cannot serve MCP session state."""


@dataclass
class McpSession:
    """The XAA subject and the tokens that Dex minted from it."""

    user_sub: str
    xaa_token: str
    xaa_expires_at: int
    email: str
    agent_token: str = ""
    agent_expires_at: int = 0
    ref_id: str = ""


@dataclass
class McpAgentBinding:
    """The XAA session that an agent token was minted from."""

    user_sub: str
    xaa_token: str
    email: str
    ref_id: str


def _binding_key(agent_token: str) -> str:
    return f"{MCP_AGENT_BINDING_PREFIX}{hashlib.sha256(agent_token.encode()).hexdigest()}"


class McpSessionStore:
    def __init__(self, async_redis: AsyncRedis, token_secret: str) -> None:
        self._redis = async_redis
        self._secret = token_secret

    async def get(self, user_sub: str) -> McpSession | None:
        try:
            raw = await self._redis.get(f"{MCP_SESSION_PREFIX}{user_sub}")
        except RedisError as exc:
            raise McpSessionUnavailableError("Could not read MCP session") from exc
        if not raw:
            return None
        try:
            data: dict[str, Any] = json.loads(raw)
            return McpSession(
                user_sub=user_sub,
                xaa_token=decrypt_token(data["xaa_token"], self._secret),
                xaa_expires_at=int(data["xaa_expires_at"]),
                email=str(data.get("email", "")),
                agent_token=decrypt_token(data["agent_token"], self._secret) if data.get("agent_token") else "",
                agent_expires_at=int(data.get("agent_expires_at", 0)),
                ref_id=str(data.get("ref_id", "")),
            )
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("MCP session is unreadable", user_sub=user_sub[:8], error=type(exc).__name__)
            return None

    async def put(self, session: McpSession) -> None:
        ttl = session.xaa_expires_at - int(time.time())
        if ttl <= 0:
            return
        data = {
            "xaa_token": encrypt_token(session.xaa_token, self._secret),
            "xaa_expires_at": session.xaa_expires_at,
            "email": session.email,
            "agent_token": encrypt_token(session.agent_token, self._secret) if session.agent_token else "",
            "agent_expires_at": session.agent_expires_at,
            "ref_id": session.ref_id,
        }
        try:
            await self._redis.setex(f"{MCP_SESSION_PREFIX}{session.user_sub}", ttl, json.dumps(data))
        except RedisError as exc:
            raise McpSessionUnavailableError("Could not write MCP session") from exc

    async def bind_agent_token(self, session: McpSession) -> None:
        """Bind the session's agent token to its XAA subject until either token expires."""
        ttl = min(session.agent_expires_at, session.xaa_expires_at) - int(time.time())
        if ttl <= 0 or not session.agent_token:
            return
        data = {
            "user_sub": session.user_sub,
            "xaa_token": encrypt_token(session.xaa_token, self._secret),
            "email": session.email,
            "ref_id": session.ref_id,
        }
        try:
            await self._redis.setex(_binding_key(session.agent_token), ttl, json.dumps(data))
        except RedisError as exc:
            raise McpSessionUnavailableError("Could not write agent token binding") from exc

    async def get_agent_binding(self, agent_token: str) -> McpAgentBinding | None:
        try:
            raw = await self._redis.get(_binding_key(agent_token))
        except RedisError as exc:
            raise McpSessionUnavailableError("Could not read agent token binding") from exc
        if not raw:
            return None
        try:
            data: dict[str, Any] = json.loads(raw)
            return McpAgentBinding(
                user_sub=str(data["user_sub"]),
                xaa_token=decrypt_token(data["xaa_token"], self._secret),
                email=str(data.get("email", "")),
                ref_id=str(data.get("ref_id", "")),
            )
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("Agent token binding is unreadable", error=type(exc).__name__)
            return None
