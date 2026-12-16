"""Experimental agent login: Dex access-token handling in OktaAgentDelegation."""

from __future__ import annotations

import time
import urllib.parse
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import jwt
import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.crypto import decrypt_token, encrypt_token
from app.services.okta_agent_delegation import AgentDelegationError, OktaAgentDelegation


def _settings() -> SimpleNamespace:
    return SimpleNamespace(
        token_secret=Fernet.generate_key().decode(),
        okta_agent_token_refresh_buffer_seconds=300,
        okta_agent_scopes=["openid", "offline_access"],
    )


def _delegation(settings: SimpleNamespace) -> OktaAgentDelegation:
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = settings
    delegation.org_token_endpoint = "https://example.okta.com/oauth2/v1/token"
    delegation._assertion = MagicMock(return_value="dex-client-assertion")
    return delegation


def _record(settings: SimpleNamespace, *, access_expires_at: int) -> dict:
    return {
        "user": {"sub": "00u-user"},
        "auth_mode": "agent",
        "agent_id_token": encrypt_token("dex-id-token", settings.token_secret),
        "agent_refresh_token": encrypt_token("refresh-1", settings.token_secret),
        "agent_access_token": encrypt_token("old-dex-access-token", settings.token_secret),
        "agent_access_token_expires_at": access_expires_at,
    }


def _store() -> MagicMock:
    store = MagicMock()
    store.merge = AsyncMock(return_value=True)
    return store


async def test_fresh_dex_access_token_is_returned_without_a_refresh() -> None:
    settings = _settings()
    delegation = _delegation(settings)
    delegation._post_token = AsyncMock()

    token = await delegation.ensure_agent_access_token(
        user_sub="00u-user",
        user_record=_record(settings, access_expires_at=int(time.time()) + 3600),
        user_store=_store(),
    )

    assert token == "old-dex-access-token"
    delegation._post_token.assert_not_awaited()


async def test_expiring_dex_access_token_is_refreshed_and_persisted() -> None:
    settings = _settings()
    delegation = _delegation(settings)
    delegation.verify_agent_id_token = MagicMock(return_value={"sub": "00u-user", "exp": 9999999999})
    delegation._post_token = AsyncMock(return_value={
        "id_token": "new-dex-id-token",
        "access_token": "new-dex-access-token",
        "expires_in": 3600,
        "refresh_token": "refresh-2",
    })
    store = _store()
    # Inside the refresh buffer, so it counts as stale.
    record = _record(settings, access_expires_at=int(time.time()) + 60)

    token = await delegation.ensure_agent_access_token(user_sub="00u-user", user_record=record, user_store=store)

    assert token == "new-dex-access-token"
    assert delegation._post_token.await_args.args[1]["refresh_token"] == "refresh-1"
    merged = store.merge.await_args.args[1]
    assert decrypt_token(merged["agent_access_token"], settings.token_secret) == "new-dex-access-token"
    assert decrypt_token(merged["agent_id_token"], settings.token_secret) == "new-dex-id-token"
    assert decrypt_token(merged["agent_refresh_token"], settings.token_secret) == "refresh-2"
    assert merged["agent_access_token_expires_at"] >= int(time.time()) + 3500


async def test_dex_access_refresh_without_an_access_token_fails_closed() -> None:
    settings = _settings()
    delegation = _delegation(settings)
    delegation.verify_agent_id_token = MagicMock(return_value={"sub": "00u-user", "exp": 9999999999})
    delegation._post_token = AsyncMock(return_value={"id_token": "new-dex-id-token"})
    store = _store()

    with pytest.raises(AgentDelegationError, match="no access token") as exc_info:
        await delegation.ensure_agent_access_token(
            user_sub="00u-user", user_record=_record(settings, access_expires_at=0), user_store=store,
        )

    assert exc_info.value.status_code == 401
    store.merge.assert_not_awaited()


async def test_dex_access_refresh_rejects_a_different_user() -> None:
    settings = _settings()
    delegation = _delegation(settings)
    delegation.verify_agent_id_token = MagicMock(return_value={"sub": "00u-other", "exp": 9999999999})
    delegation._post_token = AsyncMock(return_value={"id_token": "x", "access_token": "y", "expires_in": 60})
    store = _store()

    with pytest.raises(AgentDelegationError) as exc_info:
        await delegation.ensure_agent_access_token(
            user_sub="00u-user", user_record=_record(settings, access_expires_at=0), user_store=store,
        )

    assert exc_info.value.status_code == 403
    store.merge.assert_not_awaited()


async def test_id_token_refresh_does_not_start_storing_access_tokens_for_regular_users() -> None:
    settings = _settings()
    delegation = _delegation(settings)
    delegation.verify_agent_id_token = MagicMock(side_effect=[
        {"sub": "00u-user", "exp": 1},
        {"sub": "00u-user", "exp": 9999999999},
    ])
    delegation._post_token = AsyncMock(return_value={
        "id_token": "new-dex-id-token",
        "access_token": "unused-access-token",
        "expires_in": 3600,
    })
    store = _store()
    record = {
        "user": {"sub": "00u-user"},
        "agent_id_token": encrypt_token("old-dex-id-token", settings.token_secret),
        "agent_refresh_token": encrypt_token("refresh-1", settings.token_secret),
    }

    await delegation.ensure_agent_id_token(user_sub="00u-user", user_record=record, user_store=store)

    assert "agent_access_token" not in store.merge.await_args.args[1]


async def test_complete_agent_login_returns_claims_and_all_three_tokens() -> None:
    settings = _settings()
    delegation = _delegation(settings)
    delegation.exchange_authorization_code = AsyncMock(return_value={
        "id_token": "dex-id-token",
        "access_token": "dex-access-token",
        "refresh_token": "dex-refresh-token",
        "expires_in": 3600,
    })
    delegation.verify_agent_id_token = MagicMock(return_value={"sub": "00u-user", "email": "u@example.com"})
    redirect_uri = "https://api.example.test/api/v1/auth/agent/callback"

    claims, fields = await delegation.complete_agent_login(
        code="code-1",
        auth_state={"code_verifier": "verifier", "nonce": "nonce-1"},
        redirect_uri=redirect_uri,
    )

    assert claims["sub"] == "00u-user"
    delegation.exchange_authorization_code.assert_awaited_once_with(
        code="code-1", code_verifier="verifier", redirect_uri=redirect_uri,
    )
    delegation.verify_agent_id_token.assert_called_once_with("dex-id-token", expected_nonce="nonce-1")
    assert decrypt_token(fields["agent_access_token"], settings.token_secret) == "dex-access-token"
    assert decrypt_token(fields["agent_refresh_token"], settings.token_secret) == "dex-refresh-token"


@pytest.mark.parametrize("missing", ["id_token", "access_token", "refresh_token"])
async def test_complete_agent_login_needs_every_token(missing: str) -> None:
    delegation = _delegation(_settings())
    tokens = {"id_token": "i", "access_token": "a", "refresh_token": "r", "expires_in": 3600}
    tokens.pop(missing)
    delegation.exchange_authorization_code = AsyncMock(return_value=tokens)
    delegation.verify_agent_id_token = MagicMock()

    with pytest.raises(AgentDelegationError) as exc_info:
        await delegation.complete_agent_login(code="c", auth_state={}, redirect_uri="https://x")

    assert exc_info.value.status_code == 401
    delegation.verify_agent_id_token.assert_not_called()


@pytest.mark.parametrize(("cid", "accepted"), [("dex-client", True), ("okta-one-web", False)])
def test_verify_agent_access_token_pins_the_dex_client(cid: str, accepted: bool) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": "https://example.okta.com",
            "aud": "https://example.okta.com",
            "sub": "u@example.com",
            "uid": "00u-user",
            "cid": cid,
            "iat": now,
            "exp": now + 300,
        },
        key,
        algorithm="RS256",
    )
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = SimpleNamespace(okta_agent_client_id="dex-client")
    delegation.org_issuer = "https://example.okta.com"
    delegation._org_jwks = MagicMock()
    delegation._org_jwks.get_signing_key_from_jwt.return_value = SimpleNamespace(key=key.public_key())

    if accepted:
        assert delegation.verify_agent_access_token(token)["uid"] == "00u-user"
    else:
        with pytest.raises(AgentDelegationError, match="not issued to Dex"):
            delegation.verify_agent_access_token(token)


def test_agent_authorize_url_omits_prompt_and_uses_its_own_redirect() -> None:
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = SimpleNamespace(
        okta_agent_client_id="dex-client",
        okta_agent_scopes=["openid", "offline_access"],
        okta_agent_redirect_uri="https://api.example.test/api/v1/auth/callback",
    )
    delegation.org_issuer = "https://example.okta.com"
    auth_state = {"state": "s", "nonce": "n", "code_challenge": "c"}

    url = delegation.get_authorization_url(
        auth_state,
        redirect_uri="https://api.example.test/api/v1/auth/agent/callback",
        prompt=None,
        scopes=["openid", "profile", "email", "offline_access"],
    )

    params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert "prompt" not in params
    assert params["redirect_uri"] == ["https://api.example.test/api/v1/auth/agent/callback"]
    assert params["scope"] == ["openid profile email offline_access"]
    # The existing silent Dex step keeps prompt=none and its configured redirect.
    default = urllib.parse.parse_qs(urllib.parse.urlparse(delegation.get_authorization_url(auth_state)).query)
    assert default["prompt"] == ["none"]
    assert default["redirect_uri"] == ["https://api.example.test/api/v1/auth/callback"]
