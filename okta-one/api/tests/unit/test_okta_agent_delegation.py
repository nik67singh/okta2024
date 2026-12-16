"""Contract tests for Okta AI Agent Directory delegation."""

from __future__ import annotations

import asyncio
import copy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest
from cryptography.fernet import Fernet

from app.core.crypto import decrypt_token, encrypt_token
from app.services.okta_agent_delegation import (
    AgentDelegationError,
    CategoryGrant,
    OktaAgentDelegation,
    build_id_jag_redemption_request,
    build_id_jag_request,
    resolve_category_grant,
    validate_category_claims,
)


def test_id_jag_request_contains_resource_connection_inputs() -> None:
    request = build_id_jag_request(
        subject_token="dex-id-token",
        client_assertion="dex-client-assertion",
        custom_as_issuer="https://example.okta.com/oauth2/custom",
        grant=CategoryGrant(
            resource="https://example.okta.com/oktaone/people",
            scope="oktaone.people.access",
        ),
    )

    assert request == {
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
        "subject_token": "dex-id-token",
        "subject_token_type": "urn:ietf:params:oauth:token-type:id_token",
        "requested_token_type": "urn:ietf:params:oauth:token-type:id-jag",
        "audience": "https://example.okta.com/oauth2/custom",
        "resource": "https://example.okta.com/oktaone/people",
        "scope": "oktaone.people.access",
        "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
        "client_assertion": "dex-client-assertion",
    }


def test_id_jag_redemption_never_sends_scope() -> None:
    request = build_id_jag_redemption_request(
        id_jag="id-jag",
        client_assertion="dex-client-assertion",
    )

    assert request == {
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": "id-jag",
        "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
        "client_assertion": "dex-client-assertion",
    }
    assert "scope" not in request


def test_category_claims_bind_user_dex_resource_and_scope() -> None:
    validate_category_claims(
        claims={
            "sub": "user@example.com",
            "scp": ["oktaone.people.access"],
            "act": {"sub": "dex-client-id", "sub_profile": "ai_agent web_app"},
        },
        grant=CategoryGrant(
            resource="https://example.okta.com/oktaone/people",
            scope="oktaone.people.access",
        ),
        user={"sub": "00u123", "email": "user@example.com"},
        dex_client_id="dex-client-id",
    )


@pytest.mark.parametrize(
    ("claims", "message"),
    [
        ({"sub": "other@example.com", "scp": ["oktaone.people.access"], "act": {"sub": "dex"}}, "user"),
        ({"sub": "user@example.com", "scp": ["wrong.scope"], "act": {"sub": "dex"}}, "scope"),
        ({"sub": "user@example.com", "scp": ["oktaone.people.access"], "act": {"sub": "other"}}, "actor"),
    ],
)
def test_category_claims_fail_closed(claims: dict, message: str) -> None:
    with pytest.raises(AgentDelegationError, match=message):
        validate_category_claims(
            claims=claims,
            grant=CategoryGrant(
                resource="https://example.okta.com/oktaone/people",
                scope="oktaone.people.access",
            ),
            user={"sub": "00u123", "email": "user@example.com"},
            dex_client_id="dex",
        )


def test_category_grant_uses_exact_existing_category_name() -> None:
    settings = SimpleNamespace(
        okta_agent_categories={
            "People": {
                "resource": "https://example.okta.com/oktaone/people",
                "scope": "oktaone.people.access",
            }
        }
    )

    assert resolve_category_grant("People", settings) == CategoryGrant(
        resource="https://example.okta.com/oktaone/people",
        scope="oktaone.people.access",
    )
    with pytest.raises(AgentDelegationError, match="not configured"):
        resolve_category_grant("people", settings)


def _delegation_settings() -> SimpleNamespace:
    return SimpleNamespace(
        token_secret=Fernet.generate_key().decode(),
        okta_agent_token_refresh_buffer_seconds=300,
        okta_agent_scopes=["openid", "offline_access"],
    )


def _mock_httpx_client(response: MagicMock) -> MagicMock:
    client = MagicMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    return client


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("upstream_status", "error", "rejection_status", "expected_status"),
    [
        (400, "invalid_grant", 400, 400),
        (400, "invalid_grant", 401, 401),
        (400, "invalid_grant", 502, 502),
        (401, "invalid_client", 502, 502),
        (500, "server_error", 502, 502),
        (400, "access_denied", 502, 403),
        (403, "invalid_grant", 502, 403),
    ],
)
async def test_post_token_maps_rejections_by_operation(
    upstream_status: int,
    error: str,
    rejection_status: int,
    expected_status: int,
) -> None:
    response = MagicMock()
    response.status_code = upstream_status
    response.json.return_value = {"error": error}
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)

    with patch(
        "app.services.okta_agent_delegation.httpx.AsyncClient",
        return_value=_mock_httpx_client(response),
    ), pytest.raises(AgentDelegationError) as exc_info:
        await delegation._post_token(
            "https://example.okta.com/token",
            {"grant_type": "test"},
            "test exchange",
            rejection_status=rejection_status,
        )

    assert exc_info.value.status_code == expected_status


@pytest.mark.asyncio
async def test_authorization_code_rejection_is_a_bad_request() -> None:
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.org_token_endpoint = "https://example.okta.com/oauth2/v1/token"
    delegation.settings = SimpleNamespace(
        okta_agent_redirect_uri="http://localhost:3000/api/auth/callback",
    )
    delegation._assertion = MagicMock(return_value="dex-client-assertion")
    delegation._post_token = AsyncMock(return_value={})

    await delegation.exchange_authorization_code(
        code="dex-code",
        code_verifier="dex-verifier",
    )

    assert delegation._post_token.await_args.kwargs["rejection_status"] == 400


@pytest.mark.asyncio
async def test_complete_authorization_encrypts_dex_credentials() -> None:
    settings = _delegation_settings()
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = settings
    delegation.exchange_authorization_code = AsyncMock(return_value={
        "id_token": "dex-id-token",
        "refresh_token": "dex-refresh-token",
    })
    delegation.verify_agent_id_token = MagicMock(return_value={"sub": "00u-user"})
    user_store = MagicMock()
    user_store.get = AsyncMock(return_value={
        "user": {"sub": "00u-user", "email": "user@example.com"},
        "id_token": "existing-web-id-token",
    })
    user_store.upsert = AsyncMock()
    user_store.merge = AsyncMock(return_value=True)

    record = await delegation.complete_authorization(
        code="dex-code",
        auth_state={
            "user_sub": "00u-user",
            "nonce": "dex-nonce",
            "code_verifier": "dex-verifier",
        },
        user_store=user_store,
    )

    assert decrypt_token(record["agent_id_token"], settings.token_secret) == "dex-id-token"
    assert decrypt_token(record["agent_refresh_token"], settings.token_secret) == "dex-refresh-token"
    assert record["id_token"] == "existing-web-id-token"
    user_store.upsert.assert_not_awaited()
    user_store.merge.assert_awaited_once_with("00u-user", {
        "agent_id_token": record["agent_id_token"],
        "agent_refresh_token": record["agent_refresh_token"],
    })


@pytest.mark.asyncio
async def test_complete_authorization_fails_when_record_deleted_before_persist() -> None:
    settings = _delegation_settings()
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = settings
    delegation.exchange_authorization_code = AsyncMock(return_value={
        "id_token": "dex-id-token",
        "refresh_token": "dex-refresh-token",
    })
    delegation.verify_agent_id_token = MagicMock(return_value={"sub": "00u-user"})
    user_store = MagicMock()
    user_store.get = AsyncMock(return_value={"user": {"sub": "00u-user"}})
    user_store.upsert = AsyncMock()
    user_store.merge = AsyncMock(return_value=False)

    with pytest.raises(AgentDelegationError, match="user record is unavailable") as exc_info:
        await delegation.complete_authorization(
            code="dex-code",
            auth_state={"user_sub": "00u-user", "nonce": "dex-nonce", "code_verifier": "dex-verifier"},
            user_store=user_store,
        )

    assert exc_info.value.status_code == 401
    user_store.upsert.assert_not_awaited()


@pytest.mark.asyncio
async def test_complete_authorization_reports_missing_refresh_token() -> None:
    settings = _delegation_settings()
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = settings
    delegation.exchange_authorization_code = AsyncMock(return_value={
        "id_token": "dex-id-token",
    })
    user_store = MagicMock()
    user_store.get = AsyncMock(return_value={"user": {"sub": "00u-user"}})

    with pytest.raises(AgentDelegationError, match="refresh token"):
        await delegation.complete_authorization(
            code="dex-code",
            auth_state={
                "user_sub": "00u-user",
                "nonce": "dex-nonce",
                "code_verifier": "dex-verifier",
            },
            user_store=user_store,
        )


@pytest.mark.asyncio
async def test_expiring_dex_id_token_is_refreshed_and_persisted() -> None:
    settings = _delegation_settings()
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = settings
    delegation.org_token_endpoint = "https://example.okta.com/oauth2/v1/token"
    delegation.verify_agent_id_token = MagicMock(side_effect=[
        {"sub": "00u-user", "exp": 1},
        {"sub": "00u-user", "exp": 9999999999},
    ])
    delegation._assertion = MagicMock(return_value="dex-client-assertion")
    delegation._post_token = AsyncMock(return_value={
        "id_token": "new-dex-id-token",
        "refresh_token": "rotated-dex-refresh-token",
    })
    user_store = MagicMock()
    user_store.merge = AsyncMock(return_value=True)
    user_record = {
        "user": {"sub": "00u-user"},
        "agent_id_token": encrypt_token("old-dex-id-token", settings.token_secret),
        "agent_refresh_token": encrypt_token("old-dex-refresh-token", settings.token_secret),
    }

    token = await delegation.ensure_agent_id_token(
        user_sub="00u-user",
        user_record=user_record,
        user_store=user_store,
    )

    assert token == "new-dex-id-token"
    request = delegation._post_token.await_args.args[1]
    assert delegation._post_token.await_args.kwargs["rejection_status"] == 401
    assert request["grant_type"] == "refresh_token"
    assert request["refresh_token"] == "old-dex-refresh-token"
    assert request["client_assertion"] == "dex-client-assertion"
    assert decrypt_token(user_record["agent_id_token"], settings.token_secret) == "new-dex-id-token"
    assert decrypt_token(user_record["agent_refresh_token"], settings.token_secret) == "rotated-dex-refresh-token"
    user_store.merge.assert_awaited_once_with("00u-user", {
        "agent_id_token": user_record["agent_id_token"],
        "agent_refresh_token": user_record["agent_refresh_token"],
    })


@pytest.mark.asyncio
async def test_dex_refresh_without_rotation_merges_only_id_token() -> None:
    settings = _delegation_settings()
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = settings
    delegation.org_token_endpoint = "https://example.okta.com/oauth2/v1/token"
    delegation.verify_agent_id_token = MagicMock(side_effect=[
        {"sub": "00u-user", "exp": 1},
        {"sub": "00u-user", "exp": 9999999999},
    ])
    delegation._assertion = MagicMock(return_value="dex-client-assertion")
    delegation._post_token = AsyncMock(return_value={"id_token": "new-dex-id-token"})
    user_store = MagicMock()
    user_store.merge = AsyncMock(return_value=True)
    user_record = {
        "user": {"sub": "00u-user"},
        "agent_id_token": encrypt_token("old-dex-id-token", settings.token_secret),
        "agent_refresh_token": encrypt_token("old-dex-refresh-token", settings.token_secret),
    }

    await delegation.ensure_agent_id_token(user_sub="00u-user", user_record=user_record, user_store=user_store)

    user_store.merge.assert_awaited_once_with("00u-user", {"agent_id_token": user_record["agent_id_token"]})


def _category_delegation(settings: SimpleNamespace) -> OktaAgentDelegation:
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = settings
    delegation.org_token_endpoint = "https://example.okta.com/oauth2/v1/token"
    delegation.custom_as_token_endpoint = "https://example.okta.com/oauth2/custom/v1/token"
    delegation.custom_as_issuer = "https://example.okta.com/oauth2/custom"
    delegation.ensure_agent_id_token = AsyncMock(return_value="dex-id-token")
    delegation._assertion = MagicMock(return_value="dex-client-assertion")
    delegation._custom_jwks = MagicMock()
    delegation._custom_jwks.get_signing_key_from_jwt.return_value.key = "signing-key"
    return delegation


def _category_settings() -> SimpleNamespace:
    return SimpleNamespace(
        token_secret=Fernet.generate_key().decode(),
        okta_agent_client_id="dex-client-id",
        okta_agent_categories={
            "People": {
                "resource": "https://example.okta.com/oktaone/people",
                "scope": "oktaone.people.access",
            },
            "Finance": {
                "resource": "https://example.okta.com/oktaone/finance",
                "scope": "oktaone.finance.access",
            },
        },
    )


@pytest.mark.asyncio
async def test_mint_category_token_reuses_valid_encrypted_cache_entry() -> None:
    now = 1_000_000
    settings = _category_settings()
    delegation = _category_delegation(settings)
    delegation._post_token = AsyncMock()
    user_store = MagicMock()
    user_store.merge = AsyncMock(return_value=True)
    user_record = {
        "user": {"sub": "00u-user", "email": "user@example.com"},
        "agent_category_tokens": {
            "People": {
                "token": encrypt_token("cached-people-token", settings.token_secret),
                "expires_at": now + 300,
                "cache_until": now + 60,
                "resource": settings.okta_agent_categories["People"]["resource"],
                "scope": settings.okta_agent_categories["People"]["scope"],
            }
        },
    }

    with patch("app.services.okta_agent_delegation.time.time", return_value=now):
        token, expires_in = await delegation.mint_category_token(
            category_name="People",
            user_sub="00u-user",
            user_record=user_record,
            user_store=user_store,
        )

    assert (token, expires_in) == ("cached-people-token", 300)
    delegation.ensure_agent_id_token.assert_not_awaited()
    delegation._post_token.assert_not_awaited()
    user_store.merge.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("cache_case", ["expired", "other_category", "grant_changed"])
async def test_mint_category_token_refreshes_invalid_cache_entry(cache_case: str) -> None:
    now = 1_000_000
    settings = _category_settings()
    delegation = _category_delegation(settings)
    delegation._post_token = AsyncMock(
        side_effect=[{"access_token": "id-jag"}, {"access_token": "fresh-people-token"}],
    )
    user_store = MagicMock()
    user_store.merge = AsyncMock(return_value=True)
    cached_category = "Finance" if cache_case == "other_category" else "People"
    cached_scope = "old.people.scope" if cache_case == "grant_changed" else "oktaone.people.access"
    cache_until = now - 1 if cache_case == "expired" else now + 60
    user_record = {
        "user": {"sub": "00u-user", "email": "user@example.com"},
        "agent_category_tokens": {
            cached_category: {
                "token": encrypt_token("stale-token", settings.token_secret),
                "expires_at": now + 300,
                "cache_until": cache_until,
                "resource": settings.okta_agent_categories["People"]["resource"],
                "scope": cached_scope,
            }
        },
    }
    claims = {
        "sub": "user@example.com",
        "scp": ["oktaone.people.access"],
        "act": {"sub": "dex-client-id"},
        "exp": now + 300,
    }

    with (
        patch("app.services.okta_agent_delegation.time.time", return_value=now),
        patch("app.services.okta_agent_delegation.jwt.decode", return_value=claims),
    ):
        token, expires_in = await delegation.mint_category_token(
            category_name="People",
            user_sub="00u-user",
            user_record=user_record,
            user_store=user_store,
        )

    assert (token, expires_in) == ("fresh-people-token", 300)
    delegation.ensure_agent_id_token.assert_awaited_once()
    assert delegation._post_token.await_count == 2
    cached = user_record["agent_category_tokens"]["People"]
    assert decrypt_token(cached["token"], settings.token_secret) == "fresh-people-token"
    assert cached["cache_until"] == now + 60
    user_store.merge.assert_awaited_once_with(
        "00u-user", {"agent_category_tokens": user_record["agent_category_tokens"]},
    )


class _InMemoryUserStore:
    def __init__(self, record: dict, *, upsert_delay: float = 0) -> None:
        self.records = {"00u-user": copy.deepcopy(record)}
        self.upsert_delay = upsert_delay
        self.get = AsyncMock(side_effect=self._get)
        self.upsert = AsyncMock(side_effect=self._upsert)
        self.merge = AsyncMock(side_effect=self._merge)

    async def _get(self, user_sub: str) -> dict | None:
        record = self.records.get(user_sub)
        return copy.deepcopy(record) if record else None

    async def _upsert(self, user_sub: str, data: dict) -> None:
        await asyncio.sleep(self.upsert_delay)
        self.records[user_sub] = copy.deepcopy(data)

    async def _merge(self, user_sub: str, fields: dict) -> bool:
        await asyncio.sleep(self.upsert_delay)
        if user_sub not in self.records:
            return False
        self.records[user_sub].update(copy.deepcopy(fields))
        return True


def _refresh_race_delegation(settings: SimpleNamespace, *, valid_id_tokens: set[str]) -> OktaAgentDelegation:
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = settings
    delegation.org_token_endpoint = "https://example.okta.com/oauth2/v1/token"
    delegation._assertion = MagicMock(return_value="dex-client-assertion")

    def verify(token: str) -> dict:
        if token in valid_id_tokens:
            return {"sub": "00u-user", "exp": 9999999999}
        try:
            raise jwt.ExpiredSignatureError("expired")
        except jwt.ExpiredSignatureError as exc:
            raise AgentDelegationError("Dex ID token validation failed", status_code=401) from exc

    delegation.verify_agent_id_token = MagicMock(side_effect=verify)
    return delegation


def _single_use_refresh(redeemable: dict[str, dict]) -> AsyncMock:
    """Mimic Okta: each refresh token can be redeemed exactly once."""

    async def post_token(endpoint: str, data: dict, step: str, **kwargs) -> dict:
        await asyncio.sleep(0)  # yield so concurrent callers both reach Okta with the same token
        response = redeemable.pop(data["refresh_token"], None)
        if response is None:
            raise AgentDelegationError(f"{step} failed: invalid refresh token", status_code=401)
        return response

    return AsyncMock(side_effect=post_token)


def _expired_dex_record(settings: SimpleNamespace) -> dict:
    return {
        "user": {"sub": "00u-user"},
        "agent_id_token": encrypt_token("old-dex-id-token", settings.token_secret),
        "agent_refresh_token": encrypt_token("refresh-1", settings.token_secret),
    }


@pytest.mark.asyncio
async def test_concurrent_refresh_race_returns_token_rotated_by_winner() -> None:
    settings = _delegation_settings()
    delegation = _refresh_race_delegation(settings, valid_id_tokens={"new-dex-id-token"})
    delegation._post_token = _single_use_refresh({
        "refresh-1": {"id_token": "new-dex-id-token", "refresh_token": "refresh-2"},
    })
    initial = _expired_dex_record(settings)
    user_store = _InMemoryUserStore(initial)
    # Each caller loaded its own copy of the record before either refreshed.
    records = [copy.deepcopy(initial), copy.deepcopy(initial)]

    with patch("app.services.okta_agent_delegation.REFRESH_RACE_POLL_DELAYS_SECONDS", (0, 0, 0)):
        tokens = await asyncio.gather(*(
            delegation.ensure_agent_id_token(user_sub="00u-user", user_record=record, user_store=user_store)
            for record in records
        ))

    assert tokens == ["new-dex-id-token", "new-dex-id-token"]
    assert delegation._post_token.await_count == 2
    user_store.merge.assert_awaited_once()
    for record in [*records, user_store.records["00u-user"]]:
        assert decrypt_token(record["agent_refresh_token"], settings.token_secret) == "refresh-2"


@pytest.mark.asyncio
async def test_refresh_race_waits_for_slow_winner_persistence() -> None:
    settings = _delegation_settings()
    delegation = _refresh_race_delegation(settings, valid_id_tokens={"new-dex-id-token"})
    delegation._post_token = _single_use_refresh({
        "refresh-1": {"id_token": "new-dex-id-token", "refresh_token": "refresh-2"},
    })
    initial = _expired_dex_record(settings)
    # The winner saves later than the first re-reads by the loser.
    user_store = _InMemoryUserStore(initial, upsert_delay=0.05)
    records = [copy.deepcopy(initial), copy.deepcopy(initial)]

    with patch("app.services.okta_agent_delegation.REFRESH_RACE_POLL_DELAYS_SECONDS", (0.01, 0.02, 0.04, 0.08)):
        tokens = await asyncio.gather(*(
            delegation.ensure_agent_id_token(user_sub="00u-user", user_record=record, user_store=user_store)
            for record in records
        ))

    assert tokens == ["new-dex-id-token", "new-dex-id-token"]
    assert delegation._post_token.await_count == 2
    assert user_store.get.await_count > 1
    user_store.merge.assert_awaited_once()


@pytest.mark.asyncio
async def test_failed_refresh_retries_once_with_concurrently_rotated_refresh_token() -> None:
    settings = _delegation_settings()
    delegation = _refresh_race_delegation(settings, valid_id_tokens={"newest-dex-id-token"})
    delegation._post_token = _single_use_refresh({
        "refresh-2": {"id_token": "newest-dex-id-token", "refresh_token": "refresh-3"},
    })
    stale_record = _expired_dex_record(settings)
    user_store = _InMemoryUserStore({
        **stale_record,
        "agent_id_token": encrypt_token("rotated-but-expiring-id-token", settings.token_secret),
        "agent_refresh_token": encrypt_token("refresh-2", settings.token_secret),
    })

    with patch("app.services.okta_agent_delegation.REFRESH_RACE_POLL_DELAYS_SECONDS", (0, 0, 0)):
        token = await delegation.ensure_agent_id_token(
            user_sub="00u-user",
            user_record=stale_record,
            user_store=user_store,
        )

    assert token == "newest-dex-id-token"
    assert [call.args[1]["refresh_token"] for call in delegation._post_token.await_args_list] == [
        "refresh-1",
        "refresh-2",
    ]
    user_store.get.assert_awaited_once_with("00u-user")
    stored = user_store.records["00u-user"]
    assert decrypt_token(stored["agent_refresh_token"], settings.token_secret) == "refresh-3"


@pytest.mark.asyncio
async def test_revoked_refresh_token_fails_closed_after_bounded_polling() -> None:
    settings = _delegation_settings()
    delegation = _refresh_race_delegation(settings, valid_id_tokens=set())
    delegation._post_token = _single_use_refresh({})
    record = _expired_dex_record(settings)
    user_store = _InMemoryUserStore(record)

    with (
        patch("app.services.okta_agent_delegation.REFRESH_RACE_POLL_DELAYS_SECONDS", (0, 0, 0)),
        pytest.raises(AgentDelegationError, match="invalid refresh token") as exc_info,
    ):
        await delegation.ensure_agent_id_token(user_sub="00u-user", user_record=record, user_store=user_store)

    assert exc_info.value.status_code == 401
    delegation._post_token.assert_awaited_once()
    assert user_store.get.await_count == 3
    user_store.merge.assert_not_awaited()


@pytest.mark.asyncio
async def test_non_auth_refresh_failure_is_not_retried() -> None:
    settings = _delegation_settings()
    delegation = _refresh_race_delegation(settings, valid_id_tokens=set())
    delegation._post_token = AsyncMock(
        side_effect=AgentDelegationError("Dex refresh-token exchange network failure", status_code=502),
    )
    record = _expired_dex_record(settings)
    user_store = _InMemoryUserStore(record)

    with pytest.raises(AgentDelegationError, match="network failure"):
        await delegation.ensure_agent_id_token(user_sub="00u-user", user_record=record, user_store=user_store)

    delegation._post_token.assert_awaited_once()
    user_store.get.assert_not_awaited()


@pytest.mark.asyncio
async def test_refresh_does_not_recreate_record_deleted_by_logout() -> None:
    settings = _delegation_settings()
    delegation = _refresh_race_delegation(settings, valid_id_tokens={"new-dex-id-token"})
    record = _expired_dex_record(settings)
    user_store = _InMemoryUserStore(record)

    async def refresh_during_logout(endpoint: str, data: dict, step: str, **kwargs) -> dict:
        user_store.records.clear()
        return {"id_token": "new-dex-id-token", "refresh_token": "refresh-2"}

    delegation._post_token = AsyncMock(side_effect=refresh_during_logout)

    with pytest.raises(AgentDelegationError, match="sign in again") as exc_info:
        await delegation.ensure_agent_id_token(user_sub="00u-user", user_record=record, user_store=user_store)

    assert exc_info.value.status_code == 401
    assert user_store.records == {}
    user_store.upsert.assert_not_awaited()
