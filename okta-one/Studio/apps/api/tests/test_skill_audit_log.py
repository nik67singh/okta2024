"""Tests for the DB-backed skill audit trail (BTGAI-3870).

Covers the diff helpers and staging in skills/audit_log.py, and GET /api/skills/audit-log. The
route test fakes the session and checks the SQL it issues, the same way
test_feedback_list_route.py does, rather than standing up Postgres.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import skills.audit_log as audit_log
import skills.routes as skill_routes
from database import SkillAuditLog, get_db
from middleware.rbac import Principal
from tests.sqlcapture import render

SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
ADMIN = Principal(
    user_id=uuid.uuid4(),
    email="admin@okta.com",
    is_super_admin=True,
    groups=[],
    assumed_role=None,
)


# ── helpers ──────────────────────────────────────────────────────────────


def test_diff_from_old_new_renames_keys_and_drops_unchanged():
    diff = audit_log.diff_from_old_new(
        {
            "skill_name": {"old": "a", "new": "b"},
            "status": {"old": "draft", "new": "draft"},
            "system_prompt": {"changed": True},
        }
    )
    assert diff == {
        "skill_name": {"from": "a", "to": "b"},
        "system_prompt": {"changed": True},
    }


def test_owner_diff_is_empty_when_nothing_changed():
    assert audit_log.owner_diff([], []) == {}
    assert audit_log.owner_diff(["a@okta.com"], []) == {
        "owners": {"added": ["a@okta.com"], "removed": []}
    }


def test_record_skill_change_stages_without_committing():
    db = MagicMock()
    with patch.object(audit_log, "get_context_value", return_value="req-1"):
        audit_log.record_skill_change(
            db,
            SKILL_ID,
            "skill.update",
            "owner@okta.com",
            {"collection_id": {"from": None, "to": uuid.UUID(int=1)}},
        )

    [row] = [call.args[0] for call in db.add.call_args_list]
    assert isinstance(row, SkillAuditLog)
    assert row.skill_id == SKILL_ID
    assert row.action == "skill.update"
    assert row.changed_by == "owner@okta.com"
    assert row.request_id == "req-1"
    # Non-JSON values (UUIDs, datetimes) are stored as strings instead of failing the insert.
    assert row.changes == {"collection_id": {"from": None, "to": str(uuid.UUID(int=1))}}
    db.commit.assert_not_called()


def test_prompt_and_utterance_markers_hold_no_content():
    assert audit_log.PROMPT_CHANGED == {"changed": True}
    assert audit_log.UTTERANCES_CHANGED == {"utterances": {"changed": True}}


# ── GET /api/skills/audit-log ────────────────────────────────────────────


def _entry(audit_id, *, action="skill.update", changed_by="owner@okta.com"):
    return SkillAuditLog(
        audit_id=audit_id,
        skill_id=SKILL_ID,
        action=action,
        changed_by=changed_by,
        changed_at=datetime(2026, 10, 20, 12, 0, tzinfo=timezone.utc),
        changes={"status": {"from": "draft", "to": "pending"}},
        request_id=f"req-{audit_id}",
    )


class _FakeAuditSession:
    def __init__(self, rows):
        self.rows = rows
        self.sql = []
        self.params = []

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)
        self.sql.append(sql)
        self.params.append(bound)
        result = MagicMock()
        result.all.return_value = self.rows
        return result


def _make_app(session):
    app = FastAPI()
    app.include_router(skill_routes.router)

    async def _override_get_db():
        yield session

    async def _override_principal():
        return ADMIN

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[skill_routes._authenticated] = _override_principal
    app.dependency_overrides[skill_routes._super_admin] = _override_principal
    return app


async def _get(app, params=None):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.get("/api/skills/audit-log", params=params or {})


@pytest.mark.asyncio
async def test_lists_newest_first_with_skill_name():
    session = _FakeAuditSession([(_entry(2), "Payroll"), (_entry(1), None)])
    resp = await _get(_make_app(session))

    assert resp.status_code == 200
    body = resp.json()
    assert [item["audit_id"] for item in body["items"]] == [2, 1]
    assert body["items"][0]["skill_name"] == "Payroll"
    # A row whose skill no longer resolves still lists, without a name.
    assert body["items"][1]["skill_name"] is None
    assert body["items"][0]["changes"] == {"status": {"from": "draft", "to": "pending"}}
    assert body["next_cursor"] is None
    [sql] = session.sql
    assert "ORDER BY skill_audit_log.audit_id DESC" in sql
    assert "LEFT OUTER JOIN skill" in sql


@pytest.mark.asyncio
async def test_next_cursor_set_when_more_rows_exist():
    # limit=2 fetches 3: the extra row only signals that another page exists.
    session = _FakeAuditSession([(_entry(9), "A"), (_entry(8), "A"), (_entry(7), "A")])
    resp = await _get(_make_app(session), {"limit": 2})

    body = resp.json()
    assert [item["audit_id"] for item in body["items"]] == [9, 8]
    assert body["next_cursor"] == 8


@pytest.mark.asyncio
async def test_filters_are_applied_in_sql():
    session = _FakeAuditSession([])
    resp = await _get(
        _make_app(session),
        {
            "skill_id": str(SKILL_ID),
            "changed_by": " Owner@Okta.com ",
            "action": "skill.activate",
            "from": "2026-10-01T00:00:00Z",
            "to": "2026-10-02T00:00:00Z",
            "before": 50,
        },
    )

    assert resp.status_code == 200
    [sql] = session.sql
    [params] = session.params
    assert "skill_audit_log.skill_id =" in sql
    assert "lower(skill_audit_log.changed_by) =" in sql
    assert "skill_audit_log.action =" in sql
    assert "skill_audit_log.changed_at >=" in sql
    assert "skill_audit_log.changed_at <" in sql
    assert "skill_audit_log.audit_id <" in sql
    bound = list(params.values())
    assert SKILL_ID in bound
    # The email filter is trimmed and lower-cased before it is compared.
    assert "owner@okta.com" in bound
    assert "skill.activate" in bound
    assert 50 in bound


@pytest.mark.asyncio
async def test_rejects_bad_skill_id():
    resp = await _get(_make_app(_FakeAuditSession([])), {"skill_id": "nope"})
    assert resp.status_code == 422
