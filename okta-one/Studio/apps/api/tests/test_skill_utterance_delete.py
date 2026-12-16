"""Delete routes commit utterances, audit fields and embedding together."""
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError

import skills.helpers as helpers
import skills.routes as routes
from schemas import UpdateSkillRequest
from tests.sqlcapture import render

SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_SKILL_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
UTTERANCE_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
OTHER_UTTERANCE_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")
TEXT = "Reset my password"
CREATED_AT = datetime(2026, 9, 17, 9, 30, tzinfo=timezone.utc)
BASE_PATH = f"/api/skills/{SKILL_ID}/utterances"


class LockNotAvailable(Exception):
    sqlstate = "55P03"


def utterance(utterance_id=UTTERANCE_ID, text=TEXT, skill_id=SKILL_ID, kind="utterance"):
    return SimpleNamespace(
        utterance_id=utterance_id, skill_id=skill_id,
        utterance_text=text, utterance_type=kind,
        created_by="author@okta.com", created_at=CREATED_AT,
        last_updated_by="last.editor@okta.com", updated_at=CREATED_AT,
    )


class Result:
    def __init__(self, rows=(), rowcount=0):
        self.rows = list(rows)
        self.rowcount = rowcount

    def scalar_one_or_none(self):
        assert len(self.rows) <= 1
        return self.rows[0] if self.rows else None

    def scalars(self):
        return self

    def all(self):
        return self.rows


class Session:
    def __init__(self):
        self.rows = [utterance(), utterance(OTHER_UTTERANCE_ID, "Connect to VPN")]
        self.skill = SimpleNamespace(
            skill_id=SKILL_ID, skill_name="IT", skill_description="IT help",
            deleted_at=None, updated_at=None, last_updated_by=None,
            collection_id=None, collection_source=None,
        )
        self.pending_deletes = set()
        self.statements = []
        self.executions = []
        self.events = []
        self.added = []
        self.committed = 0
        self.rolled_back = 0
        self.failure = None
        self.delete_rowcount = 1

    async def execute(self, statement, params=None):
        self.executions.append((statement, params))
        sql, bound = render(statement, params)
        self.statements.append((sql, bound))
        if sql.startswith("UPDATE skill SET embedding"):
            self.events.append("embedding")
            if self.failure == "embedding":
                raise RuntimeError("Embedding write failed")
            return Result(rowcount=1)
        if sql.startswith("DELETE FROM skill_utterance"):
            self.events.append("delete")
            assert bound["skill_id"] == SKILL_ID
            assert bound["utterance_type"] == "utterance"
            ids = bound.get("utterance_id", [row.utterance_id for row in self.rows])
            if isinstance(ids, list):
                deleted = [r.utterance_id for r in self.rows
                           if r.utterance_id in ids and r.skill_id == bound["skill_id"]
                           and r.utterance_type == "utterance"]
                self.pending_deletes.update(deleted)
                return Result(deleted, rowcount=len(deleted))
            if self.delete_rowcount:
                self.pending_deletes.add(ids)
            return Result(rowcount=self.delete_rowcount)
        if "FROM skill_utterance" in sql:
            lookup = "FOR UPDATE" in sql
            self.events.append("lookup" if lookup else "fetch")
            if lookup:
                assert "FOR UPDATE NOWAIT" in sql
                if self.failure == "child-lock":
                    raise DBAPIError(sql, bound, LockNotAvailable())
            if self.failure == ("lookup" if lookup else "fetch"):
                raise RuntimeError("Utterance query failed")
            assert bound["utterance_type"] == "utterance"
            rows = [r for r in self.rows if r.skill_id == bound["skill_id"]
                    and r.utterance_type == "utterance" and r.utterance_id not in self.pending_deletes]
            if "utterance_id" in bound:
                ids = bound["utterance_id"]
                rows = [r for r in rows if r.utterance_id in (ids if isinstance(ids, list) else [ids])]
            return Result(rows)
        if "FROM skill" in sql:
            self.events.append("parent-lock")
            assert "FOR UPDATE NOWAIT" in sql
            assert "skill.deleted_at IS NULL" in sql
            if self.failure == "parent-lock":
                raise DBAPIError(sql, bound, LockNotAvailable())
            return Result([self.skill] if self.skill and self.skill.deleted_at is None else [])
        raise AssertionError(f"Unexpected query: {sql}")

    async def commit(self):
        self.events.append("commit")
        if self.failure == "commit":
            raise RuntimeError("Commit failed")
        self.rows = [r for r in self.rows if r.utterance_id not in self.pending_deletes]
        self.pending_deletes.clear()
        self.committed += 1

    async def rollback(self):
        self.pending_deletes.clear()
        self.rolled_back += 1

    async def refresh(self, row):
        pass

    def add(self, row):
        self.added.append(row)


@pytest.fixture
def db():
    return Session()


@pytest.fixture(autouse=True)
def embed(monkeypatch):
    embed = Mock(side_effect=lambda texts: iter([SimpleNamespace(tolist=lambda: [0.1, 0.2])]))
    monkeypatch.setattr(helpers, "_get_embedding_model", lambda: SimpleNamespace(embed=embed))
    return embed


@pytest.fixture
def app(db):
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.get_db] = lambda: db
    app.dependency_overrides[routes._authenticated] = lambda: None
    app.dependency_overrides[routes._skill_edit_policy] = lambda: None
    return app


async def delete_request(app, *, skill_id=SKILL_ID, utterance_id=UTTERANCE_ID):
    path = f"/api/skills/{skill_id}/utterances/{utterance_id}"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.delete(path)


async def test_deletes_only_target_and_commits_after_embedding(app, db, embed):
    db.rows.append(utterance(uuid.uuid4(), "Password topic", kind="topic"))
    response = await delete_request(app)
    assert response.status_code == 200
    assert response.json() == {
        "success": True, "utterance_id": str(UTTERANCE_ID), "utterance_text": TEXT,
        "created_by": "author@okta.com", "created_at": "2026-09-17T09:30:00Z",
        "last_updated_by": "last.editor@okta.com", "updated_at": "2026-09-17T09:30:00Z",
    }
    assert [r.utterance_text for r in db.rows] == ["Connect to VPN", "Password topic"]
    assert db.skill.updated_at is not None
    assert db.skill.last_updated_by == "system"
    assert db.committed == 1 and db.rolled_back == 0
    assert db.events[-3:] == ["fetch", "embedding", "commit"]
    assert db.events[:3] == ["parent-lock", "lookup", "delete"]
    embed.assert_called_once_with(["IT: IT help Connect to VPN"])
    # The audit row records only that utterances changed, never their text.
    [row] = db.added
    assert row.action == "skill_utterance.delete"
    assert row.changes == {"utterances": {"changed": True}}


@pytest.mark.parametrize("failure", ["lookup", "fetch", "embedding", "commit", "model"])
async def test_failure_rolls_back_deletion_and_never_reports_success(app, db, embed, failure):
    db.failure = failure
    if failure == "model":
        embed.side_effect = RuntimeError("Model unavailable")
    response = await delete_request(app)
    assert response.status_code == 500
    assert db.committed == 0
    assert db.rolled_back == 1
    assert db.pending_deletes == set()
    assert db.rows[0].utterance_id == UTTERANCE_ID
    if failure == "model":
        embed.assert_called_once()
        assert db.events[-1] == "fetch"
    else:
        assert db.events[-1] == failure


@pytest.mark.parametrize("missing", ["utterance", "other-skill", "topic", "skill", "deleted-skill", "vanished"])
async def test_missing_or_out_of_scope_rows_are_not_deleted(app, db, missing):
    if missing == "utterance":
        db.rows = []
    elif missing == "other-skill":
        db.rows[0].skill_id = OTHER_SKILL_ID
    elif missing == "topic":
        db.rows[0].utterance_type = "topic"
    elif missing == "skill":
        db.skill = None
    elif missing == "deleted-skill":
        db.skill.deleted_at = "2026-09-16"
    else:
        db.delete_rowcount = 0
    response = await delete_request(app)
    assert response.status_code == 404
    assert db.committed == 0 and db.pending_deletes == set()


async def test_invalid_skill_uuid_is_400(app, db):
    response = await delete_request(app, skill_id="invalid")
    assert response.status_code == 400
    assert not db.statements


async def test_invalid_utterance_uuid_is_400(app, db):
    response = await delete_request(app, utterance_id="invalid")
    assert response.status_code == 400
    assert not db.statements


@pytest.mark.parametrize("guard,status", [(routes._authenticated, 401), (routes._skill_edit_policy, 403)])
async def test_routes_keep_authentication_and_policy_guards(app, db, guard, status):
    def deny():
        raise HTTPException(status_code=status)
    app.dependency_overrides[guard] = deny
    response = await delete_request(app)
    assert response.status_code == status
    assert not db.statements


async def test_repeated_delete_is_404_without_another_commit(app, db):
    assert (await delete_request(app)).status_code == 200
    assert (await delete_request(app)).status_code == 404
    assert db.committed == 1


def test_openapi_exposes_only_id_based_deletion(app):
    spec = app.openapi()
    paths = spec["paths"]
    assert "delete" not in paths.get("/api/skills/{skill_id}/utterances", {})
    assert "DeleteUtteranceRequest" not in spec["components"]["schemas"]
    by_id = paths["/api/skills/{skill_id}/utterances/{utterance_id}"]["delete"]
    assert "requestBody" not in by_id
    assert "409" in by_id["responses"]
    assert by_id["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith("/DeleteUtteranceResponse")


async def test_text_delete_route_is_not_available(app, db):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.request("DELETE", BASE_PATH, json={"utterance_text": TEXT})
    assert response.status_code in (404, 405)
    assert not db.statements


async def test_other_embedding_callers_retain_best_effort_behavior(db, embed):
    embed.side_effect = RuntimeError("Model unavailable")
    await helpers._generate_and_store_embedding(db, SKILL_ID, "IT", "IT help")
    assert not db.statements


async def bulk_request(app, ids, skill_id=SKILL_ID):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post(
            f"/api/skills/{skill_id}/utterances/bulk-delete",
            json={"utterance_ids": [str(value) for value in ids]},
        )


async def test_bulk_deletes_300_rows_with_one_delete_embedding_and_commit(app, db, embed):
    ids = [uuid.uuid4() for _ in range(300)]
    db.rows.extend(utterance(value, f"Question {i}") for i, value in enumerate(ids))
    response = await bulk_request(app, ids + [ids[0]])
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert set(response.json()["deleted_utterance_ids"]) == {str(value) for value in ids}
    assert len(response.json()["deleted_utterance_ids"]) == 300
    bound_ids = db.executions[1][1]["utterance_id"]
    assert len(bound_ids) == 300 and set(bound_ids) == set(ids)
    assert len(db.rows) == 2
    assert db.events.count("delete") == 1
    assert db.events.count("embedding") == 1
    assert db.committed == 1
    assert db.skill.last_updated_by == "system" and db.skill.updated_at is not None
    embed.assert_called_once_with(["IT: IT help Reset my password | Connect to VPN"])
    assert any("ORDER BY skill_utterance.utterance_id" in sql and "FOR UPDATE" in sql
               for sql, _ in db.statements)
    assert db.events[:3] == ["parent-lock", "lookup", "delete"]
    [row] = db.added
    assert row.action == "skill_utterance.bulk_delete"
    assert row.changes == {"utterances": {"changed": True}}


@pytest.mark.parametrize("ids", [None, [], [UTTERANCE_ID]])
async def test_shared_mutation_lock_is_parent_first_then_ordered_children(db, ids):
    skill, rows = await helpers._locking_rows_for_utterance_mutations(db, SKILL_ID, ids)
    assert skill is db.skill
    parent_sql, parent_params = db.statements[0]
    assert "FROM skill " in parent_sql and "FOR UPDATE NOWAIT" in parent_sql
    assert parent_params["skill_id"] == SKILL_ID
    assert "skill.deleted_at IS NULL" in parent_sql
    if ids == []:
        assert rows == [] and len(db.statements) == 1
    else:
        child_sql, child_params = db.statements[1]
        assert "ORDER BY skill_utterance.utterance_id FOR UPDATE NOWAIT" in child_sql
        assert child_params["skill_id"] == SKILL_ID
        assert child_params["utterance_type"] == "utterance"
        expected = {UTTERANCE_ID, OTHER_UTTERANCE_ID} if ids is None else set(ids)
        assert {row.utterance_id for row in rows} == expected
    assert db.committed == db.rolled_back == 0


async def test_shared_mutation_lock_does_not_lock_children_of_missing_parent(db):
    db.skill = None
    skill, rows = await helpers._locking_rows_for_utterance_mutations(db, SKILL_ID)
    assert skill is None and rows == []
    assert db.events == ["parent-lock"]


@pytest.fixture
def put_dependencies(monkeypatch):
    monkeypatch.setattr(
        routes, "_generate_utterances_via_bedrock", AsyncMock(return_value=[])
    )
    monkeypatch.setattr(routes, "_save_utterances", AsyncMock())
    monkeypatch.setattr(routes, "get_skill_by_id", AsyncMock(return_value="saved"))


async def put_utterances_noop(db):
    """PUT with utterances=[] adds zero new utterances. Since PUT is add-only
    (see update_skill), this must be a true no-op on existing rows — no delete,
    no re-embed of what's already there — while still exercising the parent/child
    locking and the final whole-skill embedding refresh, which always run."""
    return await routes.update_skill(
        str(SKILL_ID),
        UpdateSkillRequest(utterances=[]),
        db=db,
        authorization=None,
        principal=None,
    )


async def test_put_empty_utterances_locks_rows_but_deletes_nothing(
    db,
    embed,
    put_dependencies,
):
    assert await put_utterances_noop(db) == "saved"
    # No "delete" event: PUT no longer replaces the utterance set, only adds to
    # it. "fetch" appears twice — once for the below-the-floor top-up check
    # (_save_utterances is mocked here, so no further "lookup"/insert happens
    # for it), once for the final embedding refresh's _fetch_utterances call.
    assert db.events == [
        "parent-lock",
        "lookup",
        "fetch",
        "fetch",
        "embedding",
        "commit",
    ]
    assert db.committed == 1 and len(db.rows) == 2
    # The whole-skill embedding text includes the two pre-existing utterances that
    # PUT correctly left alone — under the old replace-all behavior this assertion
    # was ["IT: IT help"] only because the delete had just wiped them.
    embed.assert_called_once_with(["IT: IT help Reset my password | Connect to VPN"])


@pytest.mark.parametrize("stage", ["parent-lock", "child-lock"])
async def test_put_contention_rolls_back_and_allows_retry(
    db,
    embed,
    put_dependencies,
    stage,
):
    db.failure = stage
    with pytest.raises(HTTPException) as exc:
        await put_utterances_noop(db)
    assert exc.value.status_code == 409
    assert db.committed == 0 and db.rolled_back == 1
    assert db.pending_deletes == set() and len(db.rows) == 2
    embed.assert_not_called()
    db.failure = None
    assert await put_utterances_noop(db) == "saved"
    assert db.committed == 1


@pytest.mark.parametrize("stage", ["embedding", "commit"])
async def test_put_failure_does_not_commit(
    db,
    put_dependencies,
    monkeypatch,
    stage,
):
    if stage == "embedding":
        monkeypatch.setattr(
            routes,
            "_generate_and_store_embedding",
            AsyncMock(side_effect=RuntimeError("Write failed")),
        )
    else:
        db.failure = "commit"
    with pytest.raises(HTTPException) as exc:
        await put_utterances_noop(db)
    assert exc.value.status_code == 500
    assert db.committed == 0 and db.rolled_back == 1
    assert db.pending_deletes == set() and len(db.rows) == 2


async def test_bulk_retry_is_noop_and_out_of_scope_ids_do_not_leak(app, db, embed):
    other = uuid.uuid4()
    topic = uuid.uuid4()
    db.rows.extend([utterance(other, skill_id=OTHER_SKILL_ID), utterance(topic, kind="topic")])
    ids = [UTTERANCE_ID, other, topic, uuid.uuid4()]
    response = await bulk_request(app, ids)
    assert response.json() == {"success": True, "deleted_utterance_ids": [str(UTTERANCE_ID)]}
    response = await bulk_request(app, ids)
    assert response.json() == {"success": True, "deleted_utterance_ids": []}
    assert {r.utterance_id for r in db.rows} == {OTHER_UTTERANCE_ID, other, topic}
    assert db.events.count("embedding") == 1
    embed.assert_called_once()
    # The no-op retry deletes nothing, so it adds no audit row.
    assert len(db.added) == 1


@pytest.mark.parametrize("failure", ["lookup", "fetch", "embedding", "commit", "model"])
async def test_bulk_failure_rolls_back_all_rows(app, db, embed, failure):
    db.failure = failure
    if failure == "model":
        embed.side_effect = RuntimeError("Model unavailable")
    response = await bulk_request(app, [UTTERANCE_ID, OTHER_UTTERANCE_ID])
    assert response.status_code == 500
    assert db.committed == 0 and db.rolled_back == 1
    assert len(db.rows) == 2 and not db.pending_deletes


@pytest.mark.parametrize("ids", [[], ["invalid"], [str(UTTERANCE_ID)] * 501])
async def test_bulk_validates_ids_and_batch_size(app, db, ids):
    assert (await bulk_request(app, ids)).status_code == 422
    assert not db.statements


@pytest.mark.parametrize("guard,status", [(routes._authenticated, 401), (routes._skill_edit_policy, 403)])
async def test_bulk_requires_authentication_and_edit_policy(app, db, guard, status):
    def deny():
        raise HTTPException(status_code=status)
    app.dependency_overrides[guard] = deny
    assert (await bulk_request(app, [UTTERANCE_ID])).status_code == status
    assert not db.statements


@pytest.mark.parametrize("missing", ["missing", "deleted"])
async def test_bulk_requires_active_parent_even_for_noop(app, db, missing):
    if missing == "missing":
        db.skill = None
    else:
        db.skill.deleted_at = "2026-09-17"
    assert (await bulk_request(app, [uuid.uuid4()])).status_code == 404
    assert db.committed == 0 and db.rolled_back == 1


async def test_bulk_invalid_skill_uuid(app, db):
    assert (await bulk_request(app, [UTTERANCE_ID], skill_id="invalid")).status_code == 400
    assert not db.statements


@pytest.mark.parametrize(
    "payload",
    [
        "11111111-1111-1111-1111-111111111111') OR TRUE --",
        "'; DROP TABLE skill_utterance; --",
    ],
)
async def test_bulk_rejects_sql_payloads_before_database_access(app, db, payload):
    assert (await bulk_request(app, [UTTERANCE_ID, payload])).status_code == 422
    response = await bulk_request(app, [UTTERANCE_ID], skill_id=payload)
    assert response.status_code == 400
    assert not db.executions
    assert db.committed == 0


@pytest.mark.parametrize("size", [1, 2, 500])
async def test_bulk_passes_uuid_values_separately_from_query_structure(app, db, size):
    ids = [uuid.uuid4() for _ in range(size)]
    db.rows = [utterance(value) for value in ids]
    response = await bulk_request(app, ids)
    assert response.status_code == 200
    assert set(response.json()["deleted_utterance_ids"]) == {str(value) for value in ids}

    # Inspect both row locks and the deletion using PostgreSQL's actual compiler.
    for statement, params in db.executions[:3]:
        compiled = statement.compile(dialect=postgresql.dialect())
        assert params is not None
        assert params["skill_id"] == SKILL_ID
        assert not any(
            isinstance(value, (uuid.UUID, list)) for value in compiled.params.values()
        )
        assert compiled.binds["skill_id"].type.python_type is uuid.UUID
        expanded = compiled.construct_expanded_state({**compiled.params, **params})
        assert str(SKILL_ID) not in expanded.statement
        if "skill_utterance" in expanded.statement:
            assert set(params["utterance_id"]) == set(ids)
            assert len(params["utterance_id"]) == len(ids)
            assert "skill_utterance.skill_id =" in expanded.statement
            assert "skill_utterance.utterance_type =" in expanded.statement
            assert compiled.binds["utterance_id"].expanding
            assert compiled.binds["utterance_id"].type.python_type is uuid.UUID
            assert " IN (" in expanded.statement
            assert all(str(value) not in expanded.statement for value in ids)
            assert set(ids).issubset(set(expanded.parameters.values()))


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("failure", ["child-lock", "parent-lock"])
async def test_busy_rows_roll_back_and_allow_retry(app, db, embed, bulk, failure):
    db.failure = failure
    response = await bulk_request(app, [UTTERANCE_ID]) if bulk else await delete_request(app)
    assert response.status_code == 409
    assert response.json()["detail"] == "Agent is being updated. Retry deletion."
    assert db.rolled_back == 1 and db.committed == 0
    assert not db.pending_deletes
    assert len(db.rows) == 2
    embed.assert_not_called()

    db.failure = None
    response = await bulk_request(app, [UTTERANCE_ID]) if bulk else await delete_request(app)
    assert response.status_code == 200
    assert db.committed == 1 and len(db.rows) == 1


def test_bulk_openapi_contract(app):
    spec = app.openapi()
    operation = spec["paths"]["/api/skills/{skill_id}/utterances/bulk-delete"]["post"]
    assert "409" in operation["responses"]
    assert operation["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith("/BulkDeleteUtterancesRequest")
    ids = spec["components"]["schemas"]["BulkDeleteUtterancesRequest"]["properties"]["utterance_ids"]
    assert ids["minItems"] == 1 and ids["maxItems"] == 500
    assert ids["items"]["format"] == "uuid"
