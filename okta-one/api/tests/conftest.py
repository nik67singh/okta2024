"""Shared pytest fixtures for the entire test suite."""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient

# Tests must never depend on a developer's local encryption key.
os.environ["TOKEN_SECRET"] = Fernet.generate_key().decode()
# Same reason: a developer with CONNECTOR_STS_VIA_AGENT=true in api/.env must
# not silently flip the whole suite onto the Dex connector-STS path. Tests that
# exercise that path opt in explicitly via their own settings object or a
# get_settings_dep override.
os.environ["CONNECTOR_STS_VIA_AGENT"] = "false"

from app.main import create_app

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


@pytest.fixture(scope="session", autouse=True)
def _configure_observability() -> None:
    """Configure the EMF metric namespace once for the whole test session.

    Pure unit tests instantiate services directly without starting the app, so
    they never hit the lifespan ``configure_logging`` call. Any code path that
    calls ``emit_metric`` / ``emit_counter`` (e.g. ``OktaAuth.verify_access_token``
    on a verification failure) would otherwise raise ``RuntimeError: EMF metric
    namespace not configured``. Configuring it here makes those paths testable.
    """
    from app.core.config import get_settings
    from app.core.logging import configure_logging

    configure_logging(get_settings())


def _stub_app_state(app) -> None:  # type: ignore[no-untyped-def]
    """Populate app.state with lightweight stubs so tests don't need live services.

    AuthMiddleware needs async_redis + settings.
    Health router needs token_store.
    Other routes need okta_auth, token_store, registry.
    """
    from app.core.config import get_settings

    settings = get_settings()
    app.state.settings = settings

    # Async Redis stub — AuthMiddleware calls await async_redis.get(key)
    async_redis_stub = AsyncMock()
    async_redis_stub.get.return_value = None  # no session → 401 on protected routes
    app.state.async_redis = async_redis_stub

    # Sync Redis stub — used by token_store and session helpers
    redis_stub = MagicMock()
    redis_stub.ping.return_value = True
    app.state.redis = redis_stub

    # TokenStore stub
    token_store_stub = MagicMock()
    token_store_stub.ping.return_value = True
    # Default ref_id TTL is "plenty fresh" so proactive refresh short-circuits
    # and tests don't accidentally trigger STS exchange. Tests that want to
    # exercise the refresh path override this with a small number or None.
    token_store_stub.ttl.return_value = 99999
    app.state.token_store = token_store_stub

    # OktaTokenStore stub — async methods so `await store.<m>(...)` doesn't explode
    okta_token_store_stub = MagicMock()
    okta_token_store_stub.store = AsyncMock(return_value=None)
    okta_token_store_stub.get = AsyncMock(return_value=None)
    okta_token_store_stub.delete = AsyncMock(return_value=None)
    okta_token_store_stub.ensure_fresh = AsyncMock(return_value="stub-access-token")
    app.state.okta_token_store = okta_token_store_stub

    # Shared user-record store stub — all auth adapters now resolve the caller
    # through auth_store.users rather than reading rich data from the session key.
    user_store_stub = MagicMock()
    user_store_stub.get = AsyncMock(return_value=None)
    user_store_stub.touch = AsyncMock(return_value=None)
    user_store_stub.upsert = AsyncMock(return_value=None)
    user_store_stub.merge = AsyncMock(return_value=True)
    user_store_stub.delete = AsyncMock(return_value=None)

    oauth_state_store_stub = MagicMock()
    oauth_state_store_stub.store = MagicMock(return_value=None)
    oauth_state_store_stub.pop = MagicMock(return_value=None)

    slack_link_store_stub = MagicMock()
    slack_link_store_stub.create = MagicMock(return_value="slack-link-token")
    slack_link_store_stub.pop = MagicMock(return_value=None)

    app.state.auth_store = SimpleNamespace(
        users=user_store_stub,
        connector_refs=token_store_stub,
        okta_tokens=okta_token_store_stub,
        oauth_states=oauth_state_store_stub,
        slack_links=slack_link_store_stub,
    )

    # OktaAuth stub — return real dicts/strings so json.dumps() doesn't fail
    okta_auth_stub = MagicMock()
    okta_auth_stub.generate_auth_state.return_value = {
        "state": "test-state-123",
        "code_verifier": "test-verifier",
        "code_challenge": "test-challenge",
    }
    okta_auth_stub.generate_browser_bound_auth_state.side_effect = lambda: (
        {
            "state": "test-state-123",
            "nonce": "test-bound-nonce",
            "code_verifier": "test-verifier",
            "code_challenge": "test-challenge",
        },
        "test-binding-secret",
    )
    okta_auth_stub.get_authorization_url.return_value = (
        "https://test.okta.com/oauth2/v1/authorize?state=test-state-123"
    )
    # Async methods must be AsyncMocks so the logout/auth hydration paths don't
    # crash on ordinary MagicMock return values.
    okta_auth_stub.refresh_access_token = AsyncMock(return_value=None)
    okta_auth_stub.revoke_token = AsyncMock(return_value=True)
    okta_auth_stub.verify_access_token = MagicMock(
        side_effect=ValueError("stub rejects by default — override per test"),
    )
    app.state.okta_auth = okta_auth_stub

    agent_delegation_stub = MagicMock()
    agent_delegation_stub.enabled = False
    agent_delegation_stub.complete_authorization = AsyncMock()
    agent_delegation_stub.mint_category_token = AsyncMock()
    app.state.okta_agent_delegation = agent_delegation_stub

    # LangGraphClient stub — async methods so `await client.<m>(...)` works
    langgraph_stub = MagicMock()
    langgraph_stub.create_thread = AsyncMock(return_value={})
    langgraph_stub.get_thread = AsyncMock(return_value={})
    langgraph_stub.get_thread_state = AsyncMock(return_value={"values": {"messages": []}})
    langgraph_stub.search_threads = AsyncMock(return_value=[])
    langgraph_stub.delete_thread = AsyncMock(return_value=None)
    langgraph_stub.patch_thread = AsyncMock(return_value=None)
    langgraph_stub.wait_run = AsyncMock(return_value={"message": "stubbed response"})

    async def _default_stream(*_args, **_kwargs):
        # Empty async generator so tests that don't override can still await.
        if False:
            yield b""  # pragma: no cover
    langgraph_stub.stream_run = _default_stream
    langgraph_stub.resume_run = _default_stream
    app.state.langgraph = langgraph_stub

    # HitlThreadLock stub — by default the lock is always free (no in-flight
    # run on the same thread), so try_lock returns a fencing token. Tests that
    # exercise the 409 path override try_lock to return None.
    hitl_thread_lock_stub = MagicMock()
    hitl_thread_lock_stub.try_lock.return_value = "test-lock-token"
    app.state.hitl_thread_lock = hitl_thread_lock_stub

    app.state.registry = MagicMock()
    app.state.registry.ids.return_value = []


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client wired directly to a fresh app instance.

    Uses httpx.ASGITransport to call the ASGI app in-process — no network
    socket needed. A fresh app is created per test to ensure isolation.
    App state is stubbed so tests run without live Redis / Okta credentials.
    """
    app = create_app()
    _stub_app_state(app)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac
