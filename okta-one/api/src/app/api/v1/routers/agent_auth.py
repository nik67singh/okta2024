"""Experimental agent login: sign in with the Dex agent client alone.

The standard web login signs in to the okta-one app first and then runs a
silent Dex step. This flow skips the okta-one app: the browser signs in to the
Dex agent client (``OKTA_AGENT_CLIENT_ID``) directly, and the api keeps Dex's
ID, access, and refresh tokens. LangGraph calls for these users carry Dex's
access token (see ``AuthHydrationMiddleware``).

On when ``AGENT_AUTH_REDIRECT_URI`` is set and agent delegation is enabled;
both routes return 404 otherwise. Scope is
the chat run plus the routes Studio's eval api calls (see ``_AGENT_ROUTES``
in ``auth_hydration``): agent-login records have no okta-one ``id_token`` or
``refresh_token``, so anything that needs those (legacy connector STS,
okta-one token refresh) is not supported.
"""

from __future__ import annotations

import hashlib
import hmac
import urllib.parse
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse as HTTPRedirect
from observability import get_logger

from app.api.v1.dependencies import (
    get_auth_store,
    get_okta_agent_delegation,
    get_okta_auth,
    get_settings_dep,
)
from app.api.v1.schemas import ErrorResponse
from app.core.config import Settings
from app.services.auth_store import (
    AuthStore,
    RefreshTemporarilyFailedError,
    RefreshTokenInvalidError,
    TokenStoreUnavailableError,
    UserStoreUnavailableError,
)
from app.services.okta_agent_delegation import AgentDelegationError, OktaAgentDelegation
from app.services.okta_auth import OktaAuth, browser_bound_nonce
from app.services.session import create_session

logger = get_logger(__name__)

router = APIRouter()

AUTH_APP_AGENT = "agent"
# The profile scopes give the Dex ID token the claims chat personalizes with.
AGENT_LOGIN_SCOPES = ["openid", "profile", "email", "offline_access"]
STATE_TTL_SECONDS = 600
AGENT_LOGIN_PROMPTS = {"auto", "none", "login"}

# Login-CSRF guard. The callback is public and signs in whichever browser
# presents a valid state, so the state's nonce is bound to a secret that only
# the starting browser's cookie holds (host-only, path-scoped to these routes).
BINDING_COOKIE = "okta1_agent_login"
BINDING_PATH = "/api/v1/auth/agent"


def binding_cookie_name(state: str) -> str:
    """The binding cookie of one login, named after a digest of its state.

    One cookie per login, so two tabs that start a login at the same time do
    not overwrite each other's binding. The state itself is not exposed in the
    name. Each cookie lives at most STATE_TTL_SECONDS and is cleared by its
    own callback.
    """
    digest = hashlib.sha256(state.encode()).hexdigest()[:16]
    return f"{BINDING_COOKIE}_{digest}"


def _require_enabled(settings: Settings, agent_delegation: OktaAgentDelegation) -> None:
    if not settings.agent_auth_enabled or not agent_delegation.enabled:
        raise HTTPException(status_code=404, detail="Not Found")


def _is_relative_path(path: str) -> bool:
    return path.startswith("/") and not path.startswith("//") and "\\" not in path


def _safe_next(next_path: str) -> str:
    """Only same-site relative paths; anything else lands on the frontend root."""
    return next_path if _is_relative_path(next_path) else "/"


def _client_return_url(client: str, return_to: str, settings: Settings) -> str:
    """Resolve a registered client's ``return_to`` to an absolute URL, or 400.

    A relative path resolves against the client's first origin; an absolute
    URL must be on one of its origins exactly.
    """
    config = settings.agent_auth_clients.get(client)
    if not config:
        raise HTTPException(status_code=400, detail="Unknown client")
    origins: list[str] = config["origins"]
    if _is_relative_path(return_to):
        return f"{origins[0]}{return_to}"
    parsed = urllib.parse.urlsplit(return_to)
    if f"{parsed.scheme}://{parsed.netloc}" in origins and "\\" not in return_to:
        return return_to
    raise HTTPException(status_code=400, detail="return_to is not allowed for this client")


def _with_result(url: str, outcome: str, reason: str = "") -> str:
    """Append the ``okta_one`` result a client app reads (see Studio's connect flow)."""
    parts = urllib.parse.urlsplit(url)
    query = [
        (key, value)
        for key, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        if key not in {"okta_one", "okta_one_reason"}
    ]
    query.append(("okta_one", outcome))
    if reason:
        query.append(("okta_one_reason", reason))
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


@router.get(
    "/auth/agent/login",
    summary="Start an experimental agent login",
    description=(
        "Redirects the browser to Okta's authorize endpoint for the Dex agent "
        "client, with no okta-one app login. No ``prompt`` is sent, so Okta's "
        "sign-on policy decides whether to show its sign-in page. Returns 404 "
        "unless AGENT_AUTH_REDIRECT_URI is set and agent delegation is on."
    ),
    response_class=HTTPRedirect,
    status_code=302,
    responses={404: {"model": ErrorResponse, "description": "Agent login is off"}},
)
def agent_login(
    next: str = "/",
    client: str = "",
    return_to: str = "/",
    prompt: str = "auto",
    okta_auth: OktaAuth = Depends(get_okta_auth),
    agent_delegation: OktaAgentDelegation = Depends(get_okta_agent_delegation),
    auth_store: AuthStore = Depends(get_auth_store),
    settings: Settings = Depends(get_settings_dep),
) -> HTTPRedirect:
    _require_enabled(settings, agent_delegation)
    if prompt not in AGENT_LOGIN_PROMPTS:
        raise HTTPException(status_code=400, detail="Unsupported prompt value")

    auth_state, binding = okta_auth.generate_browser_bound_auth_state()
    auth_state["app"] = AUTH_APP_AGENT
    if client:
        # A registered app (e.g. Studio): it gets the browser back with an
        # okta_one result. The destination is fixed here, server-side.
        auth_state["agent_client"] = client
        auth_state["return_url"] = _client_return_url(client, return_to, settings)
    else:
        auth_state["next"] = _safe_next(next)
    auth_store.oauth_states.store(auth_state, ttl_seconds=STATE_TTL_SECONDS)

    url = agent_delegation.get_authorization_url(
        auth_state,
        redirect_uri=settings.agent_auth_redirect_uri,
        # "auto" sends no prompt, so Okta's sign-on policy decides.
        prompt=None if prompt == "auto" else prompt,
        scopes=AGENT_LOGIN_SCOPES,
    )
    response = HTTPRedirect(url=url, status_code=302)
    response.set_cookie(
        binding_cookie_name(auth_state["state"]),
        binding,
        max_age=STATE_TTL_SECONDS,
        path=BINDING_PATH,
        secure=True,
        httponly=True,
        samesite="lax",
    )
    return response


@router.get(
    "/auth/agent/callback",
    summary="Finish an experimental agent login",
    description=(
        "Okta redirects here after the agent login. Checks the browser "
        "binding, exchanges the code for Dex's tokens, saves the user record, "
        "sets the okta-one session cookie, and redirects to the frontend."
    ),
    response_class=HTTPRedirect,
    status_code=302,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid state, binding, or Okta error"},
        404: {"model": ErrorResponse, "description": "Agent login is off"},
    },
)
async def agent_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    agent_delegation: OktaAgentDelegation = Depends(get_okta_agent_delegation),
    auth_store: AuthStore = Depends(get_auth_store),
    okta_auth: OktaAuth = Depends(get_okta_auth),
    settings: Settings = Depends(get_settings_dep),
) -> HTTPRedirect:
    _require_enabled(settings, agent_delegation)
    auth_state = auth_store.oauth_states.pop(state) if state else None
    client_return_url = auth_state.get("return_url") if auth_state else None
    if not auth_state or auth_state.get("app") != AUTH_APP_AGENT:
        if error:
            logger.info("Agent login returned an Okta error", error=error)
            raise HTTPException(status_code=400, detail=f"Okta returned {error}")
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state")
    if client_return_url and not _client_return_still_allowed(auth_state, settings):
        # The client or origin was removed from the registry since login started.
        raise HTTPException(status_code=400, detail="return_to is no longer allowed for this client")

    binding_cookie = binding_cookie_name(state)
    binding = request.cookies.get(binding_cookie, "")
    if not binding or not hmac.compare_digest(
        browser_bound_nonce(binding).encode(), str(auth_state.get("nonce", "")).encode(),
    ):
        # Never redirect here, even for an Okta error: this browser did not
        # start the login, and redirecting would clear its own binding cookie.
        logger.warning("Agent-login callback rejected — browser binding missing or mismatched")
        raise HTTPException(status_code=400, detail="Login was not started in this browser")

    if error:
        # e.g. access_denied when the user is not assigned to the Dex agent.
        logger.info("Agent login returned an Okta error", error=error)
        if client_return_url:
            # Okta error codes are short tokens; anything else is reported generically.
            reason = error if error.replace("_", "").isalnum() and len(error) <= 64 else "okta_error"
            return _client_result(client_return_url, binding_cookie, "error", reason)
        raise HTTPException(status_code=400, detail=f"Okta returned {error}")

    if not code:
        if client_return_url:
            return _client_result(client_return_url, binding_cookie, "error", "missing_code")
        raise HTTPException(status_code=400, detail="Missing authorization code")

    try:
        claims, agent_fields = await agent_delegation.complete_agent_login(
            code=code,
            auth_state=auth_state,
            redirect_uri=settings.agent_auth_redirect_uri,
        )
    except AgentDelegationError as exc:
        if client_return_url:
            logger.warning("Agent login exchange failed", error=str(exc))
            return _client_result(client_return_url, binding_cookie, "error", "login_failed")
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    user_sub = str(claims.get("sub", ""))
    user_record: dict[str, Any] = {
        "user": {
            "sub": user_sub,
            "email": claims.get("email", ""),
            "name": claims.get("name", ""),
            # Category-token checks match the token subject against these.
            "preferred_username": claims.get("preferred_username", ""),
        },
        "auth_mode": AUTH_APP_AGENT,
        # No connector STS in this flow: chat runs without connector tokens.
        "token_ref_id": "",
        "connector_statuses": {},
        "interaction_uris": {},
        "last_login": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **agent_fields,
    }
    try:
        await _save_user_record(auth_store, user_sub, user_record, agent_fields, okta_auth)
    except (UserStoreUnavailableError, TokenStoreUnavailableError) as exc:
        logger.error("Could not persist agent-login user record", user_sub=user_sub[:8], error=str(exc))
        raise HTTPException(status_code=503, detail="Could not persist user record") from exc

    logger.info("Agent login completed", user_sub=user_sub[:8])
    if client_return_url:
        response = _client_result(client_return_url, binding_cookie, "connected")
    else:
        response = HTTPRedirect(
            url=f"{settings.frontend_url.rstrip('/')}{auth_state.get('next') or '/'}",
            status_code=302,
        )
        _clear_binding(response, binding_cookie)
    create_session(request.app.state.redis, settings, response, {"user_sub": user_sub})
    return response


async def _save_user_record(
    auth_store: AuthStore,
    user_sub: str,
    user_record: dict[str, Any],
    agent_fields: dict[str, Any],
    okta_auth: OktaAuth,
) -> None:
    """Save the agent-login record, or reuse the user's standard web record.

    Every session of a user reads the same record. A standard (Okta One Web)
    record supports every route, so the new session reuses it with this
    login's Dex tokens merged in. Replacing it would strip the okta-one app
    tokens and connectors from the user's other sessions. A standard record
    whose okta-one refresh token Okta rejects is replaced.
    """
    existing = await auth_store.users.get(user_sub) or {}
    # Store this login's Dex tokens in a reused record: its own may be missing
    # (its Dex step never completed) or no longer refresh, and only the Dex
    # fields change. merge() is False when the record was deleted (e.g. a
    # logout) after the read.
    if (
        existing
        and existing.get("auth_mode") != AUTH_APP_AGENT
        and await _okta_one_tokens_refresh(auth_store, user_sub, existing, okta_auth)
        and await auth_store.users.merge(user_sub, agent_fields)
    ):
        return
    await auth_store.users.upsert(user_sub, user_record)


async def _okta_one_tokens_refresh(
    auth_store: AuthStore,
    user_sub: str,
    record: dict[str, Any],
    okta_auth: OktaAuth,
) -> bool:
    """False only when the standard record's okta-one tokens are proven dead.

    A reused record goes down the standard path, which needs this refresh on
    every request. A record whose refresh token Okta rejects (revoked, expired,
    or issued to another okta-one client), or that has none or cannot decrypt
    it, would fail every route, and its web sessions are already broken, so
    the agent login replaces it instead.

    A temporary failure (Okta unreachable, a 5xx, an unusable response) proves
    nothing, so the record is kept: replacing it would strip a working web
    login's tokens and connectors. Its Dex tokens are still merged in.
    """
    try:
        await auth_store.okta_tokens.ensure_fresh(user_sub, record, okta_auth)
    except RefreshTemporarilyFailedError as exc:
        logger.warning(
            "Keeping a standard record whose okta-one refresh failed temporarily",
            user_sub=user_sub[:8],
            reason=str(exc),
        )
        return True
    except RefreshTokenInvalidError as exc:
        logger.info(
            "Replacing a standard record whose okta-one refresh fails",
            user_sub=user_sub[:8],
            reason=str(exc),
        )
        return False
    return True


def _clear_binding(response: HTTPRedirect, cookie_name: str) -> None:
    response.delete_cookie(
        cookie_name, path=BINDING_PATH, secure=True, httponly=True, samesite="lax",
    )


def _client_result(return_url: str, cookie_name: str, outcome: str, reason: str = "") -> HTTPRedirect:
    response = HTTPRedirect(url=_with_result(return_url, outcome, reason), status_code=302)
    _clear_binding(response, cookie_name)
    return response


def _client_return_still_allowed(auth_state: dict[str, Any], settings: Settings) -> bool:
    try:
        _client_return_url(
            str(auth_state.get("agent_client", "")),
            str(auth_state.get("return_url", "")),
            settings,
        )
    except HTTPException:
        return False
    return True
