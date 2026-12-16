"""Tests for GET /api/skills' search/status/category/pagination filters (BTGAI-3314).

get_all_skills makes several sequential db.execute() calls (the skills+category query
itself, then a fan-out for tools/utterances/collections, then an owners lookup) — rather
than mock every downstream shape, FakeSession dispatches on rendered SQL text: the
skills+category query is captured for shape assertions, everything else gets an empty
result. This keeps the tests about the filter clauses themselves, not the unrelated
enrichment machinery downstream of them.

Two things carry the weight:

* **every filter is additive and optional** — the WHERE clause only grows when a param is
  actually passed; a call with no params renders the exact same SQL as before this change,
  which is the backward-compatibility guarantee every existing frontend caller depends on
  (none of them send query params today).
* **pagination is opt-in on limit's presence, not offset's** — passing offset alone without
  limit must not silently start paginating a caller that isn't expecting it.
"""
from unittest.mock import AsyncMock

import skills.routes as routes
from tests.sqlcapture import render


class _EmptyResult:
    def fetchall(self):
        return []

    def scalars(self):
        return self

    def all(self):
        return []


class FakeSession:
    """Captures the rendered SQL of the first db.execute() call (the skills+category
    query) and returns an empty result for it and everything after."""

    def __init__(self):
        self.first_sql = None
        self.first_params = None

    async def execute(self, stmt, params=None):
        if self.first_sql is None:
            self.first_sql, self.first_params = render(stmt, params)
        return _EmptyResult()


async def _call(**kwargs):
    db = FakeSession()
    result = await routes.get_all_skills(
        search=kwargs.get("search"),
        status=kwargs.get("status"),
        category_id=kwargs.get("category_id"),
        limit=kwargs.get("limit"),
        offset=kwargs.get("offset", 0),
        db=db,
    )
    return db, result


async def test_no_params_returns_everything_same_as_before_this_change():
    """The backward-compatibility guarantee: every existing caller (the Next proxy,
    use-skills.tsx, the generated Orval client) calls with zero query params and expects
    the full unfiltered array — this must render the exact same base query as before."""
    db, result = await _call()

    assert result == []
    assert "skill.deleted_at IS NULL" in db.first_sql
    assert "ILIKE" not in db.first_sql
    assert "skill.status =" not in db.first_sql
    # The join's own "ON skill.category_id = skill_category.category_id" always appears —
    # a WHERE-clause category filter would add a second, differently-worded occurrence
    # bound to a parameter, which db.first_params (empty here) rules out directly.
    assert not db.first_params
    assert "LIMIT" not in db.first_sql


async def test_search_adds_a_case_insensitive_name_filter():
    db, _ = await _call(search="support")

    assert "skill.skill_name ILIKE" in db.first_sql
    assert any("support" in str(v) for v in db.first_params.values())


async def test_status_filters_by_exact_match():
    db, _ = await _call(status="active")

    assert "skill.status =" in db.first_sql
    assert "active" in db.first_params.values()


async def test_category_id_filters_by_exact_match():
    import uuid

    category_id = uuid.uuid4()
    db, _ = await _call(category_id=category_id)

    assert "skill.category_id =" in db.first_sql
    assert category_id in db.first_params.values()


async def test_limit_applies_pagination():
    db, _ = await _call(limit=10, offset=20)

    assert "LIMIT" in db.first_sql
    assert "OFFSET" in db.first_sql


async def test_offset_alone_without_limit_does_not_paginate():
    """Passing offset with no limit must not silently start paginating a caller that isn't
    expecting it — pagination is opt-in on limit's presence."""
    db, _ = await _call(offset=20)

    assert "LIMIT" not in db.first_sql
    assert "OFFSET" not in db.first_sql


async def test_all_filters_compose_together():
    import uuid

    category_id = uuid.uuid4()
    db, _ = await _call(search="it", status="active", category_id=category_id, limit=5, offset=0)

    assert "ILIKE" in db.first_sql
    assert "skill.status =" in db.first_sql
    assert "skill.category_id =" in db.first_sql
    assert "LIMIT" in db.first_sql



def test_status_filter_is_typed_against_the_skill_status_enum():
    """?status= is a SkillStatus, so FastAPI 422s a retired label before it reaches the query."""
    import inspect
    from typing import Optional

    from enums import SkillStatus

    param = inspect.signature(routes.get_all_skills).parameters["status"]
    assert param.annotation == Optional[SkillStatus]
