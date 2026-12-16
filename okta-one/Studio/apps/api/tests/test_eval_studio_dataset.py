"""Tests for the StudioDataset write path (BTGAI-3313).

_record_dataset is exercised directly against a fake dispatching on rendered SQL, as in
test_skill_owners_write.py — it's a single ORM statement, and asserting its shape here is
cheaper and more precise than re-deriving it through eval_create_dataset/eval_upload_dataset's
full LangSmith-faking machinery (that wiring is already covered by test_eval_audit.py's
"records a studio dataset row" tests, which assert _record_dataset is CALLED with the right
arguments — this file asserts what it DOES with them).

One thing carries the weight: **ON CONFLICT DO NOTHING, not a plain INSERT.** A retry after a
partial prior failure (LangSmith dataset created, but this insert never ran) must not raise a
duplicate-key error — the row from whichever attempt landed first is the one that sticks.
"""
import uuid
from unittest.mock import AsyncMock

import eval_routes
from tests.sqlcapture import render


class FakeSession:
    """Records every statement passed to execute(); does not need to return anything —
    _record_dataset never reads the result."""

    def __init__(self):
        self.statements = []
        self.commit = AsyncMock()

    async def execute(self, stmt, params=None):
        self.statements.append(render(stmt, params))


async def test_inserts_the_dataset_with_the_given_fields():
    db = FakeSession()
    dataset_id = str(uuid.uuid4())

    await eval_routes._record_dataset(
        db,
        dataset_id=dataset_id,
        name="Billing QA",
        description="desc",
        uploaded_by="alice@okta.com",
    )

    assert len(db.statements) == 1
    sql, bound = db.statements[0]
    assert "INSERT INTO studio_datasets" in sql
    assert bound["dataset_id"] == dataset_id
    assert bound["name"] == "Billing QA"
    assert bound["description"] == "desc"
    assert bound["uploaded_by"] == "alice@okta.com"


async def test_uses_on_conflict_do_nothing_not_a_plain_insert():
    """A retry after a partial prior failure (the LangSmith dataset exists, but this
    insert never ran) must not raise a duplicate-key error on the second attempt."""
    db = FakeSession()

    await eval_routes._record_dataset(
        db, dataset_id=str(uuid.uuid4()), name="X", description="", uploaded_by="a@okta.com"
    )

    sql, _ = db.statements[0]
    assert "ON CONFLICT" in sql
    assert "DO NOTHING" in sql


async def test_does_not_commit_itself():
    """Does NOT commit — the caller's transaction owns that (same convention as grant_owner),
    so a later failure in the same request rolls this insert back with it."""
    db = FakeSession()

    await eval_routes._record_dataset(
        db, dataset_id=str(uuid.uuid4()), name="X", description="", uploaded_by="a@okta.com"
    )

    db.commit.assert_not_called()
