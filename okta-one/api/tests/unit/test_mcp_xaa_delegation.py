"""Unit tests for running Dex for an XAA caller with no web sign-in."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis
import pytest
from cryptography.fernet import Fernet
from mcp.server.auth.provider import AccessToken

from app.mcp.caller import CallerNotReady, resolve_caller
from app.mcp.session import McpSession, McpSessionStore, McpSessionUnavailableError
from app.services.okta_agent_delegation import (
    ACCESS_TOKEN_TYPE,
    AgentDelegationError,
    CategoryGrant,
    OktaAgentDelegation,
    build_id_jag_request,
)

UID = "00uXAAUSER"
EMAIL = "xaa.user@example.com"
SECRET = Fernet.generate_key().decode()
NOW = 1_800_000_000


def _token(token: str = "xaa-token", via: str = "xaa") -> AccessToken:
    return AccessToken(
        token=token, client_id="gateway", scopes=["dex:ask"], expires_at=NOW + 3600,
        subject=UID, claims={"via": via, "email": EMAIL},
    )


def _services(*, web_record: dict[str, Any] | None = None) -> MagicMock:
    services = MagicMock()
    services.settings.mcp_xaa_delegation_active = True
    services.settings.connector_sts_via_agent = True
    services.settings.token_secret = SECRET
    services.settings.frontend_url = "http://localhost:3000"
    services.async_redis = fakeredis.FakeAsyncRedis()
    services.auth_store.users.get = AsyncMock(return_value=web_record)
    services.auth_store.users.upsert = AsyncMock()
    services.auth_store.connector_refs.ttl = MagicMock(return_value=None)
    services.delegation.mint_agent_token = AsyncMock(
        return_value=("agent-token", {"exp": NOW + 3600, "uid": UID}),
    )
    services.delegation.sts_client = MagicMock(return_value="sts-client")
    return services


@pytest.fixture(autouse=True)
def _frozen_time():
    with (
        patch("app.mcp.caller.time.time", return_value=NOW),
        patch("app.mcp.session.time.time", return_value=NOW),
    ):
        yield


async def test_xaa_caller_runs_with_agent_token_and_no_web_record() -> None:
    services = _services()
    sts = AsyncMock(return_value=({}, "ref-xaa", {}))
    with (
        patch("app.mcp.caller.run_sts_exchange", sts),
        patch("app.mcp.caller.hydrate_agent_auth", AsyncMock()) as hydrate,
    ):
        caller = await resolve_caller(services, _token())

    assert caller.access_token == "agent-token"
    assert caller.context["user_id"] == UID
    assert caller.context["ref_id"] == "ref-xaa"
    assert caller.context["user_meta"]["email"] == EMAIL
    hydrate.assert_not_called()
    services.auth_store.users.upsert.assert_not_called()
    services.delegation.mint_agent_token.assert_awaited_once_with(user_sub=UID, xaa_subject="xaa-token")
    assert sts.await_args.args[0] == "xaa-token"
    services.delegation.sts_client.assert_called_once_with(subject_token_type=ACCESS_TOKEN_TYPE)


async def test_xaa_caller_reuses_agent_token_and_ref_on_next_call() -> None:
    services = _services()
    services.auth_store.connector_refs.ttl = MagicMock(return_value=800)
    sts = AsyncMock(return_value=({}, "ref-xaa", {}))
    with patch("app.mcp.caller.run_sts_exchange", sts):
        await resolve_caller(services, _token())
        caller = await resolve_caller(services, _token())

    assert caller.access_token == "agent-token"
    assert caller.context["ref_id"] == "ref-xaa"
    services.delegation.mint_agent_token.assert_awaited_once()
    sts.assert_awaited_once()


async def test_new_xaa_token_replaces_the_stored_subject() -> None:
    services = _services()
    with patch("app.mcp.caller.run_sts_exchange", AsyncMock(return_value=({}, "ref", {}))):
        await resolve_caller(services, _token("xaa-1"))
        await resolve_caller(services, _token("xaa-2"))

    calls = services.delegation.mint_agent_token.await_args_list
    assert [c.kwargs["xaa_subject"] for c in calls] == ["xaa-1", "xaa-2"]
    session = await McpSessionStore(services.async_redis, SECRET).get(UID)
    assert session is not None and session.xaa_token == "xaa-2"


async def test_each_agent_token_keeps_its_own_binding() -> None:
    services = _services()
    services.delegation.mint_agent_token = AsyncMock(side_effect=[
        ("agent-1", {"exp": NOW + 3600, "uid": UID}),
        ("agent-2", {"exp": NOW + 3600, "uid": UID}),
    ])
    with patch("app.mcp.caller.run_sts_exchange", AsyncMock(return_value=({}, "ref", {}))):
        await resolve_caller(services, _token("xaa-1"))
        await resolve_caller(services, _token("xaa-2"))

    store = McpSessionStore(services.async_redis, SECRET)
    first = await store.get_agent_binding("agent-1")
    second = await store.get_agent_binding("agent-2")
    assert first is not None and first.xaa_token == "xaa-1"
    assert second is not None and second.xaa_token == "xaa-2"


async def test_session_write_failure_stops_the_run() -> None:
    services = _services()
    with (
        patch("app.mcp.caller.run_sts_exchange", AsyncMock(return_value=({}, "ref", {}))),
        patch.object(McpSessionStore, "bind_agent_token", AsyncMock(side_effect=McpSessionUnavailableError("down"))),
        pytest.raises(CallerNotReady) as exc_info,
    ):
        await resolve_caller(services, _token())

    assert "Try again shortly" in exc_info.value.user_message


async def test_xaa_caller_keeps_web_profile_without_writing_it() -> None:
    web = {"user": {"sub": UID, "email": EMAIL, "department": "Engineering"}, "token_ref_id": "web-ref"}
    services = _services(web_record=web)
    with patch("app.mcp.caller.run_sts_exchange", AsyncMock(return_value=({}, "ref-xaa", {}))):
        caller = await resolve_caller(services, _token())

    assert caller.context["user_meta"]["department"] == "Engineering"
    assert caller.context["ref_id"] == "ref-xaa"
    services.auth_store.users.upsert.assert_not_called()


async def test_agent_token_mint_failure_is_a_safe_message() -> None:
    services = _services()
    services.delegation.mint_agent_token = AsyncMock(side_effect=AgentDelegationError("no delegation"))
    with pytest.raises(CallerNotReady) as exc_info:
        await resolve_caller(services, _token())

    assert "no delegation" not in exc_info.value.user_message


async def test_sts_failure_degrades_to_no_connectors() -> None:
    services = _services()
    with patch("app.mcp.caller.run_sts_exchange", AsyncMock(side_effect=RuntimeError("boom"))):
        caller = await resolve_caller(services, _token())

    assert caller.context["ref_id"] == ""


async def test_flag_off_keeps_the_web_credential_path() -> None:
    services = _services()
    services.settings.mcp_xaa_delegation_active = False
    with pytest.raises(CallerNotReady) as exc_info:
        await resolve_caller(services, _token())

    assert "sign in to Dex once" in exc_info.value.user_message
    services.delegation.mint_agent_token.assert_not_called()


async def test_session_store_round_trip_encrypts_tokens() -> None:
    redis = fakeredis.FakeAsyncRedis()
    store = McpSessionStore(redis, SECRET)
    await store.put(McpSession(
        user_sub=UID, xaa_token="xaa", xaa_expires_at=NOW + 60, email=EMAIL,
        agent_token="agent", agent_expires_at=NOW + 60, ref_id="ref",
    ))

    raw = await redis.get(f"okta1:mcp:{UID}")
    assert b'"xaa_token": "xaa"' not in raw
    assert b'"agent_token": "agent"' not in raw
    assert await redis.ttl(f"okta1:mcp:{UID}") == 60
    session = await store.get(UID)
    assert session == McpSession(
        user_sub=UID, xaa_token="xaa", xaa_expires_at=NOW + 60, email=EMAIL,
        agent_token="agent", agent_expires_at=NOW + 60, ref_id="ref",
    )


async def test_session_store_skips_an_expired_subject() -> None:
    redis = fakeredis.FakeAsyncRedis()
    await McpSessionStore(redis, SECRET).put(
        McpSession(user_sub=UID, xaa_token="xaa", xaa_expires_at=NOW, email=EMAIL),
    )

    assert await redis.get(f"okta1:mcp:{UID}") is None


async def test_agent_binding_is_encrypted_and_expires_with_the_first_token() -> None:
    redis = fakeredis.FakeAsyncRedis()
    store = McpSessionStore(redis, SECRET)
    await store.bind_agent_token(McpSession(
        user_sub=UID, xaa_token="xaa", xaa_expires_at=NOW + 600, email=EMAIL,
        agent_token="agent", agent_expires_at=NOW + 60, ref_id="ref",
    ))

    keys = await redis.keys("okta1:mcp:agent:*")
    assert len(keys) == 1
    assert b"agent" not in keys[0].split(b":")[-1]
    assert b'"xaa_token": "xaa"' not in await redis.get(keys[0])
    assert await redis.ttl(keys[0]) == 60
    binding = await store.get_agent_binding("agent")
    assert binding is not None and (binding.user_sub, binding.ref_id) == (UID, "ref")
    assert await store.get_agent_binding("another-agent") is None


# ── Delegation ───────────────────────────────────────────────────────────────


def test_id_jag_request_without_resource_for_the_custom_as_connection() -> None:
    request = build_id_jag_request(
        subject_token="xaa",
        client_assertion="assertion",
        custom_as_issuer="https://example.okta.com/oauth2/custom",
        grant=CategoryGrant(resource="", scope="oktaone.agent.access"),
        subject_token_type=ACCESS_TOKEN_TYPE,
    )

    assert "resource" not in request
    assert request["subject_token_type"] == ACCESS_TOKEN_TYPE
    assert request["scope"] == "oktaone.agent.access"


def _delegation() -> OktaAgentDelegation:
    delegation = OktaAgentDelegation.__new__(OktaAgentDelegation)
    delegation.settings = SimpleNamespace(
        token_secret=SECRET,
        okta_agent_client_id="dex-agent",
        okta_agent_private_jwk={"kty": "RSA"},
        mcp_agent_token_scope="oktaone.agent.access",
        mcp_agent_token_audience="https://one.example.com",
        okta_agent_categories={
            "People": {"resource": "https://example.okta.com/oktaone/people", "scope": "oktaone.people.access"},
        },
    )
    delegation.org_token_endpoint = "https://example.okta.com/oauth2/v1/token"
    delegation.custom_as_issuer = "https://example.okta.com/oauth2/custom"
    delegation.custom_as_token_endpoint = "https://example.okta.com/oauth2/custom/v1/token"
    delegation.ensure_agent_id_token = AsyncMock(return_value="dex-id-token")
    delegation._assertion = MagicMock(return_value="assertion")
    delegation._custom_jwks = MagicMock()
    delegation._custom_jwks.get_signing_key_from_jwt.return_value.key = "signing-key"
    return delegation


AGENT_CLAIMS = {
    "uid": UID, "cid": "dex-agent", "scp": ["oktaone.agent.access"], "exp": NOW + 3600,
    "act": {"sub": "dex-agent", "act": {"sub": "gateway"}},
}


async def test_mint_agent_token_uses_the_xaa_subject() -> None:
    delegation = _delegation()
    delegation._post_token = AsyncMock(side_effect=[{"access_token": "id-jag"}, {"access_token": "agent"}])
    with patch("app.services.okta_agent_delegation.jwt.decode", return_value=AGENT_CLAIMS):
        token, claims = await delegation.mint_agent_token(user_sub=UID, xaa_subject="xaa")

    assert token == "agent"
    first = delegation._post_token.await_args_list[0].args[1]
    assert first["subject_token"] == "xaa"
    assert first["subject_token_type"] == ACCESS_TOKEN_TYPE
    assert "resource" not in first
    delegation.ensure_agent_id_token.assert_not_called()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"uid": "00uOTHER"}, "does not match"),
        ({"cid": "gateway"}, "client is not Dex"),
        ({"scp": ["dex:ask"]}, "missing the required scope"),
        ({"act": {"sub": "gateway"}}, "not issued through Dex"),
    ],
)
async def test_mint_agent_token_fails_closed(change: dict, message: str) -> None:
    delegation = _delegation()
    delegation._post_token = AsyncMock(side_effect=[{"access_token": "id-jag"}, {"access_token": "agent"}])
    with (
        patch("app.services.okta_agent_delegation.jwt.decode", return_value={**AGENT_CLAIMS, **change}),
        pytest.raises(AgentDelegationError, match=message),
    ):
        await delegation.mint_agent_token(user_sub=UID, xaa_subject="xaa")


async def test_category_token_for_an_xaa_caller_skips_the_shared_cache() -> None:
    delegation = _delegation()
    delegation._post_token = AsyncMock(side_effect=[{"access_token": "id-jag"}, {"access_token": "people"}])
    user_store = MagicMock()
    user_store.update_existing = AsyncMock()
    record = {"user": {"sub": UID, "email": EMAIL}}
    claims = {"sub": EMAIL, "scp": ["oktaone.people.access"], "act": {"sub": "dex-agent"}, "exp": NOW + 300}
    with (
        patch("app.services.okta_agent_delegation.time.time", return_value=NOW),
        patch("app.services.okta_agent_delegation.jwt.decode", return_value=claims),
    ):
        token, _ = await delegation.mint_category_token(
            category_name="People", user_sub=UID, user_record=record, user_store=user_store, xaa_subject="xaa",
        )

    assert token == "people"
    assert delegation._post_token.await_args_list[0].args[1]["subject_token"] == "xaa"
    assert "agent_category_tokens" not in record
    user_store.update_existing.assert_not_called()
    delegation.ensure_agent_id_token.assert_not_called()
