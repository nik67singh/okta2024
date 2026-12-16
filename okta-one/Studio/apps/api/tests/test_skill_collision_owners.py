"""Collision responses reuse the catalog's batched, active-owner display query."""
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy import TextClause
from sqlalchemy.dialects import postgresql

import skills.routes as routes
from schemas import CheckCollisionsRequest, CollisionOwnerResponse, DescriptionCollisionMatch, SkillToolResponse, UtteranceCollisionMatch
from tests.sqlcapture import render

SKILL_A = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
SKILL_B = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
OWNER_A = uuid.UUID("11111111-1111-1111-1111-111111111111")
OWNER_B = uuid.UUID("22222222-2222-2222-2222-222222222222")


def test_skill_tool_response_preserves_nullable_database_fields():
    tool = SkillToolResponse(tool_id="tool-id", tool_name=None, injected_params=None)
    assert tool.model_dump() == {
        "tool_id": "tool-id", "tool_name": None, "injected_params": None,
    }


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def __iter__(self):
        return iter(self.rows)

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, *, utterances=(), descriptions=(), owners=(), sources=()):
        self.utterances = utterances
        self.descriptions = descriptions
        self.owners = owners
        self.owner_queries = []
        self.sources = sources
        self.source_queries = []
        self.collision_queries = []
        self.description_queries = []

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)
        if "FROM skill_utterance" in sql and "similarity" in sql:
            self.collision_queries.append((stmt, params))
            return FakeResult(self.utterances)
        if "FROM skill_utterance JOIN skill" in sql:
            self.source_queries.append((sql, bound))
            return FakeResult(self.sources)
        if "FROM skill_utterance" in sql:
            return FakeResult(self.utterances)
        if "FROM skill " in sql:
            self.description_queries.append((stmt, params))
            return FakeResult(self.descriptions)
        if "owner_entity_ids" in bound:
            self.owner_queries.append((sql, bound))
            return FakeResult(self.owners)
        raise AssertionError(f"Unexpected query: {sql}")


def collision_row(skill_id=SKILL_A, utterance_text="Reset password"):
    """Stands in for a row of the batched utterance-collision query.

    `utterance_text` is the INPUT utterance this row matched against (what the caller
    submitted), matching the query's `input.utterance_text` column; the matched catalog
    row's own text comes back separately as `matched_utterance_text`.
    """
    return SimpleNamespace(
        skill_id=skill_id,
        utterance_id=uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc"),
        skill_name="Password support",
        utterance_text=utterance_text,
        matched_utterance_text="Reset my password",
        similarity=0.9,
    )


def owner_row(user_id=OWNER_A, email="owner@okta.com", display_name="Owner"):
    return SimpleNamespace(
        entity_id=SKILL_A,
        user_id=user_id,
        email=email,
        display_name=display_name,
        status="active",
    )


@pytest.fixture(autouse=True)
def embedding_model(monkeypatch):
    model = SimpleNamespace(
        embed=lambda texts: (
            SimpleNamespace(tolist=lambda: [1.0, 0.0]) for _ in texts
        ),
    )
    get_model = Mock(return_value=model)
    monkeypatch.setattr(routes, "_get_embedding_model", get_model)
    return get_model


async def test_batches_distinct_agents_across_both_collision_types():
    db = FakeSession(
        # One matching row per submitted utterance — the batched query returns a row per
        # (input utterance, matched catalog row) pair, not one row total.
        utterances=[
            collision_row(utterance_text="Reset password"),
            collision_row(utterance_text="Recover password"),
        ],
        descriptions=[collision_row(), collision_row(SKILL_B)],
        owners=[owner_row(), owner_row(OWNER_B, "second@okta.com", None)],
    )
    response = await routes.check_skill_collisions(
        CheckCollisionsRequest(
            utterances=["Reset password", "Recover password"],
            skill_description="Password assistance",
        ),
        db,
    )

    assert len(db.owner_queries) == 1
    sql, params = db.owner_queries[0]
    assert params["owner_entity_ids"] == [SKILL_A, SKILL_B]
    assert "ra.revoked_at IS NULL" in sql
    assert "u.status =" in sql
    assert "ra.role =" in sql
    expected = [
        {"name": "Owner", "email": "owner@okta.com"},
        {"name": None, "email": "second@okta.com"},
    ]
    payload = response.model_dump()
    assert len(payload["utterance_collisions"]) == 2
    for match in payload["utterance_collisions"]:
        assert match["owners"] == expected
    assert payload["description_collisions"][0]["owners"] == expected
    assert payload["description_collisions"][1]["owners"] == []
    assert response.description_checked and response.utterances_checked


@pytest.mark.parametrize("description_only", [False, True])
async def test_matches_without_active_owners_return_empty_lists(description_only):
    db = FakeSession(
        utterances=[] if description_only else [collision_row()],
        descriptions=[collision_row()] if description_only else [],
    )
    response = await routes.check_skill_collisions(
        CheckCollisionsRequest(
            utterances=[] if description_only else ["Reset password"],
            skill_description="Password assistance" if description_only else None,
        ),
        db,
    )
    matches = response.description_collisions if description_only else response.utterance_collisions
    assert len(matches) == 1
    assert matches[0].model_dump()["owners"] == []
    assert len(db.owner_queries) == 1


async def test_no_collisions_skips_owner_lookup():
    db = FakeSession()
    response = await routes.check_skill_collisions(
        CheckCollisionsRequest(utterances=["Reset password"]), db,
    )
    assert response.utterance_collisions == []
    assert response.utterances_checked
    assert db.owner_queries == []


@pytest.mark.parametrize("excluded", [[], [SKILL_A, SKILL_B]])
async def test_utterance_collision_query_uses_bound_sqlalchemy_text(monkeypatch, excluded):
    """The batched query is a `text()` clause (unnest+LATERAL isn't expressible via Core
    Select), so this asserts on its bound params and rendered SQL shape instead of a
    `Select`'s bind objects — same injection/threshold/exclusion guarantees, new statement
    type because the query now handles every input utterance in one round trip.
    """
    monkeypatch.setattr(
        routes, "_resolve_collision_exclusion_set", AsyncMock(return_value=excluded)
    )
    db = FakeSession(utterances=[collision_row()])
    utterance_text = "Reset password'); DROP TABLE skill; --"
    response = await routes.check_skill_collisions(
        CheckCollisionsRequest(utterances=[utterance_text]), db
    )
    assert len(db.collision_queries) == 1
    statement, params = db.collision_queries[0]
    assert isinstance(statement, TextClause)
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert utterance_text not in sql
    assert params["texts"] == [utterance_text]
    assert params["vecs"] == ["[1.0,0.0]"]
    assert params["vecs"][0] not in sql
    assert params["excluded"] == (excluded or routes._NO_EXCLUSIONS)
    assert compiled.binds["excluded"].expanding
    assert params["threshold"] == routes.UTTERANCE_COLLISION_THRESHOLD
    assert params["limit"] == routes.COLLISION_MATCHES_PER_ITEM
    assert "JOIN skill s ON s.skill_id = su.skill_id" in sql
    assert "su.embedding IS NOT NULL" in sql
    assert "s.deleted_at IS NULL" in sql
    # Deactivated agents are retired; a new agent overlapping one is not a real collision.
    assert "s.status <> :deactivated" in str(statement)
    assert params["deactivated"] == routes.SKILL_STATUS_DEACTIVATED
    assert "su.utterance_type = 'utterance'" in sql
    assert "NOT IN" in sql and ">=" in sql
    assert "unnest(CAST(" in sql and "WITH ORDINALITY" in sql
    assert "CROSS JOIN LATERAL" in sql
    assert "ORDER BY su.embedding <=> input.vec" in sql
    assert "AS vector[]" in sql and "LIMIT" in sql
    assert response.utterance_collisions[0].matched_utterance_id == str(
        collision_row().utterance_id
    )
    assert response.utterance_collisions[0].similarity == 0.9


async def test_empty_check_skips_embeddings_and_owners(embedding_model):
    db = FakeSession()
    response = await routes.check_skill_collisions(CheckCollisionsRequest(), db)
    assert not response.description_checked and not response.utterances_checked
    assert db.owner_queries == []
    embedding_model.assert_not_called()


async def test_collision_ids_distinguish_persisted_source_from_matched_utterance(monkeypatch):
    monkeypatch.setattr(routes, "_resolve_collision_exclusion_set", AsyncMock(return_value=[SKILL_B]))
    source_id = uuid.uuid4()
    db = FakeSession(
        # One row per submitted (stripped) input utterance: "Reset password" has a
        # persisted source row below, "New question" does not.
        utterances=[
            collision_row(utterance_text="Reset password"),
            collision_row(utterance_text="New question"),
        ],
        sources=[SimpleNamespace(utterance_id=source_id, utterance_text="Reset password")],
    )
    response = await routes.check_skill_collisions(
        CheckCollisionsRequest(skill_id=str(SKILL_B), utterances=[" Reset password ", "New question"]), db,
    )
    saved, unsaved = response.utterance_collisions
    assert saved.utterance_id == str(source_id)
    assert saved.matched_utterance_id == str(collision_row().utterance_id)
    assert unsaved.utterance_id is None
    assert len(db.source_queries) == 1
    sql, bound = db.source_queries[0]
    assert bound["skill_id"] == SKILL_B
    assert bound["utterance_type"] == "utterance"
    assert "skill.deleted_at IS NULL" in sql


async def test_create_and_ambiguous_source_text_do_not_guess_an_id(monkeypatch):
    monkeypatch.setattr(routes, "_resolve_collision_exclusion_set", AsyncMock(return_value=[]))
    sources = [SimpleNamespace(utterance_id=uuid.uuid4(), utterance_text="Reset password") for _ in range(2)]
    for skill_id in [None, str(SKILL_B)]:
        db = FakeSession(utterances=[collision_row()], sources=sources)
        response = await routes.check_skill_collisions(
            CheckCollisionsRequest(skill_id=skill_id, utterances=["Reset password"]), db,
        )
        assert response.utterance_collisions[0].utterance_id is None
        assert len(db.source_queries) == (1 if skill_id else 0)


@pytest.mark.parametrize("model", [UtteranceCollisionMatch, DescriptionCollisionMatch])
def test_owner_defaults_are_empty_and_not_shared(model):
    fields = dict(matched_skill_id=str(SKILL_A), matched_skill_name="Support", similarity=0.9)
    if model is UtteranceCollisionMatch:
        fields.update(utterance_text="Reset password", matched_utterance_text="Reset my password")
    first, second = model(**fields), model(**fields)
    assert first.model_dump()["owners"] == []
    first.owners.append(CollisionOwnerResponse(name="Owner", email="owner@okta.com"))
    assert second.owners == []


async def test_description_collision_query_skips_deactivated_agents():
    db = FakeSession()
    await routes.check_skill_collisions(
        CheckCollisionsRequest(skill_name="New agent", skill_description="Resets passwords"), db
    )
    statement, params = db.description_queries[0]
    assert "status <> :deactivated" in str(statement)
    assert params["deactivated"] == routes.SKILL_STATUS_DEACTIVATED


async def test_status_scope_is_bound_on_both_collision_queries(monkeypatch):
    monkeypatch.setattr(routes, "_resolve_collision_exclusion_set", AsyncMock(return_value=[]))
    db = FakeSession()
    await routes.check_skill_collisions(
        CheckCollisionsRequest(
            utterances=["Reset password"],
            skill_description="Resets passwords",
            statuses=["staging", "active", "pending"],
        ),
        db,
    )
    for statement, params in [db.collision_queries[0], db.description_queries[0]]:
        compiled = statement.compile(dialect=postgresql.dialect())
        assert "status IN" in str(statement)
        assert compiled.binds["statuses"].expanding
        assert params["statuses"] == ["active", "pending", "staging"]
        # The scope narrows the match set; deprecated and soft-deleted skills stay excluded.
        assert "deleted_at IS NULL" in str(statement)
        assert "status <> :deactivated" in str(statement)
        assert params["deactivated"] == routes.SKILL_STATUS_DEACTIVATED


async def test_no_status_scope_keeps_every_non_deactivated_status():
    db = FakeSession()
    await routes.check_skill_collisions(
        CheckCollisionsRequest(utterances=["Reset password"], skill_description="Resets"), db
    )
    for statement, params in [db.collision_queries[0], db.description_queries[0]]:
        assert "status IN" not in str(statement)
        assert "statuses" not in params
