"""Name availability uses HEAD and the same lookup as create/update validation."""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

import skills.routes as routes
from schemas import CreateSkillRequest, UpdateSkillRequest
from tests.sqlcapture import render

SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")


@pytest.fixture
def db():
    session = AsyncMock()
    session.execute.return_value = Mock(scalar_one_or_none=Mock(return_value=None))
    return session


@pytest.fixture
def app(db):
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.get_db] = lambda: db
    app.dependency_overrides[routes._authenticated] = lambda: None
    return app


@pytest.mark.parametrize("exists,status", [(True, 200), (False, 404)])
async def test_head_returns_only_status_and_disables_caching(app, db, exists, status):
    db.execute.return_value.scalar_one_or_none.return_value = SKILL_ID if exists else None
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.head("/api/skills/name-exists", params={"skill_name": "Support"})
    assert response.status_code == status
    assert response.content == b""
    assert response.headers["cache-control"] == "no-store"


async def test_lookup_normalizes_name_reserves_deleted_agents_and_excludes_self(db):
    assert not await routes._skill_name_exists(db, "  SuPpOrt  ", SKILL_ID)
    sql, params = render(db.execute.call_args.args[0])
    assert "lower(trim(skill.skill_name)) =" in sql
    assert "support" in params.values()
    assert "skill.deleted_at" not in sql
    assert "skill.skill_id !=" in sql
    assert SKILL_ID in params.values()
    assert "LIMIT" in sql


async def test_create_lookup_does_not_exclude_any_agent(db):
    await routes._skill_name_exists(db, "Support")
    sql, _ = render(db.execute.call_args.args[0])
    assert "skill.skill_id !=" not in sql


async def test_reservation_locks_normalized_name_before_lookup_without_committing(db):
    await routes._reserve_skill_name(db, "  SuPpOrt  ", SKILL_ID)
    lock, lookup = db.execute.await_args_list
    sql, _ = render(lock.args[0])
    assert "pg_advisory_xact_lock(hashtextextended(" in sql
    assert "support" in lock.args[0].compile().params.values()
    sql, _ = render(lookup.args[0])
    assert "FROM skill" in sql
    db.commit.assert_not_awaited()
    db.rollback.assert_not_awaited()


async def test_duplicate_reservation_releases_transaction_lock(db):
    db.execute.return_value.scalar_one_or_none.return_value = SKILL_ID
    with pytest.raises(HTTPException) as error:
        await routes._reserve_skill_name(db, "Support")
    assert error.value.status_code == 400
    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()


async def test_head_passes_current_agent_exclusion(app, monkeypatch):
    lookup = AsyncMock(return_value=False)
    monkeypatch.setattr(routes, "_skill_name_exists", lookup)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.head(
            "/api/skills/name-exists",
            params={"skill_name": "Support", "exclude_skill_id": str(SKILL_ID)},
        )
    assert response.status_code == 404
    assert lookup.call_args.args[1:] == ("Support", SKILL_ID)


@pytest.mark.parametrize("params", [
    {},
    {"skill_name": ""},
    {"skill_name": "   "},
    {"skill_name": "a" * 101},
    {"skill_name": "Support", "exclude_skill_id": "invalid"},
])
async def test_invalid_queries_do_not_reach_database(app, db, params):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.head("/api/skills/name-exists", params=params)
    assert response.status_code == 422
    assert response.content == b""
    db.execute.assert_not_awaited()


async def test_head_keeps_router_authentication_floor(app, db):
    def deny_access():
        raise HTTPException(status_code=401)

    app.dependency_overrides[routes._authenticated] = deny_access
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.head("/api/skills/name-exists", params={"skill_name": "Support"})
    assert response.status_code == 401
    assert response.content == b""
    db.execute.assert_not_awaited()


async def test_create_rejects_duplicate_before_side_effects(db, monkeypatch):
    lookup = AsyncMock(return_value=True)
    push_prompt = AsyncMock()
    monkeypatch.setattr(routes, "_skill_name_exists", lookup)
    monkeypatch.setattr(routes, "push_to_langsmith", push_prompt)
    with pytest.raises(HTTPException) as error:
        await routes.create_skill(
            CreateSkillRequest(
                skill_name="Support", skill_description="Help",
                category_id=str(SKILL_ID), system_prompt_content="Instructions",
            ),
            db=db, authorization=None, principal=None,
        )
    assert error.value.status_code == 400
    lookup.assert_awaited_once_with(db, "Support", None)
    assert "pg_advisory_xact_lock" in render(db.execute.call_args.args[0])[0]
    db.rollback.assert_awaited_once()
    push_prompt.assert_not_awaited()
    db.flush.assert_not_awaited()
    db.commit.assert_not_awaited()


async def test_update_rejects_duplicate_before_side_effects(db, monkeypatch):
    skill = SimpleNamespace(skill_id=SKILL_ID, skill_name="Original")
    db.execute.return_value.scalar_one_or_none.return_value = skill
    lookup = AsyncMock(return_value=True)
    push_prompt = AsyncMock()
    monkeypatch.setattr(routes, "_skill_name_exists", lookup)
    monkeypatch.setattr(routes, "push_to_langsmith", push_prompt)
    with pytest.raises(HTTPException) as error:
        await routes.update_skill(
            str(SKILL_ID), UpdateSkillRequest(skill_name="Support", system_prompt_content="Instructions"),
            db=db, authorization=None, principal=None,
        )
    assert error.value.status_code == 400
    assert skill.skill_name == "Original"
    lookup.assert_awaited_once_with(db, "Support", SKILL_ID)
    assert "pg_advisory_xact_lock" in render(db.execute.call_args.args[0])[0]
    # Both reservation rejection and route cleanup may release the transaction.
    db.rollback.assert_awaited()
    push_prompt.assert_not_awaited()
    db.commit.assert_not_awaited()
