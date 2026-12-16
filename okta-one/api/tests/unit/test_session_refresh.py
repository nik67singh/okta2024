"""Unit tests for services.session.refresh_ref_id_if_stale."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import fakeredis
import pytest

from app.core.config import get_settings
from app.core.crypto import encrypt_token
from app.services.session import RefIdRefreshError, refresh_ref_id_if_stale


@pytest.fixture
def redis_client() -> fakeredis.FakeRedis:
    return fakeredis.FakeRedis()


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def token_store_stub():
    store = MagicMock()
    store.ttl.return_value = None
    return store


@pytest.fixture
def registry_stub():
    registry = MagicMock()
    registry.__iter__ = lambda self: iter([])
    return registry


@pytest.fixture
def user_store_stub():
    store = MagicMock()
    store.merge = AsyncMock(return_value=True)
    return store


def _user_record_with_refresh_ready(settings) -> dict:
    return {
        "user": {"sub": "00u-test-user"},
        "id_token": encrypt_token("fake.id.token", settings.token_secret),
        "token_ref_id": "current-ref-id",
        "connector_statuses": {},
        "interaction_uris": {},
    }


async def test_returns_current_ref_id_when_ttl_exceeds_buffer(
    redis_client, settings, token_store_stub, registry_stub,
):
    token_store_stub.ttl.return_value = 900
    user_record = _user_record_with_refresh_ready(settings)

    result = await refresh_ref_id_if_stale(
        redis_client=redis_client,
        session_id="sid-1",
        session_data=user_record,
        token_store=token_store_stub,
        registry=registry_stub,
        settings=settings,
        buffer_seconds=600,
    )

    assert result == "current-ref-id"
    assert user_record["token_ref_id"] == "current-ref-id"


async def test_refreshes_when_ttl_below_buffer(
    redis_client, settings, token_store_stub, registry_stub, user_store_stub, monkeypatch,
):
    token_store_stub.ttl.return_value = 60
    user_record = _user_record_with_refresh_ready(settings)
    fake_run_sts = AsyncMock(return_value=({}, "new-ref-id-xyz", {}))
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake_run_sts)

    result = await refresh_ref_id_if_stale(
        redis_client=redis_client,
        session_id="sid-1",
        session_data=user_record,
        token_store=token_store_stub,
        registry=registry_stub,
        settings=settings,
        buffer_seconds=600,
        user_store=user_store_stub,
        user_sub="00u-test-user",
    )

    assert result == "new-ref-id-xyz"
    assert user_record["token_ref_id"] == "new-ref-id-xyz"
    user_store_stub.merge.assert_awaited_once_with("00u-test-user", {
        "connector_statuses": {},
        "interaction_uris": {},
        "token_ref_id": "new-ref-id-xyz",
    })


async def test_refreshes_when_ttl_is_none_ref_id_gone(
    redis_client, settings, token_store_stub, registry_stub, user_store_stub, monkeypatch,
):
    token_store_stub.ttl.return_value = None
    user_record = _user_record_with_refresh_ready(settings)
    fake_run_sts = AsyncMock(return_value=({}, "brand-new-ref", {}))
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake_run_sts)

    result = await refresh_ref_id_if_stale(
        redis_client=redis_client,
        session_id="sid-1",
        session_data=user_record,
        token_store=token_store_stub,
        registry=registry_stub,
        settings=settings,
        buffer_seconds=600,
        user_store=user_store_stub,
        user_sub="00u-test-user",
    )
    assert result == "brand-new-ref"


async def test_returns_empty_string_when_session_has_no_token_ref_id(
    redis_client, settings, token_store_stub, registry_stub,
):
    user_record = {"user": {"sub": "u"}}
    result = await refresh_ref_id_if_stale(
        redis_client=redis_client,
        session_id="sid-1",
        session_data=user_record,
        token_store=token_store_stub,
        registry=registry_stub,
        settings=settings,
        buffer_seconds=600,
    )
    assert result == ""


async def test_returns_empty_when_no_ref_id_and_no_connector_connected(
    redis_client, settings, token_store_stub, registry_stub, monkeypatch,
):
    user_record = {
        "user": {"sub": "u"},
        "token_ref_id": "",
        "connector_statuses": {
            "servicenow": {"connected": False, "error": "consent_required"},
            "google": {"connected": False, "error": "consent_required"},
        },
        "id_token": encrypt_token("fake.id.token", settings.token_secret),
    }
    fake_run_sts = AsyncMock()
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake_run_sts)

    result = await refresh_ref_id_if_stale(
        redis_client=redis_client,
        session_id="sid-1",
        session_data=user_record,
        token_store=token_store_stub,
        registry=registry_stub,
        settings=settings,
        buffer_seconds=600,
    )
    assert result == ""
    fake_run_sts.assert_not_awaited()


async def test_self_heals_when_ref_id_empty_but_connector_is_connected(
    redis_client, settings, token_store_stub, registry_stub, user_store_stub, monkeypatch,
):
    user_record = {
        "user": {"sub": "00u-test"},
        "token_ref_id": "",
        "connector_statuses": {
            "servicenow": {"connected": True, "error": None, "user_info": {"name": "Jane"}},
            "google": {"connected": False, "error": "consent_required"},
        },
        "id_token": encrypt_token("fake.id.token", settings.token_secret),
        "interaction_uris": {"google": "https://example/consent"},
    }

    healed_statuses = {
        "servicenow": MagicMock(connected=True, error=None, user_info={"name": "Jane"}),
        "google": MagicMock(connected=False, error="consent_required", user_info=None),
    }
    fake_run_sts = AsyncMock(return_value=(healed_statuses, "healed-ref-id", {"google": "https://example/consent"}))
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake_run_sts)

    result = await refresh_ref_id_if_stale(
        redis_client=redis_client,
        session_id="sid-1",
        session_data=user_record,
        token_store=token_store_stub,
        registry=registry_stub,
        settings=settings,
        buffer_seconds=600,
        user_store=user_store_stub,
        user_sub="00u-test",
    )

    assert result == "healed-ref-id"
    assert user_record["token_ref_id"] == "healed-ref-id"
    user_store_stub.merge.assert_awaited_once_with("00u-test", {
        "connector_statuses": user_record["connector_statuses"],
        "interaction_uris": {"google": "https://example/consent"},
        "token_ref_id": "healed-ref-id",
    })
    assert set(user_record["connector_statuses"]) == {"servicenow", "google"}


async def test_raises_when_missing_user_record_context(
    redis_client, settings, token_store_stub, registry_stub,
):
    token_store_stub.ttl.return_value = None
    user_record = _user_record_with_refresh_ready(settings)

    with pytest.raises(RefIdRefreshError, match="User record unavailable"):
        await refresh_ref_id_if_stale(
            redis_client=redis_client,
            session_id="sid-1",
            session_data=user_record,
            token_store=token_store_stub,
            registry=registry_stub,
            settings=settings,
            buffer_seconds=600,
        )


async def test_raises_when_session_has_no_id_token(
    redis_client, settings, token_store_stub, registry_stub, user_store_stub,
):
    token_store_stub.ttl.return_value = None
    user_record = {
        "user": {"sub": "u"},
        "token_ref_id": "ref-1",
    }
    with pytest.raises(RefIdRefreshError):
        await refresh_ref_id_if_stale(
            redis_client=redis_client,
            session_id="sid-1",
            session_data=user_record,
            token_store=token_store_stub,
            registry=registry_stub,
            settings=settings,
            buffer_seconds=600,
            user_store=user_store_stub,
            user_sub="u",
        )


async def test_raises_when_id_token_cannot_be_decrypted(
    redis_client, settings, token_store_stub, registry_stub, user_store_stub,
):
    token_store_stub.ttl.return_value = None
    user_record = {
        "user": {"sub": "u"},
        "token_ref_id": "ref-1",
        "id_token": "this-is-not-a-valid-fernet-ciphertext",
    }
    with pytest.raises(RefIdRefreshError):
        await refresh_ref_id_if_stale(
            redis_client=redis_client,
            session_id="sid-1",
            session_data=user_record,
            token_store=token_store_stub,
            registry=registry_stub,
            settings=settings,
            buffer_seconds=600,
            user_store=user_store_stub,
            user_sub="u",
        )


async def test_raises_when_sts_exchange_raises(
    redis_client, settings, token_store_stub, registry_stub, user_store_stub, monkeypatch,
):
    token_store_stub.ttl.return_value = None
    user_record = _user_record_with_refresh_ready(settings)
    fake = AsyncMock(side_effect=RuntimeError("okta is down"))
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake)

    with pytest.raises(RefIdRefreshError):
        await refresh_ref_id_if_stale(
            redis_client=redis_client,
            session_id="sid-1",
            session_data=user_record,
            token_store=token_store_stub,
            registry=registry_stub,
            settings=settings,
            buffer_seconds=600,
            user_store=user_store_stub,
            user_sub="00u-test-user",
        )


async def test_raises_when_sts_returns_empty_ref_id_and_no_interaction_uris(
    redis_client, settings, token_store_stub, registry_stub, user_store_stub, monkeypatch,
):
    token_store_stub.ttl.return_value = None
    user_record = _user_record_with_refresh_ready(settings)
    fake = AsyncMock(return_value=({}, "", {}))
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake)

    with pytest.raises(RefIdRefreshError):
        await refresh_ref_id_if_stale(
            redis_client=redis_client,
            session_id="sid-1",
            session_data=user_record,
            token_store=token_store_stub,
            registry=registry_stub,
            settings=settings,
            buffer_seconds=600,
            user_store=user_store_stub,
            user_sub="00u-test-user",
        )


async def test_soft_recovers_when_sts_returns_no_ref_id_but_has_interaction_uris(
    redis_client, settings, token_store_stub, registry_stub, user_store_stub, monkeypatch,
):
    token_store_stub.ttl.return_value = None
    user_record = _user_record_with_refresh_ready(settings)

    servicenow_status = MagicMock(connected=False, error="consent_required", user_info=None)
    google_status = MagicMock(connected=False, error="consent_required", user_info=None)
    jira_status = MagicMock(connected=False, error="consent_required", user_info=None)
    fake = AsyncMock(return_value=(
        {
            "servicenow": servicenow_status,
            "google": google_status,
            "jira": jira_status,
        },
        "",
        {
            "servicenow": "https://okta/consent/servicenow",
            "google": "https://okta/consent/google",
            "jira": "https://okta/consent/jira",
        },
    ))
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake)

    result = await refresh_ref_id_if_stale(
        redis_client=redis_client,
        session_id="sid-1",
        session_data=user_record,
        token_store=token_store_stub,
        registry=registry_stub,
        settings=settings,
        buffer_seconds=600,
        user_store=user_store_stub,
        user_sub="00u-test-user",
    )

    assert result == ""
    assert user_record["token_ref_id"] == ""
    assert user_record["interaction_uris"] == {
        "servicenow": "https://okta/consent/servicenow",
        "google": "https://okta/consent/google",
        "jira": "https://okta/consent/jira",
    }
    user_store_stub.merge.assert_awaited_once_with("00u-test-user", {
        "token_ref_id": "",
        "connector_statuses": user_record["connector_statuses"],
        "interaction_uris": user_record["interaction_uris"],
    })
    assert set(user_record["connector_statuses"]) == {"servicenow", "google", "jira"}
