"""Unit tests for resolving a verified MCP token to a Dex caller."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mcp.server.auth.provider import AccessToken

from app.mcp.caller import CallerNotReady, resolve_caller
from app.services.session import AgentAuthError

UID = "00uTESTUSER"


def _token(via: str = "oauth") -> AccessToken:
    return AccessToken(
        token="mcp-token", client_id="client", scopes=["dex:ask"], expires_at=2_000_000_000,
        subject=UID, claims={"via": via, "email": "test.user@example.com"},
    )
RECORD: dict[str, Any] = {
    "user": {"sub": UID, "email": "test.user@example.com", "name": "Test User"},
    "token_ref_id": "ref-123",
}


def _services(record: dict[str, Any] | None) -> MagicMock:
    services = MagicMock()
    services.settings.frontend_url = "http://localhost:3000"
    services.settings.mcp_xaa_delegation_active = False
    services.auth_store.users.get = AsyncMock(return_value=record)
    return services


async def test_no_user_record_asks_for_web_sign_in() -> None:
    with (
        patch("app.mcp.caller.hydrate_agent_auth", AsyncMock()) as hydrate,
        pytest.raises(CallerNotReady) as exc_info,
    ):
        await resolve_caller(_services(None), _token())

    assert "http://localhost:3000" in exc_info.value.user_message
    hydrate.assert_not_called()


async def test_ready_caller_has_fresh_token_and_run_context() -> None:
    with patch("app.mcp.caller.hydrate_agent_auth", AsyncMock(return_value="okta-at")):
        caller = await resolve_caller(_services(RECORD), _token())

    assert caller.user_sub == UID
    assert caller.access_token == "okta-at"
    assert caller.context["user_id"] == UID
    assert caller.context["ref_id"] == "ref-123"
    assert caller.context["user_meta"]["email"] == "test.user@example.com"


async def test_expired_credentials_ask_for_web_sign_in() -> None:
    error = AgentAuthError("Your session has expired.", needs_relogin=True)
    with (
        patch("app.mcp.caller.hydrate_agent_auth", AsyncMock(side_effect=error)),
        pytest.raises(CallerNotReady) as exc_info,
    ):
        await resolve_caller(_services(RECORD), _token())

    assert "sign in to Dex once" in exc_info.value.user_message


async def test_store_outage_passes_safe_message_through() -> None:
    error = AgentAuthError("I can't reach the credential store right now.")
    with (
        patch("app.mcp.caller.hydrate_agent_auth", AsyncMock(side_effect=error)),
        pytest.raises(CallerNotReady) as exc_info,
    ):
        await resolve_caller(_services(RECORD), _token())

    assert exc_info.value.user_message == "I can't reach the credential store right now."
