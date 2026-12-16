import asyncio
import json
from contextlib import asynccontextmanager
from enum import Enum
from functools import lru_cache
from typing import Mapping, AsyncIterator, AsyncGenerator

import aiohttp

from okta.tdi.external.common.utils import default_if_none, safe_len, logger, filter_none, check_true, safe_decode

log = logger(__name__)


class AgentHeaders(Enum):
    IS_AUTHENTICATED = "X-Authenticated"
    IDENTITY_REF_ID = "X-Identity-Ref-Id"

    def lower(self) -> str:
        return self.value.lower()

    def lower_encoded(self) -> bytes:
        return self.lower().encode("utf-8")


def new_http_client() -> aiohttp.ClientSession:
    """
    Configure here aiohttp ClientSession with connection pooling etc., based on env settings.
    Note: this should be used when you explicitly want a new ClientSession instance instead of the cached one from http_client().
    :return: new (not cached) aiohttp ClientSession instance
    """
    return aiohttp.ClientSession()


@lru_cache(maxsize=1)
def http_client() -> aiohttp.ClientSession:
    """
    Configure here aiohttp ClientSession with connection pooling etc., based on env settings.
    Note: the cached ClientSession must not be used between multiple threads (different event loops).
    :return: cached aiohttp ClientSession instance (created once per process).
    """
    return new_http_client()


@asynccontextmanager
async def http_json(url: str, payload: dict = None, method: str = None,
                    headers: Mapping[str, str] = None, cookies: dict = None, timeout=300,
                    is_cached_session=True) -> AsyncGenerator[aiohttp.ClientResponse, None]:
    kwargs = filter_none({
        "url": url,
        "json": payload,
        "headers": headers,
        "cookies": cookies,
        "timeout": timeout,
        "method": default_if_none(method, "POST" if safe_len(payload) > 0 else "GET")
    })
    need_new = not is_cached_session or http_client().closed
    if is_cached_session and need_new:
        log.warning("Wrong usage of cached HTTP client session, it was closed during runtime, creating a new one")
    client = new_http_client() if need_new else http_client()
    try:
        yield await client.request(**kwargs)
    finally:
        if need_new:
            await client.close()


async def fetch_json(url: str, payload: dict = None, method: str = None,
                     headers: Mapping[str, str] = None, cookies: dict = None, timeout=300, is_cached_session=True,
                     reconnect_attempts=5) -> dict:
    attempt = 1
    while attempt <= max(1, reconnect_attempts):
        try:
            async with http_json(url=url, payload=payload, method=method, headers=headers, cookies=cookies,
                                 timeout=timeout, is_cached_session=is_cached_session) as response:
                json_body = await response.json()
                # do not use response.raise_for_status() as it considers any response < 400 as successful
                # and doesn't capture body which may contain useful error information
                check_true(
                    response.status == 200 or response.status == 201,
                    msg=f"Response status {response.status}: {response.reason}, body: {json_body}"
                )
                return json_body
        except aiohttp.client_exceptions.ServerDisconnectedError:
            log.warning("Server abruptly disconnected, reconnecting...")
            attempt += 1
    raise Exception(f"Server keep disconnecting after {reconnect_attempts} attempts")


async def stream_json(url: str, payload: dict = None, method: str = None,
                      headers: Mapping[str, str] = None, timeout=300, is_cached_session=True,
                      reconnect_attempts=5) -> AsyncIterator[dict]:
    """
    Simple SSE client as an async generator, no re-connect and doesn't use Last-Event-Id header.
    It is assumed that each event is a complete JSON object, so the client yields deserialized JSON dicts.
    """
    streamed_headers = {
        **default_if_none(headers, {}),
        aiohttp.hdrs.ACCEPT: "text/event-stream",
        aiohttp.hdrs.CACHE_CONTROL: "no-cache"
    }
    attempt = 1
    while attempt <= max(1, reconnect_attempts):
        try:
            async with http_json(url=url, payload=payload, method=method, headers=streamed_headers,
                                 timeout=timeout, is_cached_session=is_cached_session) as response:
                async for encoded in response.content:
                    if response.status == 204:  # no more data
                        return
                    line = safe_decode(encoded)
                    if safe_len(line) == 0:
                        continue
                    fields = line.strip().split(":", maxsplit=1)
                    event_name, event_data = [it.strip() for it in fields] if len(fields) == 2 else ["", ""]
                    if event_name == "event" and event_data == "done":
                        return
                    if event_name == "data" and safe_len(event_data) > 0:
                        yield json.loads(event_data)
        except aiohttp.client_exceptions.ServerDisconnectedError:
            log.warning("Server abruptly disconnected, reconnecting...")
            attempt += 1
    raise Exception(f"Server keep disconnecting after {reconnect_attempts} attempts")


def awaited_fetch_json(url: str, payload: dict = None, method: str = None,
                     headers: dict = None, timeout=10, is_cached_session=True) -> dict:
    """
    Must be run only from non-async context, it creates a new event loop to run the async fetch_json function.
    If you are already in an async context, please call fetch_json directly.
    """
    return asyncio.run(fetch_json(url=url, payload=payload, method=method,
                                  headers=headers, timeout=timeout, is_cached_session=is_cached_session))
