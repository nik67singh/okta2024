"""Tests for RunRoutingEvalRequest.all_active (BTGAI-3314).

Follows test_eval_chat.py's test_eval_run_routing_start_and_status_poll pattern — full
HTTP-layer request through eval_routes.router, with AsyncSessionLocal/the background task/
job-status lookup all faked, so this exercises the real FastAPI request parsing and
eval_run_routing's own control flow rather than calling the handler function directly.

Three things carry the weight:

* **all_active resolves the active set fresh from the DB at submit time** — the resolved list
  is what reaches _launch_eval_run (asserted by inspecting what the (mocked) background
  task/EvalJob insert actually received).
* **skill_ids in the body are added to that set when all_active=True** (BTGAI-4228) — the
  dataset's own draft or staging agent stays in the run, and an already-active pick is not
  repeated.
* **an empty active-skill set 400s the same way an empty skill_ids list already does** — no
  new error message needed, this is the same failure mode from a different cause.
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


class _ScalarsResult:
    def __init__(self, rows, clone_rows=()):
        self._rows = rows
        self._clone_rows = list(clone_rows)

    def scalars(self):
        return self

    def all(self):
        return self._rows

    def fetchall(self):
        # The counterpart lookup (BTGAI-3472) reads (skill_id, source_skill_id) rows.
        return self._clone_rows


def _run_routing_app(*, active_skill_ids, clone_rows=()):
    """Builds the FastAPI app with every eval_run_routing dependency faked, including a
    get_db override whose execute() returns the given active-skill-id rows — this is the
    query eval_run_routing issues when all_active=True."""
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
        db = AsyncMock()
        db.execute = AsyncMock(return_value=_ScalarsResult(active_skill_ids, clone_rows))
        yield db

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


async def test_all_active_resolves_the_active_set_from_the_database_and_adds_the_picks():
    """BTGAI-4228: the agent a dataset tests is often a draft, so a pick that is not active is
    added to the active set rather than dropped."""
    active_ids = [uuid.uuid4(), uuid.uuid4()]
    draft_id = str(uuid.uuid4())
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app(active_skill_ids=active_ids)

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
            cookies={"okta1_session": "test-session-cookie"},
        ) as c:
            resp = await c.post(
                "/api/eval/run-routing",
                json={"skill_ids": [draft_id], "all_active": True, "dataset_id": str(uuid.uuid4())},
            )

    assert resp.status_code == 200
    assert captured["skill_ids"] == [str(sid) for sid in active_ids] + [draft_id]


async def test_all_active_does_not_repeat_a_pick_that_is_already_active():
    """An active pick is already in the pool; spelled in upper case or sent twice, it must not
    appear twice."""
    active_ids = [uuid.uuid4()]
    draft_id = str(uuid.uuid4())
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app(active_skill_ids=active_ids)

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
            cookies={"okta1_session": "test-session-cookie"},
        ) as c:
            resp = await c.post(
                "/api/eval/run-routing",
                json={
                    "skill_ids": [str(active_ids[0]).upper(), draft_id, draft_id],
                    "all_active": True,
                    "dataset_id": str(uuid.uuid4()),
                },
            )

    assert resp.status_code == 200
    assert captured["skill_ids"] == [str(active_ids[0]), draft_id]


async def test_all_active_with_no_active_skills_400s_like_an_empty_list_would():
    app, _captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app(active_skill_ids=[])

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
            cookies={"okta1_session": "test-session-cookie"},
        ) as c:
            resp = await c.post(
                "/api/eval/run-routing",
                json={"all_active": True, "dataset_id": str(uuid.uuid4())},
            )

    assert resp.status_code == 400
    assert "At least one skill_id is required" in resp.text


async def test_omitting_all_active_keeps_the_existing_explicit_skill_ids_behavior():
    """all_active defaults to False — a request that omits it entirely must behave exactly
    as before this change (explicit skill_ids, no DB lookup for active skills)."""
    explicit_ids = [str(uuid.uuid4()), str(uuid.uuid4())]
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app(active_skill_ids=[])

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
            cookies={"okta1_session": "test-session-cookie"},
        ) as c:
            resp = await c.post(
                "/api/eval/run-routing",
                json={"skill_ids": explicit_ids, "dataset_id": str(uuid.uuid4())},
            )

    assert resp.status_code == 200
    assert captured["skill_ids"] == explicit_ids


async def _post_run_routing(app, fake_session_local, noop_bg, capturing_launch, body):
    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", fake_session_local),
        patch("eval_routes._run_eval_background", noop_bg),
        patch("eval_routes._launch_eval_run", capturing_launch),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
            cookies={"okta1_session": "test-session-cookie"},
        ) as c:
            return await c.post("/api/eval/run-routing", json=body)


async def test_the_live_parent_of_a_selected_clone_does_not_reach_the_launched_pool():
    """BTGAI-3472: the exclusion happens in the route itself, before the run is launched."""
    parent, clone, other = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app(
        active_skill_ids=[], clone_rows=[(clone, parent)]
    )

    resp = await _post_run_routing(
        app, fake_session_local, noop_bg, capturing_launch,
        {"skill_ids": [str(parent), str(clone), str(other)], "dataset_id": str(uuid.uuid4())},
    )

    assert resp.status_code == 200
    assert captured["skill_ids"] == [str(clone), str(other)]


async def test_the_parent_is_also_dropped_when_the_pool_comes_from_all_active():
    parent, clone = uuid.uuid4(), uuid.uuid4()
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app(
        active_skill_ids=[parent, clone], clone_rows=[(clone, parent)]
    )

    resp = await _post_run_routing(
        app, fake_session_local, noop_bg, capturing_launch,
        {"all_active": True, "dataset_id": str(uuid.uuid4())},
    )

    assert resp.status_code == 200
    assert captured["skill_ids"] == [str(clone)]


async def test_all_active_lists_a_non_active_pick_once_however_its_id_is_spelled():
    """The same draft agent sent in lower case, upper case and without hyphens is one agent."""
    active_ids = [uuid.uuid4()]
    draft = uuid.uuid4()
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app(active_skill_ids=active_ids)

    resp = await _post_run_routing(
        app, fake_session_local, noop_bg, capturing_launch,
        {
            "all_active": True,
            "skill_ids": [str(draft), str(draft).upper(), draft.hex],
            "dataset_id": str(uuid.uuid4()),
        },
    )

    assert resp.status_code == 200
    assert captured["skill_ids"] == [str(active_ids[0]), str(draft)]


async def test_a_picked_draft_clone_replaces_its_active_parent_under_all_active():
    """BTGAI-4228 with BTGAI-3472: the dataset's draft clone joins the pool, so its live parent
    leaves it."""
    parent, other, clone = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    app, captured, fake_session_local, noop_bg, capturing_launch = _run_routing_app(
        active_skill_ids=[parent, other], clone_rows=[(clone, parent)]
    )

    resp = await _post_run_routing(
        app, fake_session_local, noop_bg, capturing_launch,
        {"all_active": True, "skill_ids": [str(clone)], "dataset_id": str(uuid.uuid4())},
    )

    assert resp.status_code == 200
    assert captured["skill_ids"] == [str(other), str(clone)]
