"""Unit tests for app.services.hitl_thread_lock — per-thread mutex."""

from __future__ import annotations

import fakeredis
import pytest

from app.services.hitl_thread_lock import HITL_LOCK_PREFIX, HitlThreadLock


@pytest.fixture()
def redis_client() -> fakeredis.FakeRedis:
    # decode_responses=True mirrors the production sync client (core/redis.py),
    # so the fencing-token compare in unlock() sees a str, not bytes.
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture()
def lock(redis_client: fakeredis.FakeRedis) -> HitlThreadLock:
    return HitlThreadLock(redis_client, lock_ttl=300)


THREAD_ID = "thread-abc-123"


# ---------------------------------------------------------------------------
# Locking — concurrency guard
# ---------------------------------------------------------------------------


def test_try_lock_first_call_returns_token(lock: HitlThreadLock) -> None:
    token = lock.try_lock(THREAD_ID)
    assert isinstance(token, str) and token


def test_try_lock_second_call_returns_none(lock: HitlThreadLock) -> None:
    assert lock.try_lock(THREAD_ID)
    assert lock.try_lock(THREAD_ID) is None


def test_unlock_with_token_allows_reacquire(lock: HitlThreadLock) -> None:
    token = lock.try_lock(THREAD_ID)
    assert token is not None
    assert lock.unlock(THREAD_ID, token) is True
    assert lock.try_lock(THREAD_ID)


def test_lock_is_per_thread(lock: HitlThreadLock) -> None:
    assert lock.try_lock("thread-A")
    # Different thread — independent lock.
    assert lock.try_lock("thread-B")
    # Same thread again — still held.
    assert lock.try_lock("thread-A") is None


def test_unlock_when_unlocked_is_noop(lock: HitlThreadLock) -> None:
    # Releasing a lock nobody holds does not raise and reports no release.
    assert lock.unlock(THREAD_ID, "some-token") is False
    assert lock.try_lock(THREAD_ID)


def test_unlock_with_wrong_token_does_not_release(lock: HitlThreadLock) -> None:
    """The fencing check: a stale unlock() must not free a lock it no longer
    owns (I-028)."""
    token = lock.try_lock(THREAD_ID)
    assert token is not None
    # A different request's token must not release this lock.
    assert lock.unlock(THREAD_ID, "not-my-token") is False
    # Lock is still held — a fresh acquire fails.
    assert lock.try_lock(THREAD_ID) is None
    # The genuine holder can still release it.
    assert lock.unlock(THREAD_ID, token) is True


def test_stale_unlock_does_not_delete_reacquired_lock(lock: HitlThreadLock) -> None:
    """Simulate the TTL-expiry race: request A's lock expires, request B
    re-acquires, then A's late unlock() fires — it must be a no-op."""
    token_a = lock.try_lock(THREAD_ID)
    assert token_a is not None
    # Simulate A's lock expiring and B re-acquiring by hand.
    assert lock.unlock(THREAD_ID, token_a) is True
    token_b = lock.try_lock(THREAD_ID)
    assert token_b is not None and token_b != token_a
    # A's late unlock() with its old token must not disturb B's lock.
    assert lock.unlock(THREAD_ID, token_a) is False
    assert lock.try_lock(THREAD_ID) is None  # still B's


def test_unlock_empty_token_is_noop(lock: HitlThreadLock) -> None:
    token = lock.try_lock(THREAD_ID)
    assert token is not None
    assert lock.unlock(THREAD_ID, "") is False
    # Lock untouched.
    assert lock.try_lock(THREAD_ID) is None


def test_lock_applies_ttl(
    lock: HitlThreadLock, redis_client: fakeredis.FakeRedis
) -> None:
    lock.try_lock(THREAD_ID)
    ttl = redis_client.ttl(f"{HITL_LOCK_PREFIX}{THREAD_ID}")
    assert 0 < ttl <= 300


def test_custom_lock_ttl(
    redis_client: fakeredis.FakeRedis,
) -> None:
    custom = HitlThreadLock(redis_client, lock_ttl=10)
    custom.try_lock(THREAD_ID)
    assert redis_client.ttl(f"{HITL_LOCK_PREFIX}{THREAD_ID}") <= 10
