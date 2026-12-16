"""Tests that a `skill:read` policy with `filter_by_owner=true` actually restricts reads.

Before this fix, `_skill_read_policy` had no `entity_type`/`path_param`, so require_policy()
never resolved a target for GET /api/skills/{skill_id}, and GET /api/skills applied no
filtering of its own — a filter_by_owner=true policy silently returned everything to anyone
who satisfied the floor's min_role on ANY skill, not just the skill(s) they qualify for.

Two separate fixes, tested separately:

* GET /api/skills/{skill_id} now depends on `_skill_read_policy_target`, so require_policy()
  resolves the path skill_id and denies a caller whose qualifying role doesn't apply to THAT
  skill — same mechanism `_skill_edit_policy` already used for PUT.
* GET /api/skills has no path skill_id to resolve a target against, so `get_all_skills`
  fetches the policy itself and filters the already-fetched rows down to
  `qualifying_skill_ids()`'s answer, mirroring `parse_feedback_query`'s collection-level
  scoping for `feedback:read`.
"""
import uuid
from collections import namedtuple
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import middleware.rbac as rbac
import skills.routes as routes
from database import Skill
from middleware.rbac import Principal
from tests.sqlcapture import render

PolicyRow = namedtuple("PolicyRow", ["min_role", "filter_by_owner"])

CALLER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
CALLER_EMAIL = "builder@okta.com"
OWNED_SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_SKILL_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
CREATED_AT = datetime(2026, 9, 17, 9, 30, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clear_cache():
    rbac._user_cache.clear()
    yield
    rbac._user_cache.clear()


def _skill(skill_id, name):
    return Skill(
        skill_id=skill_id,
        skill_name=name,
        skill_description="desc",
        created_at=CREATED_AT,
        updated_at=CREATED_AT,
        created_by="author@okta.com",
        last_updated_by="editor@okta.com",
    )


class _Result:
    def __init__(self, rows):
        self.rows = rows

    def scalar(self):
        return self.rows[0] if self.rows else None

    def scalar_one_or_none(self):
        return self.rows[0] if self.rows else None

    def one_or_none(self):
        return self.rows[0] if self.rows else None

    def scalars(self):
        return self

    def all(self):
        return self.rows

    def fetchall(self):
        return self.rows


class _CollectionSession:
    """Backs GET /api/skills: a two-skill catalog (one owned, one not) plus a
    filter_by_owner policy row and qualifying_skill_ids' own query."""

    def __init__(self, *, filter_by_owner, min_role="owner"):
        self.filter_by_owner = filter_by_owner
        self.min_role = min_role
        self.skills = [_skill(OWNED_SKILL_ID, "Owned Agent"), _skill(OTHER_SKILL_ID, "Other Agent")]

    async def execute(self, stmt, params=None):
        sql, params = render(stmt, params)
        if "FROM skill LEFT OUTER JOIN" in sql:
            return _Result([(s, None) for s in self.skills])
        if "FROM skill_tool_config " in sql or "FROM agent_tools " in sql:
            return _Result([])
        if "FROM skill_utterance" in sql:
            return _Result([])
        if "FROM studio_rbac_policy" in sql:
            return _Result([PolicyRow(self.min_role, self.filter_by_owner)])
        if "FROM studio_role_assignment AS ra" in sql:
            # active_owners_by_entity's owner-table enrichment — irrelevant to this test.
            return _Result([])
        if "JOIN studio_role_assignment" in sql:
            # qualifying_skill_ids' scoped-role join: only the owned skill qualifies.
            return _Result([(OWNED_SKILL_ID,)])
        raise AssertionError(f"unexpected SQL: {sql[:160]}")


def _principal():
    return Principal(user_id=CALLER_ID, email=CALLER_EMAIL, is_super_admin=False, groups=[])


async def _call_get_all_skills(session):
    return await routes.get_all_skills(
        search=None,
        status=None,
        category_id=None,
        limit=None,
        offset=0,
        db=session,
        principal=_principal(),
    )


async def test_collection_read_is_unfiltered_when_policy_has_filter_by_owner_false():
    session = _CollectionSession(filter_by_owner=False)

    result = await _call_get_all_skills(session)

    assert {r.skill_id for r in result} == {str(OWNED_SKILL_ID), str(OTHER_SKILL_ID)}


async def test_collection_read_is_restricted_to_qualifying_skills_when_filter_by_owner_true():
    session = _CollectionSession(filter_by_owner=True)

    result = await _call_get_all_skills(session)

    assert [r.skill_id for r in result] == [str(OWNED_SKILL_ID)]


async def test_collection_read_returns_empty_list_not_an_error_when_nothing_qualifies():
    class _NothingQualifiesSession(_CollectionSession):
        async def execute(self, stmt, params=None):
            sql, params = render(stmt, params)
            if "JOIN studio_role_assignment" in sql:
                return _Result([])
            return await super().execute(stmt, params)

    session = _NothingQualifiesSession(filter_by_owner=True)

    result = await _call_get_all_skills(session)

    assert result == []


async def test_collection_read_is_unfiltered_for_a_super_admin_even_when_filter_by_owner_true():
    session = _CollectionSession(filter_by_owner=True)
    admin = Principal(user_id=CALLER_ID, email=CALLER_EMAIL, is_super_admin=True, groups=[])

    result = await routes.get_all_skills(
        search=None, status=None, category_id=None, limit=None, offset=0,
        db=session, principal=admin,
    )

    assert {r.skill_id for r in result} == {str(OWNED_SKILL_ID), str(OTHER_SKILL_ID)}


async def test_reviewer_only_collection_read_is_unfiltered_when_policy_filters_by_owner():
    class _ReviewerSession(_CollectionSession):
        async def execute(self, stmt, params=None):
            sql, _ = render(stmt, params)
            if "FROM studio_role_assignment" in sql and "JOIN skill" in sql:
                return _Result([])
            return await super().execute(stmt, params)

    session = _ReviewerSession(filter_by_owner=True, min_role="owner")
    reviewer = Principal(
        user_id=CALLER_ID,
        email=CALLER_EMAIL,
        is_super_admin=False,
        is_reviewer=True,
        groups=[],
    )

    result = await routes.get_all_skills(
        search=None,
        status=None,
        category_id=None,
        limit=None,
        offset=0,
        db=session,
        principal=reviewer,
    )

    assert {row.skill_id for row in result} == {
        str(OWNED_SKILL_ID),
        str(OTHER_SKILL_ID),
    }


# ── GET /api/skills/{skill_id} — target-scoped policy ─────────────────────────


def make_client(session, monkeypatch):
    app = FastAPI()
    app.include_router(routes.router)

    async def _get_test_db():
        return session

    app.dependency_overrides[routes.get_db] = _get_test_db
    # This test is about the target-scoped policy dependency, not the enrichment
    # get_skill_by_id does afterward — short-circuit it the same way
    # test_skill_utterances_payload.py does for the collection route.
    monkeypatch.setattr(routes, "_fetch_utterances", AsyncMock(return_value=[]))
    monkeypatch.setattr(routes, "_fetch_skill_owners", AsyncMock(return_value=[]))
    monkeypatch.setattr(routes, "_get_primary_category", AsyncMock(return_value=None))
    monkeypatch.setattr(routes, "_get_collection_name", AsyncMock(return_value=None))
    monkeypatch.setattr(routes, "_get_source_skill_name", AsyncMock(return_value=None))
    return TestClient(app, raise_server_exceptions=False)


class _TargetSession:
    """Backs GET /api/skills/{skill_id} through the real require_policy() dependency:
    identity, the policy row, and a scoped-role grant on exactly OWNED_SKILL_ID."""

    def __init__(self, *, filter_by_owner, has_grant_on_owned_skill):
        self.filter_by_owner = filter_by_owner
        self.has_grant_on_owned_skill = has_grant_on_owned_skill

    async def execute(self, stmt, params=None):
        sql, params = render(stmt, params)
        if "FROM studio_user" in sql and "user_sub" in sql:
            return _Result([(CALLER_ID, CALLER_EMAIL, "active")])
        if "FROM studio_role_assignment" in sql and "entity_type IS NULL" in sql:
            return _Result([])  # not a super admin
        if "FROM studio_role_assignment" in sql:
            entity_id = params.get("entity_id")
            matches = str(entity_id) == str(OWNED_SKILL_ID) if entity_id else True
            granted = self.has_grant_on_owned_skill and matches
            return _Result([(1,)] if granted else [])
        if "FROM studio_rbac_policy" in sql:
            return _Result([PolicyRow("owner", self.filter_by_owner)])
        if "FROM agent_tools" in sql or "FROM skill_tool_config" in sql:
            return _Result([])
        if "FROM skill " in sql:
            return _Result([_skill(OWNED_SKILL_ID, "Owned Agent")])
        raise AssertionError(f"unexpected SQL: {sql[:160]}")


def claims():
    return {"sub": "00uBUILDER", "email": CALLER_EMAIL}


def test_target_read_allows_a_qualifying_caller_when_filter_by_owner_true(monkeypatch):
    session = _TargetSession(filter_by_owner=True, has_grant_on_owned_skill=True)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session, monkeypatch).get(
            f"/api/skills/{OWNED_SKILL_ID}", headers={"Authorization": "Bearer test"}
        )

    assert resp.status_code == 200


def test_target_read_blocks_a_non_qualifying_caller_when_filter_by_owner_true(monkeypatch):
    session = _TargetSession(filter_by_owner=True, has_grant_on_owned_skill=False)
    with patch.object(rbac, "_extract_claims", return_value=claims()):
        resp = make_client(session, monkeypatch).get(
            f"/api/skills/{OWNED_SKILL_ID}", headers={"Authorization": "Bearer test"}
        )

    assert resp.status_code == 403


async def test_collection_read_returns_clone_provenance():
    """BTGAI-3472: New experiment needs each clone's parent from the list, not one call per skill."""
    session = _CollectionSession(filter_by_owner=False)
    # OTHER is a clone of OWNED, and OWNED itself is a clone of an agent outside this result.
    session.skills[1].source_skill_id = OWNED_SKILL_ID
    outside = uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
    session.skills[0].source_skill_id = outside
    execute = session.execute

    async def execute_with_parent_lookup(stmt, params=None):
        sql, _ = render(stmt, params)
        if "SELECT skill.skill_id, skill.skill_name" in sql and "skill.skill_id IN" in sql:
            return _Result([(outside, "Outside Parent")])
        return await execute(stmt, params)

    session.execute = execute_with_parent_lookup

    result = {r.skill_id: r for r in await _call_get_all_skills(session)}

    clone = result[str(OTHER_SKILL_ID)]
    assert (clone.source_skill_id, clone.source_skill_name) == (str(OWNED_SKILL_ID), "Owned Agent")
    # A parent that is not part of this result is still named, through the one extra query.
    nested = result[str(OWNED_SKILL_ID)]
    assert (nested.source_skill_id, nested.source_skill_name) == (str(outside), "Outside Parent")


async def test_collection_read_leaves_provenance_empty_for_authored_skills():
    result = await _call_get_all_skills(_CollectionSession(filter_by_owner=False))

    assert all(r.source_skill_id is None and r.source_skill_name is None for r in result)
