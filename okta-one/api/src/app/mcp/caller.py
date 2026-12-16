"""Resolve a verified MCP token to a Dex user who can run the agent.

Two paths:

- XAA delegation (``MCP_XAA_DELEGATION_ENABLED``): Dex swaps the caller's XAA
  token for an agent token and connector tokens. The caller needs no Dex web
  sign-in, and the gateway stays in the ``act`` chain of every token.
- Web credentials: Dex uses the credentials it stored at the user's web sign-in
  (Okta refresh token, Dex agent tokens, connector ref). Without that record
  the caller gets no user data.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from observability import get_logger

from app.api.v1.routers.langgraph import _build_context
from app.mcp.session import McpSession, McpSessionStore, McpSessionUnavailableError
from app.services.okta_agent_delegation import ACCESS_TOKEN_TYPE, AgentDelegationError
from app.services.session import AgentAuthError, hydrate_agent_auth
from app.services.sts_token_exchange import run_sts_exchange

if TYPE_CHECKING:
    from mcp.server.auth.provider import AccessToken

    from app.mcp.services import McpServices

logger = get_logger(__name__)

# An agent run can outlive the agent token. Mint a new one when less remains.
_AGENT_TOKEN_MIN_SECONDS = 600
# Reuse the connector ref while it lives this long; the agent re-exchanges it later if needed.
_REF_ID_MIN_SECONDS = 300


class CallerNotReady(Exception):
    """The caller is authenticated but Dex cannot act for them yet.

    ``user_message`` is safe to return to the MCP host.
    """

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message


@dataclass(frozen=True)
class McpCaller:
    user_sub: str
    access_token: str
    context: dict[str, Any]


def _sign_in_message(services: McpServices) -> str:
    return (
        "You need to sign in to Dex once before you can use it here. "
        f"Open {services.settings.frontend_url}, sign in, then ask again."
    )


async def resolve_caller(services: McpServices, token: AccessToken) -> McpCaller:
    """Return fresh credentials to run Dex as the token's user.

    Raises:
        CallerNotReady: Dex cannot act for this user yet.
    """
    user_sub = str(token.subject)
    via = (token.claims or {}).get("via")
    if via == "xaa" and services.settings.mcp_xaa_delegation_active:
        return await _resolve_xaa_caller(services, token)
    return await _resolve_web_caller(services, user_sub)


async def _resolve_web_caller(services: McpServices, user_sub: str) -> McpCaller:
    user_record = await services.auth_store.users.get(user_sub)
    if not user_record:
        logger.info("MCP caller has no Dex user record", user_sub=user_sub[:8])
        raise CallerNotReady(_sign_in_message(services))

    try:
        access_token = await hydrate_agent_auth(
            user_sub=user_sub,
            user_record=user_record,
            auth_store=services.auth_store,
            okta_auth=services.okta_auth,
            delegation=services.delegation,
            registry=services.registry,
            settings=services.settings,
            redis_client=services.redis,
        )
    except AgentAuthError as exc:
        if exc.needs_relogin:
            raise CallerNotReady(_sign_in_message(services)) from exc
        raise CallerNotReady(exc.user_message) from exc

    return McpCaller(
        user_sub=user_sub,
        access_token=access_token,
        context=_build_context(user_record),
    )


def mcp_session_store(services: McpServices) -> McpSessionStore:
    return McpSessionStore(services.async_redis, services.settings.token_secret)


async def _resolve_xaa_caller(services: McpServices, token: AccessToken) -> McpCaller:
    user_sub = str(token.subject)
    email = str((token.claims or {}).get("email") or "")
    store = mcp_session_store(services)
    try:
        session = await store.get(user_sub)
    except McpSessionUnavailableError as exc:
        logger.error("MCP session store unavailable", user_sub=user_sub[:8])
        raise CallerNotReady("Dex is unavailable right now. Try again shortly.") from exc

    # The newest XAA token is the subject, so a revoked gateway connection
    # stops Dex at the next call.
    now = int(time.time())
    if session is None or session.xaa_token != token.token:
        session = McpSession(
            user_sub=user_sub,
            xaa_token=token.token,
            xaa_expires_at=int(token.expires_at or now),
            email=email or (session.email if session else ""),
        )

    if session.agent_expires_at - now < _AGENT_TOKEN_MIN_SECONDS:
        try:
            agent_token, claims = await services.delegation.mint_agent_token(
                user_sub=user_sub, xaa_subject=session.xaa_token,
            )
        except AgentDelegationError as exc:
            logger.warning("MCP agent token mint failed", user_sub=user_sub[:8], reason=str(exc))
            raise CallerNotReady("Dex could not act for you. Ask your admin to check Dex access.") from exc
        session.agent_token = agent_token
        session.agent_expires_at = int(claims["exp"])

    ref_ttl = services.auth_store.connector_refs.ttl(session.ref_id) if session.ref_id else None
    if ref_ttl is None or ref_ttl < _REF_ID_MIN_SECONDS:
        session.ref_id = await _connector_ref_id(services, session)
    # The broker accepts the agent token only through its binding, so a failed write stops the run.
    try:
        await store.put(session)
        await store.bind_agent_token(session)
    except McpSessionUnavailableError as exc:
        logger.error("MCP session not saved", user_sub=user_sub[:8])
        raise CallerNotReady("Dex is unavailable right now. Try again shortly.") from exc

    record = await _user_record(services, user_sub, session.email)
    record["token_ref_id"] = session.ref_id
    return McpCaller(
        user_sub=user_sub,
        access_token=session.agent_token,
        context=_build_context(record),
    )


async def _user_record(services: McpServices, user_sub: str, email: str) -> dict[str, Any]:
    """Profile for the run. Use the web profile when the user has one; it is never written."""
    record = await services.auth_store.users.get(user_sub)
    user = dict((record or {}).get("user") or {})
    user["sub"] = user_sub
    user["email"] = user.get("email") or email
    return {"user": user}


async def _connector_ref_id(services: McpServices, session: McpSession) -> str:
    """Run connector STS with the XAA token as the subject. Failures degrade to no connectors."""
    if not services.settings.connector_sts_via_agent:
        return ""
    try:
        _, ref_id, interaction_uris = await run_sts_exchange(
            session.xaa_token,
            {"sub": session.user_sub, "email": session.email},
            services.registry,
            services.auth_store.connector_refs,
            services.settings,
            client=services.delegation.sts_client(subject_token_type=ACCESS_TOKEN_TYPE),
        )
    except Exception as exc:
        logger.error("MCP connector STS failed", user_sub=session.user_sub[:8], error=str(exc))
        return ""
    if interaction_uris:
        logger.info(
            "MCP connector STS needs user consent",
            user_sub=session.user_sub[:8],
            connectors=sorted(interaction_uris),
        )
    return ref_id
