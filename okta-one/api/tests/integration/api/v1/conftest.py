"""Shared fixtures for v1 integration tests.

Provides ``authed_client`` — an AsyncClient pre-loaded with a valid
HMAC-signed session cookie backed by a stubbed Redis session.
"""

from __future__ import annotations

from copy import deepcopy
import json
import uuid
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.core.crypto import encrypt_token, sign_session_cookie
from app.main import create_app
from app.services.session import COOKIE_NAME, SESSION_PREFIX

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from tests.conftest import _stub_app_state  # type: ignore[attr-defined]


# Re-export the helper so we don't have to import it here at runtime
def _make_app_with_session(session_data: dict, session_id: str):  # type: ignore[no-untyped-def]
    """Return a fully-stubbed app whose Redis stub serves one session."""
    from tests.conftest import _stub_app_state  # noqa: PLC0415

    app = create_app()
    _stub_app_state(app)

    user_sub = session_data.get("user_sub") or (session_data.get("user") or {}).get("sub")
    if not user_sub:
        raise ValueError("session_data must include user_sub or user.sub")

    key = f"{SESSION_PREFIX}{session_id}"
    raw = json.dumps({"user_sub": user_sub}).encode()
    state = {"record": deepcopy(session_data)}

    async def _mock_get(k: str) -> bytes | None:
        return raw if k == key else None

    async def _user_get(_user_sub: str) -> dict | None:
        record = state["record"]
        return deepcopy(record) if record is not None else None

    async def _user_delete(_user_sub: str) -> None:
        state["record"] = None

    app.state.async_redis.get = _mock_get
    app.state.auth_store.users.get = AsyncMock(side_effect=_user_get)
    app.state.auth_store.users.delete = AsyncMock(side_effect=_user_delete)
    return app


@pytest_asyncio.fixture
async def authed_client() -> AsyncGenerator[tuple[AsyncClient, str], None]:
    """AsyncClient with a valid session cookie and a known token_ref_id.

    Yields: ``(client, ref_id)``
    """
    settings = get_settings()
    session_id = str(uuid.uuid4())
    ref_id = str(uuid.uuid4())

    session_data = {
        "user": {"sub": "00u1testuser", "email": "test@example.com"},
        "id_token": encrypt_token("id-token", settings.token_secret),
        "refresh_token": encrypt_token("refresh-token", settings.token_secret),
        "token_ref_id": ref_id,
        "connector_statuses": {},
        "exchange_log": [],
    }

    app = _make_app_with_session(session_data, session_id)
    cookie_value = sign_session_cookie(session_id, settings.session_secret)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies={COOKIE_NAME: cookie_value},
    ) as ac:
        yield ac, ref_id
