from collections.abc import Callable
from typing import Any

import structlog

from app.auth.config import ValkeyConfig

logger = structlog.get_logger(__name__)


def _build_client(config: ValkeyConfig) -> Any:
    """Construct a valkey client from config. Lazy import so the dep is optional at import time."""
    import valkey

    if config.url:
        return valkey.Valkey.from_url(config.url, ssl=config.ssl, decode_responses=True)
    return valkey.Valkey(
        host=config.host,
        port=config.port,
        password=config.password,
        ssl=config.ssl,
        decode_responses=True,
    )


class ValkeyStore:
    """Keyed L2 cache backed by Valkey.

    Generic over payload type via caller-supplied serialize/deserialize callables.
    All operations swallow errors (connection/timeout/serialization) and degrade to
    a miss/no-op, so Valkey is never a hard dependency.
    """

    def __init__(self, config: ValkeyConfig, client: Any | None = None) -> None:
        self._config = config
        self._client = client if client is not None else _build_client(config)

    def get(self, key: str, deserialize: Callable[[str], Any]) -> Any | None:
        try:
            raw = self._client.get(key)
            if raw is None:
                return None
            return deserialize(raw)
        except Exception as e:
            logger.warning("valkey_get_failed", key=key, error=str(e))
            return None

    def set(self, key: str, value: Any, serialize: Callable[[Any], str], ttl: int | None = None) -> None:
        try:
            payload = serialize(value)
            self._client.set(key, payload, ex=ttl if ttl is not None else self._config.ttl_seconds)
        except Exception as e:
            logger.warning("valkey_set_failed", key=key, error=str(e))
