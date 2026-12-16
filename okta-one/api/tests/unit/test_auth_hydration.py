"""Regression tests for the STS refresh failure → 401 bug.

Scenario (production symptom):
  - User logs in; connector ref_id stored in Redis with 15-min TTL.
  - After ~5 min the ref_id TTL drops below the 600 s buffer.
  - Every subsequent stream request triggers a proactive STS re-exchange.
  - If the STS exchange fails (transient Okta error, network blip, etc.),
    the OLD code returned HTTP 401 → frontend showed "Something went wrong".
  - The FIX: RefIdRefreshError must never block the stream.  The middleware
    logs a warning and proceeds; the agent handles missing/expired connector
    tokens gracefully via MCPNotConnectedError downstream.

Two independent layers are tested:
  1. session.refresh_ref_id_if_stale — fallback to existing ref_id when STS
     fails but the current ref_id is still alive in Redis.
  2. auth_hydration.AuthHydrationMiddleware._hydrate_ref_id — must not block
     (return 401) when RefIdRefreshError is raised.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import get_settings
from app.core.crypto import encrypt_token
from app.middleware.auth_adapters.base import AuthContext
from app.middleware.auth_hydration import (
    AuthHydrationMiddleware,
    _needs_agent_authorization,
    _needs_fresh_ref_id,
)
from app.services.auth_store import UserStoreUnavailableError
from app.services.okta_agent_delegation import AgentDelegationError
from app.services.session import RefIdRefreshError, refresh_ref_id_if_stale

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SETTINGS = get_settings()
_TOKEN_SECRET = _SETTINGS.token_secret


def _user_record(*, ref_id: str = "live-ref-id-abc") -> dict[str, Any]:
    return {
        "user": {"sub": "00u-test"},
        "id_token": encrypt_token("fake.id.token", _TOKEN_SECRET),
        "token_ref_id": ref_id,
        "connector_statuses": {"servicenow": {"connected": True}},
        "interaction_uris": {},
    }


def _auth_context(ref_id: str = "live-ref-id-abc") -> AuthContext:
    return AuthContext(
        channel="web",
        user_sub="00u-test",
        user_record=_user_record(ref_id=ref_id),
        session_id="sid-test-1234",
        okta_access_token="stub-access-token",
    )


def _app_state_stub(ref_id_ttl: int = 300) -> MagicMock:
    """Build a minimal app.state stub that _hydrate_ref_id reads."""
    token_store = MagicMock()
    token_store.ttl.return_value = ref_id_ttl

    app = MagicMock()
    app.state.redis = MagicMock()
    app.state.auth_store = MagicMock()
    app.state.auth_store.connector_refs = token_store
    app.state.auth_store.users = MagicMock()
    app.state.auth_store.users.upsert = AsyncMock()
    app.state.auth_store.users.merge = AsyncMock(return_value=True)
    app.state.registry = MagicMock()
    app.state.settings = _SETTINGS
    app.state.okta_agent_delegation = MagicMock()
    app.state.okta_agent_delegation.enabled = True
    app.state.okta_agent_delegation.ensure_agent_id_token = AsyncMock(return_value="dex-id-token")
    return app


def _scope(app: MagicMock) -> dict:
    return {
        "type": "http",
        "path": "/api/v1/langgraph/threads/abc/runs/stream",
        "method": "POST",
        "state": {},
        "app": app,
    }


@pytest.mark.parametrize(
    ("path", "method", "expected"),
    [
        ("/api/v1/langgraph/threads/abc/runs/stream", "POST", True),
        ("/api/v2/langgraph/threads/abc/runs/stream", "POST", True),
        # chat/eval also hand a ref_id to the agent, so they need one refreshed
        # too — non-stream does not mean non-run.
        ("/api/v1/langgraph/threads/runs/chat", "POST", True),
        ("/api/v1/langgraph/threads/runs/eval", "POST", True),
        ("/api/v1/langgraph/threads", "GET", False),
        ("/api/v1/langgraph/threads/abc", "DELETE", False),
        ("/api/v1/langgraph/threads/abc/runs/stream", "GET", False),
    ],
)
def test_needs_fresh_ref_id_scope(path: str, method: str, expected: bool) -> None:
    assert _needs_fresh_ref_id(path, method) is expected


@pytest.mark.parametrize(
    ("path", "method", "expected"),
    [
        ("/api/v1/langgraph/threads/runs/chat", "POST", True),
        ("/api/v1/langgraph/threads/runs/eval", "POST", True),
        ("/api/v1/langgraph/threads/abc/runs/stream", "POST", True),
        ("/api/v2/langgraph/threads/abc/runs/stream", "POST", True),
        ("/api/v1/langgraph/threads", "GET", False),
        ("/api/v1/langgraph/threads/abc", "GET", False),
        ("/api/v1/langgraph/threads/abc/feedback", "POST", False),
        ("/api/v1/langgraph/threads/abc/runs/stream", "GET", False),
    ],
)
def test_needs_agent_authorization_scope(path: str, method: str, expected: bool) -> None:
    assert _needs_agent_authorization(path, method) is expected


# ---------------------------------------------------------------------------
# Layer 1 — session.refresh_ref_id_if_stale
#
# Bug: when STS exchange raises AND the current ref_id is still alive (ttl > 0),
# the old code propagated RefIdRefreshError.  The fix falls back to the
# existing ref_id so the caller never blocks.
# ---------------------------------------------------------------------------


@pytest.fixture
def token_store_stub():
    s = MagicMock()
    s.ttl.return_value = 300  # below 600 s buffer → triggers refresh attempt
    return s


@pytest.fixture
def registry_stub():
    r = MagicMock()
    r.__iter__ = lambda self: iter([])
    return r


@pytest.fixture
def user_store_stub():
    s = MagicMock()
    s.upsert = AsyncMock()
    s.merge = AsyncMock(return_value=True)
    return s


async def test_sts_raises_but_ref_id_alive__returns_existing_ref_id(
    token_store_stub, registry_stub, user_store_stub, monkeypatch
):
    """STS exchange throws, BUT the current ref_id has 300 s left → return it.

    OLD behaviour: RefIdRefreshError propagated → middleware returned 401.
    NEW behaviour: existing ref_id returned → stream proceeds.
    """
    token_store_stub.ttl.return_value = 300  # still alive
    user_record = _user_record(ref_id="still-valid-ref")

    monkeypatch.setattr(
        "app.services.session.run_sts_exchange",
        AsyncMock(side_effect=RuntimeError("Okta STS unavailable")),
    )

    result = await refresh_ref_id_if_stale(
        redis_client=MagicMock(),
        session_id="sid-1",
        session_data=user_record,
        token_store=token_store_stub,
        registry=registry_stub,
        settings=_SETTINGS,
        buffer_seconds=600,
        user_store=user_store_stub,
        user_sub="00u-test",
    )

    assert result == "still-valid-ref", (
        "Expected fallback to existing ref_id, got RefIdRefreshError (bug not fixed)"
    )
    assert user_record["token_ref_id"] == "still-valid-ref"


async def test_sts_returns_empty_but_ref_id_alive__returns_existing_ref_id(
    token_store_stub, registry_stub, user_store_stub, monkeypatch
):
    """STS returns no ref_id (all connectors failed), BUT current ref_id still
    alive → return it instead of raising.

    OLD behaviour: RefIdRefreshError raised → middleware returned 401.
    NEW behaviour: existing ref_id returned → stream proceeds.
    """
    token_store_stub.ttl.return_value = 200
    user_record = _user_record(ref_id="still-valid-ref")

    monkeypatch.setattr(
        "app.services.session.run_sts_exchange",
        AsyncMock(return_value=({}, "", {})),  # empty ref_id, no interaction_uris
    )

    result = await refresh_ref_id_if_stale(
        redis_client=MagicMock(),
        session_id="sid-1",
        session_data=user_record,
        token_store=token_store_stub,
        registry=registry_stub,
        settings=_SETTINGS,
        buffer_seconds=600,
        user_store=user_store_stub,
        user_sub="00u-test",
    )

    assert result == "still-valid-ref", (
        "Expected fallback to existing ref_id, got RefIdRefreshError (bug not fixed)"
    )


async def test_sts_raises_and_ref_id_expired__still_raises(
    token_store_stub, registry_stub, user_store_stub, monkeypatch
):
    """Both STS and the ref_id itself are gone — RefIdRefreshError is correct here."""
    token_store_stub.ttl.return_value = None  # key expired in Redis
    user_record = _user_record(ref_id="dead-ref")

    monkeypatch.setattr(
        "app.services.session.run_sts_exchange",
        AsyncMock(side_effect=RuntimeError("Okta STS unavailable")),
    )

    with pytest.raises(RefIdRefreshError):
        await refresh_ref_id_if_stale(
            redis_client=MagicMock(),
            session_id="sid-1",
            session_data=user_record,
            token_store=token_store_stub,
            registry=registry_stub,
            settings=_SETTINGS,
            buffer_seconds=600,
            user_store=user_store_stub,
            user_sub="00u-test",
        )


# ---------------------------------------------------------------------------
# Layer 2 — AuthHydrationMiddleware._hydrate_ref_id
#
# Bug: when refresh_ref_id_if_stale raises RefIdRefreshError, the old code
# sent a 401 JSONResponse and returned False (blocking the stream).
# Fix: catch the exception, log a warning, return True (stream proceeds).
# ---------------------------------------------------------------------------


async def _collect_send_calls(
    middleware: AuthHydrationMiddleware,
    scope: dict,
    auth_context: AuthContext,
    refresh_side_effect,
) -> tuple[bool, list]:
    """Run _hydrate_ref_id, collect ASGI send() calls, return (result, sends)."""
    sent: list = []

    async def mock_send(msg):
        sent.append(msg)

    with patch(
        "app.middleware.auth_hydration.refresh_ref_id_if_stale",
        new=AsyncMock(side_effect=refresh_side_effect),
    ):
        result = await middleware._hydrate_ref_id(scope, AsyncMock(), mock_send, auth_context)

    return result, sent


async def test_middleware_does_not_return_401_when_sts_fails():
    """Core regression: RefIdRefreshError must NOT produce a 401 response.

    OLD behaviour: returned False + sent HTTP 401 → "Something went wrong".
    NEW behaviour: returns True + sends nothing → stream proceeds.
    """
    app = _app_state_stub()
    middleware = AuthHydrationMiddleware(app=MagicMock())
    scope = _scope(app)
    auth_context = _auth_context()

    result, sent = await _collect_send_calls(
        middleware,
        scope,
        auth_context,
        refresh_side_effect=RefIdRefreshError("Okta STS failed transiently"),
    )

    assert result is True, (
        "Middleware returned False (blocked the stream) on STS failure — bug not fixed"
    )
    # No 401 response should have been sent
    status_codes = [msg.get("status") for msg in sent if msg.get("type") == "http.response.start"]
    assert 401 not in status_codes, (
        f"Middleware sent HTTP 401 on STS failure — bug not fixed. Sent: {sent}"
    )


async def test_middleware_proceeds_when_sts_succeeds():
    """Sanity: when refresh succeeds (returns new ref_id), stream proceeds normally."""
    app = _app_state_stub()
    middleware = AuthHydrationMiddleware(app=MagicMock())
    scope = _scope(app)
    auth_context = _auth_context()

    result, sent = await _collect_send_calls(
        middleware,
        scope,
        auth_context,
        refresh_side_effect=None,  # no exception → success
    )

    assert result is True
    status_codes = [msg.get("status") for msg in sent if msg.get("type") == "http.response.start"]
    assert 401 not in status_codes


async def test_middleware_session_id_passed_to_refresh(monkeypatch):
    """Ensure the session_id from auth_context is forwarded to refresh_ref_id_if_stale."""
    app = _app_state_stub()
    middleware = AuthHydrationMiddleware(app=MagicMock())
    scope = _scope(app)
    auth_context = _auth_context()

    captured: dict = {}

    async def capturing_refresh(**kwargs):
        captured["session_id"] = kwargs.get("session_id")

    with patch(
        "app.middleware.auth_hydration.refresh_ref_id_if_stale",
        new=AsyncMock(side_effect=capturing_refresh),
    ):
        await middleware._hydrate_ref_id(scope, AsyncMock(), AsyncMock(), auth_context)

    assert captured.get("session_id") == "sid-test-1234"


async def test_middleware_requires_fresh_dex_authorization_for_langgraph() -> None:
    app = _app_state_stub()
    middleware = AuthHydrationMiddleware(app=MagicMock())
    scope = _scope(app)
    auth_context = _auth_context()

    result = await middleware._hydrate_agent_authorization(
        scope,
        AsyncMock(),
        AsyncMock(),
        auth_context,
    )

    assert result is True
    app.state.okta_agent_delegation.ensure_agent_id_token.assert_awaited_once_with(
        user_sub=auth_context.user_sub,
        user_record=auth_context.user_record,
        user_store=app.state.auth_store.users,
    )


async def test_middleware_blocks_when_dex_authorization_is_unavailable() -> None:
    app = _app_state_stub()
    app.state.okta_agent_delegation.ensure_agent_id_token.side_effect = AgentDelegationError(
        "Dex authorization is missing; sign in again",
        status_code=401,
    )
    middleware = AuthHydrationMiddleware(app=MagicMock())
    scope = _scope(app)
    auth_context = _auth_context()
    sent: list[dict] = []

    async def send(message: dict) -> None:
        sent.append(message)

    result = await middleware._hydrate_agent_authorization(
        scope,
        AsyncMock(),
        send,
        auth_context,
    )

    assert result is False
    assert any(message.get("status") == 401 for message in sent)


async def test_middleware_proceeds_when_only_dex_token_persist_fails() -> None:
    app = _app_state_stub()
    auth_context = _auth_context()

    async def refresh_then_fail_persist(*, user_record: dict[str, Any], **_: Any) -> None:
        user_record["agent_id_token"] = "fresh-encrypted-dex-token"
        raise UserStoreUnavailableError("redis down")

    app.state.okta_agent_delegation.ensure_agent_id_token.side_effect = refresh_then_fail_persist
    middleware = AuthHydrationMiddleware(app=MagicMock())
    sent: list[dict] = []

    async def send(message: dict) -> None:
        sent.append(message)

    result = await middleware._hydrate_agent_authorization(
        _scope(app),
        AsyncMock(),
        send,
        auth_context,
    )

    assert result is True
    assert sent == []
    assert auth_context.user_record["agent_id_token"] == "fresh-encrypted-dex-token"


async def test_middleware_returns_503_when_user_store_fails_without_fresh_dex_token() -> None:
    app = _app_state_stub()
    app.state.okta_agent_delegation.ensure_agent_id_token.side_effect = UserStoreUnavailableError(
        "redis down",
    )
    middleware = AuthHydrationMiddleware(app=MagicMock())
    sent: list[dict] = []

    async def send(message: dict) -> None:
        sent.append(message)

    result = await middleware._hydrate_agent_authorization(
        _scope(app),
        AsyncMock(),
        send,
        _auth_context(),
    )

    assert result is False
    assert any(message.get("status") == 503 for message in sent)
