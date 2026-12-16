"""Auth router — Okta OIDC login, session management."""

from __future__ import annotations

import hmac
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from observability import bind_context, emit_counter, get_context_value, get_logger
from observability.client_context import normalize_client, normalize_traffic

from app.api.v1.dependencies import (
    get_auth_context,
    get_auth_store,
    get_okta_agent_delegation,
    get_okta_auth,
    get_registry,
    get_settings_dep,
)
from app.api.v1.schemas import (
    CallbackResponse,
    ErrorResponse,
    ExchangeCodeRequest,
    ExchangeCodeResponse,
    LogoutResponse,
    MeResponse,
    RedirectResponse,
    ResolveAgentTokenRequest,
    ResolveAgentTokenResponse,
    ResolveTokenRequest,
    ResolveTokenResponse,
)
from app.core.config import Settings
from app.core.crypto import decrypt_token, encrypt_token
from app.middleware.auth_adapters.base import AuthContext
from app.services.auth_store import AuthStore, TokenStoreUnavailableError, UserStoreUnavailableError
from app.services.connector_sts import resolve_connector_sts_subject
from app.services.okta_agent_delegation import (
    ACCESS_TOKEN_TYPE,
    AgentDelegationError,
    OktaAgentDelegation,
)
from app.services.okta_auth import OktaAuth, browser_bound_nonce
from app.services.session import create_session, delete_session
from app.services.sts_token_exchange import STS_CONSENT_REQUIRED, run_sts_exchange

logger = get_logger(__name__)

router = APIRouter()

AUTH_APP_WEB = "web"
AUTH_APP_CLI = "cli"
BROWSER_BINDING_HEADER = "X-Login-Binding"
# The agent mints a placeholder ref_id with this prefix when the run started
# without one. Keep it in sync with backend/agent/agent_core/graph/nodes/setup.py.
AGENT_PLACEHOLDER_REF_ID_PREFIX = "tmp-"


def _require_browser_binding(request: Request, auth_state: dict[str, Any]) -> None:
    """Reject a callback whose browser did not start this login.

    The nonce of a browser-bound state is the hash of a secret that only the
    initiating browser's cookie holds (relayed by the web app's server). Runs
    before the code exchange so a rejected callback never spends the code. A
    state that was not browser-bound (the CLI's) holds a random nonce, which no
    header can hash to, so it fails here without needing a separate marker.
    """
    binding = request.headers.get(BROWSER_BINDING_HEADER, "")
    expected = str(auth_state.get("nonce", ""))
    if not binding or not hmac.compare_digest(
        browser_bound_nonce(binding).encode(), expected.encode(),
    ):
        logger.warning("Login callback rejected — browser binding missing or mismatched")
        raise HTTPException(status_code=400, detail="Login was not started in this browser")


def _bind_login_tags(auth_state: dict[str, Any]) -> None:
    """Tag the rest of this request with the client that started the login.

    Login is a redirect flow: the callback is always called by the Okta One web
    app's server, so the request header says ``okta-one-web`` even for a login a
    Studio user started. ``/auth/login`` therefore stores the originating client
    in the OAuth state, and this binds it over the header-derived value. A stored
    value always wins, including the default ``unknown`` / ``organic`` that an
    unregistered one was normalized to. States with no stored value (a login
    started without the parameters, or an older in-flight one) keep the header's
    tags. The tags are advisory log labels, never used for authorization.
    """
    client = auth_state.get("client")
    traffic_type = auth_state.get("traffic_type")
    if client:
        bind_context(client=normalize_client(client))
    if traffic_type:
        bind_context(traffic_type=normalize_traffic(traffic_type))


def _login_tag_fields() -> dict[str, str]:
    """The request's current tags, for business-event payloads."""
    return {
        "client": normalize_client(get_context_value("client")),
        "traffic_type": normalize_traffic(get_context_value("traffic_type")),
    }


def _post_login_redirect(auth_state: dict[str, Any], settings: Settings) -> str:
    """Where the browser lands after login.

    Slack-initiated logins get a confirmation page instead of the dashboard, which
    is disorienting for someone who never opened the web app. Must stay
    same-origin: the frontend callback strips the host off this value
    (see frontend/src/app/api/auth/callback/route.ts), so a slack:// deep link
    cannot be used here.
    """
    if auth_state.get("slack_user_id"):
        return f"{settings.frontend_url}/slack/connected"
    return f"{settings.frontend_url}/"


async def _require_slack_owner_matches(
    request: Request,
    auth_state: dict[str, Any],
    okta_email: str,
    user_sub: str,
) -> None:
    """Refuse a Slack link unless the Okta user owns the Slack account.

    A link minted for one Slack account can be completed in anyone's browser,
    silently on their Okta SSO session, which would bind that Slack account to
    them. Slack profile emails are provisioned from Okta, so a mismatch means the
    person signing in is not the account's owner. Fails closed when either email
    is unavailable.

    Raised before the user record, session or binding is written. With
    delegation the binding is written in leg 2, which only this leg can start.
    """
    slack_user_id = str(auth_state.get("slack_user_id", ""))
    slack_client = getattr(request.app.state, "slack_client", None)
    slack_email = (
        await slack_client.get_user_email(user_id=slack_user_id) if slack_client else None
    )
    if slack_email and okta_email and slack_email.casefold() == okta_email.casefold():
        return
    logger.warning(
        "Rejected Slack link — Okta user does not own the Slack account",
        slack_user=slack_user_id[:12],
        user_sub=user_sub[:8],
        slack_email_found=bool(slack_email),
        okta_email_found=bool(okta_email),
    )
    emit_counter("SlackLinkRejected", dimensions={"reason": "email_mismatch"}, namespace="OktaOne/API")
    raise HTTPException(
        status_code=403,
        detail="This Slack account belongs to someone else. Sign in from your own Slack account.",
    )


async def _link_slack_identity(
    request: Request,
    auth_state: dict[str, Any],
    user_sub: str,
) -> None:
    """Bind the Slack user carried in ``auth_state`` to this Okta identity.

    No-op unless the login started from a Slack link prompt. Failures are logged,
    not raised — the login itself succeeded, and the user can retry the link from
    Slack rather than being shown an OAuth error.
    """
    slack_user_id = str(auth_state.get("slack_user_id", ""))
    if not slack_user_id or not user_sub:
        return
    # Re-checked here as well as at /auth/login: an auth_state minted while Slack
    # was enabled must not write a row after the flag is turned off.
    settings = getattr(request.app.state, "settings", None)
    if settings is None or not settings.slack_enabled:
        logger.warning("Skipped Slack identity link — SLACK_ENABLED is false")
        return
    slack_repo = getattr(request.app.state, "slack_repo", None)
    if slack_repo is None:
        logger.error(
            "Slack link requested but the Slack repository is unavailable",
            user_sub=user_sub[:8],
        )
        return
    try:
        await slack_repo.link_identity(
            enterprise_id=str(auth_state.get("slack_enterprise_id", "")),
            slack_user_id=slack_user_id,
            user_sub=user_sub,
        )
    except Exception as exc:
        logger.error(
            "Could not persist Slack identity link",
            user_sub=user_sub[:8],
            error=str(exc),
        )
        return

    # Flip the App Home tab to its signed-in state now, rather than leaving the
    # user looking at a "Sign in" button until they happen to reopen the tab.
    # Runs before the channel_id check below: a Home tab sign-in carries no
    # channel or thread, which is exactly the case that check returns on.
    # Best-effort for the same reason as the confirmation — the link is persisted.
    slack_home = getattr(request.app.state, "slack_home", None)
    if slack_home is not None:
        try:
            await slack_home.publish(
                enterprise_id=str(auth_state.get("slack_enterprise_id", "")),
                slack_user_id=slack_user_id,
            )
        except Exception as exc:
            logger.warning(
                "Could not refresh Slack App Home after linking",
                user_sub=user_sub[:8],
                error=str(exc),
            )

    # Confirm in Slack, where the user actually is. Without this they have to guess
    # that linking worked and message Dex again. Best-effort: the link is already
    # persisted, so a failed notification must not fail the login.
    channel_id = str(auth_state.get("slack_channel_id", ""))
    if not channel_id:
        return
    slack_client = getattr(request.app.state, "slack_client", None)
    if slack_client is None:
        return
    try:
        await slack_client.post_message(
            channel=channel_id,
            thread_ts=str(auth_state.get("slack_thread_ts", "")) or None,
            text=(
                "You're connected — your Okta account is linked. "
                "Ask me anything whenever you're ready."
            ),
        )
    except Exception as exc:
        logger.warning(
            "Could not post Slack link confirmation",
            user_sub=user_sub[:8],
            error=str(exc),
        )


def _resolve_redirect_uri(app: str, settings: Settings) -> str:
    """Return the server-owned redirect URI for a supported auth app."""
    if app == AUTH_APP_WEB:
        return settings.okta_redirect_uri
    if app == AUTH_APP_CLI:
        return settings.okta_redirect_cli_uri
    raise HTTPException(status_code=400, detail="Unsupported auth app")


def _redirect_uri_from_state(auth_state: dict[str, Any], settings: Settings) -> str:
    redirect_uri = auth_state.get("redirect_uri")
    if isinstance(redirect_uri, str) and redirect_uri:
        return redirect_uri

    app = auth_state.get("app", AUTH_APP_WEB)
    return _resolve_redirect_uri(app if isinstance(app, str) else AUTH_APP_WEB, settings)


def _serialize_connector_statuses(connector_statuses: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        connector_id: {
            "connected": status.connected,
            "error": status.error,
            "user_info": status.user_info,
        }
        for connector_id, status in connector_statuses.items()
    }


async def _run_connector_sts_as_agent(
    *,
    user_sub: str,
    user_record: dict[str, Any],
    agent_delegation: OktaAgentDelegation,
    auth_store: AuthStore,
    registry: Any,
    settings: Settings,
) -> None:
    """Populate connector state by running connector STS as Dex.

    Runs once Dex's ID token exists (after leg 2 of login). Failures are
    logged, not raised: login still succeeds and connectors show as not
    connected, matching the silent behaviour of the legacy leg-1 exchange.
    """
    try:
        id_token, sts_client = await agent_delegation.connector_sts_subject(
            user_sub=user_sub,
            user_record=user_record,
            user_store=auth_store.users,
        )
        connector_statuses, token_ref_id, interaction_uris = await run_sts_exchange(
            id_token, user_record.get("user", {}) or {}, registry,
            auth_store.connector_refs, settings, client=sts_client,
        )
    except Exception as exc:
        logger.error(
            "Connector STS as Dex failed at login",
            user_sub=user_sub[:8],
            error=str(exc),
        )
        return

    connector_fields = {
        "token_ref_id": token_ref_id,
        "connector_statuses": _serialize_connector_statuses(connector_statuses),
        "interaction_uris": interaction_uris,
    }
    user_record.update(connector_fields)
    try:
        merged = await auth_store.users.merge(user_sub, connector_fields)
    except UserStoreUnavailableError as exc:
        logger.error(
            "Could not persist connector state after Dex login",
            user_sub=user_sub[:8],
            error=str(exc),
        )
        return
    if not merged:
        logger.info("Connector state not persisted after Dex login; user record was deleted", user_sub=user_sub[:8])


async def _exchange_and_persist_login(
    *,
    code: str,
    code_verifier: str,
    expected_nonce: str,
    redirect_uri: str,
    okta_auth: OktaAuth,
    auth_store: AuthStore,
    registry: Any,
    settings: Settings,
) -> dict[str, Any]:
    """Exchange an auth code and persist the shared auth state for the user."""
    token_response = await okta_auth.exchange_code(code, code_verifier, redirect_uri)
    if not token_response:
        raise HTTPException(status_code=400, detail="Failed to exchange authorization code")

    id_token = token_response.get("id_token")
    if not id_token:
        raise HTTPException(status_code=400, detail="No id_token in token response")

    access_token = token_response.get("access_token")
    refresh_token_plain = token_response.get("refresh_token")
    try:
        expires_in = int(token_response.get("expires_in", 0))
    except (TypeError, ValueError):
        expires_in = 0

    if not refresh_token_plain:
        logger.warning(
            "Okta token response has no refresh_token — "
            "check that the Okta app has refresh_token grant enabled "
            "and offline_access scope is requested",
        )

    user = okta_auth.get_user_info(id_token, expected_nonce=expected_nonce)
    user_sub = user.get("sub", "")
    if not user_sub:
        raise HTTPException(status_code=400, detail="No user subject in id_token")

    logger.info(
        "user_authenticated",
        event_id=str(uuid.uuid4()),
        event_type="user_authenticated",
        event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        tags="business",
        payload={
            "user_sub": user_sub,
            **_login_tag_fields(),
        },
    )

    # ``upsert`` replaces the whole record, and this flow has no Dex leg, so the
    # existing record is read first and its Dex credentials carried over —
    # otherwise a CLI login silently revokes Dex access for the user's other
    # sessions (the category gate and, with connector STS via Dex, connectors).
    try:
        existing_record = await auth_store.users.get(user_sub) or {}
    except UserStoreUnavailableError as exc:
        logger.error(
            "Could not read existing user record at login",
            user_sub=user_sub[:8],
            error=str(exc),
        )
        raise HTTPException(status_code=503, detail="Could not read user record") from exc

    if settings.connector_sts_via_agent:
        # Connector STS needs Dex's ID token, which this non-browser flow never
        # obtains. Keep whatever the web/agent legs already established rather
        # than blanking connectors this login cannot repopulate.
        serialized_connector_statuses = existing_record.get("connector_statuses", {})
        token_ref_id = existing_record.get("token_ref_id", "")
        interaction_uris = existing_record.get("interaction_uris", {})
    else:
        connector_statuses, token_ref_id, interaction_uris = await run_sts_exchange(
            id_token, user, registry, auth_store.connector_refs, settings,
        )
        serialized_connector_statuses = _serialize_connector_statuses(connector_statuses)

    user_record: dict[str, Any] = {
        "user": user,
        "id_token": encrypt_token(id_token, settings.token_secret),
        "token_ref_id": token_ref_id,
        "connector_statuses": serialized_connector_statuses,
        "interaction_uris": interaction_uris,
        "last_login": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    for carried_field in ("agent_id_token", "agent_refresh_token", "agent_category_tokens"):
        if carried_field in existing_record:
            user_record[carried_field] = existing_record[carried_field]
    if refresh_token_plain:
        user_record["refresh_token"] = encrypt_token(
            refresh_token_plain, settings.token_secret,
        )

    try:
        await auth_store.users.upsert(user_sub, user_record)
    except UserStoreUnavailableError as exc:
        logger.error(
            "Could not persist user record at login",
            user_sub=user_sub[:8],
            error=str(exc),
        )
        raise HTTPException(status_code=503, detail="Could not persist user record") from exc

    if access_token and expires_in > 0:
        try:
            await auth_store.okta_tokens.store(user_sub, access_token, expires_in)
        except TokenStoreUnavailableError as exc:
            logger.error(
                "Could not store Okta access token at login — proceeding without it",
                user_sub=user_sub[:8],
                error=str(exc),
            )
    else:
        logger.warning(
            "Okta token response missing access_token or expires_in — nothing to store",
            has_access_token=bool(access_token),
            expires_in=expires_in,
        )

    return {
        "user_sub": user_sub,
        "user": user,
        "access_token": access_token,
        "expires_in": expires_in,
        "token_ref_id": token_ref_id,
        "connector_statuses": serialized_connector_statuses,
        "interaction_uris": interaction_uris,
    }


# ── Endpoints ─────────────────────────────────────────────────────────────


_ALLOWED_PROMPTS = {"login", "none"}


@router.get(
    "/auth/login",
    response_model=RedirectResponse,
    summary="Start Okta login",
    description=(
        "Generates PKCE auth state, stores it in Redis, and returns the "
        "Okta authorization URL. The frontend should redirect the user's "
        "browser to this URL. ``prompt=none`` requests a silent attempt "
        "(succeeds only with an existing Okta SSO session) instead of the "
        "default forced credential re-entry — intended for a hidden-iframe "
        "caller, not the visible login page."
    ),
)
def auth_login(
    app: str = AUTH_APP_WEB,
    prompt: str = "login",
    slack_link: str = "",
    client: str = "",
    traffic_type: str = "",
    okta_auth: OktaAuth = Depends(get_okta_auth),
    auth_store: AuthStore = Depends(get_auth_store),
    settings: Settings = Depends(get_settings_dep),
) -> dict[str, str]:
    """Generate PKCE auth state and return the Okta authorization URL."""
    if prompt not in _ALLOWED_PROMPTS:
        raise HTTPException(status_code=400, detail="Unsupported prompt value")

    redirect_uri = _resolve_redirect_uri(app, settings)
    # Only the web flow has a browser to bind to; the CLI listens on localhost.
    browser_binding = ""
    if app == AUTH_APP_WEB:
        auth_state, browser_binding = okta_auth.generate_browser_bound_auth_state()
    else:
        auth_state = okta_auth.generate_auth_state()
    auth_state["app"] = app
    auth_state["redirect_uri"] = redirect_uri
    auth_state["prompt"] = prompt
    # Originating client, kept in the state so the callback (called by the web
    # app's server, whatever client started the login) can tag its logs with it.
    # A supplied value is normalized and stored, so an unregistered one is kept as
    # the default (unknown / organic) rather than dropped: the callback then logs
    # that, not the web app's own okta-one-web header. Only a parameter that was
    # not supplied at all is left out, and the callback keeps the request's own
    # tags for it. Advisory only.
    if client:
        auth_state["client"] = normalize_client(client)
    if traffic_type:
        auth_state["traffic_type"] = normalize_traffic(traffic_type)
    _bind_login_tags(auth_state)

    # Slack account-link flow. The token carries the Slack ids server-side so the
    # callback can bind them to this Okta identity; nothing user-supplied is
    # trusted. Reject an unusable token rather than completing a login that would
    # leave the user still unlinked and looping on the same prompt in Slack.
    if slack_link:
        # Ignore the parameter entirely when the Slack surface is off, so an
        # accidental deploy cannot consume link tokens or write identity rows.
        if not settings.slack_enabled:
            logger.warning("Rejected slack_link — SLACK_ENABLED is false")
            raise HTTPException(status_code=404, detail="Slack is not enabled")
        # Defense in depth only — the authorize URL's prompt can be edited out.
        # The owner-email check at the callback is the real control.
        if prompt != "login":
            raise HTTPException(status_code=400, detail="Slack linking requires prompt=login")
        intent = auth_store.slack_links.pop(slack_link)
        if not intent:
            raise HTTPException(
                status_code=400,
                detail="This link has expired. Message Dex in Slack again for a fresh one.",
            )
        auth_state["slack_enterprise_id"] = intent.get("enterprise_id", "")
        auth_state["slack_user_id"] = intent.get("slack_user_id", "")
        # Carried so the callback can confirm in the same Slack conversation.
        auth_state["slack_channel_id"] = intent.get("channel_id", "")
        auth_state["slack_thread_ts"] = intent.get("thread_ts", "")

    auth_store.oauth_states.store(auth_state, ttl_seconds=600)

    auth_url = okta_auth.get_authorization_url(auth_state, redirect_uri, prompt=prompt)
    result = {"redirect_url": auth_url}
    if browser_binding:
        result["browser_binding"] = browser_binding
    return result


@router.get(
    "/auth/callback",
    response_model=CallbackResponse,
    summary="OAuth callback",
    description=(
        "Okta redirects the browser here after login. Exchanges the authorization "
        "code for tokens, runs the STS token exchange for each connector "
        "(silently — connectors needing consent are marked ``consent_required``), "
        "creates a session, and returns a redirect URL to the frontend dashboard."
    ),
    responses={400: {"model": ErrorResponse, "description": "Invalid state or code exchange failure"}},
)
async def auth_callback(
    code: str,
    state: str,
    request: Request,
    response: Response,
    okta_auth: OktaAuth = Depends(get_okta_auth),
    agent_delegation: OktaAgentDelegation = Depends(get_okta_agent_delegation),
    auth_store: AuthStore = Depends(get_auth_store),
    registry: Any = Depends(get_registry),
    settings: Settings = Depends(get_settings_dep),
) -> dict[str, Any]:
    """Handle OAuth callback: exchange code, run STS exchange, create session."""
    # Load and validate auth state from Redis
    auth_state = auth_store.oauth_states.pop(state)
    if not auth_state:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state")

    if auth_state.get("state") != state:
        raise HTTPException(status_code=400, detail="OAuth state mismatch")

    _require_browser_binding(request, auth_state)

    # The web app's server calls this route for every client, so the header says
    # okta-one-web. Re-tag with the client that started the login.
    _bind_login_tags(auth_state)

    if auth_state.get("flow") == "agent":
        if not agent_delegation.enabled:
            raise HTTPException(status_code=400, detail="Agent delegation is disabled")
        try:
            user_record = await agent_delegation.complete_authorization(
                code=code,
                auth_state=auth_state,
                user_store=auth_store.users,
            )
        except AgentDelegationError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        if settings.connector_sts_via_agent:
            await _run_connector_sts_as_agent(
                user_sub=str(auth_state.get("user_sub", "")),
                user_record=user_record,
                agent_delegation=agent_delegation,
                auth_store=auth_store,
                registry=registry,
                settings=settings,
            )
        # Bind Slack here rather than in leg 1: agent_id_token only exists once
        # this leg succeeds, and a row written earlier would mean "linked but
        # every message 401s", with no way out of the loop.
        await _link_slack_identity(
            request, auth_state, str(auth_state.get("user_sub", "")),
        )
        return {
            "redirect_url": _post_login_redirect(auth_state, settings),
            "user": user_record.get("user", {}),
        }

    # Exchange authorization code for tokens
    code_verifier = auth_state.get("code_verifier", "")
    redirect_uri = _redirect_uri_from_state(auth_state, settings)
    token_response = await okta_auth.exchange_code(code, code_verifier, redirect_uri)
    if not token_response:
        raise HTTPException(status_code=400, detail="Failed to exchange authorization code")

    id_token = token_response.get("id_token")
    if not id_token:
        raise HTTPException(status_code=400, detail="No id_token in token response")

    # Capture the Okta user access + refresh tokens. access_token is short-lived
    # and lives in OktaTokenStore; refresh_token is long-lived and is encrypted
    # into the shared user record so all channels use one credential set.
    access_token = token_response.get("access_token")
    refresh_token_plain = token_response.get("refresh_token")
    try:
        expires_in = int(token_response.get("expires_in", 0))
    except (TypeError, ValueError):
        expires_in = 0

    if not refresh_token_plain:
        # Either offline_access wasn't requested (config issue) or Okta refused
        # to issue one (app settings). User can still log in, but any feature
        # that depends on ensure_fresh will fail until they re-login.
        logger.warning(
            "Okta token response has no refresh_token — "
            "check that the Okta app has refresh_token grant enabled "
            "and offline_access scope is requested",
        )

    user = okta_auth.get_user_info(id_token, expected_nonce=auth_state["nonce"])
    user_sub = user.get("sub", "")
    if not user_sub:
        raise HTTPException(status_code=400, detail="No user subject in id_token")

    if auth_state.get("slack_user_id"):
        await _require_slack_owner_matches(request, auth_state, str(user.get("email", "")), user_sub)

    logger.info(
        "user_authenticated",
        event_id=str(uuid.uuid4()),
        event_type="user_authenticated",
        event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        tags="business",
        payload={
            "user_sub": user_sub,
            **_login_tag_fields(),
        },
    )

    # Run STS exchange for all connectors (silent — never raises). When
    # connector STS runs as Dex it happens in leg 2, once Dex's ID token exists.
    if settings.connector_sts_via_agent:
        connector_statuses: dict[str, Any] = {}
        token_ref_id = ""
        interaction_uris: dict[str, str] = {}
    else:
        connector_statuses, token_ref_id, interaction_uris = await run_sts_exchange(
            id_token, user, registry, auth_store.connector_refs, settings,
        )

    user_record: dict[str, Any] = {
        "user": user,
        "id_token": encrypt_token(id_token, settings.token_secret),
        "token_ref_id": token_ref_id,
        "connector_statuses": {
            cid: {"connected": s.connected, "error": s.error, "user_info": s.user_info}
            for cid, s in connector_statuses.items()
        },
        # interaction_uris: per-connector consent URLs for connectors needing user consent
        "interaction_uris": interaction_uris,
        "last_login": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if refresh_token_plain:
        user_record["refresh_token"] = encrypt_token(
            refresh_token_plain, settings.token_secret,
        )

    try:
        await auth_store.users.upsert(user_sub, user_record)
    except UserStoreUnavailableError as exc:
        logger.error(
            "Could not persist user record at login",
            user_sub=user_sub[:8],
            error=str(exc),
        )
        raise HTTPException(status_code=503, detail="Could not persist user record") from exc

    redis_client = request.app.state.redis
    create_session(redis_client, settings, response, {"user_sub": user_sub})

    # Store the Okta access token under the user_sub. Log+continue on
    # failure — the user is still authenticated; downstream agent calls will
    # refresh on demand from the persisted refresh_token.
    if access_token and expires_in > 0:
        try:
            await auth_store.okta_tokens.store(user_sub, access_token, expires_in)
        except TokenStoreUnavailableError as exc:
            logger.error(
                "Could not store Okta access token at login — proceeding without it",
                user_sub=user_sub[:8],
                error=str(exc),
            )
    else:
        logger.warning(
            "Okta token response missing access_token or expires_in — nothing to store",
            has_access_token=bool(access_token),
            expires_in=expires_in,
        )

    result = {
        "redirect_url": _post_login_redirect(auth_state, settings),
        "user": user,
    }
    if agent_delegation.enabled:
        agent_state, agent_binding = okta_auth.generate_browser_bound_auth_state()
        agent_state["flow"] = "agent"
        agent_state["user_sub"] = user_sub
        # Leg 2 is a separate callback with a fresh state; carry the originating
        # client so its logs are tagged the same as leg 1.
        for key in ("client", "traffic_type"):
            if auth_state.get(key):
                agent_state[key] = auth_state[key]
        # Carry the Slack ids into leg 2, which is where the binding is written.
        agent_state["slack_enterprise_id"] = auth_state.get("slack_enterprise_id", "")
        agent_state["slack_user_id"] = auth_state.get("slack_user_id", "")
        agent_state["slack_channel_id"] = auth_state.get("slack_channel_id", "")
        agent_state["slack_thread_ts"] = auth_state.get("slack_thread_ts", "")
        auth_store.oauth_states.store(agent_state, ttl_seconds=600)
        result["external_redirect_url"] = agent_delegation.get_authorization_url(agent_state)
        result["browser_binding"] = agent_binding
    else:
        # No leg 2 in this environment, so leg 1 completing means the user is
        # fully able to run the agent.
        await _link_slack_identity(request, auth_state, user_sub)
    return result


@router.post(
    "/auth/resolve-agent-token",
    response_model=ResolveAgentTokenResponse,
    summary="Resolve a category-agent token",
    responses={
        400: {"model": ErrorResponse, "description": "Unknown category"},
        401: {"model": ErrorResponse, "description": "Dex authorization missing or expired"},
        403: {"model": ErrorResponse, "description": "Resource connection or agent access denied"},
        502: {"model": ErrorResponse, "description": "Okta token exchange failed"},
        503: {
            "model": ErrorResponse,
            "description": (
                "Agent delegation is unavailable or refreshed authorization could not be persisted"
            ),
        },
    },
)
async def resolve_agent_token(
    body: ResolveAgentTokenRequest,
    auth_context: AuthContext = Depends(get_auth_context),
    auth_store: AuthStore = Depends(get_auth_store),
    agent_delegation: OktaAgentDelegation = Depends(get_okta_agent_delegation),
) -> dict[str, Any]:
    """Return a short-lived cached token or mint one for the selected category."""
    if not agent_delegation.enabled:
        raise HTTPException(status_code=503, detail="Agent delegation is disabled")
    try:
        access_token, expires_in = await agent_delegation.mint_category_token(
            category_name=body.category_name,
            user_sub=auth_context.user_sub,
            user_record=auth_context.user_record,
            user_store=auth_store.users,
            xaa_subject=auth_context.xaa_subject,
        )
    except AgentDelegationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except UserStoreUnavailableError as exc:
        logger.error(
            "Could not persist refreshed agent authorization",
            user_sub=auth_context.user_sub[:8],
            category_name=body.category_name,
            error=str(exc),
        )
        raise HTTPException(
            status_code=503, detail="Could not persist refreshed authorization",
        ) from exc
    return {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": expires_in,
    }


@router.post(
    "/auth/exchange-code",
    response_model=ExchangeCodeResponse,
    summary="Exchange authorization code for bearer token",
    description=(
        "Exchanges an Okta authorization code for tokens without creating a browser session. "
        "Intended for non-browser clients that already performed the PKCE authorize step and "
        "need a bearer token plus the shared API-side auth state."
    ),
    responses={
        400: {"model": ErrorResponse, "description": "Code exchange failed or id_token validation failed"},
        502: {"model": ErrorResponse, "description": "Okta returned no usable access token"},
        503: {"model": ErrorResponse, "description": "Could not persist shared auth state"},
    },
)
async def auth_exchange_code(
    body: ExchangeCodeRequest,
    okta_auth: OktaAuth = Depends(get_okta_auth),
    auth_store: AuthStore = Depends(get_auth_store),
    registry: Any = Depends(get_registry),
    settings: Settings = Depends(get_settings_dep),
) -> dict[str, Any]:
    """Exchange a PKCE authorization code for a bearer token and shared auth state."""
    auth_state = auth_store.oauth_states.pop(body.state)
    if not auth_state:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state")
    if auth_state.get("state") != body.state:
        raise HTTPException(status_code=400, detail="OAuth state mismatch")

    # Only the CLI flow redeems here, since it has no browser to bind to. Web and
    # agent-leg states need the callback's binding check and must not skip it.
    if auth_state.get("app") != AUTH_APP_CLI:
        raise HTTPException(status_code=400, detail="OAuth state is not valid for token exchange")

    login_state = await _exchange_and_persist_login(
        code=body.code,
        code_verifier=auth_state.get("code_verifier", ""),
        expected_nonce=auth_state["nonce"],
        redirect_uri=_redirect_uri_from_state(auth_state, settings),
        okta_auth=okta_auth,
        auth_store=auth_store,
        registry=registry,
        settings=settings,
    )

    access_token = login_state["access_token"]
    expires_in = login_state["expires_in"]
    if not access_token or expires_in <= 0:
        raise HTTPException(
            status_code=502,
            detail="Okta token response missing access_token or expires_in",
        )

    return {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": expires_in,
        "user": login_state["user"],
        "connectors": login_state["connector_statuses"],
        "token_ref_id": login_state["token_ref_id"],
        "interaction_uris": login_state["interaction_uris"],
    }


@router.get(
    "/auth/me",
    response_model=MeResponse,
    summary="Current session",
    description=(
        "Returns the authenticated user's info, connector statuses, "
        "token_ref_id, and whether the user has an authorization for the "
        "delegating agent (``agent_authorized``). Requires a valid "
        "authenticated request."
    ),
    responses={401: {"model": ErrorResponse, "description": "Not authenticated or session expired"}},
)
def auth_me(
    auth_context: AuthContext = Depends(get_auth_context),
    agent_delegation: OktaAgentDelegation = Depends(get_okta_agent_delegation),
) -> dict[str, Any]:
    """Return current user info and connector statuses."""
    session = auth_context.session
    return {
        "authenticated": True,
        "user": session.get("user"),
        "connectors": session.get("connector_statuses", {}),
        "token_ref_id": session.get("token_ref_id"),
        "interaction_uris": session.get("interaction_uris", {}),
        # Presence only: an expired agent grant still refreshes on use, and one
        # that cannot makes the run answer 401, which Studio handles itself.
        "agent_authorized": (
            not agent_delegation.enabled or bool(auth_context.user_record.get("agent_id_token"))
        ),
    }


@router.post(
    "/auth/logout",
    response_model=LogoutResponse,
    summary="Logout",
    description=(
        "Revokes the user's shared connector tokens from Redis, deletes the "
        "persisted shared auth record so all app channels must re-login, "
        "best-effort revokes the Okta refresh token at Okta (RFC 7009), and "
        "destroys the current session cookie. The Okta SSO session on the Okta org is "
        "intentionally left intact so other apps the user has signed into via "
        "the same Okta org are not disrupted. Re-login is still guarded by "
        "``prompt=login`` on the authorize URL, which forces a credential "
        "re-prompt."
    ),
    responses={401: {"model": ErrorResponse}},
)
async def auth_logout(
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(get_auth_context),
    auth_store: AuthStore = Depends(get_auth_store),
    okta_auth: OktaAuth = Depends(get_okta_auth),
    settings: Settings = Depends(get_settings_dep),
) -> dict[str, bool]:
    """Revoke shared auth state and destroy the current session."""
    session = auth_context.session
    user_sub = auth_context.user_sub

    ref_id = session.get("token_ref_id")
    if ref_id:
        auth_store.connector_refs.revoke(ref_id)
        logger.info("Revoked connector tokens", ref_id=ref_id[:8], user_sub=user_sub[:8])

    await auth_store.okta_tokens.delete(user_sub)

    encrypted_refresh = session.get("refresh_token")
    if encrypted_refresh:
        try:
            refresh_plain = decrypt_token(encrypted_refresh, settings.token_secret)
            ok = await okta_auth.revoke_token(refresh_plain, "refresh_token")
            logger.info("Revoked refresh_token at Okta", ok=ok, user_sub=user_sub[:8])
        except ValueError as exc:
            logger.warning(
                "Failed to decrypt refresh_token for Okta revocation — skipping",
                user_sub=user_sub[:8],
                error=str(exc),
            )
        except Exception as exc:
            logger.warning(
                "Unexpected error revoking refresh_token at Okta — continuing with logout",
                user_sub=user_sub[:8],
                error=str(exc),
            )

    try:
        await auth_store.users.delete(user_sub)
    except UserStoreUnavailableError as exc:
        logger.error(
            "Could not clear user record at logout — continuing with session delete",
            user_sub=user_sub[:8],
            error=str(exc),
        )

    session_id: str | None = auth_context.session_id or getattr(request.state, "session_id", None)
    redis_client = request.app.state.redis
    delete_session(redis_client, settings, session_id, response)
    return {"ok": True}


@router.post(
    "/auth/resolve-token",
    response_model=ResolveTokenResponse,
    summary="Resolve tokens by ref_id",
    description=(
        "Resolves a ``ref_id`` into connector tokens for the authenticated caller. "
        "Both web and Bearer callers may refresh an expired ref_id from the shared "
        "user record: when the ref_id has expired the STS exchange is re-run and a "
        "fresh ref_id is minted and persisted. Bearer callers must request a specific "
        "connector token (``connector_id`` is required)."
    ),
    responses={
        400: {"model": ErrorResponse, "description": "connector_id missing on the Bearer path"},
        401: {"model": ErrorResponse, "description": "Not authenticated or shared auth state cannot be refreshed"},
        403: {"model": ErrorResponse, "description": "ref_id does not belong to the caller"},
        404: {"model": ErrorResponse, "description": "No token found for the requested connector"},
        502: {"model": ErrorResponse, "description": "Token re-exchange failed"},
        503: {"model": ErrorResponse, "description": "Could not persist refreshed auth state"},
    },
)
async def resolve_token(
    body: ResolveTokenRequest,
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
    auth_store: AuthStore = Depends(get_auth_store),
    registry: Any = Depends(get_registry),
    settings: Settings = Depends(get_settings_dep),
    agent_delegation: OktaAgentDelegation = Depends(get_okta_agent_delegation),
) -> dict[str, Any]:
    """Resolve connector tokens from the normalized authenticated caller state."""
    if auth_context.channel == "bearer":
        return await _resolve_via_bearer(
            body=body,
            auth_context=auth_context,
            auth_store=auth_store,
            registry=registry,
            settings=settings,
            agent_delegation=agent_delegation,
        )
    if auth_context.channel != "web":
        raise HTTPException(status_code=403, detail="Unsupported auth channel")

    return await _resolve_via_session(
        body=body,
        request=request,
        auth_context=auth_context,
        auth_store=auth_store,
        registry=registry,
        settings=settings,
        agent_delegation=agent_delegation,
    )


async def _reexchange_tokens(
    *,
    user_record: dict[str, Any],
    user_sub: str,
    auth_store: AuthStore,
    registry: Any,
    settings: Settings,
    agent_delegation: OktaAgentDelegation,
    xaa_subject: str | None = None,
) -> tuple[dict[str, str], str]:
    """Re-run the STS exchange for an authenticated user and persist the result.

    Shared by both the cookie/web and Bearer resolve-token paths. Decrypts the
    ``id_token`` from the user record and re-runs the STS exchange. The refreshed
    ``connector_statuses`` / ``interaction_uris`` / ``token_ref_id`` are persisted
    to the shared user record whenever STS produces tokens (a new ref_id) or
    consent URLs; a bare failure (neither) leaves the record untouched so a
    transient blip can't wipe the user's connectors.

    Returns ``(tokens, new_ref_id)``. When the exchange produces no ref_id the
    return is ``({}, "")`` — the caller decides how to surface that (the web
    path treats it as a 502, the Bearer path as a 404). Raises ``HTTPException``
    (401/502/503) for the failure modes shared by both channels.
    """
    if xaa_subject:
        # An MCP caller: the XAA token is the subject. The user record is built
        # per request, so the result is not persisted; the MCP caller path
        # refreshes its own ref on the next call.
        id_token = xaa_subject
        sts_client = agent_delegation.sts_client(subject_token_type=ACCESS_TOKEN_TYPE)
    else:
        id_token, sts_client = await resolve_connector_sts_subject(
            user_record=user_record,
            user_sub=user_sub,
            auth_store=auth_store,
            settings=settings,
            agent_delegation=agent_delegation,
        )

    user = user_record.get("user", {}) or {}
    try:
        connector_statuses, new_ref_id, interaction_uris = await run_sts_exchange(
            id_token,
            user,
            registry,
            auth_store.connector_refs,
            settings,
            client=sts_client,
        )
    except Exception as exc:
        logger.error(
            "resolve-token re-exchange — STS exchange failed",
            user_sub=user_sub[:8],
            error=str(exc),
        )
        raise HTTPException(
            status_code=502,
            detail="Token re-exchange failed. Please try again or re-login.",
        ) from exc

    # Persist refreshed connector state only when STS produced something
    # actionable: tokens (a new ref_id) OR consent URLs (interaction_uris). A
    # bare failure with neither is transient and leaves the stored record
    # untouched, so a blip can't wipe the user's connectors — mirroring
    # services.session.refresh_ref_id_if_stale.
    if (new_ref_id or interaction_uris) and not xaa_subject:
        connector_fields = {
            "connector_statuses": _serialize_connector_statuses(connector_statuses),
            "interaction_uris": interaction_uris,
            "token_ref_id": new_ref_id,  # "" on consent-required
        }
        user_record.update(connector_fields)
        try:
            merged = await auth_store.users.merge(user_sub, connector_fields)
        except UserStoreUnavailableError as exc:
            logger.error(
                "resolve-token re-exchange — could not persist refreshed auth state",
                user_sub=user_sub[:8],
                ref_id=(new_ref_id or "")[:8],
                error=str(exc),
            )
            raise HTTPException(
                status_code=503,
                detail="Could not persist refreshed auth state",
            ) from exc
        if not merged:
            logger.info(
                "resolve-token re-exchange — refreshed auth state not persisted; user record was deleted",
                user_sub=user_sub[:8],
            )

    new_tokens: dict[str, str] = {}
    if new_ref_id:
        new_tokens = auth_store.connector_refs.resolve_tokens(new_ref_id) or {}

    logger.info(
        "resolve-token re-exchange — complete",
        user_sub=user_sub[:8],
        new_ref=(new_ref_id or "")[:8],
        token_count=len(new_tokens),
    )
    return new_tokens, new_ref_id


async def _resolve_via_bearer(
    *,
    body: ResolveTokenRequest,
    auth_context: AuthContext,
    auth_store: AuthStore,
    registry: Any,
    settings: Settings,
    agent_delegation: OktaAgentDelegation,
) -> dict[str, Any]:
    """Resolve a single connector token for a Bearer-authenticated caller.

    When the supplied ``ref_id`` is still live it is used directly. When it has
    expired or is missing we do NOT force a re-login: the Bearer token has
    already been cryptographically verified upstream, so we re-run the STS
    exchange from the caller's own user record to mint a fresh ref_id. Both
    paths converge on the same connector-token lookup and response — this lets
    the agent's resolve-token callback survive a connector ref_id that expired
    during a long HITL pause.
    """
    if not body.connector_id:
        raise HTTPException(
            status_code=400,
            detail="connector_id is required on the Bearer path",
        )

    resolved = auth_store.connector_refs.resolve_with_owner(body.ref_id)
    if resolved is not None:
        # Live ref_id — verify ownership and use it as-is.
        tokens, owner_sub = resolved
        if auth_context.user_sub != owner_sub:
            logger.warning(
                "resolve-token Bearer — cross-user attempt blocked",
                caller_sub=auth_context.user_sub[:8],
                owner_sub=owner_sub[:8],
                ref_id=body.ref_id[:8],
            )
            raise HTTPException(
                status_code=403,
                detail="ref_id does not belong to the access token holder",
            )
        ref_id = body.ref_id
        refreshed = False
    else:
        # A placeholder ref_id means the run started with no linked connector.
        # Skip the STS round trip only when the record says consent is
        # missing: the exchange can only fail until the user links the
        # connector, and /link updates the record. Other errors can be
        # transient, so they go to the re-exchange.
        connector_statuses = auth_context.user_record.get("connector_statuses", {}) or {}
        status = connector_statuses.get(body.connector_id) or {}
        needs_consent = not status.get("connected") and status.get("error") == STS_CONSENT_REQUIRED
        if body.ref_id.startswith(AGENT_PLACEHOLDER_REF_ID_PREFIX) and needs_consent:
            logger.info(
                "resolve-token Bearer — placeholder ref_id and connector needs consent, skipping re-exchange",
                ref_id=body.ref_id[:8],
                connector_id=body.connector_id,
                user_sub=auth_context.user_sub[:8],
            )
            raise HTTPException(
                status_code=404,
                detail=f"No token found for connector '{body.connector_id}' — user may need to connect it",
            )
        # ref_id expired/missing — re-exchange for the verified caller and mint
        # a fresh ref_id rather than dead-ending with a re-login.
        logger.info(
            "resolve-token Bearer — ref_id expired or missing, re-exchanging",
            ref_id=body.ref_id[:8],
            user_sub=auth_context.user_sub[:8],
        )
        tokens, ref_id = await _reexchange_tokens(
            user_record=auth_context.user_record,
            user_sub=auth_context.user_sub,
            auth_store=auth_store,
            registry=registry,
            settings=settings,
            agent_delegation=agent_delegation,
            xaa_subject=auth_context.xaa_subject,
        )
        if not ref_id:
            logger.info(
                "resolve-token Bearer — re-exchange produced no ref_id",
                connector_id=body.connector_id,
                user_sub=auth_context.user_sub[:8],
            )
            raise HTTPException(
                status_code=404,
                detail=f"No token found for connector '{body.connector_id}' — user may need to connect it",
            )
        refreshed = True

    token = tokens.get(body.connector_id)
    if not token:
        logger.info(
            "resolve-token Bearer — connector token not found",
            ref_id=ref_id[:8],
            connector_id=body.connector_id,
            user_sub=auth_context.user_sub[:8],
            refreshed=refreshed,
        )
        raise HTTPException(
            status_code=404,
            detail=f"No token found for connector '{body.connector_id}' — user may need to connect it",
        )

    logger.info(
        "resolve-token Bearer — token resolved",
        ref_id=ref_id[:8],
        connector_id=body.connector_id,
        user_sub=auth_context.user_sub[:8],
        refreshed=refreshed,
    )
    return {
        "ref_id": ref_id,
        "refreshed": refreshed,
        "tokens": {body.connector_id: token},
    }


async def _resolve_via_session(
    *,
    body: ResolveTokenRequest,
    request: Request,
    auth_context: AuthContext,
    auth_store: AuthStore,
    registry: Any,
    settings: Settings,
    agent_delegation: OktaAgentDelegation,
) -> dict[str, Any]:
    """Resolve tokens for a cookie-authenticated session, refreshing on expiry."""
    session = auth_context.session
    requested_ref_id = body.ref_id
    session_ref_id = session.get("token_ref_id")
    if session_ref_id != requested_ref_id:
        logger.warning(
            "Token ref_id does not belong to this session",
            requested=requested_ref_id[:8],
            session_ref=(session_ref_id or "")[:8],
            user_sub=auth_context.user_sub[:8],
        )
        raise HTTPException(
            status_code=403,
            detail="ref_id does not belong to your session",
        )

    tokens = auth_store.connector_refs.resolve_tokens(requested_ref_id)
    if tokens:
        return {
            "ref_id": requested_ref_id,
            "refreshed": False,
            "tokens": tokens,
        }

    new_tokens, new_ref_id = await _reexchange_tokens(
        user_record=auth_context.user_record,
        user_sub=auth_context.user_sub,
        auth_store=auth_store,
        registry=registry,
        settings=settings,
        agent_delegation=agent_delegation,
    )
    if not new_ref_id:
        raise HTTPException(status_code=502, detail="Token re-exchange produced no tokens")

    request.state.session = auth_context.session

    logger.info(
        "Token refreshed successfully",
        user_sub=auth_context.user_sub[:8],
        old_ref=requested_ref_id[:8],
        new_ref=new_ref_id[:8],
        token_count=len(new_tokens),
    )
    return {
        "ref_id": new_ref_id,
        "refreshed": True,
        "tokens": new_tokens,
    }
