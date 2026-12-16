"""Async Redis client factory — used by ASGI middleware.

The sync ``redis.Redis`` client is still used by services that run inside
``async def`` route handlers (they call sync Redis inside the event loop
which is fine for sub-ms local Redis calls), but the middleware layer now
uses ``redis.asyncio`` to avoid blocking the event loop on *every* request.
"""

from __future__ import annotations

import redis.asyncio as aioredis
from observability import get_logger

from app.core.config import Settings

logger = get_logger(__name__)


async def create_async_redis_client(settings: Settings) -> aioredis.Redis:
    """Create an async Redis client and verify connectivity with PING.

    Raises ``redis.ConnectionError`` if Redis is unreachable.
    """
    client: aioredis.Redis = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password or None,
        db=settings.redis_db,
        ssl=settings.redis_ssl,
        socket_connect_timeout=5,
        socket_timeout=5,
        decode_responses=True,
    )

    await client.ping()
    logger.info(
        "async_redis_connected",
        host=settings.redis_host,
        port=settings.redis_port,
        ssl=settings.redis_ssl,
    )
    return client
