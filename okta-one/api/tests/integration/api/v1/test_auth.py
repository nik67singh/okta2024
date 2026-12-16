"""Integration tests for the /api/v1/auth endpoints."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.services.auth_store import UserStoreUnavailableError
from app.services.okta_agent_delegation import AgentDelegationError
from app.services.okta_auth import browser_bound_nonce
from tests.conftest import _stub_app_state

_BINDING = "binding-secret-123"
_BINDING_HEADERS = {"X-Login-Binding": _BINDING}


def _auth_flow_state(*, app_name: str = "cli", redirect_uri: str = "http://localhost:8765/api/auth/callback") -> dict[str, Any]:
    state: dict[str, Any] = {
        "state": "state-123",
        "nonce": "nonce-123",
        "code_verifier": "verifier-123",
        "app": app_name,
        "redirect_uri": redirect_uri,
    }
    if app_name == "web":
        state["nonce"] = browser_bound_nonce(_BINDING)
    return state


def _agent_flow_state() -> dict[str, Any]:
    return {
        "state": "agent-state",
        "nonce": browser_bound_nonce(_BINDING),
        "code_verifier": "agent-verifier",
        "flow": "agent",
        "user_sub": "00u-user",
    }


async def test_login_endpoint_is_public(client: AsyncClient) -> None:
    """GET /auth/login must be reachable without a session cookie (public path)."""
    response = await client.get("/api/v1/auth/login")
    # Must NOT be blocked by AuthMiddleware (401). May be 200 or 500 depending
    # on service mocks, but never 401.
    assert response.status_code != 401


async def test_slack_link_rejected_when_slack_disabled() -> None:
    """The whole Slack surface sits behind SLACK_ENABLED, including this param.

    Guards an accidental uat/prod deploy: without the flag, a link token must not
    be consumed and no slack_identity row may be written.
    """
    app = create_app()
    _stub_app_state(app)
    app.state.settings.slack_enabled = False

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/auth/login?slack_link=some-token")

    assert response.status_code == 404
    app.state.auth_store.slack_links.pop.assert_not_called()


async def test_slack_link_consumed_when_slack_enabled() -> None:
    app = create_app()
    _stub_app_state(app)
    app.state.settings.slack_enabled = True
    app.state.auth_store.slack_links.pop.return_value = {
        "enterprise_id": "E1",
        "slack_user_id": "U1",
        "channel_id": "D1",
        "thread_ts": "1.1",
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/auth/login?slack_link=good-token")

    assert response.status_code == 200
    app.state.auth_store.slack_links.pop.assert_called_once_with("good-token")
    auth_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert auth_state["slack_user_id"] == "U1"


async def test_plain_login_unaffected_when_slack_disabled() -> None:
    """Turning Slack off must not touch the normal web login."""
    app = create_app()
    _stub_app_state(app)
    app.state.settings.slack_enabled = False

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/auth/login")

    assert response.status_code == 200


async def test_login_defaults_to_web_redirect_uri() -> None:
    app = create_app()
    _stub_app_state(app)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/auth/login")

    assert response.status_code == 200
    auth_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert auth_state["app"] == "web"
    assert auth_state["redirect_uri"] == app.state.settings.okta_redirect_uri
    # The browser gets the binding; the stored state holds only its hash (the nonce).
    assert response.json()["browser_binding"] == "test-binding-secret"
    assert "test-binding-secret" not in str(auth_state)
    app.state.okta_auth.get_authorization_url.assert_called_once_with(
        auth_state,
        app.state.settings.okta_redirect_uri,
        prompt="login",
    )


async def test_login_cli_uses_cli_redirect_uri() -> None:
    app = create_app()
    _stub_app_state(app)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/auth/login?app=cli")

    assert response.status_code == 200
    auth_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert auth_state["app"] == "cli"
    assert auth_state["redirect_uri"] == app.state.settings.okta_redirect_cli_uri
    # The CLI has no browser to bind to.
    assert response.json().get("browser_binding") is None
    app.state.okta_auth.generate_browser_bound_auth_state.assert_not_called()
    app.state.okta_auth.get_authorization_url.assert_called_once_with(
        auth_state,
        app.state.settings.okta_redirect_cli_uri,
        prompt="login",
    )


async def test_login_rejects_unknown_app(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/login?app=desktop")

    assert response.status_code == 400


async def test_login_prompt_none_requests_silent_authorize() -> None:
    app = create_app()
    _stub_app_state(app)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/auth/login?prompt=none")

    assert response.status_code == 200
    auth_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert auth_state["prompt"] == "none"
    app.state.okta_auth.get_authorization_url.assert_called_once_with(
        auth_state,
        app.state.settings.okta_redirect_uri,
        prompt="none",
    )


async def test_login_rejects_unknown_prompt(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/login?prompt=consent")

    assert response.status_code == 400


async def test_exchange_code_uses_redirect_uri_from_oauth_state() -> None:
    app = create_app()
    _stub_app_state(app)
    auth_state = _auth_flow_state()
    app.state.auth_store.oauth_states.pop.return_value = auth_state
    app.state.okta_auth.exchange_code = AsyncMock(
        return_value={
            "id_token": "id-token-123",
            "access_token": "access-token-123",
            "refresh_token": "refresh-token-123",
            "expires_in": 3600,
        },
    )
    app.state.okta_auth.get_user_info.return_value = {
        "sub": "00u-cli",
        "email": "cli@example.com",
    }

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-123", {}))):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/exchange-code",
                json={"code": "code-123", "state": "state-123"},
            )

    assert response.status_code == 200
    app.state.okta_auth.exchange_code.assert_awaited_once_with(
        "code-123",
        "verifier-123",
        auth_state["redirect_uri"],
    )
    app.state.auth_store.users.upsert.assert_awaited_once()


def _override_settings(app, **overrides) -> None:
    from app.api.v1.dependencies import get_settings_dep

    settings = app.state.settings.model_copy(update=overrides)
    app.dependency_overrides[get_settings_dep] = lambda: settings


async def test_cli_login_preserves_dex_credentials_and_connector_state() -> None:
    """A CLI login must not revoke Dex access or blank connectors it cannot refill.

    ``upsert`` replaces the whole record and this flow has no Dex leg, so the
    existing Dex credentials (and, with connector STS via Dex, connector state)
    have to be carried over.
    """
    app = create_app()
    _stub_app_state(app)
    _override_settings(app, connector_sts_via_agent=True)
    app.state.auth_store.oauth_states.pop.return_value = _auth_flow_state()
    app.state.auth_store.users.get = AsyncMock(return_value={
        "agent_id_token": "encrypted-dex-id",
        "agent_refresh_token": "encrypted-dex-refresh",
        "agent_category_tokens": {"People": {"token": "encrypted-cat"}},
        "token_ref_id": "ref-from-web",
        "connector_statuses": {"servicenow": {"connected": True, "error": None, "user_info": {}}},
        "interaction_uris": {"workday": "https://consent.example"},
    })
    app.state.okta_auth.exchange_code = AsyncMock(return_value={
        "id_token": "cli-id-token",
        "access_token": "cli-access-token",
        "refresh_token": "cli-refresh-token",
        "expires_in": 3600,
    })
    app.state.okta_auth.get_user_info.return_value = {"sub": "00u-cli"}

    sts = AsyncMock()
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/exchange-code",
                json={"code": "code-123", "state": "state-123"},
            )

    assert response.status_code == 200
    sts.assert_not_called()
    written = app.state.auth_store.users.upsert.call_args.args[1]
    assert written["agent_id_token"] == "encrypted-dex-id"
    assert written["agent_refresh_token"] == "encrypted-dex-refresh"
    assert written["agent_category_tokens"] == {"People": {"token": "encrypted-cat"}}
    assert written["token_ref_id"] == "ref-from-web"
    assert written["connector_statuses"]["servicenow"]["connected"] is True
    assert written["interaction_uris"] == {"workday": "https://consent.example"}


async def test_cli_login_preserves_dex_credentials_on_legacy_path() -> None:
    """The same carry-over applies with the flag off, where STS still runs."""
    app = create_app()
    _stub_app_state(app)
    app.state.auth_store.oauth_states.pop.return_value = _auth_flow_state()
    app.state.auth_store.users.get = AsyncMock(return_value={
        "agent_id_token": "encrypted-dex-id",
        "agent_refresh_token": "encrypted-dex-refresh",
    })
    app.state.okta_auth.exchange_code = AsyncMock(return_value={
        "id_token": "cli-id-token",
        "access_token": "cli-access-token",
        "refresh_token": "cli-refresh-token",
        "expires_in": 3600,
    })
    app.state.okta_auth.get_user_info.return_value = {"sub": "00u-cli"}

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-cli", {}))):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/exchange-code",
                json={"code": "code-123", "state": "state-123"},
            )

    assert response.status_code == 200
    written = app.state.auth_store.users.upsert.call_args.args[1]
    assert written["agent_id_token"] == "encrypted-dex-id"
    assert written["agent_refresh_token"] == "encrypted-dex-refresh"
    # The legacy path still repopulates connectors from its own exchange.
    assert written["token_ref_id"] == "ref-cli"


async def test_cli_login_fails_closed_when_user_record_unreadable() -> None:
    from app.services.auth_store import UserStoreUnavailableError

    app = create_app()
    _stub_app_state(app)
    app.state.auth_store.oauth_states.pop.return_value = _auth_flow_state()
    app.state.auth_store.users.get = AsyncMock(side_effect=UserStoreUnavailableError("redis down"))
    app.state.okta_auth.exchange_code = AsyncMock(return_value={
        "id_token": "cli-id-token",
        "access_token": "cli-access-token",
        "expires_in": 3600,
    })
    app.state.okta_auth.get_user_info.return_value = {"sub": "00u-cli"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/exchange-code",
            json={"code": "code-123", "state": "state-123"},
        )

    assert response.status_code == 503
    app.state.auth_store.users.upsert.assert_not_awaited()


async def test_web_callback_starts_silent_dex_authorization_when_enabled() -> None:
    app = create_app()
    _stub_app_state(app)
    auth_state = _auth_flow_state(app_name="web", redirect_uri=app.state.settings.okta_redirect_uri)
    app.state.auth_store.oauth_states.pop.return_value = auth_state
    app.state.okta_auth.exchange_code = AsyncMock(return_value={
        "id_token": "web-id-token",
        "access_token": "web-access-token",
        "refresh_token": "web-refresh-token",
        "expires_in": 3600,
    })
    app.state.okta_auth.get_user_info.return_value = {
        "sub": "00u-user",
        "email": "user@example.com",
    }
    delegation = MagicMock()
    delegation.enabled = True
    delegation.get_authorization_url.return_value = "https://test.okta.com/dex-authorize"
    app.state.okta_agent_delegation = delegation

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-123", {}))):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(
                "/api/v1/auth/callback?code=code-123&state=state-123",
                headers=_BINDING_HEADERS,
            )

    assert response.status_code == 200
    body = response.json()
    assert body["external_redirect_url"] == "https://test.okta.com/dex-authorize"
    assert body["browser_binding"] == "test-binding-secret"
    stored_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert stored_state["flow"] == "agent"
    assert stored_state["user_sub"] == "00u-user"
    delegation.get_authorization_url.assert_called_once_with(stored_state)


async def test_agent_callback_completes_bootstrap_without_repeating_web_exchange() -> None:
    app = create_app()
    _stub_app_state(app)
    app.state.auth_store.oauth_states.pop.return_value = _agent_flow_state()
    delegation = MagicMock()
    delegation.enabled = True
    delegation.complete_authorization = AsyncMock(return_value={
        "user": {"sub": "00u-user", "email": "user@example.com"},
    })
    app.state.okta_agent_delegation = delegation

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(
            "/api/v1/auth/callback?code=dex-code&state=agent-state",
            headers=_BINDING_HEADERS,
        )

    assert response.status_code == 200
    assert response.json()["redirect_url"] == f"{app.state.settings.frontend_url}/"
    delegation.complete_authorization.assert_awaited_once()
    app.state.okta_auth.exchange_code.assert_not_called()


async def test_web_callback_skips_connector_sts_when_run_as_agent() -> None:
    app = create_app()
    _stub_app_state(app)
    _override_settings(app, connector_sts_via_agent=True)
    auth_state = _auth_flow_state(app_name="web", redirect_uri=app.state.settings.okta_redirect_uri)
    app.state.auth_store.oauth_states.pop.return_value = auth_state
    app.state.okta_auth.exchange_code = AsyncMock(return_value={
        "id_token": "web-id-token",
        "access_token": "web-access-token",
        "refresh_token": "web-refresh-token",
        "expires_in": 3600,
    })
    app.state.okta_auth.get_user_info.return_value = {"sub": "00u-user"}
    delegation = MagicMock()
    delegation.enabled = True
    delegation.get_authorization_url.return_value = "https://test.okta.com/dex-authorize"
    app.state.okta_agent_delegation = delegation

    sts = AsyncMock()
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(
                "/api/v1/auth/callback?code=code-123&state=state-123",
                headers=_BINDING_HEADERS,
            )

    assert response.status_code == 200
    sts.assert_not_called()
    user_record = app.state.auth_store.users.upsert.call_args.args[1]
    assert user_record["token_ref_id"] == ""


async def test_agent_callback_runs_connector_sts_as_dex() -> None:
    from app.services.sts_token_exchange import STSClient

    app = create_app()
    _stub_app_state(app)
    _override_settings(app, connector_sts_via_agent=True)
    app.state.auth_store.oauth_states.pop.return_value = _agent_flow_state()
    dex_client = STSClient(client_id="dex-client", jwk={"kty": "RSA"})
    delegation = MagicMock()
    delegation.enabled = True
    delegation.complete_authorization = AsyncMock(return_value={"user": {"sub": "00u-user"}})
    delegation.connector_sts_subject = AsyncMock(return_value=("dex-id-token", dex_client))
    app.state.okta_agent_delegation = delegation

    status = SimpleNamespace(connected=True, error=None, user_info={})
    sts = AsyncMock(return_value=({"servicenow": status}, "ref-dex", {}))
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(
                "/api/v1/auth/callback?code=dex-code&state=agent-state",
                headers=_BINDING_HEADERS,
            )

    assert response.status_code == 200
    assert sts.call_args.args[0] == "dex-id-token"
    assert sts.call_args.kwargs["client"] == dex_client
    app.state.auth_store.users.upsert.assert_not_awaited()
    app.state.auth_store.users.merge.assert_awaited_once_with("00u-user", {
        "token_ref_id": "ref-dex",
        "connector_statuses": {"servicenow": {"connected": True, "error": None, "user_info": {}}},
        "interaction_uris": {},
    })


@pytest.mark.parametrize(
    "merge_mock",
    [
        AsyncMock(return_value=False),
        AsyncMock(side_effect=UserStoreUnavailableError("redis down")),
    ],
    ids=["record-deleted", "redis-unavailable"],
)
async def test_agent_callback_login_survives_connector_state_persist_failure(merge_mock: AsyncMock) -> None:
    from app.services.sts_token_exchange import STSClient

    app = create_app()
    _stub_app_state(app)
    _override_settings(app, connector_sts_via_agent=True)
    app.state.auth_store.oauth_states.pop.return_value = _agent_flow_state()
    app.state.auth_store.users.merge = merge_mock
    delegation = MagicMock()
    delegation.enabled = True
    delegation.complete_authorization = AsyncMock(return_value={"user": {"sub": "00u-user"}})
    delegation.connector_sts_subject = AsyncMock(
        return_value=("dex-id-token", STSClient(client_id="dex-client", jwk={"kty": "RSA"})),
    )
    app.state.okta_agent_delegation = delegation

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-dex", {}))):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(
                "/api/v1/auth/callback?code=dex-code&state=agent-state",
                headers=_BINDING_HEADERS,
            )

    assert response.status_code == 200
    merge_mock.assert_awaited_once()
    app.state.auth_store.users.upsert.assert_not_awaited()


async def test_agent_callback_login_survives_connector_sts_failure() -> None:
    app = create_app()
    _stub_app_state(app)
    _override_settings(app, connector_sts_via_agent=True)
    app.state.auth_store.oauth_states.pop.return_value = _agent_flow_state()
    delegation = MagicMock()
    delegation.enabled = True
    delegation.complete_authorization = AsyncMock(return_value={"user": {"sub": "00u-user"}})
    delegation.connector_sts_subject = AsyncMock(side_effect=AgentDelegationError("boom"))
    app.state.okta_agent_delegation = delegation

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(
            "/api/v1/auth/callback?code=dex-code&state=agent-state",
            headers=_BINDING_HEADERS,
        )

    assert response.status_code == 200


async def test_resolve_agent_token_returns_fresh_category_token() -> None:
    app = create_app()
    _stub_app_state(app)
    user_record = {"user": {"sub": "00u-user", "email": "user@example.com"}}
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-user"}
    app.state.auth_store.users.get.return_value = user_record
    delegation = MagicMock()
    delegation.enabled = True
    delegation.mint_category_token = AsyncMock(return_value=("category-token", 300))
    app.state.okta_agent_delegation = delegation

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            headers={"Authorization": "Bearer web-user-token"},
            json={"category_name": "People"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "access_token": "category-token",
        "token_type": "Bearer",
        "expires_in": 300,
    }
    delegation.mint_category_token.assert_awaited_once_with(
        category_name="People",
        user_sub="00u-user",
        user_record=user_record,
        user_store=app.state.auth_store.users,
        xaa_subject=None,
    )


AGENT_ISSUER = "https://example.okta.com/oauth2/custom"


def _agent_token_app(*, session_agent_token: str = "agent-token"):  # type: ignore[no-untyped-def]
    """App whose bearer is a Dex agent token with a live MCP session."""
    import fakeredis
    from cryptography.fernet import Fernet

    from app.mcp.session import McpSession, McpSessionStore

    app = create_app()
    _stub_app_state(app)
    secret = Fernet.generate_key().decode()
    app.state.settings = app.state.settings.model_copy(update={
        "mcp_xaa_delegation_enabled": True,
        "mcp_enabled": True,
        "mcp_xaa_enabled": True,
        "agent_delegation_enabled": True,
        "connector_sts_via_agent": True,
        "mcp_agent_token_audience": "https://one.example.com",
        "okta_agent_custom_as_issuer": AGENT_ISSUER,
        "token_secret": secret,
    })
    app.state.async_redis = fakeredis.FakeAsyncRedis()
    app.state.auth_store.users.get.return_value = None
    delegation = MagicMock()
    delegation.enabled = True
    delegation.verify_agent_token = MagicMock(return_value={"uid": "00u-xaa", "cid": "dex"})
    delegation.mint_category_token = AsyncMock(return_value=("category-token", 300))
    app.state.okta_agent_delegation = delegation
    session = McpSession(
        user_sub="00u-xaa", xaa_token="xaa-subject", xaa_expires_at=2_000_000_000,
        email="xaa@example.com", agent_token=session_agent_token, agent_expires_at=2_000_000_000,
        ref_id="ref-xaa",
    )
    return app, delegation, _store_session(McpSessionStore(app.state.async_redis, secret), session)


async def _store_session(store, session) -> None:  # type: ignore[no-untyped-def]
    await store.put(session)
    await store.bind_agent_token(session)


def _agent_bearer() -> str:
    import jwt

    return jwt.encode({"iss": AGENT_ISSUER}, "k" * 32, algorithm="HS256")


async def test_resolve_agent_token_accepts_dex_agent_token_with_xaa_subject() -> None:
    app, delegation, put = _agent_token_app(session_agent_token=_agent_bearer())
    await put

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            headers={"Authorization": f"Bearer {_agent_bearer()}"},
            json={"category_name": "People"},
        )

    assert response.status_code == 200
    kwargs = delegation.mint_category_token.await_args.kwargs
    assert kwargs["xaa_subject"] == "xaa-subject"
    assert kwargs["user_sub"] == "00u-xaa"
    assert kwargs["user_record"]["user"] == {"sub": "00u-xaa", "email": "xaa@example.com"}
    app.state.okta_auth.verify_access_token.assert_not_called()
    app.state.auth_store.users.upsert.assert_not_called()


async def test_agent_token_without_a_live_binding_is_refused() -> None:
    app, delegation, put = _agent_token_app(session_agent_token="an-older-agent-token")
    await put

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            headers={"Authorization": f"Bearer {_agent_bearer()}"},
            json={"category_name": "People"},
        )

    assert response.status_code == 401
    delegation.mint_category_token.assert_not_called()


async def test_earlier_agent_token_still_works_after_the_session_rotates() -> None:
    from app.mcp.session import McpSession, McpSessionStore

    app, delegation, put = _agent_token_app(session_agent_token=_agent_bearer())
    await put
    store = McpSessionStore(app.state.async_redis, app.state.settings.token_secret)
    await _store_session(store, McpSession(
        user_sub="00u-xaa", xaa_token="xaa-rotated", xaa_expires_at=2_000_000_000,
        email="xaa@example.com", agent_token="a-newer-agent-token", agent_expires_at=2_000_000_000,
        ref_id="ref-rotated",
    ))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            headers={"Authorization": f"Bearer {_agent_bearer()}"},
            json={"category_name": "People"},
        )

    assert response.status_code == 200
    assert delegation.mint_category_token.await_args.kwargs["xaa_subject"] == "xaa-subject"


async def test_agent_token_bound_to_another_user_is_refused() -> None:
    app, delegation, put = _agent_token_app(session_agent_token=_agent_bearer())
    await put
    delegation.verify_agent_token.return_value = {"uid": "00u-other", "cid": "dex"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            headers={"Authorization": f"Bearer {_agent_bearer()}"},
            json={"category_name": "People"},
        )

    assert response.status_code == 401
    delegation.mint_category_token.assert_not_called()


async def test_agent_token_is_not_accepted_on_other_bearer_routes() -> None:
    app, delegation, put = _agent_token_app(session_agent_token=_agent_bearer())
    await put
    app.state.okta_auth.verify_access_token.side_effect = ValueError("wrong issuer")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {_agent_bearer()}"})

    assert response.status_code == 401
    delegation.verify_agent_token.assert_not_called()


async def test_agent_token_path_is_off_without_the_flag() -> None:
    app, delegation, put = _agent_token_app(session_agent_token=_agent_bearer())
    await put
    app.state.settings = app.state.settings.model_copy(update={"mcp_xaa_delegation_enabled": False})
    app.state.okta_auth.verify_access_token.side_effect = ValueError("wrong issuer")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            headers={"Authorization": f"Bearer {_agent_bearer()}"},
            json={"category_name": "People"},
        )

    assert response.status_code == 401
    delegation.verify_agent_token.assert_not_called()


async def test_resolve_agent_token_fails_closed() -> None:
    app = create_app()
    _stub_app_state(app)
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-user"}
    app.state.auth_store.users.get.return_value = {"user": {"sub": "00u-user"}}
    delegation = MagicMock()
    delegation.enabled = True
    delegation.mint_category_token = AsyncMock(
        side_effect=AgentDelegationError("resource connection denied", status_code=403),
    )
    app.state.okta_agent_delegation = delegation

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            headers={"Authorization": "Bearer web-user-token"},
            json={"category_name": "People"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "resource connection denied"


async def test_resolve_agent_token_returns_503_when_user_store_unavailable() -> None:
    app = create_app()
    _stub_app_state(app)
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-user"}
    app.state.auth_store.users.get.return_value = {"user": {"sub": "00u-user"}}
    delegation = MagicMock()
    delegation.enabled = True
    delegation.mint_category_token = AsyncMock(side_effect=UserStoreUnavailableError("redis down"))
    app.state.okta_agent_delegation = delegation

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            headers={"Authorization": "Bearer web-user-token"},
            json={"category_name": "People"},
        )

    assert response.status_code == 503
    assert response.json()["detail"] == "Could not persist refreshed authorization"


async def test_me_requires_auth(client: AsyncClient) -> None:
    """GET /auth/me must return 401 when no session cookie is present."""
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_logout_requires_auth(client: AsyncClient) -> None:
    """POST /auth/logout must return 401 when no session cookie is present."""
    response = await client.post("/api/v1/auth/logout")
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# /auth/me — response shape
# ---------------------------------------------------------------------------


async def test_me_returns_full_user_and_connector_shape(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """GET /auth/me must return authenticated, user, connectors, and token_ref_id."""
    ac, ref_id = authed_client

    response = await ac.get("/api/v1/auth/me")

    assert response.status_code == 200
    body = response.json()
    assert body["authenticated"] is True
    assert body["user"]["sub"] == "00u1testuser"
    assert body["user"]["email"] == "test@example.com"
    assert isinstance(body["connectors"], dict)
    assert body["token_ref_id"] == ref_id
    # Agent delegation is off in this app, so no Dex authorization is needed.
    assert body["agent_authorized"] is True


# ── Client tagging of the login flow ──────────────────────────────────────────
#
# The callback is always called by the okta-one web app's server (so its header
# says okta-one-web), whichever client started the login. /auth/login therefore
# keeps the originating client in the OAuth state, and the callback re-tags.


async def test_login_stores_registered_client_tags_in_oauth_state() -> None:
    app = create_app()
    _stub_app_state(app)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/auth/login?client=studio-web&traffic_type=organic_testers")

    assert response.status_code == 200
    auth_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert auth_state["client"] == "studio-web"
    assert auth_state["traffic_type"] == "organic_testers"


async def test_login_collapses_unregistered_client_tags_to_defaults() -> None:
    app = create_app()
    _stub_app_state(app)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/auth/login?client=attacker%0Ainjected&traffic_type=nope")

    assert response.status_code == 200
    auth_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert auth_state["client"] == "unknown"
    assert auth_state["traffic_type"] == "organic"
    assert "injected" not in str(auth_state)


async def test_login_without_client_tags_stores_none() -> None:
    app = create_app()
    _stub_app_state(app)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.get("/api/v1/auth/login")

    auth_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert "client" not in auth_state
    assert "traffic_type" not in auth_state


def _callback_app(auth_state: dict[str, str], *, delegation_enabled: bool = False):
    app = create_app()
    _stub_app_state(app)
    app.state.auth_store.oauth_states.pop.return_value = auth_state
    app.state.okta_auth.exchange_code = AsyncMock(return_value={
        "id_token": "web-id-token",
        "access_token": "web-access-token",
        "refresh_token": "web-refresh-token",
        "expires_in": 3600,
    })
    app.state.okta_auth.get_user_info.return_value = {"sub": "00u-user", "email": "user@example.com"}
    delegation = MagicMock()
    delegation.enabled = delegation_enabled
    delegation.get_authorization_url.return_value = "https://test.okta.com/dex-authorize"
    app.state.okta_agent_delegation = delegation
    return app


def _user_authenticated_event(logs: list[dict]) -> dict:
    return next(entry for entry in logs if entry.get("event_type") == "user_authenticated")


async def test_callback_tags_user_authenticated_with_client_that_started_login() -> None:
    from structlog.testing import capture_logs

    state = {
        **_auth_flow_state(app_name="web"),
        "client": "studio-web",
        "traffic_type": "organic_testers",
    }
    app = _callback_app(state)
    state["redirect_uri"] = app.state.settings.okta_redirect_uri

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-123", {}))):
        with capture_logs() as logs:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                # The web app's server makes this call, so the header says okta-one-web.
                response = await client.get(
                    "/api/v1/auth/callback?code=code-123&state=state-123",
                    headers={**_BINDING_HEADERS, "X-Okta-One-Client": "okta-one-web"},
                )

    assert response.status_code == 200
    payload = _user_authenticated_event(logs)["payload"]
    assert payload["client"] == "studio-web"
    assert payload["traffic_type"] == "organic_testers"


async def test_callback_keeps_request_tags_when_state_has_no_client() -> None:
    from structlog.testing import capture_logs

    state = _auth_flow_state(app_name="web")
    app = _callback_app(state)
    state["redirect_uri"] = app.state.settings.okta_redirect_uri

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-123", {}))):
        with capture_logs() as logs:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/auth/callback?code=code-123&state=state-123",
                    headers={**_BINDING_HEADERS, "X-Okta-One-Client": "okta-one-web"},
                )

    assert response.status_code == 200
    payload = _user_authenticated_event(logs)["payload"]
    assert payload["client"] == "okta-one-web"
    assert payload["traffic_type"] == "organic"


async def test_callback_ignores_unregistered_client_in_state() -> None:
    from structlog.testing import capture_logs

    state = {**_auth_flow_state(app_name="web"), "client": "forged", "traffic_type": "forged"}
    app = _callback_app(state)
    state["redirect_uri"] = app.state.settings.okta_redirect_uri

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-123", {}))):
        with capture_logs() as logs:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                await client.get(
                    "/api/v1/auth/callback?code=code-123&state=state-123",
                    headers=_BINDING_HEADERS,
                )

    payload = _user_authenticated_event(logs)["payload"]
    assert payload["client"] == "unknown"
    assert payload["traffic_type"] == "organic"


async def test_callback_stored_default_overrides_the_request_header() -> None:
    """An unregistered client at login is stored as the default, not dropped, so
    the callback logs that rather than falling back to the web app's own header."""
    from structlog.testing import capture_logs

    state = {**_auth_flow_state(app_name="web"), "client": "unknown", "traffic_type": "organic"}
    app = _callback_app(state)
    state["redirect_uri"] = app.state.settings.okta_redirect_uri

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-123", {}))):
        with capture_logs() as logs:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                await client.get(
                    "/api/v1/auth/callback?code=code-123&state=state-123",
                    headers={
                        **_BINDING_HEADERS,
                        "X-Okta-One-Client": "okta-one-web",
                        "X-Okta-One-Traffic": "organic_testers",
                    },
                )

    payload = _user_authenticated_event(logs)["payload"]
    assert payload["client"] == "unknown"
    assert payload["traffic_type"] == "organic"


async def test_callback_carries_client_tags_into_the_agent_leg_state() -> None:
    state = {**_auth_flow_state(app_name="web"), "client": "studio-web", "traffic_type": "organic_testers"}
    app = _callback_app(state, delegation_enabled=True)
    state["redirect_uri"] = app.state.settings.okta_redirect_uri

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-123", {}))):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.get(
                "/api/v1/auth/callback?code=code-123&state=state-123",
                headers=_BINDING_HEADERS,
            )

    agent_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert agent_state["flow"] == "agent"
    assert agent_state["client"] == "studio-web"
    assert agent_state["traffic_type"] == "organic_testers"


# ── Browser-bound nonce ─────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("stored_state", "state_value", "headers"),
    [
        (_auth_flow_state(app_name="web"), "state-123", {}),
        (_auth_flow_state(app_name="web"), "state-123", {"X-Login-Binding": "someone-elses-secret"}),
        ({**_auth_flow_state(app_name="web"), "nonce": "plain-nonce"}, "state-123", _BINDING_HEADERS),
        (_auth_flow_state(app_name="cli"), "state-123", _BINDING_HEADERS),
        (_agent_flow_state(), "agent-state", {"X-Login-Binding": "wrong"}),
    ],
    ids=["missing-binding", "wrong-binding", "nonce-not-a-binding-hash", "cli-state", "agent-leg-wrong-binding"],
)
async def test_callback_rejects_without_valid_binding_and_does_not_spend_the_code(
    stored_state: dict[str, Any], state_value: str, headers: dict[str, str],
) -> None:
    app = _callback_app(stored_state, delegation_enabled=True)
    app.state.okta_agent_delegation.complete_authorization = AsyncMock()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(
            f"/api/v1/auth/callback?code=code-123&state={state_value}", headers=headers,
        )

    assert response.status_code == 400
    app.state.okta_auth.exchange_code.assert_not_called()
    app.state.okta_agent_delegation.complete_authorization.assert_not_awaited()
    app.state.auth_store.users.upsert.assert_not_awaited()


@pytest.mark.parametrize(
    ("stored_state", "state_value"),
    [
        (_auth_flow_state(app_name="web"), "state-123"),
        (_agent_flow_state(), "agent-state"),
    ],
    ids=["web", "agent-leg"],
)
async def test_exchange_code_rejects_non_cli_state(stored_state: dict[str, Any], state_value: str) -> None:
    app = create_app()
    _stub_app_state(app)
    app.state.auth_store.oauth_states.pop.return_value = stored_state
    app.state.okta_auth.exchange_code = AsyncMock()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/exchange-code",
            json={"code": "code-123", "state": state_value},
        )

    assert response.status_code == 400
    app.state.okta_auth.exchange_code.assert_not_called()
async def test_slack_link_rejects_silent_prompt() -> None:
    app = create_app()
    _stub_app_state(app)
    app.state.settings.slack_enabled = True

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/auth/login?slack_link=good-token&prompt=none")

    assert response.status_code == 400
    # Rejected before the single-use token is spent.
    app.state.auth_store.slack_links.pop.assert_not_called()


# ── Slack link binds only the account's owner ─────────────────────────────────
#
# A link token for one Slack account can be completed in a colleague's browser,
# silently on their Okta session. The Slack profile email (provisioned from Okta)
# must match the email of whoever completed the sign-in.

def _slack_link_callback_app(*, slack_email: str | None, okta_email: str = "user@example.com",
                             delegation_enabled: bool = False):
    state = {**_auth_flow_state(app_name="web"), "slack_enterprise_id": "E1", "slack_user_id": "U1"}
    app = _callback_app(state, delegation_enabled=delegation_enabled)
    state["redirect_uri"] = app.state.settings.okta_redirect_uri
    app.state.settings.slack_enabled = True
    app.state.okta_auth.get_user_info.return_value = {"sub": "00u-user", "email": okta_email}
    app.state.slack_client = MagicMock()
    app.state.slack_client.get_user_email = AsyncMock(return_value=slack_email)
    app.state.slack_client.post_message = AsyncMock()
    app.state.slack_repo = MagicMock()
    app.state.slack_repo.link_identity = AsyncMock()
    app.state.slack_home = None
    return app


async def _call_callback(app):
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(return_value=({}, "ref-123", {}))):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.get("/api/v1/auth/callback?code=code-123&state=state-123")


async def test_slack_link_binds_when_owner_signs_in() -> None:
    app = _slack_link_callback_app(slack_email="User@Example.com")

    response = await _call_callback(app)

    assert response.status_code == 200
    app.state.slack_client.get_user_email.assert_awaited_once_with(user_id="U1")
    app.state.slack_repo.link_identity.assert_awaited_once_with(
        enterprise_id="E1", slack_user_id="U1", user_sub="00u-user",
    )


async def test_slack_link_rejected_when_someone_else_signs_in() -> None:
    app = _slack_link_callback_app(slack_email="attacker@example.com")

    response = await _call_callback(app)

    assert response.status_code == 403
    app.state.slack_repo.link_identity.assert_not_awaited()
    # Refused before anything was persisted for the signer.
    app.state.auth_store.users.upsert.assert_not_awaited()


async def test_slack_link_rejected_when_slack_email_unavailable() -> None:
    app = _slack_link_callback_app(slack_email=None)

    response = await _call_callback(app)

    assert response.status_code == 403
    app.state.slack_repo.link_identity.assert_not_awaited()


async def test_slack_link_rejected_when_okta_email_missing() -> None:
    app = _slack_link_callback_app(slack_email="", okta_email="")

    response = await _call_callback(app)

    assert response.status_code == 403
    app.state.slack_repo.link_identity.assert_not_awaited()


async def test_slack_link_mismatch_never_starts_dex_leg() -> None:
    """With delegation the binding is written in leg 2, so leg 1 must not start it."""
    app = _slack_link_callback_app(slack_email="attacker@example.com", delegation_enabled=True)

    response = await _call_callback(app)

    assert response.status_code == 403
    app.state.okta_agent_delegation.get_authorization_url.assert_not_called()
    app.state.auth_store.oauth_states.store.assert_not_called()


async def test_plain_web_login_skips_owner_check() -> None:
    state = _auth_flow_state(app_name="web")
    app = _callback_app(state)
    state["redirect_uri"] = app.state.settings.okta_redirect_uri
    app.state.slack_client = MagicMock()
    app.state.slack_client.get_user_email = AsyncMock()

    response = await _call_callback(app)

    assert response.status_code == 200
    app.state.slack_client.get_user_email.assert_not_awaited()
