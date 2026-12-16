"""Tests for GET /api/eval/feedback (BTGAI-3294).

Serves the observability Feedback tab from studio_feedback directly, replacing
the old parse_feedback_query (okta-one middleware) round-trip for that tab.
Mirrors parse_feedback_query's RBAC-scoping structurally, but applies it as a
SQL filter against studio_feedback rather than filtering an already-fetched list.

get_policy and qualifying_skill_ids are patched directly rather than
re-implemented through the full RBAC/Postgres fake chain: _feedback_read_policy
(the floor-gate dependency) is overridden outright via dependency_overrides,
since this suite is about list_feedback's own row-level scoping/filtering
logic, not about re-proving require_policy's independently-tested behavior.
"""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import eval_routes
from database import StudioFeedback, get_db
from middleware.rbac import Principal

CALLER_EMAIL = "builder@okta.com"
CALLER_ID = uuid.uuid4()


def _principal(*, is_super_admin: bool, assumed_role=None) -> Principal:
    return Principal(
        user_id=CALLER_ID,
        email=CALLER_EMAIL,
        is_super_admin=is_super_admin,
        groups=[],
        assumed_role=assumed_role,
    )


def _row(
    *,
    feedback_id=None,
    thread_id="thread-1",
    message_id="msg-1",
    helpful=True,
    routed_skill_name="Payroll",
    routed_skill_id=None,
    correct_skill_name=None,
    correct_skill_id=None,
    category=None,
    detail=None,
    submitted_by_email="someone@okta.com",
    submitted_by_user_id=None,
    created_at=None,
    question="What is my PTO balance?",
    answer="You have 10 days.",
    source_docs=None,
    run_id="run-123",
    channel="studio",
) -> StudioFeedback:
    return StudioFeedback(
        feedback_id=feedback_id or uuid.uuid4(),
        thread_id=thread_id,
        message_id=message_id,
        helpful=helpful,
        category=category if category is not None else (None if helpful else "inaccurate"),
        detail=detail,
        routed_skill_id=routed_skill_id,
        routed_skill_name=routed_skill_name,
        correct_skill_id=correct_skill_id,
        correct_skill_name=correct_skill_name,
        submitted_by_email=submitted_by_email,
        submitted_by_user_id=submitted_by_user_id or str(uuid.uuid4()),
        question=question,
        answer=answer,
        source_docs=source_docs,
        run_id=run_id,
        channel=channel,
        created_at=created_at or datetime(2026, 10, 5, 12, 0, tzinfo=timezone.utc),
        updated_at=created_at or datetime(2026, 10, 5, 12, 0, tzinfo=timezone.utc),
    )


class _FakeFeedbackSession:
    """Backs GET /api/eval/feedback's own `select(StudioFeedback)...` query.

    Row-level filtering normally applied in Postgres (date range and skill filters)
    is reproduced here in Python against `all_rows`, so this
    fake also serves as an executable spec of the handler's intended SQL semantics.
    """

    def __init__(self, all_rows: list[StudioFeedback]):
        self.all_rows = all_rows

    async def execute(self, stmt, params=None):
        compiled = stmt.compile(compile_kwargs={"literal_binds": True})
        sql = str(compiled)
        rows = list(self.all_rows)

        if "created_at >=" in sql or "created_at <" in sql:
            # Pull the two bound datetime literals in source order (ge, then lt).
            import re

            matches = re.findall(r"'([\d\-: +.]+)'", sql)
            lo = datetime.fromisoformat(matches[0].strip())
            hi = datetime.fromisoformat(matches[1].strip())
            rows = [r for r in rows if lo <= r.created_at < hi]

        if "routed_skill_name IN" in sql:
            # There may be up to two IN-clauses (owned_names, then skills); apply
            # each occurrence found as an intersecting filter.
            import re

            for in_match in re.findall(r"routed_skill_name IN \(([^)]*)\)", sql):
                allowed = {v.strip().strip("'") for v in in_match.split(",") if v.strip()}
                rows = [r for r in rows if r.routed_skill_name in allowed]

        if "routed_skill_id IN" in sql:
            import re

            for in_match in re.findall(r"routed_skill_id IN \(([^)]*)\)", sql):
                allowed = {
                    v.strip().strip("'").replace("-", "")
                    for v in in_match.split(",")
                    if v.strip()
                }
                rows = [
                    r for r in rows if str(r.routed_skill_id).replace("-", "") in allowed
                ]

        if "correct_skill_id IN" in sql:
            import re

            for in_match in re.findall(r"correct_skill_id IN \(([^)]*)\)", sql):
                allowed = {
                    v.strip().strip("'").replace("-", "")
                    for v in in_match.split(",")
                    if v.strip()
                }
                rows = [
                    r for r in rows if str(r.correct_skill_id).replace("-", "") in allowed
                ]
        if "helpful IS true" in sql:
            rows = [r for r in rows if r.helpful]
        elif "helpful IS false" in sql:
            rows = [r for r in rows if not r.helpful]
        if "category = 'misrouted'" in sql:
            rows = [r for r in rows if r.category == "misrouted"]

        rows = sorted(rows, key=lambda r: (r.created_at, r.feedback_id), reverse=True)

        result = MagicMock()
        if "count(*)" in sql:
            result.scalar_one.return_value = len(rows)
            return result

        import re

        limit_match = re.search(r"LIMIT (\d+)", sql)
        offset_match = re.search(r"OFFSET (\d+)", sql)
        offset = int(offset_match.group(1)) if offset_match else 0
        limit = int(limit_match.group(1)) if limit_match else len(rows)
        rows = rows[offset : offset + limit]
        result.scalars.return_value.all.return_value = rows
        return result


def _make_app(session: _FakeFeedbackSession, principal: Principal) -> FastAPI:
    app = FastAPI()
    app.include_router(eval_routes.router)

    async def _override_get_db():
        yield session

    async def _override_policy():
        return principal

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[eval_routes._feedback_read_policy] = _override_policy
    # The router's own default-deny floor (Depends(_authenticated), applied to every
    # route in this module) is a separate dependency instance from _feedback_read_policy
    # and must be overridden too, or an unauthenticated-caller 401 fires before the
    # route-specific policy dependency above ever runs.
    app.dependency_overrides[eval_routes._authenticated] = _override_policy
    return app


async def _get_feedback(app, params: dict):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.get("/api/eval/feedback", params=params)


PolicyRow = type("PolicyRow", (), {})


def _policy(min_role="owner", filter_by_owner=True):
    row = MagicMock()
    row.min_role = min_role
    row.filter_by_owner = filter_by_owner
    return row


@pytest.mark.asyncio
async def test_super_admin_sees_all_rows_including_submitted_by_email():
    rows = [
        _row(routed_skill_name="Payroll", submitted_by_email="alice@okta.com"),
        _row(routed_skill_name="Benefits", submitted_by_email="bob@okta.com"),
    ]
    app = _make_app(_FakeFeedbackSession(rows), _principal(is_super_admin=True))

    with (
        patch.object(eval_routes, "get_policy", AsyncMock(return_value=_policy())),
        patch.object(eval_routes, "qualifying_skill_names_by_email", AsyncMock(return_value=[])),
    ):
        resp = await _get_feedback(app, {"start_date": "2026-10-01", "end_date": "2026-10-10"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 2
    emails = {row["submitted_by_email"] for row in body["rows"]}
    assert emails == {"alice@okta.com", "bob@okta.com"}


@pytest.mark.asyncio
async def test_scoped_owner_sees_only_qualifying_skills_with_submitter_identity():
    payroll_id = uuid.uuid4()
    rows = [
        _row(
            routed_skill_name="Payroll",
            routed_skill_id=payroll_id,
            submitted_by_email="alice@okta.com",
        ),
        _row(
            routed_skill_name="Benefits",
            routed_skill_id=uuid.uuid4(),
            submitted_by_email="bob@okta.com",
        ),
    ]
    app = _make_app(_FakeFeedbackSession(rows), _principal(is_super_admin=False))

    with (
        patch.object(
            eval_routes, "get_policy", AsyncMock(return_value=_policy(filter_by_owner=True))
        ),
        patch.object(
            eval_routes,
            "qualifying_skill_ids",
            AsyncMock(return_value=[str(payroll_id)]),
        ),
    ):
        resp = await _get_feedback(app, {"start_date": "2026-10-01", "end_date": "2026-10-10"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 1
    assert body["rows"][0]["routed_skill_name"] == "Payroll"
    assert body["rows"][0]["submitted_by_email"] == "alice@okta.com"


@pytest.mark.asyncio
async def test_skills_query_param_filters_on_top_of_rbac_scoping():
    rows = [
        _row(routed_skill_name="Payroll", submitted_by_email="alice@okta.com"),
        _row(routed_skill_name="Benefits", submitted_by_email="bob@okta.com"),
    ]
    app = _make_app(_FakeFeedbackSession(rows), _principal(is_super_admin=True))

    with (
        patch.object(
            eval_routes, "get_policy", AsyncMock(return_value=_policy(filter_by_owner=False))
        ),
        patch.object(eval_routes, "qualifying_skill_names_by_email", AsyncMock(return_value=[])),
    ):
        resp = await _get_feedback(
            app,
            {
                "start_date": "2026-10-01",
                "end_date": "2026-10-10",
                "skills": ["Benefits"],
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 1
    assert body["rows"][0]["routed_skill_name"] == "Benefits"


@pytest.mark.asyncio
async def test_date_range_filtering_is_end_of_day_inclusive():
    in_range = _row(
        message_id="in-range",
        created_at=datetime(2026, 10, 10, 23, 30, tzinfo=timezone.utc),
    )
    out_of_range = _row(
        message_id="out-of-range",
        created_at=datetime(2026, 10, 11, 0, 30, tzinfo=timezone.utc),
    )
    app = _make_app(_FakeFeedbackSession([in_range, out_of_range]), _principal(is_super_admin=True))

    with (
        patch.object(eval_routes, "get_policy", AsyncMock(return_value=_policy())),
        patch.object(eval_routes, "qualifying_skill_names_by_email", AsyncMock(return_value=[])),
    ):
        resp = await _get_feedback(app, {"start_date": "2026-10-01", "end_date": "2026-10-10"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 1
    assert body["rows"][0]["message_id"] == in_range.message_id


@pytest.mark.asyncio
async def test_response_includes_question_answer_run_id_and_channel():
    row = _row(
        question="How many vacation days do I have?",
        answer="You have 12 days remaining.",
        source_docs=[{"uri": "https://wiki/pto", "title": "PTO Policy"}],
        run_id="run-abc-123",
        channel="studio",
    )
    app = _make_app(_FakeFeedbackSession([row]), _principal(is_super_admin=True))

    with (
        patch.object(eval_routes, "get_policy", AsyncMock(return_value=_policy())),
        patch.object(eval_routes, "qualifying_skill_names_by_email", AsyncMock(return_value=[])),
    ):
        resp = await _get_feedback(app, {"start_date": "2026-10-01", "end_date": "2026-10-10"})

    assert resp.status_code == 200
    body = resp.json()["rows"][0]
    assert body["question"] == "How many vacation days do I have?"
    assert body["answer"] == "You have 12 days remaining."
    assert body["source_docs"] == [{"uri": "https://wiki/pto", "title": "PTO Policy"}]
    assert body["run_id"] == "run-abc-123"
    assert body["channel"] == "studio"


@pytest.mark.asyncio
async def test_submitted_misroute_exposes_actual_and_expected_agents_to_observability():
    row = _row(
        helpful=False,
        category="misrouted",
        routed_skill_name="Benefits Advisor",
        correct_skill_name="Payroll Expert",
    )
    app = _make_app(_FakeFeedbackSession([row]), _principal(is_super_admin=True))

    with (
        patch.object(eval_routes, "get_policy", AsyncMock(return_value=_policy())),
        patch.object(eval_routes, "qualifying_skill_names_by_email", AsyncMock(return_value=[])),
    ):
        resp = await _get_feedback(app, {"start_date": "2026-10-01", "end_date": "2026-10-10"})

    assert resp.status_code == 200
    feedback = resp.json()["rows"][0]
    assert feedback["category"] == "misrouted"
    assert feedback["routed_skill_name"] == "Benefits Advisor"
    assert feedback["correct_skill_name"] == "Payroll Expert"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("time_zone_name", "expected"),
    [("PT", {"pt-start", "pt-end"}), ("UTC", {"before", "pt-start"})],
)
async def test_calendar_boundaries_respect_timezone_and_dst(time_zone_name, expected):
    rows = [
        _row(message_id="before", created_at=datetime(2026, 3, 8, 7, 59, tzinfo=timezone.utc)),
        _row(message_id="pt-start", created_at=datetime(2026, 3, 8, 8, 0, tzinfo=timezone.utc)),
        _row(message_id="pt-end", created_at=datetime(2026, 3, 9, 6, 59, tzinfo=timezone.utc)),
        _row(message_id="after", created_at=datetime(2026, 3, 9, 7, 0, tzinfo=timezone.utc)),
    ]
    app = _make_app(_FakeFeedbackSession(rows), _principal(is_super_admin=True))
    with patch.object(eval_routes, "get_policy", AsyncMock(return_value=_policy())):
        resp = await _get_feedback(
            app,
            {
                "start_date": "2026-03-08",
                "end_date": "2026-03-08",
                "time_zone": time_zone_name,
            },
        )
    assert resp.status_code == 200
    assert {row["message_id"] for row in resp.json()["rows"]} == expected


@pytest.mark.asyncio
async def test_response_contains_complete_fields_and_submitter_identity():
    routed_id, correct_id, user_id = uuid.uuid4(), uuid.uuid4(), str(uuid.uuid4())
    row = _row(
        helpful=False,
        category="misrouted",
        detail="Use payroll.",
        correct_skill_name="Payroll Expert",
        submitted_by_user_id=user_id,
    )
    row.routed_skill_id, row.correct_skill_id = routed_id, correct_id
    app = _make_app(_FakeFeedbackSession([row]), _principal(is_super_admin=False))
    with (
        patch.object(eval_routes, "get_policy", AsyncMock(return_value=_policy())),
        patch.object(
            eval_routes, "qualifying_skill_ids", AsyncMock(return_value=[str(routed_id)])
        ),
    ):
        resp = await _get_feedback(app, {"start_date": "2026-10-01", "end_date": "2026-10-10"})
    feedback = resp.json()["rows"][0]
    assert feedback["detail"] == "Use payroll."
    assert feedback["submitted_by_user_id"] == user_id
    assert feedback["submitted_by_email"] == "someone@okta.com"
    assert feedback["routed_skill_id"] == str(routed_id)
    assert feedback["correct_skill_id"] == str(correct_id)


@pytest.mark.asyncio
async def test_filters_and_total_count_are_applied_before_pagination():
    payroll_id = uuid.uuid4()
    rows = [
        _row(message_id="helpful"),
        _row(
            message_id="first",
            helpful=False,
            category="misrouted",
            correct_skill_name="Payroll Expert",
            correct_skill_id=payroll_id,
        ),
        _row(
            message_id="second",
            helpful=False,
            category="misrouted",
            correct_skill_name="Payroll Expert",
            correct_skill_id=payroll_id,
            created_at=datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc),
        ),
        _row(
            message_id="other",
            helpful=False,
            category="misrouted",
            correct_skill_name="Benefits Expert",
        ),
    ]
    app = _make_app(_FakeFeedbackSession(rows), _principal(is_super_admin=True))
    with patch.object(eval_routes, "get_policy", AsyncMock(return_value=_policy())):
        resp = await _get_feedback(
            app,
            {
                "start_date": "2026-10-01",
                "end_date": "2026-10-10",
                "feedback_type": "not_helpful",
                "misrouted_skills": [str(payroll_id)],
                "limit": 1,
                "offset": 1,
            },
        )
    assert resp.status_code == 200
    assert resp.json()["count"] == 2
    assert [row["message_id"] for row in resp.json()["rows"]] == ["first"]


@pytest.mark.asyncio
async def test_requested_skill_cannot_bypass_ownership_scope():
    payroll_id = uuid.uuid4()
    rows = [
        _row(routed_skill_name="Payroll", routed_skill_id=payroll_id),
        _row(routed_skill_name="Benefits", routed_skill_id=uuid.uuid4()),
    ]
    app = _make_app(_FakeFeedbackSession(rows), _principal(is_super_admin=False))
    with (
        patch.object(eval_routes, "get_policy", AsyncMock(return_value=_policy())),
        patch.object(
            eval_routes, "qualifying_skill_ids", AsyncMock(return_value=[str(payroll_id)])
        ),
    ):
        resp = await _get_feedback(
            app,
            {
                "start_date": "2026-10-01",
                "end_date": "2026-10-10",
                "skills": ["Benefits"],
            },
        )
    assert resp.json() == {"rows": [], "count": 0}


@pytest.mark.asyncio
async def test_invalid_date_order_and_query_enums_are_rejected():
    app = _make_app(_FakeFeedbackSession([]), _principal(is_super_admin=True))
    invalid_dates = await _get_feedback(app, {"start_date": "2026-10-11", "end_date": "2026-10-10"})
    invalid_zone = await _get_feedback(
        app, {"start_date": "2026-10-01", "end_date": "2026-10-10", "time_zone": "IST"}
    )
    assert invalid_dates.status_code == 400
    assert invalid_zone.status_code == 422
