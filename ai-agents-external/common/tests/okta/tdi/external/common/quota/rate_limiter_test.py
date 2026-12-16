import asyncio
import math
import time

import pytest
from glide_shared import Batch

from okta.tdi.external.common.quota.rate_limiter import ValkeyRateLimiter


class GlideClientMock:

    def __init__(self, conflict=False, init_state: tuple[str, bytes] | None = None) -> None:
        self.watching = set()
        self.conflict = conflict
        self.cache = {} if init_state is None else {init_state[0]: init_state[1]}

    async def watch(self, keys: list[str]):
        self.watching.update(keys)

    async def get(self, key: str) -> bytes | None:
        return self.cache.get(key)

    def get_float(self, key: str) -> float | None:
        value = self.cache.get(key)
        return float(value.decode("utf-8")) if value is not None else None

    def get_available(self, key: str, rps: float) -> int:
        return int(math.floor((time.time() - float(self.cache[key].decode("utf-8"))) * rps))

    async def unwatch(self):
        self.watching.clear()

    async def exec(self, batch: Batch, raise_on_error=False) -> list[str] | None:
        if self.conflict:
            return None
        _, command_data = batch.commands[0]
        self.cache[command_data[0]] = command_data[1].encode("utf-8")
        return ["OK"]


@pytest.mark.asyncio
async def test_no_bucket():
    bucket_name = "test:rate_limiter"
    mock_client = GlideClientMock(
        conflict=False,
        init_state=None
    )
    rps = 3
    burst = 5
    limiter = ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name, client=mock_client)
    assert await limiter.is_allowed()
    assert len(mock_client.cache) == 1
    assert mock_client.get_available(bucket_name, rps) == burst - 1


@pytest.mark.asyncio
async def test_stale_bucket():
    bucket_name = "test:rate_limiter"
    mock_client = GlideClientMock(
        conflict=False,
        init_state=(bucket_name, b"123.456"),
    )
    rps = 3
    burst = 5
    limiter = ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name, client=mock_client)
    assert await limiter.is_allowed()
    assert len(mock_client.cache) == 1
    assert mock_client.get_available(bucket_name, rps) == burst - 1


@pytest.mark.asyncio
async def test_rate_limits():
    bucket_name = "test:rate_limiter"
    mock_client = GlideClientMock(
        conflict=False,
        init_state=None,
    )
    rps = 0.01  # 1 req per 100 seconds
    burst = 1
    limiter = ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name, client=mock_client)
    assert await limiter.is_allowed()
    assert not await limiter.is_allowed()
    assert not await limiter.until_allowed(timeout=0.1)  # should not become available within 0.1 second


@pytest.mark.asyncio
async def test_rate_refill():
    bucket_name = "test:rate_limiter"
    mock_client = GlideClientMock(
        conflict=False,
        init_state=None,
    )
    rps = 10  # 1 req per 0.1 second
    burst = 1
    limiter = ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name, client=mock_client)
    await asyncio.sleep(0.11)
    assert await limiter.is_allowed()
    assert not await limiter.is_allowed()
    assert await limiter.until_allowed(timeout=0.2)  # must become available within 0.2 seconds


@pytest.mark.asyncio
async def test_rate_conflict():
    bucket_name = "test:rate_limiter"
    mock_client = GlideClientMock(
        conflict=True,
        init_state=(bucket_name, str(time.time() - 5).encode("utf-8")),
    )
    rps = 10  # 1 req per 0.1 second
    burst = 5
    limiter = ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name, client=mock_client)
    assert not await limiter.is_allowed()


@pytest.mark.asyncio
async def test_rate_buffer():
    bucket_name = "test:rate_limiter"
    mock_client = GlideClientMock(
        conflict=False,
        init_state=(bucket_name, str(time.time() - 5).encode("utf-8")),
    )
    rps = 10  # 1 req per 0.1 second
    burst = 50
    buffer_size = 5
    limiter = ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name, client=mock_client, buffer_size=buffer_size)
    assert await limiter.is_allowed()  # will prefetch buffer_size tokens and use 1
    mock_client.conflict = True
    for _ in range(buffer_size - 1):
        assert await limiter.is_allowed()
    assert not await limiter.is_allowed()  # ran out of buffered tokens
    mock_client.conflict = False
    assert await limiter.is_allowed()


@pytest.mark.asyncio
async def test_rate_small():
    bucket_name = "test:rate_limiter"
    mock_client = GlideClientMock(
        conflict=False,
        init_state=None,
    )
    rps = 1e-6
    burst = 5
    limiter = ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name, client=mock_client)
    for _ in range(burst):
        assert await limiter.is_allowed()
    assert not await limiter.is_allowed()


@pytest.mark.asyncio
async def test_rate_zero():
    bucket_name = "test:rate_limiter"
    mock_client = GlideClientMock(
        conflict=False,
        init_state=None,
    )
    rps = 1e-12  # with such RPS even time from start of epoch would not be enough to fill the bucket, so whatever burst is, bucket is always empty
    burst = 5
    limiter = ValkeyRateLimiter(rps=rps, burst=burst, bucket_name=bucket_name, client=mock_client)
    assert not await limiter.is_allowed()
