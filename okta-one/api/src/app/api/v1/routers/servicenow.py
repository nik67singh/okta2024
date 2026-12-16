"""ServiceNow data router — read-only endpoints backed by the ServiceNow connector.

These endpoints resolve the caller's ServiceNow OAuth token (from the Redis
token store, or a fresh STS exchange when it has expired) and query the
ServiceNow instance on the user's behalf.  Token acquisition reuses the same
machinery as ``/auth/resolve-token`` — ``TokenStore.resolve_token`` for the
cheap path and ``_reexchange_tokens`` for the refresh path — so behavior stays
consistent with the rest of the app.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, HTTPException
from observability import get_logger

from app.api.v1.dependencies import (
    get_auth_context,
    get_auth_store,
    get_okta_agent_delegation,
    get_registry,
    get_settings_dep,
)
from app.api.v1.routers.auth import _reexchange_tokens
from app.api.v1.schemas import (
    ErrorResponse,
    ServiceNowNotLinkedResponse,
    ServiceNowTicket,
    ServiceNowTicketsResponse,
)
from app.connectors.base import ConnectorTokenRejectedError, ConnectorUpstreamError

if TYPE_CHECKING:
    from app.core.config import Settings
    from app.middleware.auth_adapters.base import AuthContext
    from app.services.auth_store import AuthStore
    from app.services.okta_agent_delegation import OktaAgentDelegation

logger = get_logger(__name__)

router = APIRouter()

_CONNECTOR_ID = "servicenow"


def _not_linked(auth_context: AuthContext) -> HTTPException:
    """Build a 409 telling the client the connector needs linking/consent."""
    interaction_uri = auth_context.session.get("interaction_uris", {}).get(_CONNECTOR_ID)
    return HTTPException(
        status_code=409,
        detail={"error": "connector_not_linked", "interaction_uri": interaction_uri},
    )


async def _acquire_token(
    auth_context: AuthContext,
    auth_store: AuthStore,
    registry: Any,
    settings: Settings,
    agent_delegation: OktaAgentDelegation,
    *,
    force_refresh: bool = False,
) -> str | None:
    """Return a ServiceNow token, re-exchanging via STS on miss/refresh.

    Mirrors the cheap-first, re-exchange-on-miss pattern used by
    ``_resolve_via_bearer``.  Returns ``None`` when no token can be obtained
    (e.g. the user has not consented yet).
    """
    if not force_refresh:
        ref_id = auth_context.session.get("token_ref_id")
        if ref_id:
            token = auth_store.connector_refs.resolve_token(ref_id, _CONNECTOR_ID)
            if token:
                return token

    tokens, _ref_id = await _reexchange_tokens(
        user_record=auth_context.user_record,
        user_sub=auth_context.user_sub,
        auth_store=auth_store,
        registry=registry,
        settings=settings,
        agent_delegation=agent_delegation,
    )
    return tokens.get(_CONNECTOR_ID)


@router.get(
    "/connectors/servicenow/tickets",
    response_model=ServiceNowTicketsResponse,
    summary="List the caller's recent ServiceNow tickets",
    description=(
        "Returns the authenticated user's ServiceNow tickets across IT incidents, "
        "HR cases, and T&E cases (those where the user is the caller/opener/"
        "subject) created in the last 90 days, regardless of status.  Each ticket "
        "carries a ``domain`` (``IT``/``HR``/``T&E``).  Resolves the ServiceNow "
        "token from the token store, running a fresh STS exchange if it has "
        "expired.  Returns ``409 connector_not_linked`` (with an "
        "``interaction_uri`` when available) if the user has not connected "
        "ServiceNow yet."
    ),
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse, "description": "ServiceNow connector not registered"},
        409: {"model": ServiceNowNotLinkedResponse, "description": "ServiceNow not linked / consent required"},
        502: {"model": ErrorResponse, "description": "ServiceNow API error"},
    },
)
async def list_tickets(
    auth_context: AuthContext = Depends(get_auth_context),
    auth_store: AuthStore = Depends(get_auth_store),
    registry: Any = Depends(get_registry),
    settings: Settings = Depends(get_settings_dep),
    agent_delegation: OktaAgentDelegation = Depends(get_okta_agent_delegation),
) -> ServiceNowTicketsResponse:
    """Fetch the caller's recent ServiceNow tickets (IT / HR / T&E)."""
    connector = registry.get(_CONNECTOR_ID)
    if not connector:
        raise HTTPException(status_code=404, detail=f"Unknown connector: {_CONNECTOR_ID}")

    token = await _acquire_token(auth_context, auth_store, registry, settings, agent_delegation)
    if not token:
        raise _not_linked(auth_context)

    try:
        rows = await connector.get_tickets(token)
    except ConnectorTokenRejectedError:
        # Token was rejected — force one fresh STS exchange and retry.
        logger.info("ServiceNow token rejected — re-exchanging and retrying tickets fetch")
        token = await _acquire_token(
            auth_context, auth_store, registry, settings, agent_delegation, force_refresh=True,
        )
        if not token:
            raise _not_linked(auth_context) from None
        try:
            rows = await connector.get_tickets(token)
        except ConnectorTokenRejectedError as exc:
            raise _not_linked(auth_context) from exc
        except ConnectorUpstreamError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ConnectorUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return ServiceNowTicketsResponse(tickets=[ServiceNowTicket(**row) for row in rows])
