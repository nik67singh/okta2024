"""Shared authentication header resolution for remote tool transports."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Optional

import aiohttp
from langchain_core.runnables import RunnableConfig

from observability import emit_metric, get_logger

from agent_core.core.config import get_config
from agent_core.core.errors import AgentError, ErrorCode, error_log_fields
from agent_core.services.auth0_token_manager import Auth0TokenManager
from agent_core.services.okta_workload_token_manager import OktaWorkloadTokenManager

logger = get_logger(__name__)


class MCPNotConnectedError(AgentError):
    """Raised when a connector is unavailable for the current user/session."""

    def __init__(self, connector_id: str, reason: str, status: Optional[int] = None):
        self.connector_id = connector_id
        self.reason = reason
        # IDGW HTTP status when the failure came from the token exchange; None otherwise.
        self.status = status
        super().__init__(
            f"MCP connector '{connector_id}' is not connected: {reason}",
            error_code=ErrorCode.MCP_NOT_CONNECTED,
            context={"connector_id": connector_id, "reason": reason},
        )


def is_user_not_connected(status: Optional[int]) -> bool:
    """True when a not-connected failure means the user has no usable connection.

    No status (missing ref_id/session) or an IDGW 404 is reconnectable by the user; any
    other status (401/403/5xx) is a login or system error that reconnecting can't fix.
    """
    return status in (None, 404)


def with_category_token(
    user_context: dict | None,
    config: RunnableConfig | None,
    *,
    access_token: str | None,
    ref_id: str | None,
    skill_id: str,
) -> dict | None:
    """Add the category token from the run config to the MCP user_context.

    The token is in the "__"-prefixed key, so LangSmith metadata excludes it.
    Without a token, return user_context unchanged. Without a user_context, build one
    from the keys that exist, because okta_agent_delegated does not need ref_id.
    """
    token = ((config or {}).get("configurable") or {}).get("__category_access_token")
    if not isinstance(token, str) or not token:
        return user_context
    context = dict(user_context) if user_context else {"skill_id": skill_id}
    if not user_context:
        if access_token:
            context["access_token"] = access_token
        if ref_id:
            context["ref_id"] = ref_id
    context["category_access_token"] = token
    return context


class ToolAuthResolver:
    """Resolve request headers from an agent_tools authentication configuration."""

    def __init__(
        self,
        token_manager: Optional[Auth0TokenManager] = None,
        workload_manager: Optional[OktaWorkloadTokenManager] = None,
    ):
        self._token_manager = token_manager or Auth0TokenManager()
        self._workload_manager = workload_manager or OktaWorkloadTokenManager()

    async def get_headers(
        self,
        tool_server_url: str,
        auth_method: str = "m2m_auth0",
        aws_secret_name: Optional[str] = None,
        access_token: Optional[str] = None,
        user_context: Optional[dict] = None,
        tool_server_name: str = "",
        ref_id_name: str = "",
        idgw_exchange: Optional[Callable[[str, str, str], Awaitable[str]]] = None,
    ) -> tuple[dict[str, str], Optional[str]]:
        """Resolve common headers and an optional connector-specific credential."""
        headers: dict[str, str] = {"Content-Type": "application/json"}
        app_token = None

        skill_id = (user_context or {}).get("skill_id")
        if skill_id:
            headers["x-verified-agent-id"] = skill_id

        if auth_method == "m2m_auth0":
            if not aws_secret_name:
                raise ValueError(
                    f"auth_method='m2m_auth0' requires aws_secret_name for {tool_server_url}"
                )
            m2m_token = await self._token_manager.get_token(secret_name=aws_secret_name)
            headers["Authorization"] = f"Bearer {m2m_token}"
        elif auth_method == "okta_workload":
            if not aws_secret_name:
                raise ValueError(
                    f"auth_method='okta_workload' requires aws_secret_name for {tool_server_url}"
                )
            user_access_token = (user_context or {}).get("access_token")
            if not user_access_token:
                raise ValueError(
                    f"auth_method='okta_workload' requires user access_token in user_context for {tool_server_url}"
                )
            delegated = await self._workload_manager.get_delegated_token(
                aws_secret_name=aws_secret_name,
                user_access_token=user_access_token,
            )
            headers["Authorization"] = f"Bearer {delegated}"
            logger.info(
                "okta_workload: OBO delegated token issued (act=agent)",
                tool_server_url=tool_server_url,
            )
        elif auth_method == "okta_bearer":
            token = None
            ref_id = None

            if user_context:
                token = user_context.get("access_token")
                ref_id = user_context.get("ref_id")
            elif access_token:
                token = access_token

            if not token:
                logger.warning(
                    "okta_bearer: no access token available - treating as not-connected",
                    tool_server_url=tool_server_url,
                    tool_server_name=tool_server_name,
                    ref_id_name=ref_id_name,
                )
                raise MCPNotConnectedError(
                    connector_id=ref_id_name or tool_server_name or "unknown_connector",
                    reason="no access_token or user_context available for okta_bearer auth",
                )

            raw_jwt = token[7:].strip() if token.lower().startswith("bearer ") else token
            headers["Authorization"] = f"Bearer {raw_jwt}"

            if ref_id and ref_id_name:
                exchange = idgw_exchange or self._exchange_idgw_token
                app_token = await exchange(
                    access_token=raw_jwt,
                    ref_id=ref_id,
                    connector_id=ref_id_name,
                )
            elif ref_id_name and not ref_id:
                logger.warning(
                    "okta_bearer: ref_id missing for connector - treating as not-connected",
                    tool_server_url=tool_server_url,
                    tool_server_name=tool_server_name,
                    ref_id_name=ref_id_name,
                )
                raise MCPNotConnectedError(
                    connector_id=ref_id_name,
                    reason="user session has no ref_id for IDGW token exchange",
                )
            else:
                if not ref_id:
                    logger.warning(
                        "okta_bearer: ref_id missing - skipping IDGW token exchange",
                        tool_server_url=tool_server_url,
                        tool_server_name=tool_server_name,
                    )
                if not ref_id_name:
                    logger.warning(
                        "okta_bearer: ref_id_name missing on agent_tools row - skipping IDGW token exchange",
                        tool_server_url=tool_server_url,
                        tool_server_name=tool_server_name,
                    )

        elif auth_method == "okta_agent_delegated":
            category_token = (user_context or {}).get("category_access_token")
            if not category_token:
                logger.warning(
                    "okta_agent_delegated: no category token available - treating as not-connected",
                    tool_server_url=tool_server_url,
                    tool_server_name=tool_server_name,
                    ref_id_name=ref_id_name,
                )
                raise MCPNotConnectedError(
                    connector_id=ref_id_name or tool_server_name or "unknown_connector",
                    reason="no category token for okta_agent_delegated",
                )
            raw_category_jwt = (
                category_token[7:].strip() if category_token.lower().startswith("bearer ") else category_token
            )
            headers["Authorization"] = f"Bearer {raw_category_jwt}"

        elif auth_method == "api_key":
            if aws_secret_name:
                try:
                    from agent_core.core.secrets import SecretsManager

                    sm = SecretsManager()
                    extra_creds = sm.get_secret(aws_secret_name)
                    if isinstance(extra_creds, dict):
                        for key, value in extra_creds.items():
                            if key.lower().startswith("x-") or key.lower() == "authorization":
                                headers[key] = value
                except Exception as error:
                    logger.warning(
                        "MCP api_key secret fetch failed - proceeding with partial headers",
                        event_type="mcp_auth",
                        tool_server_url=tool_server_url,
                        aws_secret_name=aws_secret_name,
                        exc_info=True,
                        **error_log_fields(error, default_code=ErrorCode.SECRET_FETCH_FAILED),
                    )
            else:
                logger.warning(f"auth_method='api_key' but no aws_secret_name for {tool_server_url}")

        elif auth_method == "none":
            pass

        else:
            logger.warning(f"Unknown auth_method '{auth_method}' for {tool_server_url}, proceeding without auth")

        return headers, app_token

    async def get_headers_mcp(self, **kwargs) -> dict[str, str]:
        """Build MCP request headers, including its connector-token header."""
        headers, app_token = await self.get_headers(**kwargs)
        if app_token:
            headers["X-App-Token"] = app_token
        return headers

    @staticmethod
    def _record_exchange_http_failure(connector_id: str, status: int, body: str) -> None:
        """Log/metric a non-200 IDGW response.

        A 404 means the user never connected this app — expected per-user state, so it
        is logged below error level and emits no IDGWTokenFailure (which drives the
        token-failure alert). Anything else is a real exchange failure.
        """
        if status == 404:
            logger.warning(
                "IDGW token exchange: connector not connected",
                event_type="idgw_exchange",
                error_code=ErrorCode.MCP_NOT_CONNECTED.value,
                connector_id=connector_id,
                status=status,
                body=body[:500],
            )
            return

        logger.error(
            "IDGW token exchange failed",
            event_type="idgw_exchange",
            error_code=ErrorCode.TOKEN_EXCHANGE_FAILED.value,
            connector_id=connector_id,
            status=status,
            body=body[:500],
        )
        # Bucket 5xx so the reason dimension stays low-cardinality.
        reason = "http_5xx" if status >= 500 else f"http_{status}"
        emit_metric(
            "IDGWTokenFailure",
            1,
            unit="Count",
            dimensions={"connector_id": connector_id, "reason": reason},
        )

    async def _exchange_idgw_token(
        self,
        access_token: str,
        ref_id: str,
        connector_id: str,
    ) -> str:
        """Exchange a user's Okta JWT for a connector-specific app token."""
        config = get_config()
        base_url = config["IDGW_BASE_URL"].rstrip("/")
        timeout_s = config["IDGW_TIMEOUT"]
        url = f"{base_url}/api/v1/auth/resolve-token"

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "ref_id": ref_id,
            "connector_id": connector_id,
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=timeout_s),
                ) as response:
                    if response.status != 200:
                        body = await response.text()
                        self._record_exchange_http_failure(connector_id, response.status, body)
                        raise MCPNotConnectedError(
                            connector_id=connector_id,
                            reason=f"IDGW token exchange failed (status={response.status})",
                            status=response.status,
                        )

                    data = await response.json()
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            reason = "timeout" if isinstance(error, asyncio.TimeoutError) else "network"
            logger.error(
                "IDGW token exchange request failed",
                event_type="idgw_exchange",
                connector_id=connector_id,
                reason=reason,
                **error_log_fields(error, default_code=ErrorCode.TOKEN_EXCHANGE_FAILED),
            )
            emit_metric(
                "IDGWTokenFailure",
                1,
                unit="Count",
                dimensions={"connector_id": connector_id, "reason": reason},
            )
            raise

        tokens = data.get("tokens") or {}
        app_token = tokens.get(connector_id)
        if not app_token:
            logger.error(
                "IDGW token exchange returned no token for connector",
                event_type="idgw_exchange",
                error_code=ErrorCode.TOKEN_EXCHANGE_FAILED.value,
                connector_id=connector_id,
                available_keys=list(tokens.keys()),
            )
            emit_metric(
                "IDGWTokenFailure",
                1,
                unit="Count",
                dimensions={"connector_id": connector_id, "reason": "missing_token"},
            )
            raise MCPNotConnectedError(
                connector_id=connector_id,
                reason=(
                    "IDGW response missing token for connector. "
                    f"Available keys: {list(tokens.keys())}"
                ),
                status=response.status,
            )

        logger.info(
            "IDGW token exchange successful",
            event_type="idgw_exchange",
            connector_id=connector_id,
        )
        return app_token