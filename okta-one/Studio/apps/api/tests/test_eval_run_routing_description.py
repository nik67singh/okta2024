"""Tests for RunRoutingEvalRequest.description (BTGAI-3419).

Follows test_eval_run_routing_all_active.py's pattern — full HTTP-layer request through
eval_routes.router, with AsyncSessionLocal/the background task/_launch_eval_run all faked, so
this exercises the real FastAPI request parsing (including the field_validator) rather than
calling the handler function directly.

Four things carry the weight:

* **Trimming**: leading/trailing whitespace is stripped before it reaches _launch_eval_run.
* **Empty/whitespace-only is normalized to None**, not stored as "".
* **Length cap applies AFTER trimming, not before** — a value that's over 1000 raw characters
  but <=1000 after stripping whitespace must be accepted, not rejected on the raw length.
* **Omitting the field entirely** keeps existing callers working — description reaches
  _launch_eval_run as None, same as before this field existed.
"""
import uuid
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import eval_routes
import middleware.rbac as rbac
from database import get_db
from middleware.rbac import Principal


def _authenticated_super_admin():
    return patch.object(
        rbac,
        "resolve_principal",
        AsyncMock(return_value=Principal(user_id=uuid.uuid4(), email="test@okta.com", is_super_admin=True, groups=[])),
    )


def _db_without_clones(spec=None):
    """A fake session whose queries find no clone rows, so the counterpart lookup
    (BTGAI-3472) leaves the pool unchanged."""
    db = AsyncMock(spec=spec) if spec else AsyncMock()
    result = MagicMock()
    result.fetchall.return_value = []
    db.execute = AsyncMock(return_value=result)
    return db


def _run_routing_app():
    captured_launch_kwargs = {}

    mock_session_local_db = AsyncMock()
    mock_session_local_db.add = MagicMock()
    mock_session_local_db.commit = AsyncMock()

    @asynccontextmanager
    async def _fake_session_local():
        yield mock_session_local_db

    async def _noop_eval_bg(*_args, **_kwargs):
        pass

    async def _capturing_launch_eval_run(**kwargs):
        captured_launch_kwargs.update(kwargs)
        return str(uuid.uuid4())

    async def _override_get_db():
        yield _db_without_clones()

    app = FastAPI()
    app.include_router(eval_routes.router)
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[eval_routes._eval_run_policy] = lambda: Principal(
        user_id=uuid.uuid4(),
        email="test@okta.com",
        is_super_admin=True,
        groups=[],
    )

    return app, captured_launch_kwargs, _fake_session_local, _noop_eval_bg, _capturing_launch_eval_run


async def _post_run_routing(app, body: dict):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test",
        cookies={"okta1_session": "test-session-cookie"},
    ) as c:
        return await c.post("/api/eval/run-routing", json=body)


def _base_body(**overrides) -> dict:
    body = {"skill_ids": [str(uuid.uuid4())], "dataset_id": str(uuid.uuid4())}
    body.update(overrides)
    return body


async def test_description_is_trimmed_before_reaching_launch_eval_run():
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app()

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        resp = await _post_run_routing(app, _base_body(description="  a sanity check run  "))

    assert resp.status_code == 200
    assert captured["description"] == "a sanity check run"
    assert resp.json()["description"] == "a sanity check run"


async def test_whitespace_only_description_is_normalized_to_none():
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app()

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        resp = await _post_run_routing(app, _base_body(description="    "))

    assert resp.status_code == 200
    assert captured["description"] is None


async def test_empty_string_description_is_normalized_to_none():
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app()

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        resp = await _post_run_routing(app, _base_body(description=""))

    assert resp.status_code == 200
    assert captured["description"] is None


async def test_omitting_description_keeps_existing_callers_working():
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app()

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        resp = await _post_run_routing(app, _base_body())  # no description key at all

    assert resp.status_code == 200
    assert captured["description"] is None


async def test_a_description_at_exactly_the_cap_after_trimming_is_accepted():
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app()
    exactly_1000 = "a" * 1000

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        resp = await _post_run_routing(app, _base_body(description=exactly_1000))

    assert resp.status_code == 200
    assert captured["description"] == exactly_1000


async def test_a_description_over_the_cap_after_trimming_is_rejected_with_a_clear_error():
    app, _captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app()
    over_1000 = "a" * 1001

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        resp = await _post_run_routing(app, _base_body(description=over_1000))

    assert resp.status_code == 422
    assert "1000 characters" in resp.text


async def test_a_description_over_the_cap_only_because_of_padding_whitespace_is_accepted():
    """The ticket's own AC: the cap applies AFTER trimming, not before. 1010 raw characters
    (1000 real chars + 10 chars of surrounding whitespace) must be accepted, since the
    trimmed value is exactly at the cap, not over it."""
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app()
    padded = "  " * 5 + "a" * 1000 + "  " * 5  # 1000 real chars, padded past 1000 raw chars

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        resp = await _post_run_routing(app, _base_body(description=padded))

    assert resp.status_code == 200
    assert captured["description"] == "a" * 1000


async def test_a_normal_description_persists_through_to_the_new_evaljob_via_the_real_launch_eval_run():
    """Not just that /run-routing PASSES description through to _launch_eval_run (asserted
    above via a capturing fake) -- confirm _launch_eval_run itself actually writes it onto
    the EvalJob it constructs, exercising the real function rather than a stand-in."""
    from contextlib import asynccontextmanager as _actx

    from types import SimpleNamespace

    mock_db = AsyncMock()
    added_rows = []

    async def _execute(stmt, *_args, **_kwargs):
        # The launcher inserts with a Core INSERT; record the row it would write.
        if getattr(stmt, "is_insert", False):
            values = {col.key: bind.value for col, bind in stmt._values.items()}
            added_rows.append(SimpleNamespace(**values))
        return MagicMock()

    mock_db.execute = _execute
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.rollback = AsyncMock()

    @_actx
    async def _fake_session_local():
        yield mock_db

    with (
        patch("eval_routes.AsyncSessionLocal", _fake_session_local),
        patch("eval_routes._acquire_dataset_lock", AsyncMock(return_value=True)),
        patch("eval_routes.asyncio.create_task", MagicMock()),
        patch("eval_routes._fetch_dataset_name", AsyncMock(return_value="ds")),
        patch("eval_routes._audit", MagicMock()),
    ):
        await eval_routes._launch_eval_run(
            skill_ids=[str(uuid.uuid4())],
            dataset_id=str(uuid.uuid4()),
            eval_type="routing_quality",
            okta_one_session="session-cookie",
            created_by="alice@okta.com",
            description="a real persisted note",
        )

    assert len(added_rows) == 1
    assert added_rows[0].description == "a real persisted note"
