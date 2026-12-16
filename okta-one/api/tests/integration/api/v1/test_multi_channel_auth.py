"""Integration coverage for multi-channel authentication."""

from __future__ import annotations

from copy import deepcopy
import json
import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.core.crypto import encrypt_token, sign_session_cookie
from app.main import create_app
from app.services.session import COOKIE_NAME, SESSION_PREFIX
from app.services.sts_token_exchange import STSResult
from tests.conftest import _stub_app_state


def _status(connected: bool = True) -> MagicMock:
    status = MagicMock()
    status.connected = connected
    status.error = None if connected else "consent_required"
    status.user_info = {"name": "ServiceNow User"} if connected else None
    return status


def _app_with_user_records(
    records: dict[str, dict[str, Any]],
    sessions: dict[str, str] | None = None,
):
    app = create_app()
    _stub_app_state(app)
    stored_records = deepcopy(records)
    session_pointers = dict(sessions or {})

    async def _redis_get(key: str) -> bytes | None:
        for session_id, user_sub in session_pointers.items():
            if key == f"{SESSION_PREFIX}{session_id}":
                return json.dumps({"user_sub": user_sub}).encode()
        return None

    def _redis_delete(key: str) -> int:
        if not key.startswith(SESSION_PREFIX):
            return 0
        session_id = key.removeprefix(SESSION_PREFIX)
        return 1 if session_pointers.pop(session_id, None) is not None else 0

    async def _user_get(user_sub: str) -> dict[str, Any] | None:
        record = stored_records.get(user_sub)
        return deepcopy(record) if record is not None else None

    async def _user_upsert(user_sub: str, data: dict[str, Any]) -> None:
        stored_records[user_sub] = deepcopy(data)

    async def _user_merge(user_sub: str, fields: dict[str, Any]) -> bool:
        record = stored_records.get(user_sub)
        if record is None:
            return False
        record.update(deepcopy(fields))
        return True

    async def _user_delete(user_sub: str) -> None:
        stored_records.pop(user_sub, None)

    app.state.async_redis.get = _redis_get
    app.state.async_redis.expire = AsyncMock(return_value=True)
    app.state.redis.delete = MagicMock(side_effect=_redis_delete)
    app.state.user_store = MagicMock()
    app.state.user_store.get = AsyncMock(side_effect=_user_get)
    app.state.user_store.touch = AsyncMock(return_value=None)
    app.state.user_store.upsert = AsyncMock(side_effect=_user_upsert)
    app.state.user_store.merge = AsyncMock(side_effect=_user_merge)
    app.state.user_store.delete = AsyncMock(side_effect=_user_delete)
    app.state.auth_store.users.get = AsyncMock(side_effect=_user_get)
    app.state.auth_store.users.touch = AsyncMock(return_value=None)
    app.state.auth_store.users.upsert = AsyncMock(side_effect=_user_upsert)
    app.state.auth_store.users.merge = AsyncMock(side_effect=_user_merge)
    app.state.auth_store.users.delete = AsyncMock(side_effect=_user_delete)
    app.state._test_user_records = stored_records
    app.state._test_session_pointers = session_pointers
    return app


async def _client(app, cookies: dict[str, str] | None = None):  # type: ignore[no-untyped-def]
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies=cookies,
    )


@pytest.mark.anyio
async def test_auth_me_accepts_bearer_without_cookie() -> None:
    record = {
        "user": {"sub": "00u-bearer", "email": "bearer@example.com"},
        "token_ref_id": "ref-bearer",
        "connector_statuses": {"servicenow": {"connected": True, "error": None, "user_info": None}},
        "interaction_uris": {},
    }
    app = _app_with_user_records({"00u-bearer": record})
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}

    async with await _client(app) as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer okta-access-token"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["authenticated"] is True
    assert body["user"]["sub"] == record["user"]["sub"]
    assert body["user"]["email"] == record["user"]["email"]
    assert body["connectors"] == record["connector_statuses"]
    assert body["token_ref_id"] == "ref-bearer"


@pytest.mark.anyio
async def test_langgraph_chat_accepts_bearer_without_cookie() -> None:
    app = _app_with_user_records({
        "00u-bearer": {
            "user": {"sub": "00u-bearer", "email": "bearer@example.com"},
            "token_ref_id": "ref-bearer",
            "refresh_token": "encrypted-refresh",
        },
    })
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}
    app.state.auth_store.okta_tokens.ensure_fresh.return_value = "fresh-okta-access-token"
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "thread-1",
        "metadata": {"user_sub": "00u-bearer", "channel": "bearer"},
    }
    app.state.langgraph.wait_run.return_value = {"message": "agent reply"}

    async with await _client(app) as client:
        response = await client.post(
            "/api/v1/langgraph/threads/runs/chat",
            json={"message": "hello", "thread_id": "thread-1"},
            headers={"Authorization": "Bearer okta-access-token"},
        )

    assert response.status_code == 200
    assert set(response.json()) == {"thread_id", "message"}
    app.state.auth_store.okta_tokens.ensure_fresh.assert_awaited_once()
    assert app.state.auth_store.okta_tokens.ensure_fresh.await_args.args[0] == "00u-bearer"


@pytest.mark.anyio
async def test_bearer_wins_when_cookie_and_bearer_are_present() -> None:
    session_id = str(uuid.uuid4())
    cookie_value = sign_session_cookie(session_id, get_settings().session_secret)
    app = _app_with_user_records(
        {
            "00u-cookie": {"user": {"sub": "00u-cookie"}, "token_ref_id": "ref-cookie"},
            "00u-bearer": {"user": {"sub": "00u-bearer"}, "token_ref_id": "ref-bearer"},
        },
        sessions={session_id: "00u-cookie"},
    )
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}

    async with await _client(app, cookies={COOKIE_NAME: cookie_value}) as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer okta-access-token"},
        )

    assert response.status_code == 200
    assert response.json()["user"]["sub"] == "00u-bearer"


@pytest.mark.anyio
async def test_cookie_link_is_visible_to_subsequent_bearer_calls() -> None:
    session_id = str(uuid.uuid4())
    record = {
        "user": {"sub": "00u-shared", "email": "shared@example.com"},
        "id_token": encrypt_token("id-token", get_settings().token_secret),
        "token_ref_id": "",
        "connector_statuses": {},
        "interaction_uris": {},
    }
    app = _app_with_user_records({"00u-shared": record}, sessions={session_id: "00u-shared"})
    connector = MagicMock(resource_indicator="urn:test:servicenow")
    connector.test_token = AsyncMock(return_value=_status(True))
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_tokens.return_value = {}
    app.state.auth_store.connector_refs.store_tokens.return_value = "ref-linked"
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-shared"}

    with patch(
        "app.api.v1.routers.connectors.sts_exchange",
        new=AsyncMock(return_value=STSResult(token="tok-123")),
    ):
        async with await _client(app, cookies={COOKIE_NAME: sign_session_cookie(session_id, get_settings().session_secret)}) as cookie_client:
            link = await cookie_client.post("/api/v1/connectors/servicenow/link/complete")

        async with await _client(app) as bearer_client:
            auth_me = await bearer_client.get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer shared-access-token"},
            )

    assert link.status_code == 200
    assert auth_me.status_code == 200
    assert auth_me.json()["connectors"]["servicenow"]["connected"] is True
    assert auth_me.json()["token_ref_id"] == "ref-linked"


@pytest.mark.anyio
async def test_bearer_link_is_visible_to_subsequent_cookie_calls() -> None:
    session_id = str(uuid.uuid4())
    record = {
        "user": {"sub": "00u-shared", "email": "shared@example.com"},
        "id_token": encrypt_token("id-token", get_settings().token_secret),
        "token_ref_id": "",
        "connector_statuses": {},
        "interaction_uris": {},
    }
    app = _app_with_user_records({"00u-shared": record}, sessions={session_id: "00u-shared"})
    connector = MagicMock(resource_indicator="urn:test:servicenow")
    connector.test_token = AsyncMock(return_value=_status(True))
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_tokens.return_value = {}
    app.state.auth_store.connector_refs.store_tokens.return_value = "ref-linked"
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-shared"}

    with patch(
        "app.api.v1.routers.connectors.sts_exchange",
        new=AsyncMock(return_value=STSResult(token="tok-123")),
    ):
        async with await _client(app) as bearer_client:
            link = await bearer_client.post(
                "/api/v1/connectors/servicenow/link/complete",
                headers={"Authorization": "Bearer shared-access-token"},
            )

        async with await _client(app, cookies={COOKIE_NAME: sign_session_cookie(session_id, get_settings().session_secret)}) as cookie_client:
            auth_me = await cookie_client.get("/api/v1/auth/me")

    assert link.status_code == 200
    assert auth_me.status_code == 200
    assert auth_me.json()["connectors"]["servicenow"]["connected"] is True
    assert auth_me.json()["token_ref_id"] == "ref-linked"


@pytest.mark.anyio
async def test_link_complete_retries_through_transient_interaction_required() -> None:
    """Okta can briefly lag before a consent grant is visible to the STS
    exchange. complete_link should retry through that instead of failing
    the very next request after the popup closes."""
    session_id = str(uuid.uuid4())
    record = {
        "user": {"sub": "00u-retry", "email": "retry@example.com"},
        "id_token": encrypt_token("id-token", get_settings().token_secret),
        "token_ref_id": "",
        "connector_statuses": {},
        "interaction_uris": {},
    }
    app = _app_with_user_records({"00u-retry": record}, sessions={session_id: "00u-retry"})
    connector = MagicMock(resource_indicator="urn:test:servicenow")
    connector.test_token = AsyncMock(return_value=_status(True))
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_tokens.return_value = {}
    app.state.auth_store.connector_refs.store_tokens.return_value = "ref-linked"

    exchange_mock = AsyncMock(
        side_effect=[
            STSResult(interaction_required=True),
            STSResult(interaction_required=True),
            STSResult(token="tok-123"),
        ]
    )
    with (
        patch("app.api.v1.routers.connectors.sts_exchange", new=exchange_mock),
        patch("app.api.v1.routers.connectors.asyncio.sleep", new=AsyncMock()),
    ):
        async with await _client(app, cookies={COOKIE_NAME: sign_session_cookie(session_id, get_settings().session_secret)}) as cookie_client:
            link = await cookie_client.post("/api/v1/connectors/servicenow/link/complete")

    assert link.status_code == 200
    assert link.json()["status"]["connected"] is True
    assert exchange_mock.await_count == 3


@pytest.mark.anyio
async def test_link_complete_returns_400_after_exhausting_retries() -> None:
    """If Okta still hasn't registered consent after all retries, surface
    the 400 so the client can show/retry rather than silently failing."""
    session_id = str(uuid.uuid4())
    record = {
        "user": {"sub": "00u-noretry", "email": "noretry@example.com"},
        "id_token": encrypt_token("id-token", get_settings().token_secret),
        "token_ref_id": "",
        "connector_statuses": {},
        "interaction_uris": {},
    }
    app = _app_with_user_records({"00u-noretry": record}, sessions={session_id: "00u-noretry"})
    connector = MagicMock(resource_indicator="urn:test:servicenow")
    app.state.registry.get.return_value = connector

    exchange_mock = AsyncMock(return_value=STSResult(interaction_required=True))
    with (
        patch("app.api.v1.routers.connectors.sts_exchange", new=exchange_mock),
        patch("app.api.v1.routers.connectors.asyncio.sleep", new=AsyncMock()),
    ):
        async with await _client(app, cookies={COOKIE_NAME: sign_session_cookie(session_id, get_settings().session_secret)}) as cookie_client:
            link = await cookie_client.post("/api/v1/connectors/servicenow/link/complete")

    assert link.status_code == 400
    assert exchange_mock.await_count == 3


@pytest.mark.anyio
async def test_bearer_user_a_thread_for_user_b_returns_403() -> None:
    app = _app_with_user_records({
        "00u-alice": {
            "user": {"sub": "00u-alice", "email": "alice@example.com"},
            "token_ref_id": "ref-alice",
            "refresh_token": "encrypted-refresh",
        },
    })
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-alice"}
    app.state.auth_store.okta_tokens.ensure_fresh.return_value = "fresh-okta-access-token"
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "thread-bob",
        "metadata": {"user_sub": "00u-bob", "channel": "bearer"},
    }

    async with await _client(app) as client:
        response = await client.post(
            "/api/v1/langgraph/threads/runs/chat",
            json={"message": "hello", "thread_id": "thread-bob"},
            headers={"Authorization": "Bearer alice-access-token"},
        )

    assert response.status_code == 403


@pytest.mark.anyio
async def test_connector_statuses_in_auth_context_reflect_sts_reexchange() -> None:
    session_id = str(uuid.uuid4())
    old_ref = "old-ref"
    new_ref = "new-ref"
    expected_connectors = {
        "servicenow": {
            "connected": True,
            "error": None,
            "user_info": {"name": "ServiceNow User"},
        },
        "jira": {
            "connected": False,
            "error": "consent_required",
            "user_info": None,
        },
    }
    expected_interaction_uris = {
        "jira": "https://consent.example.test/jira",
    }
    record = {
        "user": {"sub": "00u-cookie", "email": "cookie@example.com"},
        "id_token": encrypt_token("id-token", get_settings().token_secret),
        "token_ref_id": old_ref,
        "connector_statuses": {},
        "interaction_uris": {},
    }
    app = _app_with_user_records({"00u-cookie": record}, sessions={session_id: "00u-cookie"})
    app.state.auth_store.connector_refs.ttl.return_value = 60
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "thread-1",
        "metadata": {"user_sub": "00u-cookie", "channel": "cookie"},
    }

    async def _stream(*_args, **_kwargs):
        yield b'event: done\ndata: {}\n\n'

    app.state.langgraph.stream_run = _stream

    with patch(
        "app.services.session.run_sts_exchange",
        new=AsyncMock(
            return_value=(
                {
                    "servicenow": _status(True),
                    "jira": _status(False),
                },
                new_ref,
                expected_interaction_uris,
            ),
        ),
    ):
        async with await _client(app, cookies={COOKIE_NAME: sign_session_cookie(session_id, get_settings().session_secret)}) as client:
            response = await client.post(
                "/api/v1/langgraph/threads/thread-1/runs/stream",
                json={"message": "hello"},
            )

            auth_me = await client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert auth_me.status_code == 200
    assert auth_me.json()["connectors"] == expected_connectors
    assert auth_me.json()["token_ref_id"] == new_ref
    assert auth_me.json()["interaction_uris"] == expected_interaction_uris


@pytest.mark.anyio
async def test_two_cookie_sessions_share_one_user_record_for_refresh() -> None:
    session_one = str(uuid.uuid4())
    session_two = str(uuid.uuid4())
    shared_record = {
        "user": {"sub": "00u-shared", "email": "shared@example.com"},
        "token_ref_id": "ref-shared",
        "refresh_token": "encrypted-refresh",
    }
    app = _app_with_user_records(
        {"00u-shared": shared_record},
        sessions={session_one: "00u-shared", session_two: "00u-shared"},
    )
    seen_user_records: list[dict[str, Any]] = []

    async def _refresh(user_sub: str, user_record: dict[str, Any], _okta_auth) -> str:  # type: ignore[no-untyped-def]
        seen_user_records.append(user_record)
        if len(seen_user_records) == 1:
            rotated_record = deepcopy(user_record)
            rotated_record["refresh_token"] = "refresh-token-rotated"
            await app.state.user_store.upsert(user_sub, rotated_record)
        return "fresh-access-token"

    app.state.auth_store.okta_tokens.ensure_fresh.side_effect = _refresh
    app.state.langgraph.get_thread.return_value = {
        "thread_id": "shared-thread",
        "metadata": {"user_sub": "00u-shared", "channel": "cookie"},
    }
    app.state.langgraph.wait_run.return_value = {"message": "ok"}

    async with await _client(app, cookies={COOKIE_NAME: sign_session_cookie(session_one, get_settings().session_secret)}) as client_one:
        first = await client_one.post(
            "/api/v1/langgraph/threads/runs/chat",
            json={"message": "one", "thread_id": "shared-thread"},
        )
    async with await _client(app, cookies={COOKIE_NAME: sign_session_cookie(session_two, get_settings().session_secret)}) as client_two:
        second = await client_two.post(
            "/api/v1/langgraph/threads/runs/chat",
            json={"message": "two", "thread_id": "shared-thread"},
        )

    assert first.status_code == 200
    assert second.status_code == 200
    assert app.state.auth_store.okta_tokens.ensure_fresh.await_count == 2
    assert seen_user_records[0] is not seen_user_records[1]
    assert seen_user_records[0]["refresh_token"] == "encrypted-refresh"
    assert seen_user_records[1]["refresh_token"] == "refresh-token-rotated"
    assert app.state._test_user_records["00u-shared"]["refresh_token"] == "refresh-token-rotated"


@pytest.mark.anyio
async def test_logout_clears_shared_auth_for_other_cookie_sessions() -> None:
    session_one = str(uuid.uuid4())
    session_two = str(uuid.uuid4())
    record = {
        "user": {"sub": "00u-shared", "email": "shared@example.com"},
        "id_token": encrypt_token("id-shared", get_settings().token_secret),
        "refresh_token": encrypt_token("refresh-shared", get_settings().token_secret),
        "token_ref_id": "ref-shared",
        "connector_statuses": {"servicenow": {"connected": True, "error": None, "user_info": None}},
        "interaction_uris": {},
    }
    app = _app_with_user_records(
        {"00u-shared": record},
        sessions={session_one: "00u-shared", session_two: "00u-shared"},
    )
    cookie_one = sign_session_cookie(session_one, get_settings().session_secret)
    cookie_two = sign_session_cookie(session_two, get_settings().session_secret)

    async with await _client(app, cookies={COOKIE_NAME: cookie_one}) as client_one:
        logout = await client_one.post("/api/v1/auth/logout")

    async with await _client(app, cookies={COOKIE_NAME: cookie_one}) as logged_out_client:
        expired = await logged_out_client.get("/api/v1/auth/me")

    async with await _client(app, cookies={COOKIE_NAME: cookie_two}) as other_session_client:
        other_session = await other_session_client.get("/api/v1/auth/me")

    assert logout.status_code == 200
    assert app.state.redis.delete.call_args.args == (f"{SESSION_PREFIX}{session_one}",)
    app.state.auth_store.connector_refs.revoke.assert_called_once_with("ref-shared")
    app.state.auth_store.okta_tokens.delete.assert_awaited_once_with("00u-shared")
    app.state.okta_auth.revoke_token.assert_awaited_once_with("refresh-shared", "refresh_token")
    app.state.auth_store.users.delete.assert_awaited_once_with("00u-shared")
    assert expired.status_code == 401
    assert expired.json()["error"] == "session_expired"
    assert other_session.status_code == 401
    assert other_session.json()["error"] == "session_expired"
    assert "00u-shared" not in app.state._test_user_records
    assert session_one not in app.state._test_session_pointers
    assert session_two in app.state._test_session_pointers


# ── Bearer resolve-token: expired ref_id self-heals via STS re-exchange ─────


def _bearer_record(token_ref_id: str = "old-ref", *, with_id_token: bool = True) -> dict[str, Any]:
    record: dict[str, Any] = {
        "user": {"sub": "00u-bearer", "email": "bearer@example.com"},
        "token_ref_id": token_ref_id,
        "connector_statuses": {},
        "interaction_uris": {},
    }
    if with_id_token:
        record["id_token"] = encrypt_token("id-token", get_settings().token_secret)
    return record


@pytest.mark.anyio
async def test_bearer_resolve_token_reexchanges_expired_ref_id() -> None:
    app = _app_with_user_records({"00u-bearer": _bearer_record()})
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}
    app.state.auth_store.connector_refs.resolve_with_owner.return_value = None
    app.state.auth_store.connector_refs.resolve_tokens.return_value = {"servicenow": "tok-new"}

    sts = AsyncMock(return_value=({"servicenow": _status(True)}, "new-ref", {}))
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with await _client(app) as client:
            response = await client.post(
                "/api/v1/auth/resolve-token",
                json={"ref_id": "old-ref", "connector_id": "servicenow"},
                headers={"Authorization": "Bearer okta-access-token"},
            )

    assert response.status_code == 200
    body = response.json()
    assert body["ref_id"] == "new-ref"
    assert body["refreshed"] is True
    assert body["tokens"] == {"servicenow": "tok-new"}
    sts.assert_awaited_once()
    # Fresh ref_id was persisted to the shared user record.
    assert app.state._test_user_records["00u-bearer"]["token_ref_id"] == "new-ref"


@pytest.mark.anyio
async def test_bearer_resolve_token_live_ref_id_cross_user_returns_403() -> None:
    app = _app_with_user_records({"00u-bearer": _bearer_record()})
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}
    # Live ref_id owned by someone else — must 403 and never re-exchange.
    app.state.auth_store.connector_refs.resolve_with_owner.return_value = (
        {"servicenow": "tok"},
        "00u-other",
    )

    sts = AsyncMock()
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with await _client(app) as client:
            response = await client.post(
                "/api/v1/auth/resolve-token",
                json={"ref_id": "ref-other", "connector_id": "servicenow"},
                headers={"Authorization": "Bearer okta-access-token"},
            )

    assert response.status_code == 403
    sts.assert_not_awaited()


@pytest.mark.anyio
async def test_bearer_resolve_token_expired_without_id_token_returns_401() -> None:
    app = _app_with_user_records({"00u-bearer": _bearer_record(with_id_token=False)})
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}
    app.state.auth_store.connector_refs.resolve_with_owner.return_value = None

    async with await _client(app) as client:
        response = await client.post(
            "/api/v1/auth/resolve-token",
            json={"ref_id": "old-ref", "connector_id": "servicenow"},
            headers={"Authorization": "Bearer okta-access-token"},
        )

    assert response.status_code == 401


@pytest.mark.anyio
async def test_bearer_resolve_token_reexchange_no_ref_id_returns_404() -> None:
    app = _app_with_user_records({"00u-bearer": _bearer_record()})
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}
    app.state.auth_store.connector_refs.resolve_with_owner.return_value = None

    # STS produced no ref_id (e.g. the connector needs consent).
    sts = AsyncMock(return_value=({"servicenow": _status(False)}, "", {"servicenow": "https://consent"}))
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with await _client(app) as client:
            response = await client.post(
                "/api/v1/auth/resolve-token",
                json={"ref_id": "old-ref", "connector_id": "servicenow"},
                headers={"Authorization": "Bearer okta-access-token"},
            )

    assert response.status_code == 404
    # Consent-required state is persisted so /auth/me surfaces the reconnect
    # prompt, and the dead ref_id is cleared.
    stored = app.state._test_user_records["00u-bearer"]
    assert stored["interaction_uris"] == {"servicenow": "https://consent"}
    assert stored["token_ref_id"] == ""


_CONSENT_REQUIRED = {"connected": False, "error": "consent_required"}


async def _post_placeholder_resolve(
    connector_statuses: dict[str, Any], sts: AsyncMock, tokens: dict[str, str] | None = None
) -> Any:
    record = _bearer_record(token_ref_id="")
    record["connector_statuses"] = connector_statuses
    app = _app_with_user_records({"00u-bearer": record})
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}
    app.state.auth_store.connector_refs.resolve_with_owner.return_value = None
    app.state.auth_store.connector_refs.resolve_tokens.return_value = tokens or {}
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with await _client(app) as client:
            return await client.post(
                "/api/v1/auth/resolve-token",
                json={"ref_id": "tmp-0123456789ab", "connector_id": "servicenow"},
                headers={"Authorization": "Bearer okta-access-token"},
            )


@pytest.mark.anyio
async def test_bearer_resolve_token_placeholder_ref_id_consent_required_skips_reexchange() -> None:
    sts = AsyncMock()
    response = await _post_placeholder_resolve({"servicenow": _CONSENT_REQUIRED}, sts)

    assert response.status_code == 404
    assert "servicenow" in response.json()["detail"]
    sts.assert_not_awaited()


@pytest.mark.anyio
async def test_bearer_resolve_token_placeholder_ref_id_linked_since_reexchanges() -> None:
    # The user linked the connector after the agent run started.
    sts = AsyncMock(return_value=({"servicenow": _status(True)}, "new-ref", {}))
    response = await _post_placeholder_resolve(
        {"servicenow": {"connected": True}}, sts, tokens={"servicenow": "tok-new"}
    )

    assert response.status_code == 200
    assert response.json()["ref_id"] == "new-ref"
    sts.assert_awaited_once()


@pytest.mark.anyio
async def test_bearer_resolve_token_placeholder_ref_id_after_transient_sts_failure_reexchanges() -> None:
    # A failed exchange at login records connected=False with a non-consent
    # error. STS has recovered since, so the re-exchange must run.
    sts = AsyncMock(return_value=({"servicenow": _status(True)}, "new-ref", {}))
    response = await _post_placeholder_resolve(
        {"servicenow": {"connected": False, "error": "invalid_request: 'subject_token' is invalid."}},
        sts,
        tokens={"servicenow": "tok-new"},
    )

    assert response.status_code == 200
    assert response.json()["ref_id"] == "new-ref"
    sts.assert_awaited_once()


@pytest.mark.anyio
async def test_bearer_resolve_token_placeholder_ref_id_unknown_status_reexchanges() -> None:
    sts = AsyncMock(return_value=({"servicenow": _status(False)}, "", {"servicenow": "https://consent"}))
    response = await _post_placeholder_resolve({}, sts)

    assert response.status_code == 404
    sts.assert_awaited_once()


@pytest.mark.anyio
async def test_bearer_resolve_token_placeholder_ref_id_other_connector_linked_skips() -> None:
    sts = AsyncMock()
    response = await _post_placeholder_resolve(
        {"jira": {"connected": True}, "servicenow": _CONSENT_REQUIRED}, sts
    )

    assert response.status_code == 404
    sts.assert_not_awaited()


@pytest.mark.anyio
async def test_bearer_resolve_token_reexchange_missing_connector_returns_404() -> None:
    app = _app_with_user_records({"00u-bearer": _bearer_record()})
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}
    app.state.auth_store.connector_refs.resolve_with_owner.return_value = None
    # New ref minted, but it has no token for the requested connector.
    app.state.auth_store.connector_refs.resolve_tokens.return_value = {"jira": "other-tok"}

    sts = AsyncMock(return_value=({"jira": _status(True)}, "new-ref", {}))
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with await _client(app) as client:
            response = await client.post(
                "/api/v1/auth/resolve-token",
                json={"ref_id": "old-ref", "connector_id": "servicenow"},
                headers={"Authorization": "Bearer okta-access-token"},
            )

    assert response.status_code == 404


@pytest.mark.anyio
async def test_bearer_resolve_token_reexchange_sts_failure_returns_502() -> None:
    app = _app_with_user_records({"00u-bearer": _bearer_record()})
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}
    app.state.auth_store.connector_refs.resolve_with_owner.return_value = None

    sts = AsyncMock(side_effect=RuntimeError("okta down"))
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with await _client(app) as client:
            response = await client.post(
                "/api/v1/auth/resolve-token",
                json={"ref_id": "old-ref", "connector_id": "servicenow"},
                headers={"Authorization": "Bearer okta-access-token"},
            )

    assert response.status_code == 502

@pytest.mark.anyio
async def test_link_complete_signs_as_dex_when_connector_sts_runs_as_agent() -> None:
    from app.api.v1.dependencies import get_settings_dep
    from app.services.sts_token_exchange import STSClient

    session_id = str(uuid.uuid4())
    record = {
        "user": {"sub": "00u-dex", "email": "dex@example.com"},
        "id_token": encrypt_token("web-id-token", get_settings().token_secret),
        "token_ref_id": "",
        "connector_statuses": {},
        "interaction_uris": {},
    }
    app = _app_with_user_records({"00u-dex": record}, sessions={session_id: "00u-dex"})
    settings = get_settings().model_copy(update={"connector_sts_via_agent": True})
    app.dependency_overrides[get_settings_dep] = lambda: settings
    dex_client = STSClient(client_id="dex-client", jwk={"kty": "RSA"})
    delegation = MagicMock()
    delegation.connector_sts_enabled = True
    delegation.connector_sts_subject = AsyncMock(return_value=("dex-id-token", dex_client))
    app.state.okta_agent_delegation = delegation
    connector = MagicMock(resource_indicator="urn:test:servicenow")
    connector.test_token = AsyncMock(return_value=_status(True))
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_tokens.return_value = {}
    app.state.auth_store.connector_refs.store_tokens.return_value = "ref-dex"

    sts = AsyncMock(return_value=STSResult(token="tok-dex"))
    with patch("app.api.v1.routers.connectors.sts_exchange", new=sts):
        cookies = {COOKIE_NAME: sign_session_cookie(session_id, get_settings().session_secret)}
        async with await _client(app, cookies=cookies) as client:
            link = await client.post("/api/v1/connectors/servicenow/link/complete")

    assert link.status_code == 200
    assert sts.call_args.args[0] == "dex-id-token"
    assert sts.call_args.kwargs["client"] == dex_client


def _link_app(*, via_agent: bool, session_id: str):  # type: ignore[no-untyped-def]
    from app.api.v1.dependencies import get_settings_dep
    from app.services.sts_token_exchange import STSClient

    record = {
        "user": {"sub": "00u-link", "email": "link@example.com"},
        "id_token": encrypt_token("web-id-token", get_settings().token_secret),
        "token_ref_id": "",
        "connector_statuses": {},
        "interaction_uris": {"servicenow": "https://okta/consent/servicenow", "google": "https://okta/consent/google"},
    }
    app = _app_with_user_records({"00u-link": record}, sessions={session_id: "00u-link"})
    settings = get_settings().model_copy(update={"connector_sts_via_agent": via_agent})
    app.dependency_overrides[get_settings_dep] = lambda: settings
    delegation = MagicMock()
    delegation.connector_sts_enabled = True
    delegation.connector_sts_subject = AsyncMock(
        return_value=("dex-id-token", STSClient(client_id="dex-client", jwk={"kty": "RSA"})),
    )
    app.state.okta_agent_delegation = delegation
    connector = MagicMock(resource_indicator="urn:test:servicenow")
    connector.test_token = AsyncMock(return_value=_status(True))
    app.state.registry.get.return_value = connector
    app.state.auth_store.connector_refs.resolve_tokens.return_value = {}
    app.state.auth_store.connector_refs.store_tokens.return_value = "ref-linked"
    return app


_LINK_PATHS = ["/api/v1/connectors/servicenow/link", "/api/v1/connectors/servicenow/link/complete"]


@pytest.mark.anyio
@pytest.mark.parametrize("via_agent", [True, False], ids=["via-agent", "legacy"])
@pytest.mark.parametrize("path", _LINK_PATHS, ids=["start", "complete"])
async def test_link_merges_only_link_fields_and_keeps_concurrent_writes(via_agent: bool, path: str) -> None:
    session_id = str(uuid.uuid4())
    app = _link_app(via_agent=via_agent, session_id=session_id)

    async def _sts(*args: Any, **kwargs: Any) -> STSResult:
        # A concurrent writer rotates the refresh token after this request read its snapshot.
        app.state._test_user_records["00u-link"]["refresh_token"] = "rotated-refresh"
        return STSResult(token="tok-123")

    with patch("app.api.v1.routers.connectors.sts_exchange", new=AsyncMock(side_effect=_sts)):
        cookies = {COOKIE_NAME: sign_session_cookie(session_id, get_settings().session_secret)}
        async with await _client(app, cookies=cookies) as client:
            link = await client.post(path)

    assert link.status_code == 200
    app.state.auth_store.users.upsert.assert_not_awaited()
    app.state.auth_store.users.merge.assert_awaited_once_with("00u-link", {
        "connector_statuses": {
            "servicenow": {"connected": True, "error": None, "user_info": {"name": "ServiceNow User"}},
        },
        "token_ref_id": "ref-linked",
        "interaction_uris": {"google": "https://okta/consent/google"},
    })
    stored = app.state._test_user_records["00u-link"]
    assert stored["refresh_token"] == "rotated-refresh"
    assert stored["token_ref_id"] == "ref-linked"


@pytest.mark.anyio
@pytest.mark.parametrize("via_agent", [True, False], ids=["via-agent", "legacy"])
@pytest.mark.parametrize("path", _LINK_PATHS, ids=["start", "complete"])
async def test_link_returns_503_when_link_state_cannot_be_persisted(via_agent: bool, path: str) -> None:
    from app.services.auth_store import UserStoreUnavailableError

    session_id = str(uuid.uuid4())
    app = _link_app(via_agent=via_agent, session_id=session_id)
    app.state.auth_store.users.merge = AsyncMock(side_effect=UserStoreUnavailableError("redis down"))

    with patch("app.api.v1.routers.connectors.sts_exchange", new=AsyncMock(return_value=STSResult(token="tok-123"))):
        cookies = {COOKIE_NAME: sign_session_cookie(session_id, get_settings().session_secret)}
        async with await _client(app, cookies=cookies) as client:
            link = await client.post(path)

    assert link.status_code == 503
    assert link.json()["detail"] == "Could not persist connector link state"


@pytest.mark.anyio
@pytest.mark.parametrize("path", _LINK_PATHS, ids=["start", "complete"])
async def test_link_does_not_recreate_record_deleted_during_link(path: str) -> None:
    session_id = str(uuid.uuid4())
    app = _link_app(via_agent=False, session_id=session_id)

    async def _sts(*args: Any, **kwargs: Any) -> STSResult:
        app.state._test_user_records.clear()
        return STSResult(token="tok-123")

    with patch("app.api.v1.routers.connectors.sts_exchange", new=AsyncMock(side_effect=_sts)):
        cookies = {COOKIE_NAME: sign_session_cookie(session_id, get_settings().session_secret)}
        async with await _client(app, cookies=cookies) as client:
            link = await client.post(path)

    assert link.status_code == 200
    assert app.state._test_user_records == {}
    app.state.auth_store.users.upsert.assert_not_awaited()


def _bearer_reexchange_app(*, via_agent: bool):  # type: ignore[no-untyped-def]
    from app.api.v1.dependencies import get_settings_dep
    from app.services.sts_token_exchange import STSClient

    app = _app_with_user_records({"00u-bearer": _bearer_record()})
    settings = get_settings().model_copy(update={"connector_sts_via_agent": via_agent})
    app.dependency_overrides[get_settings_dep] = lambda: settings
    delegation = MagicMock()
    delegation.connector_sts_enabled = True
    delegation.connector_sts_subject = AsyncMock(
        return_value=("dex-id-token", STSClient(client_id="dex-client", jwk={"kty": "RSA"})),
    )
    app.state.okta_agent_delegation = delegation
    app.state.okta_auth.verify_access_token.side_effect = None
    app.state.okta_auth.verify_access_token.return_value = {"uid": "00u-bearer"}
    app.state.auth_store.connector_refs.resolve_with_owner.return_value = None
    app.state.auth_store.connector_refs.resolve_tokens.return_value = {"servicenow": "tok-new"}
    return app


@pytest.mark.anyio
@pytest.mark.parametrize("via_agent", [True, False], ids=["via-agent", "legacy"])
async def test_resolve_token_reexchange_merges_only_connector_fields(via_agent: bool) -> None:
    app = _bearer_reexchange_app(via_agent=via_agent)

    async def _sts(*args: Any, **kwargs: Any) -> tuple:
        # A concurrent writer rotates the refresh token after this request read its snapshot.
        app.state._test_user_records["00u-bearer"]["refresh_token"] = "rotated-refresh"
        return {"servicenow": _status(True)}, "new-ref", {}

    with patch("app.api.v1.routers.auth.run_sts_exchange", new=AsyncMock(side_effect=_sts)):
        async with await _client(app) as client:
            response = await client.post(
                "/api/v1/auth/resolve-token",
                json={"ref_id": "old-ref", "connector_id": "servicenow"},
                headers={"Authorization": "Bearer okta-access-token"},
            )

    assert response.status_code == 200
    app.state.auth_store.users.upsert.assert_not_awaited()
    app.state.auth_store.users.merge.assert_awaited_once_with("00u-bearer", {
        "connector_statuses": {
            "servicenow": {"connected": True, "error": None, "user_info": {"name": "ServiceNow User"}},
        },
        "interaction_uris": {},
        "token_ref_id": "new-ref",
    })
    stored = app.state._test_user_records["00u-bearer"]
    assert stored["refresh_token"] == "rotated-refresh"
    assert stored["token_ref_id"] == "new-ref"


@pytest.mark.anyio
@pytest.mark.parametrize("via_agent", [True, False], ids=["via-agent", "legacy"])
async def test_resolve_token_reexchange_returns_503_when_merge_fails(via_agent: bool) -> None:
    from app.services.auth_store import UserStoreUnavailableError

    app = _bearer_reexchange_app(via_agent=via_agent)
    app.state.auth_store.users.merge = AsyncMock(side_effect=UserStoreUnavailableError("redis down"))

    sts = AsyncMock(return_value=({"servicenow": _status(True)}, "new-ref", {}))
    with patch("app.api.v1.routers.auth.run_sts_exchange", new=sts):
        async with await _client(app) as client:
            response = await client.post(
                "/api/v1/auth/resolve-token",
                json={"ref_id": "old-ref", "connector_id": "servicenow"},
                headers={"Authorization": "Bearer okta-access-token"},
            )

    assert response.status_code == 503
