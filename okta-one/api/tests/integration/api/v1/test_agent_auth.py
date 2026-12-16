"""Experimental agent login (/auth/agent/*) and the chat run it enables."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies import get_settings_dep
from app.api.v1.routers.agent_auth import AGENT_LOGIN_SCOPES, binding_cookie_name
from app.core.crypto import sign_session_cookie
from app.main import create_app
from app.services.auth_store import (
    RefreshTemporarilyFailedError,
    RefreshTokenInvalidError,
    TokenStoreUnavailableError,
)
from app.services.langgraph_client import LangGraphApiError
from app.services.okta_agent_delegation import AgentDelegationError
from app.services.okta_auth import browser_bound_nonce
from app.services.session import COOKIE_NAME, SESSION_PREFIX
from tests.conftest import _stub_app_state

REDIRECT_URI = "https://api.example.test/api/v1/auth/agent/callback"
# The binding cookie of the login whose state is "state-1" (see _stored_state).
BINDING_COOKIE_1 = binding_cookie_name("state-1")
CHAT = "/api/v1/langgraph/threads/runs/chat"
STUDIO = "https://studio.example.test"
STUDIO_ALT = "http://localhost:3001"


def _app(*, enabled: bool = True, delegation: bool = True):  # type: ignore[no-untyped-def]
    app = create_app()
    _stub_app_state(app)
    settings = app.state.settings.model_copy(
        update={
            "agent_delegation_enabled": True,
            "agent_auth_redirect_uri": REDIRECT_URI if enabled else "",
            "frontend_url": "https://one.example.test",
            "agent_auth_clients": {"studio-web": {"origins": [STUDIO, STUDIO_ALT]}},
        },
    )
    app.state.settings = settings
    app.dependency_overrides[get_settings_dep] = lambda: settings
    app.state.okta_agent_delegation.enabled = delegation
    app.state.okta_agent_delegation.get_authorization_url = MagicMock(
        return_value="https://okta.example.test/oauth2/v1/authorize?client_id=dex",
    )
    return app


def _client(app, cookies: dict[str, str] | None = None) -> AsyncClient:  # type: ignore[no-untyped-def]
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://api.example.test",
        cookies=cookies or {},
    )


def _stored_state(target_app, *, binding: str = "binding-secret", **extra):  # type: ignore[no-untyped-def]
    state = {
        "state": "state-1",
        "nonce": browser_bound_nonce(binding),
        "code_verifier": "verifier",
        "code_challenge": "challenge",
        "app": "agent",
        "next": "/chat",
        **extra,
    }
    target_app.state.auth_store.oauth_states.pop.return_value = state
    return state


# ── /auth/agent/login ──────────────────────────────────────────────────


async def test_login_redirects_to_dex_authorize_with_no_prompt_and_binds_the_browser() -> None:
    app = _app()

    async with _client(app) as client:
        response = await client.get("/api/v1/auth/agent/login", params={"next": "/chat?x=1"})

    assert response.status_code == 302
    assert response.headers["location"].startswith("https://okta.example.test/oauth2/v1/authorize")
    auth_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert auth_state["app"] == "agent"
    assert auth_state["next"] == "/chat?x=1"
    # The nonce is bound to the browser cookie, not stored as the secret itself.
    assert auth_state["nonce"] == "test-bound-nonce"
    app.state.okta_agent_delegation.get_authorization_url.assert_called_once_with(
        auth_state, redirect_uri=REDIRECT_URI, prompt=None, scopes=AGENT_LOGIN_SCOPES,
    )
    cookie = response.headers["set-cookie"]
    assert f"{binding_cookie_name('test-state-123')}=test-binding-secret" in cookie
    assert "HttpOnly" in cookie and "Secure" in cookie and "Path=/api/v1/auth/agent" in cookie
    assert "Domain=" not in cookie


@pytest.mark.parametrize("next_path", ["https://evil.example/", "//evil.example/", "chat", "/\\evil"])
async def test_login_never_redirects_off_site(next_path: str) -> None:
    app = _app()

    async with _client(app) as client:
        await client.get("/api/v1/auth/agent/login", params={"next": next_path})

    assert app.state.auth_store.oauth_states.store.call_args.args[0]["next"] == "/"


@pytest.mark.parametrize(("enabled", "delegation"), [(False, True), (True, False)])
async def test_login_is_404_unless_flag_and_delegation_are_on(enabled: bool, delegation: bool) -> None:
    app = _app(enabled=enabled, delegation=delegation)

    async with _client(app) as client:
        response = await client.get("/api/v1/auth/agent/login")

    assert response.status_code == 404
    app.state.auth_store.oauth_states.store.assert_not_called()


# ── /auth/agent/callback ───────────────────────────────────────────────


def _dex_tokens(app) -> None:  # type: ignore[no-untyped-def]
    app.state.okta_agent_delegation.complete_agent_login = AsyncMock(
        return_value=(
            {"sub": "00u-dex", "email": "dex@example.com", "name": "Dex User"},
            {
                "agent_id_token": "enc-id",
                "agent_refresh_token": "enc-refresh",
                "agent_access_token": "enc-access",
                "agent_access_token_expires_at": 9999999999,
            },
        ),
    )


async def test_callback_saves_a_agent_record_sets_the_session_and_returns_to_next() -> None:
    app = _app()
    state = _stored_state(app)
    _dex_tokens(app)

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 302
    assert response.headers["location"] == "https://one.example.test/chat"
    app.state.okta_agent_delegation.complete_agent_login.assert_awaited_once_with(
        code="code-1", auth_state=state, redirect_uri=REDIRECT_URI,
    )
    user_sub, record = app.state.auth_store.users.upsert.await_args.args
    assert user_sub == "00u-dex"
    assert record["auth_mode"] == "agent"
    assert record["user"]["email"] == "dex@example.com"
    assert record["agent_access_token"] == "enc-access"
    # No okta-one app tokens exist in this flow.
    assert "id_token" not in record and "refresh_token" not in record
    cookies = response.headers.get_list("set-cookie")
    assert any(c.startswith(f"{COOKIE_NAME}=") for c in cookies)
    assert any(c.startswith(f'{BINDING_COOKIE_1}=""') for c in cookies)


async def test_callback_reuses_a_standard_record_and_renews_its_dex_tokens() -> None:
    # Every session reads this record: replacing it would strip the okta-one
    # app tokens and connectors from the user's standard web sessions. Its own
    # Dex tokens may no longer refresh, so this login's replace them.
    app = _app()
    _stored_state(app)
    _dex_tokens(app)
    users = app.state.auth_store.users
    users.get.return_value = {
        "user": {"sub": "00u-dex"},
        "id_token": "enc-web-id",
        "agent_id_token": "enc-web-dex-id",
    }

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 302
    assert any(c.startswith(f"{COOKIE_NAME}=") for c in response.headers.get_list("set-cookie"))
    users.upsert.assert_not_awaited()
    user_sub, fields = users.merge.await_args.args
    assert user_sub == "00u-dex"
    assert fields["agent_id_token"] == "enc-id"
    assert fields["agent_refresh_token"] == "enc-refresh"
    assert "auth_mode" not in fields and "id_token" not in fields
    app.state.auth_store.okta_tokens.ensure_fresh.assert_awaited_once_with(
        "00u-dex", users.get.return_value, app.state.okta_auth,
    )


@pytest.mark.parametrize("dex_tokens", [{"agent_id_token": "enc-web-dex-id"}, {}])
async def test_callback_replaces_a_standard_record_whose_okta_one_refresh_fails(dex_tokens: dict) -> None:
    # e.g. its refresh token was issued to another okta-one client: every
    # standard-path route would answer 401, so the record must not be reused.
    app = _app()
    _stored_state(app)
    _dex_tokens(app)
    users = app.state.auth_store.users
    users.get.return_value = {"user": {"sub": "00u-dex"}, "id_token": "enc-web-id", **dex_tokens}
    app.state.auth_store.okta_tokens.ensure_fresh.side_effect = RefreshTokenInvalidError("issued to another client")

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 302
    users.touch.assert_not_awaited()
    users.merge.assert_not_awaited()
    _, record = users.upsert.await_args.args
    assert record["auth_mode"] == "agent"
    assert record["agent_access_token"] == "enc-access"
    assert "id_token" not in record


async def test_callback_keeps_a_standard_record_when_okta_fails_temporarily() -> None:
    # An Okta timeout or 5xx proves nothing about the web login's refresh
    # token; replacing the record would strip a working web login's tokens
    # and connectors, and its web sessions would then answer 401.
    app = _app()
    _stored_state(app)
    _dex_tokens(app)
    users = app.state.auth_store.users
    users.get.return_value = {"user": {"sub": "00u-dex"}, "id_token": "enc-web-id", "refresh_token": "enc-rt"}
    app.state.auth_store.okta_tokens.ensure_fresh.side_effect = RefreshTemporarilyFailedError("Okta 503")

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 302
    users.upsert.assert_not_awaited()
    _, fields = users.merge.await_args.args
    assert fields["agent_id_token"] == "enc-id"
    assert "auth_mode" not in fields


async def test_callback_is_503_when_the_token_store_is_down() -> None:
    app = _app()
    _stored_state(app)
    _dex_tokens(app)
    app.state.auth_store.users.get.return_value = {"user": {"sub": "00u-dex"}, "id_token": "enc-web-id"}
    app.state.auth_store.okta_tokens.ensure_fresh.side_effect = TokenStoreUnavailableError("redis down")

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 503
    app.state.auth_store.users.upsert.assert_not_awaited()


async def test_callback_adds_dex_tokens_to_a_standard_record_without_them() -> None:
    # The web login's Dex step did not complete, so the record has no Dex tokens.
    app = _app()
    _stored_state(app)
    _dex_tokens(app)
    users = app.state.auth_store.users
    users.get.return_value = {"user": {"sub": "00u-dex"}, "id_token": "enc-web-id"}

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 302
    users.upsert.assert_not_awaited()
    user_sub, fields = users.merge.await_args.args
    assert user_sub == "00u-dex"
    assert fields["agent_access_token"] == "enc-access"
    assert "auth_mode" not in fields


@pytest.mark.parametrize(
    ("existing", "merged"),
    [
        ({"user": {"sub": "00u-dex"}, "auth_mode": "agent"}, True),
        # The standard record was deleted (e.g. a logout) after it was read.
        ({"user": {"sub": "00u-dex"}, "id_token": "enc-web-id"}, False),
    ],
)
async def test_callback_replaces_a_agent_or_vanished_record(existing: dict, merged: bool) -> None:
    app = _app()
    _stored_state(app)
    _dex_tokens(app)
    users = app.state.auth_store.users
    users.get.return_value = existing
    users.merge.return_value = merged

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 302
    _, record = users.upsert.await_args.args
    assert record["auth_mode"] == "agent"


async def test_callback_rejects_a_browser_that_did_not_start_the_login() -> None:
    app = _app()
    _stored_state(app)
    _dex_tokens(app)

    async with _client(app, {BINDING_COOKIE_1: "someone-else"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 400
    app.state.okta_agent_delegation.complete_agent_login.assert_not_awaited()
    app.state.auth_store.users.upsert.assert_not_awaited()


@pytest.mark.parametrize("stored_app", [None, "web", "dex"])
async def test_callback_rejects_a_state_from_another_flow(stored_app: str | None) -> None:
    app = _app()
    if stored_app is None:
        app.state.auth_store.oauth_states.pop.return_value = None
    else:
        _stored_state(app, app=stored_app)
    _dex_tokens(app)

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 400
    app.state.okta_agent_delegation.complete_agent_login.assert_not_awaited()


@pytest.mark.parametrize("has_state", [True, False])
async def test_callback_reports_an_okta_error_as_a_400_without_a_client(has_state: bool) -> None:
    app = _app()
    if has_state:
        _stored_state(app)  # an okta-one web login: no client to send the browser back to
    else:
        app.state.auth_store.oauth_states.pop.return_value = None

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"error": "access_denied", "state": "state-1"},
        )

    assert response.status_code == 400
    assert "access_denied" in response.json()["detail"]
    app.state.auth_store.users.upsert.assert_not_awaited()


async def test_callback_surfaces_a_dex_exchange_failure() -> None:
    app = _app()
    _stored_state(app)
    app.state.okta_agent_delegation.complete_agent_login = AsyncMock(
        side_effect=AgentDelegationError("Agent login needs an ID, access, and refresh token", status_code=401),
    )

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 401
    app.state.auth_store.users.upsert.assert_not_awaited()


# ── Registered client apps (Studio's connect flow) ─────────────────────────


@pytest.mark.parametrize(
    ("return_to", "stored"),
    [("/play?tab=chat", f"{STUDIO}/play?tab=chat"), (f"{STUDIO_ALT}/datasets", f"{STUDIO_ALT}/datasets")],
)
async def test_client_login_fixes_the_return_url_server_side(return_to: str, stored: str) -> None:
    app = _app()

    async with _client(app) as client:
        response = await client.get(
            "/api/v1/auth/agent/login",
            params={"client": "studio-web", "return_to": return_to, "prompt": "login"},
        )

    assert response.status_code == 302
    auth_state = app.state.auth_store.oauth_states.store.call_args.args[0]
    assert auth_state["agent_client"] == "studio-web"
    assert auth_state["return_url"] == stored
    assert "next" not in auth_state
    assert app.state.okta_agent_delegation.get_authorization_url.call_args.kwargs["prompt"] == "login"


@pytest.mark.parametrize(
    ("params", "detail"),
    [
        ({"client": "evil-app"}, "Unknown client"),
        ({"client": "studio-web", "return_to": "https://evil.example/"}, "not allowed"),
        ({"client": "studio-web", "return_to": "//evil.example/"}, "not allowed"),
        ({"client": "studio-web", "return_to": f"{STUDIO}.evil.example/"}, "not allowed"),
        ({"client": "studio-web", "prompt": "consent"}, "Unsupported prompt"),
    ],
)
async def test_client_login_rejects_unknown_clients_destinations_and_prompts(params: dict, detail: str) -> None:
    app = _app()

    async with _client(app) as client:
        response = await client.get("/api/v1/auth/agent/login", params=params)

    assert response.status_code == 400
    assert detail in response.json()["detail"]
    app.state.auth_store.oauth_states.store.assert_not_called()


async def test_client_callback_returns_connected_to_the_stored_url() -> None:
    app = _app()
    _stored_state(app, agent_client="studio-web", return_url=f"{STUDIO}/play?tab=chat&okta_one=stale")
    _dex_tokens(app)

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 302
    assert response.headers["location"] == f"{STUDIO}/play?tab=chat&okta_one=connected"
    cookies = response.headers.get_list("set-cookie")
    assert any(c.startswith(f"{COOKIE_NAME}=") for c in cookies)
    assert any(c.startswith(f'{BINDING_COOKIE_1}=""') for c in cookies)


@pytest.mark.parametrize(
    ("params", "reason"),
    [
        ({"error": "login_required"}, "login_required"),
        ({"error": "<script>"}, "okta_error"),
        ({}, "missing_code"),
    ],
)
async def test_client_callback_sends_okta_errors_back_to_the_client(params: dict, reason: str) -> None:
    app = _app()
    _stored_state(app, agent_client="studio-web", return_url=f"{STUDIO}/play")
    _dex_tokens(app)

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get("/api/v1/auth/agent/callback", params={"state": "state-1", **params})

    assert response.status_code == 302
    assert response.headers["location"] == f"{STUDIO}/play?okta_one=error&okta_one_reason={reason}"
    app.state.auth_store.users.upsert.assert_not_awaited()
    assert not any(c.startswith(f"{COOKIE_NAME}=") for c in response.headers.get_list("set-cookie"))


async def test_client_callback_reports_a_failed_exchange_as_login_failed() -> None:
    app = _app()
    _stored_state(app, agent_client="studio-web", return_url=f"{STUDIO}/play")
    app.state.okta_agent_delegation.complete_agent_login = AsyncMock(
        side_effect=AgentDelegationError("Agent login needs an ID, access, and refresh token", status_code=401),
    )

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.headers["location"] == f"{STUDIO}/play?okta_one=error&okta_one_reason=login_failed"


@pytest.mark.parametrize("params", [{"code": "code-1"}, {"error": "access_denied"}])
async def test_client_callback_from_another_browser_is_a_400_not_a_redirect(params: dict) -> None:
    # An Okta error too: redirecting would clear this browser's own binding
    # cookie and abort the login it has in progress.
    app = _app()
    _stored_state(app, agent_client="studio-web", return_url=f"{STUDIO}/play")
    _dex_tokens(app)

    async with _client(app, {BINDING_COOKIE_1: "someone-else"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"state": "state-1", **params},
        )

    assert response.status_code == 400
    assert not any(c.startswith(f"{BINDING_COOKIE_1}=") for c in response.headers.get_list("set-cookie"))
    app.state.okta_agent_delegation.complete_agent_login.assert_not_awaited()


async def test_logins_started_in_two_tabs_keep_separate_bindings() -> None:
    # Each tab auto-connects once; two logins at the same time must not
    # overwrite each other's binding, or the first tab's callback would 400.
    app = _app()
    bindings = iter([("state-a", "secret-a"), ("state-b", "secret-b")])

    def _bound_state():  # type: ignore[no-untyped-def]
        state, secret = next(bindings)
        return {"state": state, "nonce": browser_bound_nonce(secret)}, secret

    app.state.okta_auth.generate_browser_bound_auth_state.side_effect = _bound_state

    async with _client(app) as client:
        first = await client.get("/api/v1/auth/agent/login", params={"client": "studio-web"})
        second = await client.get("/api/v1/auth/agent/login", params={"client": "studio-web"})
        jar = {c.name: c.value for c in client.cookies.jar}

    assert binding_cookie_name("state-a") in first.headers["set-cookie"]
    assert binding_cookie_name("state-b") in second.headers["set-cookie"]
    # Both are still in the browser after the second login started.
    assert jar[binding_cookie_name("state-a")] == "secret-a"
    assert jar[binding_cookie_name("state-b")] == "secret-b"

    # The first tab's callback still finds its own binding.
    _stored_state(app, binding="secret-a", state="state-a", agent_client="studio-web", return_url=f"{STUDIO}/play")
    _dex_tokens(app)
    async with _client(app, jar) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-a"},
        )

    assert response.status_code == 302
    assert response.headers["location"] == f"{STUDIO}/play?okta_one=connected"
    cleared = response.headers.get_list("set-cookie")
    assert any(c.startswith(f'{binding_cookie_name("state-a")}=""') for c in cleared)
    # The other tab's login is left alone.
    assert not any(c.startswith(f"{binding_cookie_name('state-b')}=") for c in cleared)


async def test_client_callback_rechecks_the_registry() -> None:
    app = _app()
    _stored_state(app, agent_client="studio-web", return_url="https://removed.example.test/play")
    _dex_tokens(app)

    async with _client(app, {BINDING_COOKIE_1: "binding-secret"}) as client:
        response = await client.get(
            "/api/v1/auth/agent/callback", params={"code": "code-1", "state": "state-1"},
        )

    assert response.status_code == 400
    app.state.okta_agent_delegation.complete_agent_login.assert_not_awaited()


# ── /langgraph/threads/runs/chat with an agent-login session ──────────────────


def _session_app(record: dict, *, enabled: bool = True):  # type: ignore[no-untyped-def]
    app = _app(enabled=enabled)
    session_id = str(uuid.uuid4())
    key = f"{SESSION_PREFIX}{session_id}"

    async def _redis_get(k: str) -> bytes | None:
        return b'{"user_sub": "00u-dex"}' if k == key else None

    app.state.async_redis.get = _redis_get
    app.state.auth_store.users.get = AsyncMock(return_value=record)
    cookie = sign_session_cookie(session_id, app.state.settings.session_secret)
    return app, {COOKIE_NAME: cookie}


def _agent_record() -> dict:
    return {
        "user": {"sub": "00u-dex", "email": "dex@example.com"},
        "auth_mode": "agent",
        "token_ref_id": "",
        "connector_statuses": {},
        "agent_id_token": "enc-id",
        "agent_refresh_token": "enc-refresh",
    }


@pytest.mark.parametrize(
    ("record", "authorized"),
    [
        (_agent_record(), True),
        ({"user": {"sub": "00u-dex"}, "id_token": "enc-web-id", "agent_id_token": "enc-id"}, True),
        # A standard session whose Dex step never completed: it works, but
        # every chat and eval run would 401, so Studio must not show Connected.
        ({"user": {"sub": "00u-dex"}, "id_token": "enc-web-id"}, False),
    ],
)
async def test_me_reports_whether_the_session_has_a_dex_authorization(record: dict, authorized: bool) -> None:
    app, cookies = _session_app(record)

    async with _client(app, cookies) as client:
        response = await client.get("/api/v1/auth/me")

    assert response.status_code == 200, response.text
    assert response.json()["agent_authorized"] is authorized


async def test_chat_runs_with_the_dex_access_token_and_never_touches_okta_one_tokens() -> None:
    app, cookies = _session_app(_agent_record())
    delegation = app.state.okta_agent_delegation
    delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")
    app.state.langgraph.create_thread = AsyncMock(return_value={"thread_id": "t-1"})
    app.state.langgraph.get_thread = AsyncMock(return_value={"metadata": {"user_sub": "00u-dex"}})

    async with _client(app, cookies) as client:
        response = await client.post(CHAT, json={"message": "hi"})

    assert response.status_code == 200, response.text
    assert response.json()["thread_id"] == "t-1"
    assert app.state.langgraph.wait_run.await_args.kwargs["access_token"] == "dex-access-token"
    app.state.auth_store.okta_tokens.ensure_fresh.assert_not_awaited()
    delegation.ensure_agent_id_token.assert_not_called()


# ── Eval endpoints Studio's eval api calls with the user's cookie ─────────


async def test_threads_list_and_create_use_the_dex_access_token() -> None:
    app, cookies = _session_app(_agent_record())
    app.state.okta_agent_delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")
    app.state.langgraph.create_thread = AsyncMock(return_value={
        "thread_id": "t-1",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
        "metadata": {"user_sub": "00u-dex", "title": "Hello"},
    })

    async with _client(app, cookies) as client:
        listed = await client.get("/api/v1/langgraph/threads", params={"limit": 5})
        created = await client.post("/api/v1/langgraph/threads", json={"title": "Hello"})

    assert listed.status_code == 200, listed.text
    assert created.status_code == 200, created.text
    search = app.state.langgraph.search_threads.await_args
    assert search.args[0] == "dex-access-token"
    # Still scoped to the caller's own threads.
    assert search.kwargs["metadata"] == {"user_sub": "00u-dex"}
    assert app.state.langgraph.create_thread.await_args.args[0] == "dex-access-token"
    assert app.state.langgraph.create_thread.await_args.kwargs["metadata"]["user_sub"] == "00u-dex"
    app.state.auth_store.okta_tokens.ensure_fresh.assert_not_awaited()


async def test_eval_run_uses_the_dex_access_token() -> None:
    app, cookies = _session_app(_agent_record())
    app.state.okta_agent_delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")
    # Stop at thread creation: this checks the auth wiring, not the eval stream.
    app.state.langgraph.create_thread = AsyncMock(side_effect=LangGraphApiError(503, "stop here"))

    async with _client(app, cookies) as client:
        response = await client.post("/api/v1/langgraph/threads/runs/eval", json={"message": "q"})

    assert response.status_code == 502
    assert app.state.langgraph.create_thread.await_args.args[0] == "dex-access-token"
    app.state.auth_store.okta_tokens.ensure_fresh.assert_not_awaited()


async def test_eval_feedback_lookups_use_the_dex_access_token() -> None:
    app, cookies = _session_app(_agent_record())
    app.state.okta_agent_delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")
    app.state.langgraph.get_thread = AsyncMock(return_value={"metadata": {"user_sub": "00u-dex"}})

    async with _client(app, cookies) as client:
        history = await client.get("/api/v1/langgraph/threads/t-1/history")
        run_id = await client.get("/api/v1/langgraph/threads/t-1/messages/m-1/run-id")

    assert history.status_code == 200, history.text
    assert run_id.status_code == 200, run_id.text
    for call in app.state.langgraph.get_thread.await_args_list:
        assert call.args[1] == "dex-access-token"
    app.state.auth_store.okta_tokens.ensure_fresh.assert_not_awaited()


async def test_thread_get_and_delete_use_the_dex_access_token() -> None:
    app, cookies = _session_app(_agent_record())
    app.state.okta_agent_delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")
    app.state.langgraph.get_thread = AsyncMock(return_value={
        "thread_id": "t-1",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
        "metadata": {"user_sub": "00u-dex", "title": "Hello"},
    })
    app.state.langgraph.delete_thread = AsyncMock(return_value=None)

    async with _client(app, cookies) as client:
        fetched = await client.get("/api/v1/langgraph/threads/t-1")
        deleted = await client.delete("/api/v1/langgraph/threads/t-1")

    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["thread_id"] == "t-1"
    assert deleted.status_code == 200, deleted.text
    for call in app.state.langgraph.get_thread.await_args_list:
        assert call.args[1] == "dex-access-token"
    app.state.langgraph.delete_thread.assert_awaited_once_with("t-1", "dex-access-token")
    app.state.auth_store.okta_tokens.ensure_fresh.assert_not_awaited()


async def test_thread_delete_still_checks_the_owner() -> None:
    app, cookies = _session_app(_agent_record())
    app.state.okta_agent_delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")
    app.state.langgraph.get_thread = AsyncMock(return_value={"metadata": {"user_sub": "00u-someone-else"}})
    app.state.langgraph.delete_thread = AsyncMock(return_value=None)

    async with _client(app, cookies) as client:
        response = await client.delete("/api/v1/langgraph/threads/t-1")

    assert response.status_code in {403, 404}
    app.state.langgraph.delete_thread.assert_not_awaited()


async def test_feedback_submit_uses_the_dex_access_token() -> None:
    app, cookies = _session_app(_agent_record())
    app.state.okta_agent_delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")
    app.state.langgraph.get_thread = AsyncMock(return_value={"metadata": {"user_sub": "00u-dex"}})

    async with _client(app, cookies) as client:
        submitted = await client.post(
            "/api/v1/langgraph/threads/t-1/feedback",
            json={"message_id": "m-1", "helpful": True, "question": "q", "answer": "a"},
        )

    assert submitted.status_code == 200, submitted.text
    assert app.state.langgraph.get_thread.await_args.args[1] == "dex-access-token"
    app.state.auth_store.okta_tokens.ensure_fresh.assert_not_awaited()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/langgraph/threads/runs/eval"),
        ("POST", "/api/v1/langgraph/threads/t-1/history"),
        ("GET", "/api/v1/langgraph/threads/t-1/history/extra"),
        ("GET", "/api/v1/langgraph/threads/t-1/messages/m-1/run-id/x"),
        ("GET", "/api/v1/langgraph/threads/t-1/feedback"),
        ("POST", "/api/v1/langgraph/threads/t-1/feedback/x"),
        ("POST", "/api/v1/langgraph/feedback"),
        # The feedback listing returns every user's feedback, with no Studio permission check.
        ("GET", "/api/v1/langgraph/feedback"),
        ("DELETE", "/api/v1/langgraph/threads"),
        # Thread search is not allowed, even though it looks like a thread id.
        ("GET", "/api/v1/langgraph/threads/search"),
        ("DELETE", "/api/v1/langgraph/threads/search"),
        ("PUT", "/api/v1/langgraph/threads/t-1"),
        ("GET", "/api/v2/langgraph/threads/t-1"),
        ("GET", "/api/v2/langgraph/threads/t-1/runs/stream"),
        ("POST", "/api/v2/langgraph/threads/t-1/runs/stream/x"),
        ("POST", "/api/v2/langgraph/threads/t-1/interrupt"),
        ("GET", "/api/v2/langgraph/threads/t-1/interrupt/x"),
    ],
)
async def test_agent_allowlist_matches_method_and_whole_path(method: str, path: str) -> None:
    app, cookies = _session_app(_agent_record())
    app.state.okta_agent_delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")

    async with _client(app, cookies) as client:
        response = await client.request(method, path, json={} if method == "POST" else None)

    assert response.status_code == 403
    app.state.okta_agent_delegation.ensure_agent_access_token.assert_not_awaited()


@pytest.mark.parametrize("version", ["v1", "v2"])
async def test_stream_runs_with_the_dex_access_token(version: str) -> None:
    app, cookies = _session_app(_agent_record())
    delegation = app.state.okta_agent_delegation
    delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")
    app.state.langgraph.get_thread = AsyncMock(return_value={"metadata": {"user_sub": "00u-dex"}})
    stream_calls: list[dict] = []

    async def _stream(*args, **kwargs):  # type: ignore[no-untyped-def]
        stream_calls.append({"args": args, "kwargs": kwargs})
        yield b"event: end\ndata: {}\n\n"

    app.state.langgraph.stream_run = _stream

    async with _client(app, cookies) as client:
        response = await client.post(f"/api/{version}/langgraph/threads/t-1/runs/stream", json={"message": "hi"})

    assert response.status_code == 200, response.text
    assert app.state.langgraph.get_thread.await_args.args[1] == "dex-access-token"
    assert stream_calls and stream_calls[0]["kwargs"]["access_token"] == "dex-access-token"
    app.state.auth_store.okta_tokens.ensure_fresh.assert_not_awaited()
    # No connectors for an agent login, so no ref_id refresh and no Dex ID-token check.
    delegation.ensure_agent_id_token.assert_not_called()


@pytest.mark.parametrize("version", ["v1", "v2"])
async def test_interrupt_read_uses_the_dex_access_token(version: str) -> None:
    app, cookies = _session_app(_agent_record())
    app.state.okta_agent_delegation.ensure_agent_access_token = AsyncMock(return_value="dex-access-token")
    app.state.langgraph.get_thread = AsyncMock(return_value={"metadata": {"user_sub": "00u-dex"}})

    async with _client(app, cookies) as client:
        response = await client.get(f"/api/{version}/langgraph/threads/t-1/interrupt")

    # The default stub state has no interrupt: "not paused" is a 200 with a null
    # body, which Play treats as normal — not the 403 that would show as an error.
    assert response.status_code == 200, response.text
    assert response.json() is None
    assert app.state.langgraph.get_thread.await_args.args[1] == "dex-access-token"
    assert app.state.langgraph.get_thread_state.await_args.args[1] == "dex-access-token"
    app.state.auth_store.okta_tokens.ensure_fresh.assert_not_awaited()


async def test_agent_session_cannot_reach_other_langgraph_routes() -> None:
    app, cookies = _session_app(_agent_record())

    async with _client(app, cookies) as client:
        response = await client.get("/api/v1/langgraph/threads/search", params={"q": "hi"})

    assert response.status_code == 403
    app.state.auth_store.okta_tokens.ensure_fresh.assert_not_awaited()


async def test_chat_needs_a_fresh_sign_in_once_the_flag_is_off() -> None:
    app, cookies = _session_app(_agent_record(), enabled=False)

    async with _client(app, cookies) as client:
        response = await client.post(CHAT, json={"message": "hi"})

    assert response.status_code == 401
    app.state.langgraph.wait_run.assert_not_awaited()


async def test_chat_returns_the_dex_refresh_failure() -> None:
    app, cookies = _session_app(_agent_record())
    app.state.okta_agent_delegation.ensure_agent_access_token = AsyncMock(
        side_effect=AgentDelegationError("Dex refresh credential is missing; sign in again", status_code=401),
    )

    async with _client(app, cookies) as client:
        response = await client.post(CHAT, json={"message": "hi"})

    assert response.status_code == 401
    app.state.langgraph.wait_run.assert_not_awaited()


# ── Agent callback: /auth/resolve-agent-token with a Dex bearer ──────────


def _bearer_app(record: dict, *, enabled: bool = True):  # type: ignore[no-untyped-def]
    app = _app(enabled=enabled)
    app.state.auth_store.users.get = AsyncMock(return_value=record)
    app.state.okta_agent_delegation.verify_agent_access_token = MagicMock(
        return_value={"sub": "dex@example.com", "uid": "00u-dex", "cid": "dex-client"},
    )
    app.state.okta_agent_delegation.mint_category_token = AsyncMock(return_value=("category-token", 60))
    return app


async def test_agent_can_mint_category_tokens_with_a_agent_users_bearer() -> None:
    app = _bearer_app(_agent_record())

    async with _client(app) as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            json={"category_name": "People"},
            headers={"Authorization": "Bearer dex-access-token"},
        )

    assert response.status_code == 200, response.text
    assert response.json()["access_token"] == "category-token"
    app.state.okta_agent_delegation.verify_agent_access_token.assert_called_once_with("dex-access-token")


async def test_a_dex_bearer_is_refused_for_a_user_who_did_not_use_the_agent_login() -> None:
    record = {**_agent_record(), "auth_mode": None}
    app = _bearer_app(record)

    async with _client(app) as client:
        response = await client.post(
            "/api/v1/auth/resolve-agent-token",
            json={"category_name": "People"},
            headers={"Authorization": "Bearer dex-access-token"},
        )

    assert response.status_code == 401
    app.state.okta_agent_delegation.mint_category_token.assert_not_awaited()


@pytest.mark.parametrize(
    ("enabled", "path"),
    [(False, "/api/v1/auth/resolve-agent-token"), (True, "/api/v1/auth/me")],
)
async def test_a_dex_bearer_is_only_accepted_on_the_agent_callback_with_the_flag_on(
    enabled: bool, path: str,
) -> None:
    app = _bearer_app(_agent_record(), enabled=enabled)

    async with _client(app) as client:
        if path.endswith("me"):
            response = await client.get(path, headers={"Authorization": "Bearer dex-access-token"})
        else:
            response = await client.post(
                path, json={"category_name": "People"}, headers={"Authorization": "Bearer dex-access-token"},
            )

    assert response.status_code == 401
    app.state.okta_agent_delegation.verify_agent_access_token.assert_not_called()


