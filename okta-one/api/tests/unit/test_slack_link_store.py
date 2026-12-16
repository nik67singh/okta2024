"""Unit tests for app.services.auth_store.SlackLinkStore."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import fakeredis
import pytest

from app.services.auth_store import (
    SLACK_LINK_PREFIX,
    SLACK_LINK_TTL,
    SlackLinkStore,
)


@pytest.fixture
def redis_client() -> fakeredis.FakeRedis:
    return fakeredis.FakeRedis()


@pytest.fixture
def store(redis_client: fakeredis.FakeRedis) -> SlackLinkStore:
    return SlackLinkStore(redis_client)


INTENT = {
    "enterprise_id": "E123ENTERPRISE",
    "slack_user_id": "U456USER",
    "channel_id": "D789CHANNEL",
    "thread_ts": "1726790000.123456",
}


def test_create_returns_opaque_token(store: SlackLinkStore) -> None:
    token = store.create(**INTENT)
    # token_urlsafe(32) — no Slack ids recoverable from the token itself.
    assert len(token) >= 40
    for value in INTENT.values():
        assert value not in token


def test_create_then_pop_roundtrip(store: SlackLinkStore) -> None:
    token = store.create(**INTENT)
    assert store.pop(token) == INTENT


def test_pop_is_single_use(store: SlackLinkStore) -> None:
    """Second redemption must fail — this is what blocks link replay."""
    token = store.create(**INTENT)
    assert store.pop(token) is not None
    assert store.pop(token) is None


def test_pop_uses_atomic_getdel(store: SlackLinkStore) -> None:
    """GET-then-DELETE would let two concurrent redemptions both see the payload
    and bind one Slack account to two Okta identities."""
    redis_client = MagicMock()
    redis_client.getdel.return_value = json.dumps(INTENT)
    store = SlackLinkStore(redis_client)

    assert store.pop("tok") == INTENT
    redis_client.getdel.assert_called_once()
    # A non-atomic implementation would show up as a separate get/delete pair.
    redis_client.get.assert_not_called()
    redis_client.delete.assert_not_called()


def test_create_sets_ttl(store: SlackLinkStore, redis_client: fakeredis.FakeRedis) -> None:
    token = store.create(**INTENT)
    ttl = redis_client.ttl(f"{SLACK_LINK_PREFIX}{token}")
    assert 0 < ttl <= SLACK_LINK_TTL


def test_expired_token_pops_none(store: SlackLinkStore, redis_client: fakeredis.FakeRedis) -> None:
    token = store.create(**INTENT)
    redis_client.delete(f"{SLACK_LINK_PREFIX}{token}")  # simulate TTL lapse
    assert store.pop(token) is None


def test_tokens_are_unique(store: SlackLinkStore) -> None:
    tokens = {store.create(**INTENT) for _ in range(20)}
    assert len(tokens) == 20


@pytest.mark.parametrize("token", ["", "never-issued", "x" * 64])
def test_pop_rejects_unknown_tokens(store: SlackLinkStore, token: str) -> None:
    assert store.pop(token) is None


def test_pop_tolerates_corrupt_payload(
    store: SlackLinkStore, redis_client: fakeredis.FakeRedis
) -> None:
    redis_client.setex(f"{SLACK_LINK_PREFIX}bad", 900, "{not-json")
    assert store.pop("bad") is None


def test_pop_rejects_non_dict_payload(
    store: SlackLinkStore, redis_client: fakeredis.FakeRedis
) -> None:
    redis_client.setex(f"{SLACK_LINK_PREFIX}arr", 900, json.dumps(["not", "a", "dict"]))
    assert store.pop("arr") is None


def test_non_grid_empty_enterprise_id_roundtrips(store: SlackLinkStore) -> None:
    """'' is the non-Grid default and must survive the round trip."""
    token = store.create(
        enterprise_id="",
        slack_user_id="U1",
        channel_id="D1",
        thread_ts="1.1",
    )
    popped = store.pop(token)
    assert popped is not None
    assert popped["enterprise_id"] == ""
