"""Utterance creation metadata in the agent list/detail read contracts."""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import skills.routes as routes
from database import Skill, SkillUtterance
from schemas import UtteranceResponse
from tests.sqlcapture import render


SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
UTTERANCE_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
CREATED_AT = datetime(2026, 9, 17, 9, 30, tzinfo=timezone.utc)


class Result:
    def __init__(self, rows):
        self.rows = rows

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


class Session:
    def __init__(self):
        self.skill = Skill(
            skill_id=SKILL_ID, skill_name="IT support", skill_description="IT requests",
            created_at=CREATED_AT, updated_at=CREATED_AT,
            created_by="agent.author@okta.com", last_updated_by="editor@okta.com",
        )
        self.utterances = [SkillUtterance(
            skill_id=SKILL_ID, utterance_id=UTTERANCE_ID,
            utterance_text="Reset my password", utterance_type="utterance",
            created_by="utterance.author@okta.com", created_at=CREATED_AT,
            last_updated_by="later.editor@okta.com", updated_at=CREATED_AT + timedelta(days=1),
        )]
        self.statements = []

    async def execute(self, statement, params=None):
        sql, bound = render(statement, params)
        self.statements.append((sql, bound))
        if "FROM skill_utterance" in sql:
            assert bound["utterance_type"] == "utterance"
            assert bound["skill_id"] in (SKILL_ID, [SKILL_ID])
            assert "ORDER BY skill_utterance.created_at" in sql
            return Result(self.utterances)
        if "FROM skill LEFT OUTER JOIN" in sql:
            return Result([(self.skill, None)])
        if "FROM skill " in sql:
            return Result([self.skill])
        if "FROM agent_tools " in sql or "FROM skill_tool_config " in sql:
            return Result([])
        if "FROM studio_rbac_policy" in sql:
            # Unseeded (resource, action): get_all_skills's filter_by_owner check treats a
            # missing row as "no additional filtering" here, same as get_policy's documented
            # None contract — this test isn't exercising the RBAC policy filter itself.
            return Result([])
        raise AssertionError(f"Unexpected query: {sql}")


@pytest.fixture
def db():
    return Session()


@pytest.fixture
def app(db, monkeypatch):
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.get_db] = lambda: db
    app.dependency_overrides[routes._authenticated] = lambda: None
    app.dependency_overrides[routes._skill_read_policy] = lambda: None
    app.dependency_overrides[routes._skill_read_policy_target] = lambda: None
    monkeypatch.setattr(routes, "_fetch_skill_owners", AsyncMock(return_value=[]))
    monkeypatch.setattr(routes, "active_owners_by_entity", AsyncMock(return_value={}))
    monkeypatch.setattr(routes, "_get_primary_category", AsyncMock(return_value=None))
    return app


@pytest.mark.parametrize("path", ["/api/skills", f"/api/skills/{SKILL_ID}"])
@pytest.mark.parametrize("has_utterances", [True, False])
async def test_reads_return_original_creation_metadata(app, db, path, has_utterances):
    if not has_utterances:
        db.utterances = []
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(path)
    assert response.status_code == 200, response.text
    payload = response.json()[0] if path == "/api/skills" else response.json()
    expected = [{
        "utterance_id": str(UTTERANCE_ID),
        "utterance_text": "Reset my password",
        "created_by": "utterance.author@okta.com",
        "created_at": "2026-09-17T09:30:00Z",
        "last_updated_by": "later.editor@okta.com",
        "updated_at": "2026-09-18T09:30:00Z",
    }] if has_utterances else []
    assert payload["utterances"] == expected
    assert len([sql for sql, _ in db.statements if "FROM skill_utterance" in sql]) == 1


def test_creation_metadata_is_optional_for_existing_response_consumers():
    response = UtteranceResponse(utterance_id=str(UTTERANCE_ID), utterance_text="Question")
    assert response.created_by is None and response.created_at is None
    assert response.last_updated_by is None


def test_timestamp_serialization_preserves_timezone():
    timestamp = CREATED_AT.astimezone(timezone(timedelta(hours=5, minutes=30)))
    response = UtteranceResponse(
        utterance_id=str(UTTERANCE_ID), utterance_text="Question",
        created_by="author@okta.com", created_at=timestamp,
    )
    assert response.model_dump(mode="json")["created_at"] == "2026-09-17T15:00:00+05:30"


def test_openapi_exposes_creation_fields_and_datetime_format(app):
    schema = app.openapi()["components"]["schemas"]["UtteranceResponse"]
    assert "created_by" in schema["properties"]
    assert "last_updated_by" in schema["properties"]
    assert {"type": "string", "format": "date-time"} in schema["properties"]["created_at"]["anyOf"]
