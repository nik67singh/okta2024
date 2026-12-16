"""Choose the subject token and client for a connector STS exchange.

Two modes, selected by ``CONNECTOR_STS_VIA_AGENT``:
  - legacy (default): the web-app ID token from the user record, signed as the
    ``OKTA_PRINCIPAL_ID`` connector agent.
  - via agent: Dex's own ID token, signed as Dex. Connector managed
    connections must be attached to Dex in Okta.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import HTTPException
from observability import get_logger

from app.core.crypto import decrypt_token
from app.services.auth_store import UserStoreUnavailableError
from app.services.okta_agent_delegation import AgentDelegationError

if TYPE_CHECKING:
    from app.core.config import Settings
    from app.services.auth_store import AuthStore
    from app.services.okta_agent_delegation import OktaAgentDelegation
    from app.services.sts_token_exchange import STSClient

logger = get_logger(__name__)


async def resolve_connector_sts_subject(
    *,
    user_record: dict[str, Any],
    user_sub: str,
    auth_store: AuthStore,
    settings: Settings,
    agent_delegation: OktaAgentDelegation,
) -> tuple[str, STSClient | None]:
    """Return ``(subject_id_token, client)`` for a connector STS exchange.

    ``client`` is ``None`` in legacy mode (the exchange uses the default
    principal). Raises ``HTTPException(401)`` when the user must sign in again.
    """
    if settings.connector_sts_via_agent:
        if not agent_delegation.connector_sts_enabled:
            logger.error("Connector STS via agent requires agent delegation", user_sub=user_sub[:8])
            raise HTTPException(status_code=503, detail="Agent delegation is disabled")
        try:
            return await agent_delegation.connector_sts_subject(
                user_sub=user_sub,
                user_record=user_record,
                user_store=auth_store.users,
            )
        except AgentDelegationError as exc:
            logger.warning(
                "Dex ID token unavailable for connector STS",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        except UserStoreUnavailableError as exc:
            # ensure_agent_id_token persists a refreshed Dex token; a store
            # outage there is transient infrastructure, not an auth failure.
            logger.error(
                "Could not persist refreshed Dex token for connector STS",
                user_sub=user_sub[:8],
                error=str(exc),
            )
            raise HTTPException(
                status_code=503, detail="Could not persist refreshed Dex authorization",
            ) from exc

    encrypted_id_token = user_record.get("id_token")
    if not encrypted_id_token:
        logger.warning("Connector STS — user record has no id_token", user_sub=user_sub[:8])
        raise HTTPException(status_code=401, detail="Session missing id_token — please re-login")
    try:
        return decrypt_token(encrypted_id_token, settings.token_secret), None
    except ValueError as exc:
        logger.error("Connector STS — id_token decrypt failed", user_sub=user_sub[:8])
        raise HTTPException(status_code=401, detail="Session data corrupted — please re-login") from exc
