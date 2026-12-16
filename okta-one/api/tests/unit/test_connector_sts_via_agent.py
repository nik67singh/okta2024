"""CONNECTOR_STS_VIA_AGENT: connector STS exchanges run as Dex instead of the
legacy OKTA_PRINCIPAL_ID agent."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

from app.core.crypto import encrypt_token
from app.services.auth_store import UserStoreUnavailableError
from app.services.connector_sts import resolve_connector_sts_subject
from app.services.okta_agent_delegation import AgentDelegationError, OktaAgentDelegation
from app.services.session import RefIdRefreshError, refresh_ref_id_if_stale
from app.services.sts_token_exchange import STSClient, exchange

DEX_JWK = {"kty": "RSA", "kid": "dex-kid"}


def _settings(*, via_agent: bool) -> SimpleNamespace:
    return SimpleNamespace(
        token_secret=Fernet.generate_key().decode(),
        connector_sts_via_agent=via_agent,
        agent_delegation_enabled=True,
        okta_agent_client_id="dex-client",
        okta_agent_private_jwk=DEX_JWK,
        okta_domain="https://test.oktapreview.com",
        okta_agent_custom_as_issuer="https://test.oktapreview.com/oauth2/custom",
    )


def _delegation(settings: SimpleNamespace) -> OktaAgentDelegation:
    with patch("app.services.okta_agent_delegation.PyJWKClient"):
        delegation = OktaAgentDelegation(settings)  # type: ignore[arg-type]
    delegation.ensure_agent_id_token = AsyncMock(return_value="dex-id-token")  # type: ignore[method-assign]
    return delegation


def _auth_store() -> MagicMock:
    store = MagicMock()
    store.users.upsert = AsyncMock()
    store.users.merge = AsyncMock(return_value=True)
    return store


# ── exchange signer ──────────────────────────────────────────────────────


def _mock_httpx(body: dict, status: int = 200) -> MagicMock:
    resp = MagicMock(status_code=status, text=str(body))
    resp.json.return_value = body
    http = MagicMock()
    http.post = AsyncMock(return_value=resp)
    http.__aenter__ = AsyncMock(return_value=http)
    http.__aexit__ = AsyncMock(return_value=False)
    return http


@pytest.mark.asyncio
async def test_exchange_signs_as_supplied_client() -> None:
    http = _mock_httpx({"access_token": "sn-token"})
    with patch("app.services.sts_token_exchange.sign_client_assertion", return_value="dex-assertion") as sign, \
         patch("app.services.sts_token_exchange.build_client_assertion") as legacy, \
         patch("app.services.sts_token_exchange.httpx.AsyncClient", return_value=http):
        result = await exchange(
            "dex-id-token", "urn:sn", _settings(via_agent=True),  # type: ignore[arg-type]
            client=STSClient(client_id="dex-client", jwk=DEX_JWK),
        )

    assert result.token == "sn-token"
    legacy.assert_not_called()
    sign.assert_called_once_with("dex-client", DEX_JWK, "https://test.oktapreview.com/oauth2/v1/token")
    data = http.post.call_args.kwargs["data"]
    assert data["subject_token"] == "dex-id-token"
    assert data["client_assertion"] == "dex-assertion"


@pytest.mark.asyncio
async def test_exchange_defaults_to_legacy_principal() -> None:
    http = _mock_httpx({"access_token": "sn-token"})
    with patch("app.services.sts_token_exchange.build_client_assertion", return_value="legacy") as legacy, \
         patch("app.services.sts_token_exchange.sign_client_assertion") as sign, \
         patch("app.services.sts_token_exchange.httpx.AsyncClient", return_value=http):
        await exchange("web-id-token", "urn:sn", _settings(via_agent=False))  # type: ignore[arg-type]

    legacy.assert_called_once()
    sign.assert_not_called()


# ── subject resolver ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_resolver_uses_dex_token_and_client_when_enabled() -> None:
    settings = _settings(via_agent=True)
    delegation = _delegation(settings)

    id_token, client = await resolve_connector_sts_subject(
        user_record={"id_token": encrypt_token("web-id-token", settings.token_secret)},
        user_sub="00u-user",
        auth_store=_auth_store(),
        settings=settings,  # type: ignore[arg-type]
        agent_delegation=delegation,
    )

    assert id_token == "dex-id-token"
    assert client == STSClient(client_id="dex-client", jwk=DEX_JWK)


@pytest.mark.asyncio
async def test_resolver_uses_web_token_and_legacy_client_when_disabled() -> None:
    settings = _settings(via_agent=False)
    delegation = _delegation(settings)

    id_token, client = await resolve_connector_sts_subject(
        user_record={"id_token": encrypt_token("web-id-token", settings.token_secret)},
        user_sub="00u-user",
        auth_store=_auth_store(),
        settings=settings,  # type: ignore[arg-type]
        agent_delegation=delegation,
    )

    assert id_token == "web-id-token"
    assert client is None
    delegation.ensure_agent_id_token.assert_not_called()  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_resolver_surfaces_missing_dex_authorization() -> None:
    settings = _settings(via_agent=True)
    delegation = _delegation(settings)
    delegation.ensure_agent_id_token = AsyncMock(  # type: ignore[method-assign]
        side_effect=AgentDelegationError("Dex authorization is missing; sign in again", status_code=401),
    )

    with pytest.raises(HTTPException) as exc_info:
        await resolve_connector_sts_subject(
            user_record={},
            user_sub="00u-user",
            auth_store=_auth_store(),
            settings=settings,  # type: ignore[arg-type]
            agent_delegation=delegation,
        )
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_resolver_maps_user_store_outage_to_503() -> None:
    """ensure_agent_id_token persists a refreshed token; a store outage is
    infrastructure, not an auth failure, so it must not surface as a 500."""
    from app.services.auth_store import UserStoreUnavailableError

    settings = _settings(via_agent=True)
    delegation = _delegation(settings)
    delegation.ensure_agent_id_token = AsyncMock(  # type: ignore[method-assign]
        side_effect=UserStoreUnavailableError("Could not write user record"),
    )

    with pytest.raises(HTTPException) as exc_info:
        await resolve_connector_sts_subject(
            user_record={},
            user_sub="00u-user",
            auth_store=_auth_store(),
            settings=settings,  # type: ignore[arg-type]
            agent_delegation=delegation,
        )
    assert exc_info.value.status_code == 503


@pytest.mark.asyncio
async def test_resolver_fails_closed_when_delegation_disabled() -> None:
    settings = _settings(via_agent=True)
    settings.agent_delegation_enabled = False

    with pytest.raises(HTTPException) as exc_info:
        await resolve_connector_sts_subject(
            user_record={},
            user_sub="00u-user",
            auth_store=_auth_store(),
            settings=settings,  # type: ignore[arg-type]
            agent_delegation=_delegation(settings),
        )
    assert exc_info.value.status_code == 503


# ── session refresh ──────────────────────────────────────────────────────


def _stale_record(settings: SimpleNamespace) -> dict:
    return {
        "user": {"sub": "00u-user"},
        "id_token": encrypt_token("web-id-token", settings.token_secret),
        "token_ref_id": "old-ref",
        "connector_statuses": {},
        "interaction_uris": {},
    }


@pytest.mark.asyncio
async def test_refresh_runs_sts_as_dex(monkeypatch) -> None:
    settings = _settings(via_agent=True)
    delegation = _delegation(settings)
    token_store = MagicMock()
    token_store.ttl.return_value = 10
    user_store = MagicMock(merge=AsyncMock(return_value=True))
    fake_sts = AsyncMock(return_value=({}, "new-ref", {}))
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake_sts)

    result = await refresh_ref_id_if_stale(
        redis_client=fakeredis.FakeRedis(),
        session_id="sid",
        session_data=_stale_record(settings),
        token_store=token_store,
        registry=MagicMock(),
        settings=settings,  # type: ignore[arg-type]
        buffer_seconds=600,
        user_store=user_store,
        user_sub="00u-user",
        delegation=delegation,
    )

    assert result == "new-ref"
    assert fake_sts.call_args.args[0] == "dex-id-token"
    assert fake_sts.call_args.kwargs["client"] == STSClient(client_id="dex-client", jwk=DEX_JWK)
    user_store.merge.assert_awaited_once_with("00u-user", {
        "connector_statuses": {},
        "interaction_uris": {},
        "token_ref_id": "new-ref",
    })


@pytest.mark.asyncio
@pytest.mark.parametrize("via_agent", [True, False], ids=["via-agent", "legacy"])
@pytest.mark.parametrize(
    ("sts_result", "expected"),
    [
        (({}, "new-ref", {}), "new-ref"),
        (({}, "", {"servicenow": "https://okta/consent"}), ""),
    ],
    ids=["new-ref", "consent-required"],
)
@pytest.mark.parametrize(
    "merge_mock_factory",
    [
        lambda: AsyncMock(return_value=True),
        lambda: AsyncMock(return_value=False),
        lambda: AsyncMock(side_effect=UserStoreUnavailableError("redis down")),
    ],
    ids=["merged", "record-deleted", "redis-unavailable"],
)
async def test_refresh_merges_owned_fields_and_degrades_on_persist_failure(
    monkeypatch, via_agent: bool, sts_result: tuple, expected: str, merge_mock_factory,
) -> None:
    """The STS work succeeded, so a persist failure returns the refreshed value
    and leaves the in-memory session updated instead of a 500."""
    settings = _settings(via_agent=via_agent)
    token_store = MagicMock()
    token_store.ttl.return_value = 10
    user_store = MagicMock(merge=merge_mock_factory(), upsert=AsyncMock())
    monkeypatch.setattr("app.services.session.run_sts_exchange", AsyncMock(return_value=sts_result))
    session_data = _stale_record(settings)

    result = await refresh_ref_id_if_stale(
        redis_client=fakeredis.FakeRedis(),
        session_id="sid",
        session_data=session_data,
        token_store=token_store,
        registry=MagicMock(),
        settings=settings,  # type: ignore[arg-type]
        buffer_seconds=600,
        user_store=user_store,
        user_sub="00u-user",
        delegation=_delegation(settings),
    )

    assert result == expected
    assert session_data["token_ref_id"] == expected
    assert session_data["interaction_uris"] == sts_result[2]
    user_store.upsert.assert_not_awaited()
    user_store.merge.assert_awaited_once()
    merged_fields = user_store.merge.call_args.args[1]
    assert set(merged_fields) == {"token_ref_id", "connector_statuses", "interaction_uris"}
    assert merged_fields["token_ref_id"] == expected


@pytest.mark.asyncio
async def test_refresh_maps_user_store_outage_to_refresh_error(monkeypatch) -> None:
    """Callers only handle RefIdRefreshError, so a store outage while persisting
    the refreshed Dex token must follow that path, not escape as a 500."""
    settings = _settings(via_agent=True)
    delegation = _delegation(settings)
    delegation.ensure_agent_id_token = AsyncMock(  # type: ignore[method-assign]
        side_effect=UserStoreUnavailableError("Could not write user record"),
    )
    token_store = MagicMock()
    token_store.ttl.return_value = 10
    fake_sts = AsyncMock()
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake_sts)

    with pytest.raises(RefIdRefreshError):
        await refresh_ref_id_if_stale(
            redis_client=fakeredis.FakeRedis(),
            session_id="sid",
            session_data=_stale_record(settings),
            token_store=token_store,
            registry=MagicMock(),
            settings=settings,  # type: ignore[arg-type]
            buffer_seconds=600,
            user_store=MagicMock(merge=AsyncMock(return_value=True)),
            user_sub="00u-user",
            delegation=delegation,
        )
    fake_sts.assert_not_called()


@pytest.mark.asyncio
async def test_refresh_without_delegation_fails_when_enabled(monkeypatch) -> None:
    settings = _settings(via_agent=True)
    token_store = MagicMock()
    token_store.ttl.return_value = None
    fake_sts = AsyncMock()
    monkeypatch.setattr("app.services.session.run_sts_exchange", fake_sts)

    with pytest.raises(RefIdRefreshError):
        await refresh_ref_id_if_stale(
            redis_client=fakeredis.FakeRedis(),
            session_id="sid",
            session_data=_stale_record(settings),
            token_store=token_store,
            registry=MagicMock(),
            settings=settings,  # type: ignore[arg-type]
            buffer_seconds=600,
            user_store=MagicMock(merge=AsyncMock(return_value=True)),
            user_sub="00u-user",
        )
    fake_sts.assert_not_called()
