"""Session management — create, read, update, delete cookie pointers in Redis.

Data classification: Okta Restricted — Okta Data Classification and Handling
Standard. Session records and the HMAC-signed session cookie are session
material (and the session references encrypted Okta tokens), which are
canonical Restricted examples.
"""

from __future__ import annotations

import json
import uuid
from typing import TYPE_CHECKING, Any

import redis as _redis
from observability import get_logger

from app.core.crypto import decrypt_token, sign_session_cookie
from app.services.auth_store import (
    RefreshTokenInvalidError,
    TokenStoreUnavailableError,
    UserStoreUnavailableError,
)
from app.services.okta_agent_delegation import AgentDelegationError
from app.services.sts_token_exchange import STSClient, run_sts_exchange

if TYPE_CHECKING:
    from fastapi import Request, Response

    from app.core.config import Settings
    from app.services.auth_store import AuthStore, TokenStore, UserStore
    from app.services.okta_agent_delegation import OktaAgentDelegation

logger = get_logger(__name__)

# Redis key prefix
SESSION_PREFIX = "okta1:session:"

# Single cookie — HMAC-signed, carries session_id only.
COOKIE_NAME = "okta1_session"


def _session_pointer(data: dict[str, Any]) -> dict[str, str]:
    """Normalize session payloads to the pointer-only shape."""
    user_sub = data.get("user_sub") or (data.get("user") or {}).get("sub")
    if not user_sub:
        raise ValueError("Session data must include user_sub")
    return {"user_sub": user_sub}


def session_ttl(settings: Settings) -> int:
    """Return session TTL in seconds."""
    return settings.session_ttl_seconds


def set_session_cookie(
    response: Response,
    settings: Settings,
    session_id: str,
) -> None:
    """Set the single HMAC-signed session cookie.

    The cookie value is ``<base64-payload>.<hmac-hex>`` where the payload
    contains only ``{"sid": session_id}``. Shared credentials live in the
    user record, not the cookie session pointer.

    ``secure=True`` is unconditional. Modern browsers treat ``http://localhost``
    as a secure context so the cookie still works in dev; any non-localhost
    HTTP deployment is insecure anyway and should be rejected early.

    ``domain`` is set from ``settings.cookie_domain`` so the session cookie
    issued at the frontend host (e.g. ``one.dev.atko.ai``) also reaches the
    api at the sibling subdomain ``api.one.dev.atko.ai``. Without this,
    cross-subdomain navigation re-initiates OAuth even with a valid session.
    Empty string → fall back to host-only (FastAPI omits the Domain attribute).
    """
    signed = sign_session_cookie(session_id, settings.session_secret)
    cookie_kwargs: dict[str, Any] = dict(
        key=COOKIE_NAME,
        value=signed,
        httponly=True,
        samesite="lax",
        secure=True,
        max_age=session_ttl(settings),
        path="/",
    )
    if settings.cookie_domain:
        cookie_kwargs["domain"] = settings.cookie_domain
    response.set_cookie(**cookie_kwargs)


def create_session(
    redis_client: _redis.Redis,
    settings: Settings,
    response: Response,
    data: dict,
) -> str:
    """Create a new slim session pointer in Redis and set the cookie."""
    payload = _session_pointer(data)
    session_id = str(uuid.uuid4())
    key = f"{SESSION_PREFIX}{session_id}"
    ttl = session_ttl(settings)
    redis_client.setex(key, ttl, json.dumps(payload))

    set_session_cookie(response, settings, session_id)

    logger.info("Session created", session_id=session_id[:8])
    return session_id


def update_session(
    redis_client: _redis.Redis,
    settings: Settings,
    session_id: str,
    data: dict,
) -> None:
    """Rewrite an existing session key with the slim pointer shape."""
    if not session_id:
        return
    payload = _session_pointer(data)
    key = f"{SESSION_PREFIX}{session_id}"
    redis_client.setex(key, session_ttl(settings), json.dumps(payload))


def touch_session(
    redis_client: _redis.Redis,
    settings: Settings,
    session_id: str,
) -> None:
    """Slide an existing session pointer TTL."""
    if session_id:
        redis_client.expire(f"{SESSION_PREFIX}{session_id}", session_ttl(settings))


def delete_session(
    redis_client: _redis.Redis,
    settings: Settings,
    session_id: str | None,
    response: Response,
) -> None:
    """Delete session from Redis and clear cookie.

    The ``secure``/``httponly``/``samesite``/``domain`` attributes on the
    clear header must match the ones on the original Set-Cookie so browsers
    honour the delete. Omitting any of them can silently no-op the clear in
    some browsers — particularly if the original Set-Cookie carried a
    ``Domain=`` and the clear doesn't, the browser treats them as different
    cookies and leaves the original in place.

    When ``settings.cookie_domain`` is set, we ALSO emit a host-only clear
    header (no Domain attribute). Reason: any user who logged in before the
    ``COOKIE_DOMAIN`` setting was added has a host-only cookie sitting in
    their browser, and the domain-scoped clear above won't match it. The
    leftover host-only cookie causes a frontend login/logout redirect loop
    because the browser keeps sending it, the api keeps rejecting it as a
    stale session, and the frontend keeps round-tripping ``/login`` ↔
    ``/logout``. Sending two Set-Cookie clear headers covers both shapes.
    Safe to keep permanently — once all old host-only cookies have been
    cleared from the wild, the second header is a no-op.
    """
    if session_id:
        redis_client.delete(f"{SESSION_PREFIX}{session_id}")
        logger.info("session_deleted", session_id=session_id[:8])

    # Single source of truth for the clear-cookie attributes. When
    # COOKIE_DOMAIN is set we emit two clear headers — one domain-scoped and
    # one host-only — both built from this base, so they can't drift. See
    # docstring above for why both shapes need clearing.
    base_clear_kwargs: dict[str, Any] = dict(
        key=COOKIE_NAME,
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )
    if settings.cookie_domain:
        response.delete_cookie(**base_clear_kwargs, domain=settings.cookie_domain)
        response.delete_cookie(**base_clear_kwargs)  # legacy host-only
    else:
        response.delete_cookie(**base_clear_kwargs)


def get_session_by_id(
    redis_client: _redis.Redis,
    session_id: str,
) -> dict | None:
    """Look up a session by its ID and return the pointer shape."""
    key = f"{SESSION_PREFIX}{session_id}"
    raw = redis_client.get(key)
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    try:
        return _session_pointer(parsed)
    except ValueError:
        return None


class RefIdRefreshError(Exception):
    """Raised when the proactive ref_id refresh cannot produce a fresh ref_id.

    The router layer catches this and responds with a fixed, user-facing 401
    message — do not surface the inner exception's string to end users, as
    it may carry internals (decryption errors, STS error codes, etc.).
    """


async def _merge_connector_state(
    user_store: UserStore,
    *,
    user_sub: str,
    session_id: str,
    session_data: dict[str, Any],
    fields: dict[str, Any],
) -> None:
    """Apply refreshed connector fields to the session and merge them into Redis.

    A persist failure does not fail the turn. The STS exchange succeeded and
    the in-memory session already holds the new state, so the stream can
    continue. The next turn tries the refresh again.
    """
    session_data.update(fields)
    try:
        merged = await user_store.merge(user_sub, fields)
    except UserStoreUnavailableError as exc:
        logger.error(
            "refresh_ref_id_if_stale: could not persist refreshed connector state",
            session_id=session_id[:8],
            error=str(exc),
        )
        return
    if not merged:
        logger.info(
            "refresh_ref_id_if_stale: refreshed connector state not persisted; user record was deleted",
            session_id=session_id[:8],
        )


async def refresh_ref_id_if_stale(
    redis_client: _redis.Redis,
    session_id: str,
    session_data: dict[str, Any],
    token_store: "TokenStore",
    registry: Any,
    settings: "Settings",
    buffer_seconds: int,
    user_store: "UserStore" | None = None,
    user_sub: str | None = None,
    delegation: "OktaAgentDelegation" | None = None,
) -> str:
    """Return a ref_id guaranteed to live at least ``buffer_seconds`` more.

    Checks the Redis TTL on the session's current ``token_ref_id``. If the
    remaining TTL is below the buffer (or the ref_id is gone entirely), runs
    a fresh STS exchange, persists the new tokens to the shared user record,
    updates the in-memory session view, and returns the new ref_id.

    If the ref_id is already fresh enough, it is returned unchanged without
    any side effects.

    Raises
    ------
    RefIdRefreshError
        Session can't be refreshed — e.g. it has no ``token_ref_id``, the
        encrypted ``id_token`` is missing or undecryptable, or the STS
        exchange failed / produced no ref_id. The caller should respond with
        a user-friendly "please sign in again" message.
    """
    current_ref_id = session_data.get("token_ref_id", "")
    ttl: int | None = None
    if not current_ref_id:
        # token_ref_id is empty. If no connector is marked as connected, the
        # user genuinely has no apps linked and there is nothing to refresh.
        # Otherwise the session is out of sync (e.g. a connector was linked
        # after login but the session's ref_id never got populated) — fall
        # through to run STS exchange and heal it.
        connector_statuses = session_data.get("connector_statuses", {}) or {}
        has_connected = any(
            (s or {}).get("connected") for s in connector_statuses.values()
        )
        if not has_connected:
            logger.debug("refresh_ref_id_if_stale: no token_ref_id — user has no connectors linked")
            return ""
        logger.info(
            "refresh_ref_id_if_stale: token_ref_id missing but connectors are linked — populating via STS",
            session_id=session_id[:8],
        )
    else:
        # Fast path: ref_id is fresh enough, nothing to do.
        ttl = token_store.ttl(current_ref_id)
        if ttl is not None and ttl > buffer_seconds:
            return current_ref_id

    if user_store is None or not user_sub:
        logger.error(
            "refresh_ref_id_if_stale: missing user record context",
            session_id=session_id[:8],
        )
        raise RefIdRefreshError("User record unavailable during refresh")

    sts_client: STSClient | None = None
    if settings.connector_sts_via_agent:
        # Connector STS runs as Dex: the subject is Dex's own ID token.
        if delegation is None or not delegation.connector_sts_enabled:
            logger.error(
                "refresh_ref_id_if_stale: connector STS via agent needs agent delegation",
                session_id=session_id[:8],
            )
            raise RefIdRefreshError("Agent delegation unavailable for connector STS")
        try:
            id_token, sts_client = await delegation.connector_sts_subject(
                user_sub=user_sub,
                user_record=session_data,
                user_store=user_store,
            )
        except (AgentDelegationError, UserStoreUnavailableError) as exc:
            # UserStoreUnavailableError: ensure_agent_id_token persists a
            # refreshed Dex token. Either way callers expect RefIdRefreshError,
            # which degrades to the existing ref_id instead of a 500.
            logger.warning(
                "refresh_ref_id_if_stale: Dex ID token unavailable",
                session_id=session_id[:8],
                error=str(exc),
            )
            raise RefIdRefreshError("Dex authorization unavailable") from exc
    else:
        # Need to refresh — decrypt the session's id_token and re-run STS.
        encrypted_id_token = session_data.get("id_token")
        if not encrypted_id_token:
            logger.warning(
                "refresh_ref_id_if_stale: session has no id_token",
                session_id=session_id[:8],
            )
            raise RefIdRefreshError("Session has no id_token")

        try:
            id_token = decrypt_token(encrypted_id_token, settings.token_secret)
        except ValueError as exc:
            logger.error(
                "refresh_ref_id_if_stale: id_token decrypt failed",
                session_id=session_id[:8],
                error=str(exc),
            )
            raise RefIdRefreshError("Could not decrypt session id_token") from exc

    user = session_data.get("user", {}) or {}
    try:
        connector_statuses, new_ref_id, interaction_uris = await run_sts_exchange(
            id_token, user, registry, token_store, settings, client=sts_client,
        )
    except Exception as exc:
        logger.error(
            "refresh_ref_id_if_stale: STS exchange raised",
            session_id=session_id[:8],
            error=str(exc),
        )
        # Graceful degradation: if the existing ref_id is still alive, let
        # the stream proceed rather than hard-blocking with 401. The token
        # will expire naturally; the next turn will retry the refresh.
        if current_ref_id and ttl is not None and ttl > 0:
            logger.warning(
                "refresh_ref_id_if_stale: STS failed — using expiring ref_id as fallback",
                session_id=session_id[:8],
                remaining_ttl=ttl,
            )
            return current_ref_id
        raise RefIdRefreshError("STS exchange failed during refresh") from exc

    if not new_ref_id:
        # STS produced no ref_id. Three sub-cases:
        #   1. Okta returned interaction_uris for one or more connectors → the
        #      user just needs to re-consent. This is recoverable: flip the
        #      session to "connectors need reconnect" state so /auth/me surfaces
        #      the Connect banner, and return "" so the current stream proceeds
        #      without a ref_id. Non-connector queries (HR, T&E RAG, general
        #      knowledge) still work; connector-backed tools degrade gracefully.
        #   2. STS returned nothing and the current ref_id is still live →
        #      fall back to the existing ref_id rather than hard-blocking. The
        #      agent may already have valid tokens and can still call connectors.
        #   3. No interaction_uris and no usable ref_id → real failure → raise
        #      so the router 401s and the user is prompted to sign in again.
        if interaction_uris:
            logger.info(
                "refresh_ref_id_if_stale: no ref_id but interaction_uris present — "
                "flipping connectors to needs-reconnect and proceeding without ref_id",
                session_id=session_id[:8],
                connectors_needing_consent=list(interaction_uris.keys()),
            )
            await _merge_connector_state(
                user_store,
                user_sub=user_sub,
                session_id=session_id,
                session_data=session_data,
                fields={
                    "token_ref_id": "",
                    "connector_statuses": {
                        cid: {"connected": s.connected, "error": s.error, "user_info": s.user_info}
                        for cid, s in connector_statuses.items()
                    },
                    "interaction_uris": interaction_uris,
                },
            )
            return ""

        if current_ref_id and ttl is not None and ttl > 0:
            logger.warning(
                "refresh_ref_id_if_stale: STS returned no ref_id — using expiring ref_id as fallback",
                session_id=session_id[:8],
                remaining_ttl=ttl,
            )
            return current_ref_id

        logger.warning(
            "refresh_ref_id_if_stale: STS exchange produced no ref_id",
            session_id=session_id[:8],
        )
        raise RefIdRefreshError("STS exchange returned no ref_id")

    await _merge_connector_state(
        user_store,
        user_sub=user_sub,
        session_id=session_id,
        session_data=session_data,
        fields={
            "connector_statuses": {
                cid: {"connected": s.connected, "error": s.error, "user_info": s.user_info}
                for cid, s in connector_statuses.items()
            },
            "interaction_uris": interaction_uris,
            "token_ref_id": new_ref_id,
        },
    )

    logger.info(
        "Proactively refreshed ref_id before agent handoff",
        session_id=session_id[:8],
        old_ref_id=current_ref_id[:8],
        new_ref_id=new_ref_id[:8],
        ttl_at_check=ttl,
    )
    return new_ref_id


class AgentAuthError(Exception):
    """Auth preconditions failed. ``user_message`` is safe to show an end user."""

    def __init__(self, user_message: str, *, needs_relogin: bool = False) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.needs_relogin = needs_relogin


async def hydrate_agent_auth(
    *,
    user_sub: str,
    user_record: dict[str, Any],
    auth_store: AuthStore,
    okta_auth: Any,
    delegation: OktaAgentDelegation,
    registry: Any,
    settings: Settings,
    redis_client: _redis.Redis,
    session_id: str = "",
) -> str:
    """Validate the caller's Okta credentials and return a fresh access token.

    The non-HTTP equivalent of ``AuthHydrationMiddleware``, for channels that
    never traverse the ASGI chain (Slack arrives over a Socket Mode WebSocket).
    The middleware runs the same three checks but gates each on the request path;
    here all three always run, since a channel message always invokes the graph.
    Any check added to one must be added to the other.

    Mutates ``user_record`` in place when a refresh rotates tokens, matching what
    the middleware path does.

    Raises:
        AgentAuthError: the user must re-authenticate, or the token store is down.
    """
    # 1. Access token — refreshes from the stored refresh_token when stale.
    try:
        access_token = await auth_store.okta_tokens.ensure_fresh(
            user_sub, user_record, okta_auth,
        )
    except RefreshTokenInvalidError as exc:
        logger.info(
            "Agent auth blocked — refresh_token invalid",
            user_sub=user_sub[:8],
            reason=str(exc),
        )
        raise AgentAuthError(
            "Your session has expired. Please sign in again to continue.",
            needs_relogin=True,
        ) from exc
    except TokenStoreUnavailableError as exc:
        logger.error(
            "Agent auth blocked — token store unavailable",
            user_sub=user_sub[:8],
            error=str(exc),
        )
        raise AgentAuthError(
            "I can't reach the credential store right now. Please try again shortly."
        ) from exc

    # 2. Dex-audience identity token. No-op when delegation is disabled, which is
    #    the case in prod today (AGENT_DELEGATION_ENABLED=false).
    if delegation.enabled:
        previous_agent_id_token = user_record.get("agent_id_token")
        try:
            await delegation.ensure_agent_id_token(
                user_sub=user_sub,
                user_record=user_record,
                user_store=auth_store.users,
            )
        except UserStoreUnavailableError as exc:
            # The refresh writes the new token into the record before it saves
            # the record. A changed token means only the save failed.
            if user_record.get("agent_id_token") == previous_agent_id_token:
                logger.error(
                    "Agent auth blocked — user store unavailable for Dex authorization",
                    user_sub=user_sub[:8],
                    error=str(exc),
                )
                raise AgentAuthError(
                    "I can't reach the credential store right now. Please try again shortly."
                ) from exc
            logger.error(
                "Could not persist refreshed Dex authorization — proceeding with the in-memory token",
                user_sub=user_sub[:8],
                error=str(exc),
            )
        except AgentDelegationError as exc:
            logger.info(
                "Agent auth blocked by Dex authorization",
                user_sub=user_sub[:8],
                reason=str(exc),
            )
            raise AgentAuthError(
                "Your access to Dex needs to be re-authorized. Please sign in again.",
                needs_relogin=True,
            ) from exc

    # 3. Connector ref_id — best-effort, mirroring the middleware. A failure here
    #    must not block the run: connector-backed tools degrade to
    #    "not connected" downstream, while everything else still works.
    try:
        await refresh_ref_id_if_stale(
            redis_client=redis_client,
            session_id=session_id,
            session_data=user_record,
            token_store=auth_store.connector_refs,
            registry=registry,
            settings=settings,
            buffer_seconds=settings.ref_id_refresh_buffer_seconds,
            user_store=auth_store.users,
            user_sub=user_sub,
            delegation=delegation,
        )
    except RefIdRefreshError as exc:
        logger.warning(
            "Proactive ref_id refresh failed — proceeding with existing ref_id",
            user_sub=user_sub[:8],
            reason=str(exc),
        )

    return access_token
