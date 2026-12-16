"""Tests for PATCH /api/skills/{skill_id}/utterances/{utterance_id}.

The bulk path (PUT /api/skills/{id} with an `utterances` list, covered in
test_skill_owners_write.py) deletes and reinserts every utterance row on the skill. This endpoint
is the targeted alternative: edit one row's text, re-embed just that row, and leave siblings
untouched. Handler is exercised directly (not through an HTTP client) with a fake AsyncSession
that dispatches on rendered SQL text, matching the style in test_skill_owners_write.py.

The shared locking helper locks the parent first, then every authored sibling in ID order.
Those locks cover deduplication, the write, and the parent embedding refresh until commit.

The embedding model and skill-level embedding regeneration are patched out — this test suite is
about the endpoint's row-selection, dedup, and no-op logic, not about fastembed or Bedrock.
"""
import inspect
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import DBAPIError

import skills.helpers as skill_helpers
import skills.routes as skill_routes
from schemas import EditUtteranceRequest
from tests.sqlcapture import render

SKILL_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_SKILL_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
UTTERANCE_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
SIBLING_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")

ORIGINAL_TEXT = "how do I reset my password"
CREATED_AT = datetime(2026, 9, 17, 9, 30, tzinfo=timezone.utc)


class FakeResult:
    def __init__(self, *, rows=None, value=None, rowcount=1):
        self._rows = rows or []
        self._value = value
        self.rowcount = rowcount

    def scalar_one_or_none(self):
        return self._value

    def scalars(self):
        return self

    def all(self):
        return self._rows

    def __iter__(self):
        return iter(self._rows)


def _utterance_row(utterance_id=UTTERANCE_ID, skill_id=SKILL_ID, text=ORIGINAL_TEXT, utype="utterance"):
    return SimpleNamespace(
        utterance_id=utterance_id, skill_id=skill_id, utterance_text=text, utterance_type=utype,
        created_by="original.author@okta.com", created_at=CREATED_AT,
        last_updated_by="previous.editor@okta.com", updated_at=CREATED_AT,
    )


def _skill_row(skill_id=SKILL_ID, deleted=False):
    return SimpleNamespace(
        skill_id=skill_id,
        skill_name="Password Reset",
        skill_description="Helps users reset passwords",
        deleted_at=None if not deleted else "2026-01-01",
        updated_at=None,
        last_updated_by=None,
    )


class FakeSession:
    """Serves the small, fixed set of statements edit_skill_utterance issues.

    `skill_utterances` is the full set of 'utterance'-type rows the FOR UPDATE lookup finds for
    the skill (empty/missing-target list models "not found"). `update_rowcount` lets a test
    model the write racing a concurrent delete. `skill` backs the audit-field update and the
    skill-level embedding refetch after a successful write.
    """

    def __init__(self, *, skill_utterances=None, update_rowcount=1, skill=None):
        self.skill_utterances = skill_utterances if skill_utterances is not None else []
        self.update_rowcount = update_rowcount
        self.skill = skill if skill is not None else _skill_row()
        self.updates = []
        self.events = []
        self.failure = None
        self.committed = 0
        self.rolled_back = 0
        self.added = []

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)

        if "UPDATE skill_utterance" in sql:
            self.events.append("update")
            self.updates.append(bound)
            return FakeResult(rowcount=self.update_rowcount)

        if "UPDATE skill SET embedding" in sql:
            self.events.append("embedding-write")
            if self.failure == "embedding-write":
                raise RuntimeError("embedding write failed")
            return FakeResult()

        if "FOR UPDATE" in sql and "skill_utterance" in sql:
            self.events.append("child-lock")
            assert "ORDER BY skill_utterance.utterance_id FOR UPDATE NOWAIT" in sql
            self._check_lock_failure("child-lock", sql, bound)
            return FakeResult(rows=self.skill_utterances)

        if "FROM skill_utterance" in sql:
            self.events.append("fetch")
            return FakeResult(rows=self.skill_utterances)

        if "FROM skill" in sql:
            self.events.append("parent-lock")
            assert "FOR UPDATE NOWAIT" in sql
            self._check_lock_failure("parent-lock", sql, bound)
            skill = self.skill if self.skill and self.skill.deleted_at is None else None
            return FakeResult(value=skill)

        raise AssertionError(f"unexpected statement: {sql}")

    def add(self, row):
        self.events.append("audit")
        self.added.append(row)

    async def commit(self):
        self.events.append("commit")
        self.committed += 1

    async def rollback(self):
        self.rolled_back += 1

    async def refresh(self, row):
        self.events.append("refresh")
        row.utterance_text = self.updates[-1]["txt"]
        row.last_updated_by = self.updates[-1]["usr"]

    def _check_lock_failure(self, stage, sql, bound):
        if self.failure == stage:
            error = Exception("Lock unavailable")
            error.sqlstate = "55P03"
            raise DBAPIError(sql, bound, error)


@contextmanager
def _patched_embedding():
    """Patch context: skip fastembed/Bedrock, just prove the call happened.

    Patches the name in both modules: the route calls its own import, while the real
    `_generate_and_store_embedding` resolves it from `skills.helpers`. Yields the routes mock.
    """
    model = SimpleNamespace(embed=lambda texts: iter([SimpleNamespace(tolist=lambda: [0.1, 0.2])]))
    with (
        patch.object(skill_routes, "_get_embedding_model", return_value=model) as routes_mock,
        patch.object(skill_helpers, "_get_embedding_model", return_value=model),
    ):
        yield routes_mock


async def _edit(session, *, skill_id=SKILL_ID, utterance_id=UTTERANCE_ID, text=ORIGINAL_TEXT):
    return await skill_routes.edit_skill_utterance(
        str(skill_id),
        str(utterance_id),
        EditUtteranceRequest(utterance_text=text),
        db=session,
        authorization=None,
        principal=None,
    )


async def test_happy_path_updates_text_embedding_and_skill_audit_fields():
    session = FakeSession(
        skill_utterances=[_utterance_row(), _utterance_row(utterance_id=SIBLING_ID, text="something unrelated")],
        skill=_skill_row(),
    )
    with _patched_embedding(), patch.object(
        skill_routes, "_fetch_utterances", return_value=[]
    ), patch.object(skill_routes, "_generate_and_store_embedding") as regen:
        result = await _edit(session, text="how do I change my password")

    assert result.utterance_text == "how do I change my password"
    assert result.last_updated_by == "system"
    assert result.utterance_id == str(UTTERANCE_ID)
    assert result.created_by == "original.author@okta.com"
    assert result.created_at == CREATED_AT
    assert len(session.updates) == 1
    assert session.updates[0]["txt"] == "how do I change my password"
    assert session.committed == 1
    # The audit row is staged before the commit, so it lands in the same transaction.
    assert session.events == ["parent-lock", "child-lock", "update", "refresh", "audit", "commit"]
    [audit_row] = session.added
    assert audit_row.action == "skill_utterance.edit"
    # Only a flag: utterance text is never copied into the audit log.
    assert audit_row.changes == {"utterances": {"changed": True}}
    assert regen.called
    assert session.skill.updated_at is not None
    assert session.skill.last_updated_by == "system"


async def test_noop_save_skips_embed_and_write():
    session = FakeSession(skill_utterances=[_utterance_row()])
    with _patched_embedding() as embed_patch, patch.object(skill_routes, "_generate_and_store_embedding") as regen:
        result = await _edit(session, text=ORIGINAL_TEXT)

    assert result.utterance_text == ORIGINAL_TEXT
    assert result.last_updated_by == "previous.editor@okta.com"
    assert result.created_by == "original.author@okta.com"
    assert result.created_at == CREATED_AT
    assert session.updates == []
    assert session.committed == 0
    assert session.rolled_back == 1
    assert not regen.called
    embed_patch.assert_not_called()


async def test_noop_save_trims_whitespace_before_comparing():
    session = FakeSession(skill_utterances=[_utterance_row()])
    with _patched_embedding(), patch.object(skill_routes, "_generate_and_store_embedding"):
        result = await _edit(session, text=f"  {ORIGINAL_TEXT}  ")

    assert result.utterance_text == ORIGINAL_TEXT
    assert session.updates == []


async def test_unknown_utterance_id_is_404():
    session = FakeSession(skill_utterances=[])
    with pytest.raises(HTTPException) as exc:
        await _edit(session, text="new text")
    assert exc.value.status_code == 404


async def test_utterance_from_a_different_skill_is_404_not_a_cross_skill_edit():
    """The lookup filters on skill_id too, so a row that belongs to another skill never
    appears in this skill's locked set — the fake's empty list stands in for that."""
    session = FakeSession(skill_utterances=[])
    with pytest.raises(HTTPException) as exc:
        await _edit(session, skill_id=OTHER_SKILL_ID, text="new text")
    assert exc.value.status_code == 404


async def test_blank_text_is_400():
    session = FakeSession(skill_utterances=[_utterance_row()])
    with pytest.raises(HTTPException) as exc:
        await _edit(session, text="   ")
    assert exc.value.status_code == 400
    assert session.updates == []


async def test_malformed_skill_id_is_400_not_500():
    session = FakeSession(skill_utterances=[_utterance_row()])
    with pytest.raises(HTTPException) as exc:
        await skill_routes.edit_skill_utterance(
            "not-a-uuid",
            str(UTTERANCE_ID),
            EditUtteranceRequest(utterance_text="new text"),
            db=session,
            authorization=None,
            principal=None,
        )
    assert exc.value.status_code == 400
    assert session.updates == []


async def test_malformed_utterance_id_is_400_not_500():
    session = FakeSession(skill_utterances=[_utterance_row()])
    with pytest.raises(HTTPException) as exc:
        await skill_routes.edit_skill_utterance(
            str(SKILL_ID),
            "not-a-uuid",
            EditUtteranceRequest(utterance_text="new text"),
            db=session,
            authorization=None,
            principal=None,
        )
    assert exc.value.status_code == 400
    assert session.updates == []


async def test_duplicate_text_against_a_sibling_is_409():
    session = FakeSession(
        skill_utterances=[
            _utterance_row(),
            _utterance_row(utterance_id=SIBLING_ID, text="How Do I Change My Password"),
        ],
    )
    with _patched_embedding(), patch.object(skill_routes, "_generate_and_store_embedding"):
        with pytest.raises(HTTPException) as exc:
            await _edit(session, text="how do i change my password")

    assert exc.value.status_code == 409
    assert session.updates == []
    assert session.rolled_back == 1


@pytest.mark.parametrize("stage", ["parent-lock", "child-lock"])
async def test_busy_mutation_rolls_back_and_allows_retry(stage):
    session = FakeSession(skill_utterances=[_utterance_row()])
    session.failure = stage
    with _patched_embedding() as model:
        with pytest.raises(HTTPException) as exc:
            await _edit(session)
        assert exc.value.status_code == 409
        assert session.rolled_back == 1 and session.committed == 0
        assert session.updates == []
        model.assert_not_called()
        session.failure = None
        result = await _edit(session)
        assert result.utterance_text == ORIGINAL_TEXT
        assert session.rolled_back == 2


@pytest.mark.parametrize("missing", ["missing", "deleted"])
async def test_patch_requires_an_active_parent(missing):
    session = FakeSession(skill_utterances=[_utterance_row()])
    session.skill = None if missing == "missing" else _skill_row(deleted=True)
    with pytest.raises(HTTPException) as exc:
        await _edit(session)
    assert exc.value.status_code == 404
    assert session.events == ["parent-lock"]
    assert session.rolled_back == 1


async def test_embedding_uses_updated_text_before_commit():
    session = FakeSession(skill_utterances=[_utterance_row()])

    async def regenerate(db, skill_id, name, description, *, utterances, raise_on_error):
        assert raise_on_error is True
        assert db.committed == 0
        assert utterances == ["Updated question"]
        db.events.append("embedding")

    with (
        _patched_embedding(),
        patch.object(
            skill_routes, "_generate_and_store_embedding", side_effect=regenerate
        ),
    ):
        await _edit(session, text="Updated question")
    assert session.events[-4:] == ["fetch", "embedding", "audit", "commit"]


async def test_embedding_write_failure_releases_locks_without_commit():
    """Runs the real embedding helper. It swallows errors unless the edit route asks it to
    raise, so this fails if `raise_on_error=True` is dropped from the route's call."""
    session = FakeSession(skill_utterances=[_utterance_row()])
    session.failure = "embedding-write"
    with _patched_embedding():
        with pytest.raises(HTTPException) as exc:
            await _edit(session, text="Updated question")
    assert exc.value.status_code == 500
    assert "embedding-write" in session.events
    assert session.committed == 0 and session.rolled_back == 1


async def test_topic_type_row_is_not_editable_via_this_endpoint():
    """The lookup is scoped to utterance_type == 'utterance', so a topic row with this id
    never enters the locked set — modeled as not-found."""
    session = FakeSession(skill_utterances=[])
    with pytest.raises(HTTPException) as exc:
        await _edit(session, text="new topic text")
    assert exc.value.status_code == 404


async def test_row_deleted_between_lock_and_write_is_404_not_a_silent_success():
    """A rowcount of 0 on the UPDATE means the row the lock found is gone by the time the
    write lands — the only way that happens is a concurrent delete/bulk-replace. That must
    surface as not-found, not a 200 for a write that never took effect."""
    session = FakeSession(skill_utterances=[_utterance_row()], update_rowcount=0)
    with _patched_embedding():
        with pytest.raises(HTTPException) as exc:
            await _edit(session, text="how do I change my password")

    assert exc.value.status_code == 404
    assert session.rolled_back == 1


def test_the_patch_route_carries_the_skill_edit_policy_on_the_path_skill():
    route = next(
        r
        for r in skill_routes.router.routes
        if getattr(r, "path", None) == "/api/skills/{skill_id}/utterances/{utterance_id}"
        and "PATCH" in (getattr(r, "methods", None) or set())
    )

    def policies(dependant):
        found = []
        for dep in dependant.dependencies:
            if getattr(dep.call, "__qualname__", "").startswith("require_policy."):
                bound = inspect.getclosurevars(dep.call).nonlocals
                found.append(
                    (bound["resource"].value, bound["action"].value,
                     bound["entity_type"].value, bound["path_param"])
                )
            found.extend(policies(dep))
        return found

    assert policies(route.dependant) == [("skill", "edit", "skill", "skill_id")]
