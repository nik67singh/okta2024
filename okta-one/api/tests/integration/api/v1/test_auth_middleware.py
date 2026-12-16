"""Integration tests for AuthMiddleware — cookie validation paths."""

from __future__ import annotations

import json
import uuid
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.core.crypto import sign_session_cookie
from app.main import create_app
from app.services.session import COOKIE_NAME, SESSION_PREFIX

if TYPE_CHECKING:
    from tests.integration.api.v1.conftest import authed_client  # noqa: F401


# ---------------------------------------------------------------------------
# Missing cookie → 401
# ---------------------------------------------------------------------------


async def test_missing_cookie_returns_401(client: AsyncClient) -> None:
    """A request to a protected endpoint with no cookie must return 401."""
    # client fixture has no cookies set and async_redis returns None
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    body = response.json()
    assert body["error"] == "not_authenticated"
    assert "redirect_url" in body


# ---------------------------------------------------------------------------
# Bad (tampered) signature → 401
# ---------------------------------------------------------------------------


async def test_bad_signature_returns_401(client: AsyncClient) -> None:
    """A cookie whose HMAC signature has been tampered with must return 401."""
    settings = get_settings()
    session_id = str(uuid.uuid4())
    good_cookie = sign_session_cookie(session_id, settings.session_secret)

    # Flip the last hex digit of the HMAC portion
    payload, sig = good_cookie.rsplit(".", 1)
    bad_sig = sig[:-1] + ("0" if sig[-1] != "0" else "1")
    tampered_cookie = f"{payload}.{bad_sig}"

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Cookie": f"{COOKIE_NAME}={tampered_cookie}"},
    )
    assert response.status_code == 401
    body = response.json()
    assert body["error"] == "invalid_cookie"


async def test_garbage_cookie_returns_401(client: AsyncClient) -> None:
    """A cookie that is complete garbage must return 401."""
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Cookie": f"{COOKIE_NAME}=totalgarbage"},
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# Valid cookie but session expired in Redis → 401
# ---------------------------------------------------------------------------


async def test_valid_cookie_expired_session_returns_401(client: AsyncClient) -> None:
    """A structurally valid cookie whose session_id has no Redis entry → 401.

    The default client stub returns None for all Redis gets (session not found).
    """
    settings = get_settings()
    session_id = str(uuid.uuid4())
    valid_cookie = sign_session_cookie(session_id, settings.session_secret)

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Cookie": f"{COOKIE_NAME}={valid_cookie}"},
    )
    assert response.status_code == 401
    assert response.json()["error"] == "session_expired"


# ---------------------------------------------------------------------------
# Valid cookie + live session → 200
# ---------------------------------------------------------------------------


async def test_valid_session_reaches_handler(authed_client: tuple[AsyncClient, str]) -> None:
    """A fully valid cookie + Redis session must reach the handler (200)."""
    ac, _ref_id = authed_client
    response = await ac.get("/api/v1/auth/me")
    assert response.status_code == 200
    body = response.json()
    assert body["authenticated"] is True
    assert body["user"]["email"] == "test@example.com"


# ---------------------------------------------------------------------------
# Corrupt session JSON in Redis → 401
# ---------------------------------------------------------------------------


async def test_corrupt_session_json_returns_401() -> None:
    """If Redis returns data that is not valid JSON, middleware must return 401."""
    from tests.conftest import _stub_app_state  # noqa: PLC0415

    settings = get_settings()
    session_id = str(uuid.uuid4())
    valid_cookie = sign_session_cookie(session_id, settings.session_secret)

    app = create_app()
    _stub_app_state(app)

    # Return raw bytes that are not valid JSON
    key = f"{SESSION_PREFIX}{session_id}"

    async def _corrupt_get(k: str) -> bytes | None:
        return b"{{not valid json" if k == key else None

    app.state.async_redis.get = _corrupt_get

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Cookie": f"{COOKIE_NAME}={valid_cookie}"},
    ) as ac:
        response = await ac.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"] == "invalid_session"


# ---------------------------------------------------------------------------
# Logout revokes shared credentials and clears the current session
# ---------------------------------------------------------------------------


async def test_logout_revokes_shared_tokens_and_returns_ok(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """POST /auth/logout must revoke connector and Okta tokens before deleting the session."""
    ac, ref_id = authed_client
    transport = ac._transport  # type: ignore[attr-defined]
    app = transport.app

    response = await ac.post("/api/v1/auth/logout")

    assert response.status_code == 200
    assert response.json()["ok"] is True
    app.state.redis.delete.assert_called_once()
    app.state.token_store.revoke.assert_called_once_with(ref_id)
    app.state.okta_token_store.delete.assert_awaited_once_with("00u1testuser")
    app.state.okta_auth.revoke_token.assert_awaited_once_with("refresh-token", "refresh_token")
    app.state.auth_store.users.delete.assert_awaited_once_with("00u1testuser")


async def test_logout_without_ref_id_still_returns_ok(
    authed_client: tuple[AsyncClient, str],
) -> None:
    """Logout still clears shared auth state even when there is no connector ref."""
    ac, _ref_id = authed_client
    transport = ac._transport  # type: ignore[attr-defined]
    app = transport.app

    # Patch the session pointer + shared user record so the auth adapter can
    # still resolve the caller but the user record has no token_ref_id.
    session_id = str(uuid.uuid4())
    session_pointer = {"user_sub": "u1"}
    user_record_no_ref = {"user": {"sub": "u1"}, "token_ref_id": None}

    key = f"{SESSION_PREFIX}{session_id}"
    raw = json.dumps(session_pointer).encode()

    async def _get(k: str) -> bytes | None:
        return raw if k == key else None

    app.state.async_redis.get = _get
    app.state.auth_store.users.get = AsyncMock(return_value=user_record_no_ref)
    settings = get_settings()
    new_cookie = sign_session_cookie(session_id, settings.session_secret)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies={COOKIE_NAME: new_cookie},
    ) as fresh_ac:
        response = await fresh_ac.post("/api/v1/auth/logout")

    assert response.status_code == 200
    assert response.json()["ok"] is True
    app.state.token_store.revoke.assert_not_called()
    app.state.okta_token_store.delete.assert_awaited_once_with("u1")
    app.state.okta_auth.revoke_token.assert_not_awaited()
    app.state.auth_store.users.delete.assert_awaited_once_with("u1")
