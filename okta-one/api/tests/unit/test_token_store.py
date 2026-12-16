"""Unit tests for app.services.token_store — Redis-backed token lifecycle."""

from __future__ import annotations

import fakeredis
import pytest

from app.services.auth_store import KEY_PREFIX, TokenStore


@pytest.fixture()
def redis_client() -> fakeredis.FakeRedis:
    """In-memory Redis substitute — isolated per test."""
    return fakeredis.FakeRedis()


@pytest.fixture()
def store(redis_client: fakeredis.FakeRedis) -> TokenStore:
    return TokenStore(redis_client, ttl=900)


TOKENS = {"servicenow": "token-sn-abc", "jira": "token-jira-xyz"}
USER_SUB = "00u1abcdef"


# ---------------------------------------------------------------------------
# store → resolve round-trip
# ---------------------------------------------------------------------------


def test_store_returns_ref_id(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    assert ref_id and len(ref_id) == 36  # UUID format


def test_resolve_tokens_roundtrip(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    resolved = store.resolve_tokens(ref_id)
    assert resolved == TOKENS


def test_resolve_single_token(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    assert store.resolve_token(ref_id, "servicenow") == "token-sn-abc"
    assert store.resolve_token(ref_id, "jira") == "token-jira-xyz"


def test_resolve_unknown_ref_id_returns_none(store: TokenStore) -> None:
    assert store.resolve_tokens("00000000-0000-0000-0000-000000000000") is None


def test_resolve_single_missing_connector_returns_none(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    assert store.resolve_token(ref_id, "github") is None


def test_is_valid_after_store(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    assert store.is_valid(ref_id) is True


def test_is_valid_unknown_returns_false(store: TokenStore) -> None:
    assert store.is_valid("no-such-ref") is False


# ---------------------------------------------------------------------------
# revoke
# ---------------------------------------------------------------------------


def test_revoke_removes_tokens(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    assert store.revoke(ref_id) is True
    assert store.resolve_tokens(ref_id) is None
    assert store.is_valid(ref_id) is False


def test_revoke_unknown_returns_false(store: TokenStore) -> None:
    assert store.revoke("no-such-ref") is False


# ---------------------------------------------------------------------------
# refresh
# ---------------------------------------------------------------------------


def test_refresh_replaces_tokens(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    new_tokens = {"servicenow": "new-token-sn", "jira": "new-token-jira"}
    returned_ref = store.refresh(ref_id, new_tokens, USER_SUB)

    assert returned_ref == ref_id  # same ref_id, not a new one
    assert store.resolve_tokens(ref_id) == new_tokens


def test_refresh_filters_out_none_tokens(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    store.refresh(ref_id, {"servicenow": "new-token", "jira": None}, USER_SUB)
    resolved = store.resolve_tokens(ref_id)
    assert resolved == {"servicenow": "new-token"}  # None-valued entry dropped


# ---------------------------------------------------------------------------
# store with all-None tokens — edge case
# ---------------------------------------------------------------------------


def test_store_all_none_tokens_still_returns_ref_id(store: TokenStore) -> None:
    """store_tokens with no active tokens logs a warning but returns a UUID."""
    ref_id = store.store_tokens({"servicenow": None}, USER_SUB)
    assert ref_id and len(ref_id) == 36
    # Key is NOT written to Redis when there are no active tokens
    assert store.resolve_tokens(ref_id) is None


# ---------------------------------------------------------------------------
# TTL is applied
# ---------------------------------------------------------------------------


def test_store_sets_ttl(store: TokenStore, redis_client: fakeredis.FakeRedis) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    key = f"{KEY_PREFIX}{ref_id}"
    ttl = redis_client.ttl(key)
    assert 0 < ttl <= 900


def test_store_custom_ttl(store: TokenStore, redis_client: fakeredis.FakeRedis) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB, ttl=60)
    key = f"{KEY_PREFIX}{ref_id}"
    assert redis_client.ttl(key) <= 60


# ---------------------------------------------------------------------------
# ttl — Phase 2 proactive ref_id refresh support
# ---------------------------------------------------------------------------


def test_ttl_returns_positive_seconds_after_store(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    remaining = store.ttl(ref_id)
    assert remaining is not None
    assert 0 < remaining <= 900


def test_ttl_returns_none_for_unknown_ref(store: TokenStore) -> None:
    assert store.ttl("no-such-ref") is None


def test_ttl_returns_none_for_revoked_ref(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB)
    store.revoke(ref_id)
    assert store.ttl(ref_id) is None


def test_ttl_reflects_custom_ttl(store: TokenStore) -> None:
    ref_id = store.store_tokens(TOKENS, USER_SUB, ttl=120)
    remaining = store.ttl(ref_id)
    assert remaining is not None
    assert 0 < remaining <= 120
