"""Unit tests for OktaTokenStore in app.services.auth_store."""

from __future__ import annotations

import json
import time
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
import pytest_asyncio

from app.core.config import get_settings
from app.core.crypto import decrypt_token, encrypt_token
from app.services.auth_store import (
    USERTOKEN_PREFIX,
    OktaTokenStore,
    RefreshTemporarilyFailedError,
    RefreshTokenInvalidError,
    TokenStoreUnavailableError,
    UserStoreUnavailableError,
)
from app.services.okta_auth import OktaRefreshUnavailableError


def _settings(buffer: int = 300) -> MagicMock:
    real = get_settings()
    settings = MagicMock()
    settings.token_secret = real.token_secret
    settings.access_token_refresh_buffer_seconds = buffer
    return settings


@pytest_asyncio.fixture
async def async_redis():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    try:
        yield client
    finally:
        await client.aclose()


@pytest.fixture
def user_store() -> MagicMock:
    store = MagicMock()
    store.touch = AsyncMock(return_value=None)
    store.upsert = AsyncMock(return_value=None)
    store.merge = AsyncMock(return_value=True)
    return store


@pytest_asyncio.fixture
async def store(async_redis, user_store):
    return OktaTokenStore(async_redis, _settings(), user_store)


async def test_store_and_get_roundtrip(store: OktaTokenStore) -> None:
    user_sub = "00u-store-roundtrip"
    await store.store(user_sub, "at-123", expires_in=3600)

    got = await store.get(user_sub)
    assert got is not None
    assert got["access_token"] == "at-123"
    now = int(time.time())
    assert now + 3500 <= got["expires_at"] <= now + 3700


async def test_store_encrypts_access_token(
    store: OktaTokenStore,
    async_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    user_sub = "00u-encrypted"
    await store.store(user_sub, "plain-token-xyz", expires_in=60)

    raw = await async_redis.get(f"{USERTOKEN_PREFIX}{user_sub}")
    assert raw is not None
    assert "plain-token-xyz" not in raw
    payload = json.loads(raw)
    decrypted = decrypt_token(payload["access_token"], get_settings().token_secret)
    assert decrypted == "plain-token-xyz"


async def test_store_sets_ttl(
    store: OktaTokenStore,
    async_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    user_sub = "00u-ttl"
    await store.store(user_sub, "at", expires_in=120)

    ttl = await async_redis.ttl(f"{USERTOKEN_PREFIX}{user_sub}")
    assert 0 < ttl <= 120


async def test_store_rejects_empty_access_token(store: OktaTokenStore) -> None:
    with pytest.raises(ValueError, match="non-empty"):
        await store.store("00u-empty", "", expires_in=3600)


async def test_store_rejects_non_positive_expires_in(store: OktaTokenStore) -> None:
    with pytest.raises(ValueError, match="positive"):
        await store.store("00u-empty", "at", expires_in=0)


async def test_get_returns_none_when_missing(store: OktaTokenStore) -> None:
    assert await store.get("00u-missing") is None


async def test_get_returns_none_on_corrupt_json(
    store: OktaTokenStore,
    async_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    user_sub = "00u-corrupt-json"
    await async_redis.setex(f"{USERTOKEN_PREFIX}{user_sub}", 60, "{{not-json")
    assert await store.get(user_sub) is None


async def test_get_returns_none_when_decrypt_fails(
    store: OktaTokenStore,
    async_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    user_sub = "00u-bad-cipher"
    payload = {"access_token": "not-a-fernet-token", "expires_at": int(time.time()) + 3600}
    await async_redis.setex(f"{USERTOKEN_PREFIX}{user_sub}", 60, json.dumps(payload))
    assert await store.get(user_sub) is None


async def test_get_returns_none_when_expires_at_is_missing(
    store: OktaTokenStore,
    async_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    user_sub = "00u-no-expiry"
    payload = {"access_token": encrypt_token("at", get_settings().token_secret)}
    await async_redis.setex(f"{USERTOKEN_PREFIX}{user_sub}", 60, json.dumps(payload))
    assert await store.get(user_sub) is None


async def test_delete_removes_entry(
    store: OktaTokenStore,
    async_redis: fakeredis.aioredis.FakeRedis,
) -> None:
    user_sub = "00u-delete"
    await store.store(user_sub, "at", expires_in=60)
    await store.delete(user_sub)
    assert await async_redis.get(f"{USERTOKEN_PREFIX}{user_sub}") is None


async def test_delete_swallows_redis_error() -> None:
    broken_redis = MagicMock()
    broken_redis.delete = AsyncMock(side_effect=_raise_redis_error)
    store = OktaTokenStore(broken_redis, _settings(), MagicMock())
    await store.delete("00u-any")


def _raise_redis_error(*_args, **_kwargs):
    from redis.exceptions import RedisError

    raise RedisError("boom")


async def test_ensure_fresh_returns_existing_when_not_expiring(
    store: OktaTokenStore,
    user_store: MagicMock,
) -> None:
    user_sub = "00u-live"
    await store.store(user_sub, "at-live", expires_in=3600)

    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock()

    result = await store.ensure_fresh(user_sub, {"refresh_token": "ignored"}, okta_auth)

    assert result == "at-live"
    okta_auth.refresh_access_token.assert_not_called()
    user_store.touch.assert_awaited_once_with(user_sub)


async def test_ensure_fresh_refreshes_when_no_token_stored(
    store: OktaTokenStore,
    user_store: MagicMock,
) -> None:
    user_sub = "00u-refresh"
    user_record = {
        "refresh_token": encrypt_token("rt-original", get_settings().token_secret),
    }
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={"access_token": "at-new", "expires_in": 3600},
    )

    result = await store.ensure_fresh(user_sub, user_record, okta_auth)

    assert result == "at-new"
    okta_auth.refresh_access_token.assert_awaited_once_with("rt-original")
    got = await store.get(user_sub)
    assert got is not None
    assert got["access_token"] == "at-new"
    user_store.touch.assert_awaited_once_with(user_sub)


async def test_ensure_fresh_refreshes_when_within_buffer(
    store: OktaTokenStore,
) -> None:
    user_sub = "00u-buffer"
    await store.store(user_sub, "at-old", expires_in=60)
    user_record = {
        "refresh_token": encrypt_token("rt-original", get_settings().token_secret),
    }
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={"access_token": "at-refreshed", "expires_in": 3600},
    )

    result = await store.ensure_fresh(user_sub, user_record, okta_auth)
    assert result == "at-refreshed"


async def test_ensure_fresh_persists_rotated_refresh_token_to_user_record(
    store: OktaTokenStore,
    user_store: MagicMock,
) -> None:
    user_sub = "00u-rotated-refresh"
    user_record = {
        "user": {"sub": user_sub},
        "refresh_token": encrypt_token("rt-original", get_settings().token_secret),
    }
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={
            "access_token": "at-new",
            "expires_in": 3600,
            "refresh_token": "rt-rotated",
        },
    )

    await store.ensure_fresh(user_sub, user_record, okta_auth)

    assert decrypt_token(user_record["refresh_token"], get_settings().token_secret) == "rt-rotated"
    user_store.upsert.assert_not_awaited()
    user_store.merge.assert_awaited_once_with(user_sub, {"refresh_token": user_record["refresh_token"]})


async def test_ensure_fresh_without_rotation_leaves_refresh_token_untouched(
    store: OktaTokenStore,
    user_store: MagicMock,
) -> None:
    user_sub = "00u-no-rotation"
    original = encrypt_token("rt-unchanged", get_settings().token_secret)
    user_record = {"refresh_token": original}
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={"access_token": "at-new", "expires_in": 3600},
    )

    await store.ensure_fresh(user_sub, user_record, okta_auth)

    assert user_record["refresh_token"] == original
    user_store.merge.assert_not_awaited()
    user_store.touch.assert_awaited_once_with(user_sub)


async def test_ensure_fresh_updates_id_token_when_okta_returns_one(
    store: OktaTokenStore,
    user_store: MagicMock,
) -> None:
    user_sub = "00u-id-token"
    user_record = {
        "refresh_token": encrypt_token("rt-original", get_settings().token_secret),
        "id_token": encrypt_token("id-token-old", get_settings().token_secret),
    }
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={
            "access_token": "at-new",
            "expires_in": 3600,
            "id_token": "id-token-fresh",
        },
    )

    await store.ensure_fresh(user_sub, user_record, okta_auth)

    assert decrypt_token(user_record["id_token"], get_settings().token_secret) == "id-token-fresh"
    user_store.upsert.assert_not_awaited()
    user_store.merge.assert_awaited_once_with(user_sub, {"id_token": user_record["id_token"]})


async def test_ensure_fresh_merges_both_rotated_tokens(
    store: OktaTokenStore,
    user_store: MagicMock,
) -> None:
    user_sub = "00u-both-rotated"
    user_record = {
        "user": {"sub": user_sub},
        "refresh_token": encrypt_token("rt-original", get_settings().token_secret),
        "agent_refresh_token": "dex-refresh",
    }
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={
            "access_token": "at-new",
            "expires_in": 3600,
            "refresh_token": "rt-rotated",
            "id_token": "id-token-fresh",
        },
    )

    await store.ensure_fresh(user_sub, user_record, okta_auth)

    user_store.merge.assert_awaited_once_with(user_sub, {
        "id_token": user_record["id_token"],
        "refresh_token": user_record["refresh_token"],
    })


async def test_ensure_fresh_continues_when_user_record_was_deleted(
    store: OktaTokenStore,
    user_store: MagicMock,
) -> None:
    user_sub = "00u-deleted"
    user_record = {"refresh_token": encrypt_token("rt-original", get_settings().token_secret)}
    user_store.merge = AsyncMock(return_value=False)
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={"access_token": "at-new", "expires_in": 3600, "refresh_token": "rt-rotated"},
    )

    assert await store.ensure_fresh(user_sub, user_record, okta_auth) == "at-new"
    user_store.upsert.assert_not_awaited()


async def test_ensure_fresh_maps_user_store_outage_on_rotation(
    store: OktaTokenStore,
    user_store: MagicMock,
) -> None:
    user_record = {"refresh_token": encrypt_token("rt-original", get_settings().token_secret)}
    user_store.merge = AsyncMock(side_effect=UserStoreUnavailableError("redis down"))
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={"access_token": "at-new", "expires_in": 3600, "refresh_token": "rt-rotated"},
    )

    with pytest.raises(TokenStoreUnavailableError):
        await store.ensure_fresh("00u-outage", user_record, okta_auth)


async def test_ensure_fresh_no_id_token_in_response_leaves_id_token_untouched(
    store: OktaTokenStore,
    user_store: MagicMock,
) -> None:
    user_sub = "00u-id-token-unchanged"
    original = encrypt_token("id-token-original", get_settings().token_secret)
    user_record = {
        "refresh_token": encrypt_token("rt", get_settings().token_secret),
        "id_token": original,
    }
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={"access_token": "at-new", "expires_in": 3600},
    )

    await store.ensure_fresh(user_sub, user_record, okta_auth)

    assert user_record["id_token"] == original
    user_store.merge.assert_not_awaited()
    user_store.touch.assert_awaited_once_with(user_sub)


async def test_ensure_fresh_raises_when_no_refresh_token_in_user_record(
    store: OktaTokenStore,
) -> None:
    with pytest.raises(RefreshTokenInvalidError, match="no refresh_token"):
        await store.ensure_fresh("00u-missing-refresh", {}, MagicMock())


async def test_ensure_fresh_raises_when_refresh_token_undecryptable(
    store: OktaTokenStore,
) -> None:
    user_record = {"refresh_token": "not-a-valid-fernet-ciphertext"}
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock()

    with pytest.raises(RefreshTokenInvalidError, match="could not be decrypted"):
        await store.ensure_fresh("00u-bad-refresh", user_record, okta_auth)

    okta_auth.refresh_access_token.assert_not_called()


async def test_ensure_fresh_raises_when_okta_rejects_refresh(
    store: OktaTokenStore,
) -> None:
    user_record = {"refresh_token": encrypt_token("rt", get_settings().token_secret)}
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(return_value=None)

    with pytest.raises(RefreshTokenInvalidError, match="revoked or expired"):
        await store.ensure_fresh("00u-rejected-refresh", user_record, okta_auth)


async def test_ensure_fresh_reports_okta_rejection_as_a_dead_token(
    store: OktaTokenStore,
) -> None:
    user_record = {"refresh_token": encrypt_token("rt", get_settings().token_secret)}
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(return_value=None)

    with pytest.raises(RefreshTokenInvalidError) as excinfo:
        await store.ensure_fresh("00u-rejected-refresh", user_record, okta_auth)

    assert not isinstance(excinfo.value, RefreshTemporarilyFailedError)


async def test_ensure_fresh_reports_an_unreachable_okta_as_temporary(
    store: OktaTokenStore,
) -> None:
    # Okta unreachable or 5xx says nothing about the token: callers that would
    # otherwise discard the record must be able to tell this apart.
    user_record = {"refresh_token": encrypt_token("rt", get_settings().token_secret)}
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(side_effect=OktaRefreshUnavailableError("503"))

    with pytest.raises(RefreshTemporarilyFailedError, match="Unexpected error"):
        await store.ensure_fresh("00u-okta-down", user_record, okta_auth)


async def test_ensure_fresh_raises_when_refresh_response_missing_access_token(
    store: OktaTokenStore,
) -> None:
    user_record = {"refresh_token": encrypt_token("rt", get_settings().token_secret)}
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(return_value={"expires_in": 3600})

    with pytest.raises(RefreshTemporarilyFailedError, match="no access_token"):
        await store.ensure_fresh("00u-missing-access-token", user_record, okta_auth)


async def test_ensure_fresh_raises_when_refresh_response_has_zero_expires_in(
    store: OktaTokenStore,
) -> None:
    user_record = {"refresh_token": encrypt_token("rt", get_settings().token_secret)}
    okta_auth = MagicMock()
    okta_auth.refresh_access_token = AsyncMock(
        return_value={"access_token": "at", "expires_in": 0},
    )

    with pytest.raises(RefreshTemporarilyFailedError, match="non-positive"):
        await store.ensure_fresh("00u-zero-expiry", user_record, okta_auth)


async def test_store_raises_token_store_unavailable_on_redis_error() -> None:
    broken_redis = MagicMock()
    broken_redis.setex = AsyncMock(side_effect=_raise_redis_error)
    store = OktaTokenStore(broken_redis, _settings(), MagicMock())

    with pytest.raises(TokenStoreUnavailableError):
        await store.store("00u-broken", "at", expires_in=60)


async def test_get_raises_token_store_unavailable_on_redis_error() -> None:
    broken_redis = MagicMock()
    broken_redis.get = AsyncMock(side_effect=_raise_redis_error)
    store = OktaTokenStore(broken_redis, _settings(), MagicMock())

    with pytest.raises(TokenStoreUnavailableError):
        await store.get("00u-broken")
