from asyncio import Lock
from time import time
from urllib.parse import urlparse

from async_lru import alru_cache
from glide import ExpirySet, ExpiryType, GlideClient
from glide_shared import NodeAddress, GlideClientConfiguration, ServerCredentials

from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import safe_len, check_true, default_if_none, logger

log = logger(__name__)


class InMemoryCacheClient:

    def __init__(self):
        self.__store = {}
        self.__lock = Lock()

    async def get(self, key: str) -> bytes | None:
        async with self.__lock:
            entry = self.__store.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if expires_at is not None and time() >= expires_at:
                del self.__store[key]
                return None
            return value

    async def set(self, key: str, value: str | None, expiry: ExpirySet | None = None):
        if value is None:
            return
        expires_at = time() + expiry.value if expiry is not None else None
        async with self.__lock:
            self.__store[key] = (value.encode("utf-8"), expires_at)

    async def delete(self, keys: list[str]) -> None:
        async with self.__lock:
            for key in keys:
                self.__store.pop(key, None)

    async def close(self):
        pass


async def glide_client(uri: str) -> GlideClient:
    # GLIDE does not parse URI, have to do it ourselves
    uri_parts = urlparse(uri)
    check_true(
        uri_parts.scheme in ["redis", "rediss", "valkey", "valkeys"],
        f"Unsupported cache URI scheme: {uri_parts.scheme}"
    )
    check_true(safe_len(uri_parts.hostname) > 0, "Missing cache hostname")
    address = NodeAddress(uri_parts.hostname, default_if_none(uri_parts.port, 6379))
    check_true(
        (safe_len(uri_parts.username) == 0) == (safe_len(uri_parts.password) == 0),
        "Cache URI must have both username and password or neither"
    )
    credentials = None
    if safe_len(uri_parts.username) > 0 and safe_len(uri_parts.password) > 0:
        credentials = ServerCredentials(
            username=uri_parts.username,
            password=uri_parts.password
        )
    return await GlideClient.create(GlideClientConfiguration(
        addresses=[address],
        credentials=credentials,
        use_tls=(uri_parts.scheme in ["rediss", "valkeys"])
    ))


@alru_cache(maxsize=1)
async def cache_client():
    uri = Env.current().cache_uri
    if safe_len(uri) == 0 or uri.lower() == "memory":
        return InMemoryCacheClient()
    return await glide_client(uri)


async def close_cache_client():
    """
    The hosting service must call this method to gracefully close the cache client when the service is shutting down.
    IMPORTANT: make sure the caller has exclusive ownership while making this call.
    """
    if cache_client.cache_info().currsize > 0:
        log.info("Closing cache client")
        client = await cache_client()
        await client.close()
        cache_client.cache_invalidate()


async def cache_get(key: str) -> str | None:
    ns = Env.current().service_name
    ns_key = key if safe_len(ns) == 0 else f"{ns}:{key}"
    client = await cache_client()
    value = await client.get(ns_key)
    return None if value is None else value.decode("utf-8")


async def cache_set(key: str, value: str | None, ttl: int | None = None):
    if value is None:
        return
    ns = Env.current().service_name
    ns_key = key if safe_len(ns) == 0 else f"{ns}:{key}"
    expiry = ExpirySet(ExpiryType.SEC, ttl) if ttl is not None else None
    client = await cache_client()
    await client.set(ns_key, value, expiry=expiry)


async def cache_delete(key: str):
    ns = Env.current().service_name
    ns_key = key if safe_len(ns) == 0 else f"{ns}:{key}"
    client = await cache_client()
    await client.delete([ns_key])
