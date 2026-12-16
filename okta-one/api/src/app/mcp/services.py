"""The api services the MCP entrypoint needs, built once at startup.

The same classes the web api builds in ``app.main.lifespan``, so an MCP call
reads the same user records and talks to the same LangGraph deployment. The
Slack surface and the feedback DB are deliberately absent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.connectors import build_registry
from app.core.async_redis import create_async_redis_client
from app.core.redis import create_redis_client
from app.services.auth_store import build_auth_store
from app.services.hitl_thread_lock import HitlThreadLock
from app.services.langgraph_client import LangGraphClient
from app.services.okta_agent_delegation import OktaAgentDelegation
from app.services.okta_auth import OktaAuth

if TYPE_CHECKING:
    import redis as _redis
    from redis.asyncio import Redis as AsyncRedis

    from app.core.config import Settings
    from app.services.auth_store import AuthStore


@dataclass
class McpServices:
    settings: Settings
    redis: _redis.Redis
    async_redis: AsyncRedis
    okta_auth: OktaAuth
    delegation: OktaAgentDelegation
    auth_store: AuthStore
    langgraph: LangGraphClient
    hitl_thread_lock: HitlThreadLock
    registry: Any

    async def aclose(self) -> None:
        await self.async_redis.aclose()
        self.redis.close()


class ServicesHolder:
    """The services, set once the lifespan has opened Redis.

    The MCP server and its tools are built before the lifespan runs, so they
    keep this holder and read ``get()`` per call.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._services: McpServices | None = None

    def set(self, services: McpServices) -> None:
        self._services = services

    def get(self) -> McpServices:
        if self._services is None:
            raise RuntimeError("MCP services are not started")
        return self._services


async def build_services(settings: Settings) -> McpServices:
    redis_client = create_redis_client(settings)
    async_redis = await create_async_redis_client(settings)
    return McpServices(
        settings=settings,
        redis=redis_client,
        async_redis=async_redis,
        okta_auth=OktaAuth(settings),
        delegation=OktaAgentDelegation(settings),
        auth_store=build_auth_store(redis_client, async_redis, settings),
        langgraph=LangGraphClient(settings),
        hitl_thread_lock=HitlThreadLock(redis_client),
        registry=build_registry(settings),
    )
