"""Client for the API-owned Okta category-agent token broker."""

from __future__ import annotations

import asyncio

import aiohttp
from observability import get_logger

from agent_core.core.config import get_config
from agent_core.core.errors import AgentError, ErrorCode

logger = get_logger(__name__)


class CategoryAgentUnavailableError(AgentError):
    """The selected category could not be authorized through Okta."""

    def __init__(self, category_name: str, reason: str) -> None:
        self.category_name = category_name
        self.reason = reason
        super().__init__(
            f"Category agent '{category_name}' is unavailable: {reason}",
            error_code=ErrorCode.CATEGORY_AGENT_UNAVAILABLE,
            context={"category_name": category_name, "reason": reason},
        )


class CategoryAgentTokenClient:
    """Obtains a valid category token immediately before subgraph entry."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        timeout_seconds: int | None = None,
        enabled: bool | None = None,
    ) -> None:
        config = get_config() if base_url is None or timeout_seconds is None or enabled is None else {}
        self.base_url = (base_url or config["IDGW_BASE_URL"]).rstrip("/")
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else config["IDGW_TIMEOUT"]
        self.enabled = config["AGENT_DELEGATION_ENABLED"] if enabled is None else enabled

    async def get_category_token(
        self,
        *,
        category_name: str,
        user_access_token: str,
    ) -> str:
        raw_token = (
            user_access_token[7:].strip()
            if user_access_token.lower().startswith("bearer ")
            else user_access_token
        )
        if not raw_token:
            raise CategoryAgentUnavailableError(category_name, "user bearer token is missing")

        url = f"{self.base_url}/api/v1/auth/resolve-agent-token"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {raw_token}",
                        "Content-Type": "application/json",
                    },
                    json={"category_name": category_name},
                    timeout=aiohttp.ClientTimeout(total=self.timeout_seconds),
                ) as response:
                    if response.status != 200:
                        await response.text()
                        logger.error(
                            "Category-agent token broker denied subgraph entry",
                            category_name=category_name,
                            status=response.status,
                        )
                        raise CategoryAgentUnavailableError(
                            category_name,
                            f"token broker failed (status={response.status})",
                        )
                    body = await response.json()
        except CategoryAgentUnavailableError:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise CategoryAgentUnavailableError(category_name, "token broker unavailable") from exc

        access_token = body.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise CategoryAgentUnavailableError(category_name, "token broker returned no token")
        return access_token