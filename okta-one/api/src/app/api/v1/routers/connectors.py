"""Connectors router — User-initiated account linking for third-party apps."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from observability import get_logger

from app.api.v1.dependencies import (
    get_auth_store,
    get_auth_context,
    get_okta_agent_delegation,
    get_registry,
    get_settings_dep,
)
from app.api.v1.schemas import (
    ErrorResponse,
    LinkCompleteResponse,
    LinkStartResponse,
)
from app.core.config import Settings
from app.middleware.auth_adapters.base import AuthContext
from app.services.auth_store import AuthStore, UserStoreUnavailableError
from app.services.connector_sts import resolve_connector_sts_subject
from app.services.okta_agent_delegation import OktaAgentDelegation
from app.services.sts_token_exchange import exchange as sts_exchange

from starlette.requests import Request

logger = get_logger(__name__)

router = APIRouter()

# Bounded retry for the STS exchange in complete_link — Okta's authorization
# server can take a moment to register consent after the user grants it in
# the popup, so the first retry right after the popup closes can still see
# interaction_required even though consent just succeeded.
_LINK_COMPLETE_ATTEMPTS = 3
_LINK_COMPLETE_BACKOFF_S = 1.5


async def _persist_link_state(auth_store: AuthStore, auth_context: AuthContext, connector_id: str) -> None:
    """Merge the connector link fields from the in-memory user record into Redis."""
    record = auth_context.user_record
    user_sub = auth_context.user_sub
    link_fields = {
        "connector_statuses": record["connector_statuses"],
        "token_ref_id": record["token_ref_id"],
        "interaction_uris": record["interaction_uris"],
    }
    try:
        merged = await auth_store.users.merge(user_sub, link_fields)
    except UserStoreUnavailableError as exc:
        logger.error(
            "Could not persist connector link state",
            user_sub=user_sub[:8],
            connector=connector_id,
            error=str(exc),
        )
        raise HTTPException(status_code=503, detail="Could not persist connector link state") from exc
    if not merged:
        logger.info(
            "Connector link state not persisted; user record was deleted",
            user_sub=user_sub[:8],
            connector=connector_id,
        )


@router.get(
    "/connectors",
    summary="List available connectors",
)
async def list_connectors(
    registry: Any = Depends(get_registry),
    auth_context: AuthContext = Depends(get_auth_context),
) -> list[dict[str, Any]]:
    statuses: dict[str, Any] = auth_context.session.get("connector_statuses", {})
    return [
        {
            "id": c.id,
            "name": c.name,
            "icon": c.icon,
            "description": c.description,
            "connected": statuses.get(c.id, {}).get("connected", False),
        }
        for c in registry.all()
    ]


@router.post(
    "/connectors/{connector_id}/link",
    response_model=LinkStartResponse,
    summary="Start user-initiated account linking",
    description=(
        "Attempts an STS token exchange for the requested connector. "
        "If the connector is already connected, returns ``already_connected=True``. "
        "If consent is required (first-time linking), returns the ``interaction_uri`` "
        "the user must visit at the target app, plus an optional ``data_handle`` for "
        "client-side reference. After the user grants consent, call ``/link/complete``."
    ),
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse, "description": "Unknown connector ID"},
    },
)
async def start_link(
    connector_id: str,
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
    auth_store: AuthStore = Depends(get_auth_store),
    registry: Any = Depends(get_registry),
    settings: Settings = Depends(get_settings_dep),
    agent_delegation: OktaAgentDelegation = Depends(get_okta_agent_delegation),
) -> dict[str, Any]:
    """Start user-initiated account linking for a connector.

    Performs a silent STS exchange.  If the connector is already connected,
    returns early.  If ``interaction_required``, surface the ``interaction_uri``.
    """
    connector = registry.get(connector_id)
    if not connector:
        raise HTTPException(status_code=404, detail=f"Unknown connector: {connector_id}")
    session = auth_context.session
    token_store = auth_store.connector_refs

    # ── Check if connector already has a live token ───────────────────
    ref_id = session.get("token_ref_id")
    if ref_id:
        existing_tokens = token_store.resolve_tokens(ref_id) or {}
        existing_token = existing_tokens.get(connector_id)
        if existing_token:
            status = await connector.test_token(existing_token)
            if status.connected:
                return {"already_connected": True, "interaction_uri": None}
            # Token in Redis but rejected by the upstream API — fall through to re-exchange
            logger.info(
                "Cached token failed live check — proceeding to re-exchange",
                connector=connector_id,
                error=status.error,
            )

    # ── Subject token + client for the exchange ───────────────────────
    id_token, sts_client = await resolve_connector_sts_subject(
        user_record=auth_context.user_record,
        user_sub=auth_context.user_sub,
        auth_store=auth_store,
        settings=settings,
        agent_delegation=agent_delegation,
    )

    # ── STS exchange for this connector ───────────────────────────────
    resource_indicator = connector.resource_indicator
    if not resource_indicator:
        raise HTTPException(status_code=502, detail=f"Connector '{connector_id}' has no resource indicator configured")

    result = await sts_exchange(id_token, resource_indicator, settings, client=sts_client)

    if result.succeeded:
        # Token obtained — test, store, and persist session (mirrors complete_link)
        status = await connector.test_token(result.token)
        user_sub = auth_context.user_sub
        existing_tokens = (token_store.resolve_tokens(ref_id) or {}) if ref_id else {}
        existing_tokens[connector_id] = result.token
        if ref_id:
            token_store.refresh(ref_id, existing_tokens, user_sub)
        else:
            # No ref_id in session yet — create a new store entry and update session
            new_ref_id = token_store.store_tokens(existing_tokens, user_sub)
            session["token_ref_id"] = new_ref_id

        connector_statuses = auth_context.user_record.get("connector_statuses", {})
        connector_statuses[connector_id] = {
            "connected": status.connected,
            "error": status.error,
            "user_info": status.user_info,
        }
        auth_context.user_record["connector_statuses"] = connector_statuses
        auth_context.user_record["token_ref_id"] = session.get("token_ref_id", "")
        # Clear stale consent URI — keeping it would contradict connected=True.
        interaction_uris = auth_context.user_record.get("interaction_uris", {})
        interaction_uris.pop(connector_id, None)
        auth_context.user_record["interaction_uris"] = interaction_uris
        await _persist_link_state(auth_store, auth_context, connector_id)

        return {"already_connected": True, "interaction_uri": None}

    if result.interaction_required:
        logger.info(
            "Connector requires user consent before token can be issued",
            connector=connector_id,
            has_uri=bool(result.interaction_uri),
        )
        return {
            "already_connected": False,
            "interaction_uri": result.interaction_uri,
            "data_handle": result.data_handle,
        }

    # Unexpected error
    logger.error("STS exchange failed during link start", connector=connector_id, error=result.error)
    raise HTTPException(status_code=502, detail=result.error or "STS exchange failed")


@router.post(
    "/connectors/{connector_id}/link/complete",
    response_model=LinkCompleteResponse,
    summary="Complete account linking after user consent",
    description=(
        "Retries the STS token exchange after the user has granted consent at the "
        "target app.  No request body is required.\n\n"
        "On success, the connector token is stored and the session connector status "
        "is updated to ``connected=True``."
    ),
    responses={
        400: {"model": ErrorResponse, "description": "STS exchange still requires interaction"},
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse, "description": "Unknown connector ID"},
    },
)
async def complete_link(
    connector_id: str,
    request: Request,
    auth_context: AuthContext = Depends(get_auth_context),
    auth_store: AuthStore = Depends(get_auth_store),
    registry: Any = Depends(get_registry),
    settings: Settings = Depends(get_settings_dep),
    agent_delegation: OktaAgentDelegation = Depends(get_okta_agent_delegation),
) -> dict[str, Any]:
    """Complete account linking after user grants consent at the target app."""
    connector = registry.get(connector_id)
    if not connector:
        raise HTTPException(status_code=404, detail=f"Unknown connector: {connector_id}")
    session = auth_context.session
    token_store = auth_store.connector_refs

    # ── Subject token + client for the exchange ───────────────────────
    id_token, sts_client = await resolve_connector_sts_subject(
        user_record=auth_context.user_record,
        user_sub=auth_context.user_sub,
        auth_store=auth_store,
        settings=settings,
        agent_delegation=agent_delegation,
    )

    resource_indicator = connector.resource_indicator
    if not resource_indicator:
        raise HTTPException(status_code=502, detail=f"Connector '{connector_id}' has no resource indicator configured")

    # ── Retry STS exchange — consent was just granted ─────────────────
    # Retried a few times with backoff: Okta's authorization server can lag
    # briefly before a token-exchange call sees consent the user just granted.
    result = await sts_exchange(id_token, resource_indicator, settings, client=sts_client)
    for attempt in range(1, _LINK_COMPLETE_ATTEMPTS + 1):
        if not result.interaction_required:
            break
        if attempt < _LINK_COMPLETE_ATTEMPTS:
            await asyncio.sleep(_LINK_COMPLETE_BACKOFF_S)
            result = await sts_exchange(id_token, resource_indicator, settings, client=sts_client)

    if result.interaction_required:
        # Consent still not registered after retries (race / user didn't
        # actually consent)
        raise HTTPException(
            status_code=400,
            detail="Consent not yet registered by Okta. Please try again in a moment.",
        )

    if not result.succeeded:
        logger.error("STS exchange failed during link complete", connector=connector_id, error=result.error)
        raise HTTPException(status_code=502, detail=result.error or "STS exchange failed after consent")

    # ── Token obtained — test and store ──────────────────────────────
    status = await connector.test_token(result.token)

    ref_id = session.get("token_ref_id")
    user_sub = auth_context.user_sub
    existing_tokens = (token_store.resolve_tokens(ref_id) or {}) if ref_id else {}
    existing_tokens[connector_id] = result.token
    if ref_id:
        token_store.refresh(ref_id, existing_tokens, user_sub)
    else:
        # No ref_id in session yet — create a new store entry
        new_ref_id = token_store.store_tokens(existing_tokens, user_sub)
        session["token_ref_id"] = new_ref_id

    connector_statuses = auth_context.user_record.get("connector_statuses", {})
    connector_statuses[connector_id] = {
        "connected": status.connected,
        "error": status.error,
        "user_info": status.user_info,
    }
    auth_context.user_record["connector_statuses"] = connector_statuses
    auth_context.user_record["token_ref_id"] = session.get("token_ref_id", "")
    # Clear stale consent URI — keeping it would contradict connected=True.
    interaction_uris = auth_context.user_record.get("interaction_uris", {})
    interaction_uris.pop(connector_id, None)
    auth_context.user_record["interaction_uris"] = interaction_uris
    await _persist_link_state(auth_store, auth_context, connector_id)

    logger.info("Connector linked successfully", connector=connector_id, connected=status.connected)

    return {
        "ok": True,
        "status": connector_statuses[connector_id],
    }
