"""Redis client factory — initializes and manages the Redis connection."""

from __future__ import annotations

import redis
from observability import get_logger

from app.core.config import Settings

logger = get_logger(__name__)


def create_redis_client(settings: Settings) -> redis.Redis:
    """Create a Redis client from application settings.

    The client is verified with a PING on creation. Raises
    ``redis.ConnectionError`` if Redis is unreachable.
    """
    client = redis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password or None,
        db=settings.redis_db,
        ssl=settings.redis_ssl,
        ssl_cert_reqs="none" if settings.redis_ssl else None,
        socket_connect_timeout=5,
        socket_timeout=5,
        decode_responses=True,
    )

    client.ping()
    logger.info(
        "redis_connected",
        host=settings.redis_host,
        port=settings.redis_port,
        ssl=settings.redis_ssl,
    )
    return client
