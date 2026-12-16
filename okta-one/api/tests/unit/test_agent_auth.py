"""Unit tests for app.services.session.hydrate_agent_auth.

This is the per-message credential gate for channels that never reach
``AuthHydrationMiddleware`` (Slack arrives over a Socket Mode WebSocket). A
regression here means a message reaching the graph on an invalid Okta token, so
both the pass and the block direction are asserted for every check.

The delegation branch is exercised in both states deliberately:
``AGENT_DELEGATION_ENABLED`` is unset locally but **true in dev/uat**, so these
tests are the only coverage that branch has before it runs in a deployed env.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import fakeredis
import pytest

from app.core.config import get_settings
from app.services.auth_store import (
    RefreshTokenInvalidError,
    TokenStoreUnavailableError,
    UserStoreUnavailableError,
)
from app.services.okta_agent_delegation import AgentDelegationError
from app.services.session import AgentAuthError, hydrate_agent_auth

USER_SUB = "00u-slack-user"
FRESH_TOKEN = "fresh-okta-access-token"


@pytest.fixture
def redis_client() -> fakeredis.FakeRedis:
    return fakeredis.FakeRedis()


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def auth_store() -> MagicMock:
    store = MagicMock()
    store.okta_tokens.ensure_fresh = AsyncMock(return_value=FRESH_TOKEN)
    store.users.upsert = AsyncMock(return_value=None)
    store.users.merge = AsyncMock(return_value=True)
    store.connector_refs.ttl.return_value = None
    return store


@pytest.fixture
def delegation_off() -> MagicMock:
    delegation = MagicMock()
    delegation.enabled = False
    delegation.ensure_agent_id_token = AsyncMock(return_value=None)
    return delegation


@pytest.fixture
def delegation_on() -> MagicMock:
    delegation = MagicMock()
    delegation.enabled = True
    delegation.ensure_agent_id_token = AsyncMock(return_value=None)
    return delegation


@pytest.fixture
def registry() -> MagicMock:
    registry = MagicMock()
    registry.__iter__ = lambda self: iter([])
    return registry


def _user_record() -> dict:
    # No token_ref_id and no connected connectors — refresh_ref_id_if_stale
    # returns "" without side effects, keeping these tests focused on checks 1-2.
    return {
        "user": {"sub": USER_SUB, "email": "someone@okta.com"},
        "token_ref_id": "",
        "connector_statuses": {},
    }


async def _run(auth_store, delegation, registry, settings, redis_client, **overrides):
    kwargs = {
        "user_sub": USER_SUB,
        "user_record": _user_record(),
        "auth_store": auth_store,
        "okta_auth": MagicMock(),
        "delegation": delegation,
        "registry": registry,
        "settings": settings,
        "redis_client": redis_client,
    }
    kwargs.update(overrides)
    return await hydrate_agent_auth(**kwargs)


# ---------------------------------------------------------------------------
# Check 1 — Okta access token
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_returns_fresh_access_token(
    auth_store, delegation_off, registry, settings, redis_client
) -> None:
    token = await _run(auth_store, delegation_off, registry, settings, redis_client)
    assert token == FRESH_TOKEN
    auth_store.okta_tokens.ensure_fresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_invalid_refresh_token_blocks_with_relogin(
    auth_store, delegation_off, registry, settings, redis_client
) -> None:
    """The non-negotiable check: a stale credential must not reach the graph."""
    auth_store.okta_tokens.ensure_fresh.side_effect = RefreshTokenInvalidError("expired")

    with pytest.raises(AgentAuthError) as exc_info:
        await _run(auth_store, delegation_off, registry, settings, redis_client)

    assert exc_info.value.needs_relogin is True
    assert "sign in again" in exc_info.value.user_message


@pytest.mark.asyncio
async def test_token_store_down_blocks_without_relogin(
    auth_store, delegation_off, registry, settings, redis_client
) -> None:
    """Infrastructure failure is not the user's fault — don't demand a re-login."""
    auth_store.okta_tokens.ensure_fresh.side_effect = TokenStoreUnavailableError("redis down")

    with pytest.raises(AgentAuthError) as exc_info:
        await _run(auth_store, delegation_off, registry, settings, redis_client)

    assert exc_info.value.needs_relogin is False


@pytest.mark.asyncio
async def test_user_message_leaks_no_internals(
    auth_store, delegation_off, registry, settings, redis_client
) -> None:
    """user_message is posted to Slack verbatim, so it must stay generic."""
    auth_store.okta_tokens.ensure_fresh.side_effect = RefreshTokenInvalidError(
        "Failed to decrypt refresh_token — key mismatch"
    )

    with pytest.raises(AgentAuthError) as exc_info:
        await _run(auth_store, delegation_off, registry, settings, redis_client)

    assert "decrypt" not in exc_info.value.user_message
    assert "key mismatch" not in exc_info.value.user_message


# ---------------------------------------------------------------------------
# Check 2 — Dex-audience identity token (live in dev/uat, off locally)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_delegation_skipped_when_disabled(
    auth_store, delegation_off, registry, settings, redis_client
) -> None:
    await _run(auth_store, delegation_off, registry, settings, redis_client)
    delegation_off.ensure_agent_id_token.assert_not_awaited()


@pytest.mark.asyncio
async def test_delegation_enforced_when_enabled(
    auth_store, delegation_on, registry, settings, redis_client
) -> None:
    token = await _run(auth_store, delegation_on, registry, settings, redis_client)
    assert token == FRESH_TOKEN
    delegation_on.ensure_agent_id_token.assert_awaited_once()


@pytest.mark.asyncio
async def test_delegation_failure_blocks_with_relogin(
    auth_store, delegation_on, registry, settings, redis_client
) -> None:
    delegation_on.ensure_agent_id_token.side_effect = AgentDelegationError(
        "agent_id_token expired",
        status_code=401,
    )

    with pytest.raises(AgentAuthError) as exc_info:
        await _run(auth_store, delegation_on, registry, settings, redis_client)

    assert exc_info.value.needs_relogin is True
    assert "re-authorized" in exc_info.value.user_message


@pytest.mark.asyncio
async def test_dex_token_persist_failure_proceeds_with_in_memory_token(
    auth_store, delegation_on, registry, settings, redis_client
) -> None:
    async def refresh_then_fail_persist(*, user_record, **_) -> None:
        user_record["agent_id_token"] = "fresh-encrypted-dex-token"
        raise UserStoreUnavailableError("redis down")

    delegation_on.ensure_agent_id_token.side_effect = refresh_then_fail_persist

    token = await _run(auth_store, delegation_on, registry, settings, redis_client)

    assert token == FRESH_TOKEN


@pytest.mark.asyncio
async def test_user_store_down_without_fresh_dex_token_blocks_without_relogin(
    auth_store, delegation_on, registry, settings, redis_client
) -> None:
    delegation_on.ensure_agent_id_token.side_effect = UserStoreUnavailableError("redis down")

    with pytest.raises(AgentAuthError) as exc_info:
        await _run(auth_store, delegation_on, registry, settings, redis_client)

    assert exc_info.value.needs_relogin is False
    assert "credential store" in exc_info.value.user_message


@pytest.mark.asyncio
async def test_delegation_runs_after_access_token(
    auth_store, delegation_on, registry, settings, redis_client
) -> None:
    """Order matters: no point minting a Dex token for an expired session."""
    auth_store.okta_tokens.ensure_fresh.side_effect = RefreshTokenInvalidError("expired")

    with pytest.raises(AgentAuthError):
        await _run(auth_store, delegation_on, registry, settings, redis_client)

    delegation_on.ensure_agent_id_token.assert_not_awaited()


# ---------------------------------------------------------------------------
# Check 3 — connector ref_id (best-effort, must never block)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ref_id_failure_does_not_block_the_run(
    auth_store, delegation_off, registry, settings, redis_client, monkeypatch
) -> None:
    """A connector hiccup must not stop a user asking a general question."""
    from app.services import session as session_module

    async def _boom(**_kwargs):
        raise session_module.RefIdRefreshError("STS exchange failed")

    monkeypatch.setattr(session_module, "refresh_ref_id_if_stale", _boom)

    token = await _run(auth_store, delegation_off, registry, settings, redis_client)
    assert token == FRESH_TOKEN


@pytest.mark.asyncio
async def test_unexpected_ref_id_error_still_propagates(
    auth_store, delegation_off, registry, settings, redis_client, monkeypatch
) -> None:
    """Only RefIdRefreshError is tolerated — don't mask real bugs."""
    from app.services import session as session_module

    async def _boom(**_kwargs):
        raise RuntimeError("programming error")

    monkeypatch.setattr(session_module, "refresh_ref_id_if_stale", _boom)

    with pytest.raises(RuntimeError):
        await _run(auth_store, delegation_off, registry, settings, redis_client)


@pytest.mark.asyncio
async def test_slack_session_id_is_forwarded(
    auth_store, delegation_off, registry, settings, redis_client, monkeypatch
) -> None:
    """Slack passes a synthetic session_id so ref_id logs are attributable."""
    from app.services import session as session_module

    seen: dict = {}

    async def _capture(**kwargs):
        seen.update(kwargs)
        return ""

    monkeypatch.setattr(session_module, "refresh_ref_id_if_stale", _capture)

    await _run(
        auth_store,
        delegation_off,
        registry,
        settings,
        redis_client,
        session_id="slack:D123:1726790000.1",
    )
    assert seen["session_id"] == "slack:D123:1726790000.1"
    assert seen["user_sub"] == USER_SUB
