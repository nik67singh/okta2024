"""
Integration tests for Test Tab core functionality — pre-merge CI gate.

These tests verify that the critical flows work end-to-end through the
FastAPI HTTP layer without requiring any live external services.  All external
dependencies (LangGraph SDK, database sessions) are replaced with AsyncMocks.

Eval run-routing start + status poll
    POST /api/eval/run-routing → returns eval_id immediately (background task
    is a no-op in tests).
    GET /api/eval/status/{eval_id} → returns the current job state.
"""
import uuid
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

# conftest.py has already set USE_LOCAL_DB=1 and other required env vars
# before this module is imported, so these imports succeed without AWS creds.
import eval_routes  # noqa: E402
import middleware.rbac as rbac  # noqa: E402
from database import get_db
from middleware.rbac import Principal


def _db_without_clones(spec=None):
    """A fake session whose queries find no clone rows, so the counterpart lookup
    (BTGAI-3472) leaves the pool unchanged."""
    db = AsyncMock(spec=spec) if spec else AsyncMock()
    result = MagicMock()
    result.fetchall.return_value = []
    db.execute = AsyncMock(return_value=result)
    return db


def _authenticated_super_admin():
    """Every route here runs behind RBAC; resolve_principal is mocked once so the guards see
    a real, privileged caller regardless of which one a given route wires up.
    """
    return patch.object(
        rbac,
        "resolve_principal",
        AsyncMock(return_value=Principal(user_id=uuid.uuid4(), email="test@okta.com", is_super_admin=True, groups=[])),
    )


def _allow_policy_dependencies(app: FastAPI) -> None:
    principal = Principal(
        user_id=uuid.uuid4(),
        email="test@okta.com",
        is_super_admin=True,
        groups=[],
    )
    app.dependency_overrides[eval_routes._eval_run_policy] = lambda: principal
    app.dependency_overrides[eval_routes._eval_diagnostics_policy] = lambda: principal


# ---------------------------------------------------------------------------
# Shared test helpers
# ---------------------------------------------------------------------------

def _skill_db_override(skills: dict) -> callable:
    """
    Return a FastAPI dependency override for get_db.

    skills: {skill_id: skill_name} — DB will return a mock Skill for each sid
    in the order they are called (matches the loop in eval_skill_chat).
    """
    session = AsyncMock(spec=AsyncSession)

    result_list = []
    for sid, name in skills.items():
        mock_skill = MagicMock()
        mock_skill.skill_id = sid
        mock_skill.skill_name = name
        r = MagicMock()
        r.scalar_one_or_none.return_value = mock_skill
        result_list.append(r)

    # side_effect with a list: first call → result_list[0], second → [1], …
    session.execute = AsyncMock(side_effect=result_list)

    async def _override():
        yield session

    return _override


def _make_app(skills: dict) -> FastAPI:
    app = FastAPI()
    app.include_router(eval_routes.router)
    app.dependency_overrides[get_db] = _skill_db_override(skills)
    _allow_policy_dependencies(app)
    return app


# ---------------------------------------------------------------------------
# Scenario 3 — Eval run-routing start + status poll
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_eval_run_routing_start_and_status_poll():
    """
    POST /api/eval/run-routing returns eval_id and status="running" immediately.
    GET /api/eval/status/{eval_id} reflects the running job state.

    The background evaluation task and all DB writes are mocked so this test
    runs without a database or LangSmith instance.
    """
    skill_ids = [str(uuid.uuid4()), str(uuid.uuid4())]
    dataset_id = str(uuid.uuid4())

    # Mock the DB session used by eval_run_routing to persist the EvalJob
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()

    @asynccontextmanager
    async def _fake_session_local():
        yield mock_db

    # Replace the background eval coroutine with a no-op
    async def _noop_eval_bg(*_args, **_kwargs):
        pass

    # Synthetic job state returned by the status endpoint
    def _fake_get_job(eval_id: str) -> dict:
        return {
            "eval_id": eval_id,
            "status": "running",
            "skill_ids": skill_ids,
            "skill_names": [],
            "dataset_id": dataset_id,
            "total": 3,
            "completed": 0,
            "correct": 0,
            "accuracy_pct": 0.0,
            "avg_correctness": None,
            "avg_hallucination": None,
            "results": [],
            "experiment_id": None,
            "error": None,
        }

    async def _override_get_db():
        yield _db_without_clones(AsyncSession)

    app = FastAPI()
    app.include_router(eval_routes.router)
    app.dependency_overrides[get_db] = _override_get_db
    _allow_policy_dependencies(app)

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", _fake_session_local),
        patch("eval_routes._run_eval_background", _noop_eval_bg),
        patch("eval_routes._get_eval_job", AsyncMock(side_effect=_fake_get_job)),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={"okta1_session": "test-session-cookie"},
        ) as c:
            # Start the eval
            start_resp = await c.post(
                "/api/eval/run-routing",
                json={"skill_ids": skill_ids, "dataset_id": dataset_id},
            )
            assert start_resp.status_code == 200
            start_data = start_resp.json()
            assert "eval_id" in start_data
            assert start_data["status"] == "running"

            eval_id = start_data["eval_id"]

            # Poll status — should reflect the mocked running state
            status_resp = await c.get(f"/api/eval/status/{eval_id}")
            assert status_resp.status_code == 200
            status_data = status_resp.json()
            assert status_data["status"] == "running"
            assert status_data["total"] == 3
            assert status_data["eval_id"] == eval_id


@pytest.mark.asyncio
async def test_eval_run_routing_requires_an_okta_one_session():
    """No okta1_session cookie ⇒ 428, not a job that will 401 on every BFF call.

    Mirrors the signal apps/web/src/app/api/okta-one/[...path]/route.ts uses for
    the same "no okta-one session yet" condition.
    """
    skill_ids = [str(uuid.uuid4())]
    dataset_id = str(uuid.uuid4())

    app = FastAPI()
    app.include_router(eval_routes.router)
    _allow_policy_dependencies(app)

    async def _override_get_db():
        yield _db_without_clones(AsyncSession)

    app.dependency_overrides[get_db] = _override_get_db

    with _authenticated_super_admin():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.post(
                "/api/eval/run-routing",
                json={"skill_ids": skill_ids, "dataset_id": dataset_id},
            )

    assert resp.status_code == 428


@pytest.mark.asyncio
async def test_eval_run_routing_forwards_the_okta_one_session_cookie_to_the_background_job():
    """The eval background job authenticates to the BFF via the caller's own
    okta-one session cookie — not any Studio-issued token, which the BFF's
    bearer adapter would reject outright.
    """
    skill_ids = [str(uuid.uuid4())]
    dataset_id = str(uuid.uuid4())

    async def _noop():
        pass

    # A MagicMock (not an AsyncMock) so the call — and its arguments — are
    # recorded synchronously, before asyncio.create_task ever schedules the
    # coroutine it returns. What matters here is what eval_run_routing passed
    # in, not whether the background job actually ran.
    mock_eval_bg = MagicMock(side_effect=lambda *a, **k: _noop())

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()

    @asynccontextmanager
    async def _fake_session_local():
        yield mock_db

    app = FastAPI()
    app.include_router(eval_routes.router)
    _allow_policy_dependencies(app)

    async def _override_get_db():
        yield _db_without_clones(AsyncSession)

    app.dependency_overrides[get_db] = _override_get_db

    with (
        _authenticated_super_admin(),
        patch("eval_routes.AsyncSessionLocal", _fake_session_local),
        patch("eval_routes._run_eval_background", mock_eval_bg),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={"okta1_session": "the-real-session-cookie"},
        ) as c:
            resp = await c.post(
                "/api/eval/run-routing",
                json={"skill_ids": skill_ids, "dataset_id": dataset_id},
            )

    assert resp.status_code == 200
    assert mock_eval_bg.call_args.args[3] == "the-real-session-cookie"
