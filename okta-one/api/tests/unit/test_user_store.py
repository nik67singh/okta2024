"""Tests for UserStore writes."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.services.auth_store import (
    USER_MERGE_MAX_ATTEMPTS,
    USER_PREFIX,
    UserStore,
    UserStoreUnavailableError,
)

KEY = f"{USER_PREFIX}00u-user"


@pytest.fixture()
def server() -> fakeredis.FakeServer:
    return fakeredis.FakeServer()


@pytest.fixture()
def redis_client(server: fakeredis.FakeServer) -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis(server=server)


@pytest.fixture()
def other_client(server: fakeredis.FakeServer) -> fakeredis.FakeAsyncRedis:
    """A second connection to the same server, for a concurrent writer."""
    return fakeredis.FakeAsyncRedis(server=server)


@pytest.fixture()
def store(redis_client: fakeredis.FakeAsyncRedis) -> UserStore:
    return UserStore(redis_client, SimpleNamespace(user_record_ttl_seconds=600))


def _write_after_watch(
    redis_client: fakeredis.FakeAsyncRedis,
    other_client: fakeredis.FakeAsyncRedis,
    *,
    concurrent_writes: int,
) -> list[int]:
    """Make another client change the record after WATCH, on the first N attempts."""
    original_pipeline = redis_client.pipeline
    writes: list[int] = []

    def pipeline(*args, **kwargs):  # type: ignore[no-untyped-def]
        pipe = original_pipeline(*args, **kwargs)
        original_get = pipe.get

        async def get(key: str):  # type: ignore[no-untyped-def]
            raw = await original_get(key)
            if len(writes) < concurrent_writes:
                writes.append(1)
                record = json.loads(await other_client.get(key))
                record[f"concurrent_{len(writes)}"] = True
                await other_client.set(key, json.dumps(record))
            return raw

        pipe.get = get
        return pipe

    redis_client.pipeline = pipeline  # type: ignore[method-assign]
    return writes


@pytest.mark.asyncio
async def test_merge_preserves_keys_written_after_stale_snapshot(
    store: UserStore,
    redis_client: fakeredis.FakeAsyncRedis,
) -> None:
    await store.upsert("00u-user", {"refresh_token": "rt-1", "token_ref_id": "ref-1"})
    stale_snapshot = await store.get("00u-user")
    assert stale_snapshot is not None

    # A concurrent writer rotates the refresh token after the snapshot.
    await store.upsert("00u-user", {**stale_snapshot, "refresh_token": "rt-2"})
    stale_snapshot["token_ref_id"] = "ref-2"

    assert await store.merge("00u-user", {"token_ref_id": stale_snapshot["token_ref_id"]}) is True

    assert await store.get("00u-user") == {"refresh_token": "rt-2", "token_ref_id": "ref-2"}


@pytest.mark.asyncio
async def test_merge_retries_on_watch_error_and_commits(
    store: UserStore,
    redis_client: fakeredis.FakeAsyncRedis,
    other_client: fakeredis.FakeAsyncRedis,
) -> None:
    await redis_client.set(KEY, json.dumps({"v": 1}))
    writes = _write_after_watch(redis_client, other_client, concurrent_writes=1)

    assert await store.merge("00u-user", {"token_ref_id": "ref-2"}) is True

    assert writes == [1]
    assert await store.get("00u-user") == {"v": 1, "concurrent_1": True, "token_ref_id": "ref-2"}


@pytest.mark.asyncio
async def test_merge_raises_when_retries_are_exhausted(
    store: UserStore,
    redis_client: fakeredis.FakeAsyncRedis,
    other_client: fakeredis.FakeAsyncRedis,
) -> None:
    await redis_client.set(KEY, json.dumps({"v": 1}))
    writes = _write_after_watch(redis_client, other_client, concurrent_writes=USER_MERGE_MAX_ATTEMPTS)

    with pytest.raises(UserStoreUnavailableError):
        await store.merge("00u-user", {"token_ref_id": "ref-2"})

    assert len(writes) == USER_MERGE_MAX_ATTEMPTS
    record = await store.get("00u-user")
    assert record is not None
    assert "token_ref_id" not in record


@pytest.mark.asyncio
async def test_merge_does_not_recreate_deleted_record(
    store: UserStore,
    redis_client: fakeredis.FakeAsyncRedis,
) -> None:
    assert await store.merge("00u-user", {"v": 2}) is False

    assert await redis_client.exists(KEY) == 0


@pytest.mark.asyncio
async def test_merge_resets_sliding_ttl(
    store: UserStore,
    redis_client: fakeredis.FakeAsyncRedis,
) -> None:
    await redis_client.set(KEY, json.dumps({"v": 1}), ex=10)

    assert await store.merge("00u-user", {"v": 2}) is True

    assert await store.get("00u-user") == {"v": 2}
    assert 590 < await redis_client.ttl(KEY) <= 600


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", ["{not-json", json.dumps(["a", "list"])], ids=["invalid-json", "non-dict"])
async def test_merge_leaves_corrupt_record_as_is(
    store: UserStore,
    redis_client: fakeredis.FakeAsyncRedis,
    raw: str,
) -> None:
    await redis_client.set(KEY, raw)

    assert await store.merge("00u-user", {"v": 2}) is False

    assert (await redis_client.get(KEY)).decode() == raw


@pytest.mark.asyncio
async def test_merge_maps_redis_error_to_user_store_unavailable() -> None:
    broken_redis = MagicMock()
    broken_redis.pipeline.return_value.__aenter__ = AsyncMock(side_effect=RedisConnectionError("down"))
    broken_redis.pipeline.return_value.__aexit__ = AsyncMock(return_value=False)
    store = UserStore(broken_redis, SimpleNamespace(user_record_ttl_seconds=600))

    with pytest.raises(UserStoreUnavailableError):
        await store.merge("00u-user", {"v": 2})


@pytest.mark.asyncio
async def test_merge_rejects_empty_user_sub(store: UserStore) -> None:
    with pytest.raises(ValueError):
        await store.merge("", {"v": 2})
