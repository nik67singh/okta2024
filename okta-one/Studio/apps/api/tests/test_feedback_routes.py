"""Tests for POST /api/eval/feedback (BTGAI-3415/BTGAI-3288).

Covers the validation matrix the ticket's AC spells out directly: thumbs-up
carries no category, thumbs-down requires one, "misrouted" requires a
resolvable correct_skill_id, and submitted_by_email/user_id always come from
the verified Principal rather than the request body. Also covers the
BFF-backed thread-ownership check added on review (PR #835): submission must
be rejected for a thread the caller cannot access. That check authenticates to
the BFF via the caller's okta1_session cookie, NOT a bearer token — see _assert_owns_thread's
docstring for why a bearer-token version of this check could never succeed.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import eval_routes  # noqa: E402
import middleware.rbac as rbac  # noqa: E402
from database import get_db
from middleware.rbac import Principal


def _authenticated(email: str = "builder@okta.com", user_id: uuid.UUID = None):
    return patch.object(
        rbac,
        "resolve_principal",
        AsyncMock(
            return_value=Principal(
                user_id=user_id or uuid.uuid4(), email=email, is_super_admin=False, groups=[]
            )
        ),
    )


def _owns_thread_client() -> MagicMock:
    """Fakes the BFF's GET /threads/{id}/history returning 200 — the caller may
    act on this thread. _assert_owns_thread only checks the status code, not
    the body, so an empty history is enough."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"messages": []}

    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    client.get = AsyncMock(return_value=resp)
    return client


def _does_not_own_thread_client(status_code: int = 404) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = "not found"

    client = MagicMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    client.get = AsyncMock(return_value=resp)
    return client


def _with_okta_one_session(cookie: str = "session-cookie"):
    """The caller's okta1_session cookie, relayed by the generic /api/studio
    proxy (see _extract_okta_one_session's docstring) — the credential
    _assert_owns_thread now authenticates to the BFF with."""
    return patch.object(eval_routes, "_extract_okta_one_session", return_value=cookie)


class _FakeSkillDB:
    """Dispatches select(Skill).where(Skill.skill_id == X) against a fixed
    {skill_id: skill_name} map (keys are uuid.UUID, matching what the route
    now binds after PR #835's review fix); everything else (add/commit/
    refresh) is a no-op, with the added row's feedback_id/created_at
    populated on refresh so the route's response body has real values.
    """

    def __init__(self, skills: dict):
        self._skills = skills
        self.added_rows = []

    async def execute(self, stmt, params=None):
        compiled = stmt.compile(compile_kwargs={"literal_binds": False})
        bound = compiled.params or {}
        skill_id = next((v for k, v in bound.items() if k.startswith("skill_id")), None)

        result = MagicMock()
        skill_name = self._skills.get(skill_id)
        if skill_name is not None:
            skill_obj = MagicMock()
            skill_obj.skill_id = skill_id
            skill_obj.skill_name = skill_name
            result.scalar_one_or_none.return_value = skill_obj
        else:
            result.scalar_one_or_none.return_value = None
        return result

    def add(self, row):
        self.added_rows.append(row)

    async def commit(self):
        pass

    async def refresh(self, row):
        if row.feedback_id is None:
            row.feedback_id = uuid.uuid4()
        if row.created_at is None:
            row.created_at = datetime.now(timezone.utc)


def _make_app(skills: dict) -> tuple:
    app = FastAPI()
    app.include_router(eval_routes.router)
    db = _FakeSkillDB(skills)

    async def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    return app, db


async def _post_feedback(app, payload, thread_id: str = None):
    payload = {"thread_id": thread_id or str(uuid.uuid4()), **payload}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        return await c.post("/api/eval/feedback", json=payload)


# ---------------------------------------------------------------------------
# Thread ownership is checked before anything is written (PR #835 review fix)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_submission_is_rejected_for_a_thread_the_caller_does_not_own():
    app, db = _make_app({})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_does_not_own_thread_client(404)),
    ):
        resp = await _post_feedback(app, {"message_id": "m1", "helpful": True})

    assert resp.status_code == 404
    assert db.added_rows == []


@pytest.mark.asyncio
async def test_submission_is_rejected_when_the_bff_says_unauthorized():
    app, db = _make_app({})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_does_not_own_thread_client(403)),
    ):
        resp = await _post_feedback(app, {"message_id": "m1", "helpful": True})

    assert resp.status_code == 403
    assert db.added_rows == []


@pytest.mark.asyncio
async def test_submission_requires_an_okta_one_session():
    """No okta1_session cookie ⇒ 428, not a BFF call that can only 401 — same
    signal run-routing/rerun use for "no okta-one session yet"."""
    app, db = _make_app({})
    mock_client_ctor = MagicMock()
    with (
        _authenticated(),
        _with_okta_one_session(cookie=None),
        patch("eval_routes.httpx.AsyncClient", mock_client_ctor),
    ):
        resp = await _post_feedback(app, {"message_id": "m1", "helpful": True})

    assert resp.status_code == 428
    assert db.added_rows == []
    mock_client_ctor.assert_not_called()


@pytest.mark.asyncio
async def test_submission_fails_clearly_when_langgraph_eval_url_is_unconfigured():
    app, db = _make_app({})
    with _authenticated(), _with_okta_one_session(), patch("eval_routes.LANGGRAPH_EVAL_URL", None):
        resp = await _post_feedback(app, {"message_id": "m1", "helpful": True})

    assert resp.status_code == 500
    assert db.added_rows == []


@pytest.mark.asyncio
async def test_a_malformed_thread_id_is_rejected_before_any_bff_call():
    app, _db = _make_app({})
    mock_client_ctor = MagicMock()
    with _authenticated(), _with_okta_one_session(), patch("eval_routes.httpx.AsyncClient", mock_client_ctor):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.post(
                "/api/eval/feedback",
                json={"thread_id": "not-a-uuid", "message_id": "m1", "helpful": True},
            )

    assert resp.status_code == 400
    mock_client_ctor.assert_not_called()


# ---------------------------------------------------------------------------
# Validation matrix (thread ownership passes in every test below)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_thumbs_up_with_no_category_succeeds():
    app, db = _make_app({})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(app, {"message_id": "m1", "helpful": True})

    assert resp.status_code == 200
    assert len(db.added_rows) == 1
    row = db.added_rows[0]
    assert row.helpful is True
    assert row.category is None


@pytest.mark.asyncio
async def test_thumbs_up_with_a_category_is_rejected():
    """A thumbs-up popover never opens per the ticket's own AC — a category
    alongside helpful=True is an invalid combination, not silently accepted."""
    app, _db = _make_app({})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app, {"message_id": "m1", "helpful": True, "category": "inaccurate"}
        )

    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_thumbs_down_with_no_category_is_rejected():
    app, _db = _make_app({})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(app, {"message_id": "m1", "helpful": False})

    assert resp.status_code == 400


@pytest.mark.parametrize("category", ["inaccurate", "missing_content", "slow_or_buggy"])
@pytest.mark.asyncio
async def test_thumbs_down_with_a_non_misrouted_category_succeeds(category):
    app, db = _make_app({})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app,
            {
                "message_id": "m1",
                "helpful": False,
                "category": category,
                "detail": "not quite right",
            },
        )

    assert resp.status_code == 200
    row = db.added_rows[0]
    assert row.category == category
    assert row.detail == "not quite right"
    assert row.correct_skill_id is None


@pytest.mark.asyncio
async def test_misrouted_without_correct_skill_id_is_rejected():
    app, _db = _make_app({})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app,
            {
                "message_id": "m1",
                "helpful": False,
                "category": "misrouted",
                "routed_skill_id": str(uuid.uuid4()),
            },
        )

    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_misrouted_without_routed_skill_id_succeeds():
    correct_id = uuid.uuid4()
    app, db = _make_app({correct_id: "Payroll Expert"})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app,
            {
                "message_id": "m1",
                "helpful": False,
                "category": "misrouted",
                "correct_skill_id": str(correct_id),
            },
        )

    assert resp.status_code == 200
    assert len(db.added_rows) == 1
    row = db.added_rows[0]
    assert row.routed_skill_id is None
    assert row.routed_skill_name is None
    assert row.correct_skill_id == correct_id
    assert row.correct_skill_name == "Payroll Expert"


@pytest.mark.asyncio
async def test_misrouted_with_a_malformed_correct_skill_id_is_rejected():
    app, _db = _make_app({})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app,
            {
                "message_id": "m1",
                "helpful": False,
                "category": "misrouted",
                "routed_skill_id": str(uuid.uuid4()),
                "correct_skill_id": "not-a-uuid",
            },
        )

    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_misrouted_with_an_unresolvable_correct_skill_id_returns_404():
    app, _db = _make_app({})
    bogus_id = str(uuid.uuid4())
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app,
            {
                "message_id": "m1",
                "helpful": False,
                "category": "misrouted",
                "routed_skill_id": str(uuid.uuid4()),
                "correct_skill_id": bogus_id,
            },
        )

    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_misrouted_with_a_valid_correct_skill_id_resolves_and_stores_both():
    correct_id = uuid.uuid4()
    routed_id = uuid.uuid4()
    app, db = _make_app({correct_id: "Payroll Expert", routed_id: "Benefits Expert"})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app,
            {
                "message_id": "m1",
                "helpful": False,
                "category": "misrouted",
                "correct_skill_id": str(correct_id),
                "routed_skill_id": str(routed_id),
            },
        )

    assert resp.status_code == 200
    row = db.added_rows[0]
    assert row.correct_skill_id == correct_id
    assert isinstance(row.correct_skill_id, uuid.UUID)
    assert row.correct_skill_name == "Payroll Expert"
    assert row.routed_skill_id == routed_id
    assert row.routed_skill_name == "Benefits Expert"


@pytest.mark.asyncio
async def test_misrouted_with_same_routed_and_expected_skill_is_rejected():
    skill_id = uuid.uuid4()
    app, db = _make_app({skill_id: "Payroll Expert"})
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app,
            {
                "message_id": "m1",
                "helpful": False,
                "category": "misrouted",
                "routed_skill_id": str(skill_id),
                "correct_skill_id": str(skill_id),
            },
        )

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Expected agent must be different from the routed agent"
    assert db.added_rows == []


@pytest.mark.asyncio
async def test_a_stale_routed_skill_id_does_not_block_submission():
    """routed_skill_id is best-effort context, not a validated field — an
    already-deleted skill shouldn't 404 an otherwise-valid submission."""
    correct_id = uuid.uuid4()
    stale_routed_id = uuid.uuid4()
    app, db = _make_app({correct_id: "Payroll Expert"})  # stale_routed_id absent
    with (
        _authenticated(),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app,
            {
                "message_id": "m1",
                "helpful": False,
                "category": "misrouted",
                "correct_skill_id": str(correct_id),
                "routed_skill_id": str(stale_routed_id),
            },
        )

    assert resp.status_code == 200
    row = db.added_rows[0]
    assert row.routed_skill_id == stale_routed_id
    assert row.routed_skill_name is None


# ---------------------------------------------------------------------------
# Identity always comes from the verified Principal
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_email_and_user_id_come_from_the_principal_not_the_request_body():
    app, db = _make_app({})
    fixed_user_id = uuid.uuid4()
    with (
        _authenticated(email="real-caller@okta.com", user_id=fixed_user_id),
        _with_okta_one_session(),
        patch("eval_routes.httpx.AsyncClient", return_value=_owns_thread_client()),
    ):
        resp = await _post_feedback(
            app,
            {
                "message_id": "m1",
                "helpful": True,
                # No email/user_id field exists on the request schema to spoof —
                # asserting the stored row reflects the principal regardless.
            },
        )

    assert resp.status_code == 200
    row = db.added_rows[0]
    assert row.submitted_by_email == "real-caller@okta.com"
    assert row.submitted_by_user_id == str(fixed_user_id)


def test_submit_feedback_request_has_no_email_or_user_id_field():
    """Guards the "never from client input" contract structurally: even if a
    caller adds an email field to the JSON body, there is no schema field for
    it to bind to."""
    fields = eval_routes.SubmitFeedbackRequest.model_fields
    assert "email" not in fields
    assert "user_id" not in fields
    assert "submitted_by_email" not in fields
    assert "submitted_by_user_id" not in fields
