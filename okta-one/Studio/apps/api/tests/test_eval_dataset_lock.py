"""Tests for the per-dataset run lock (BTGAI-3313).

_acquire_dataset_lock and _release_dataset_lock are exercised directly against a fake
dispatching on rendered SQL, as in test_eval_studio_dataset.py — single ORM statements, cheaper
and more precise to pin here than through eval_run_routing/eval_cancel's full request-handling
machinery. The actual correlated-subquery SEMANTICS of the stale-lock reclaim (does Postgres
really evaluate it against the conflicting row, not some other row) are NOT re-provable with a
fake — those were verified directly against real Postgres during development; what's pinned
here is the SQL shape and the pure-Python boundary logic around it.

Four things carry the weight:

* **one statement, not read-then-write.** _acquire_dataset_lock's INSERT ... ON CONFLICT DO
  UPDATE ... WHERE (nobody alive holds it) closes the race window a SELECT-then-UPDATE would
  leave open between two concurrent callers. Pinned as SQL shape (ON CONFLICT + an EXISTS
  subquery against eval_jobs), not just behavior, since the atomicity is the point — a
  refactor that kept the same return value but split it into two statements would defeat the
  design invisibly to a behavior-only test.
* **stale-lock reclaim.** A held lock is reclaimable once its holder can no longer plausibly
  be doing work (status != running, or hasn't updated recently) — added after review flagged
  that a crashed/evicted pod would otherwise orphan the lock forever, since nothing else ever
  transitions that job out of "running".
* **the release guard.** _release_dataset_lock only clears the lock if `eval_id` still holds
  it — a stale release from a superseded run must not clear a newer holder's lock.
  eval_cancel deliberately does NOT call this anymore (also after review) — only
  _run_eval_background's finally-block release does, since that's the only place that knows
  the work has actually stopped.
* **the missing-row case.** A dataset with no prior StudioDataset row (anything from before
  this feature shipped) must still become lockable — the INSERT half of ON CONFLICT creates a
  minimal placeholder rather than leaving such datasets permanently unlockable.
"""
import uuid
from unittest.mock import AsyncMock

from sqlalchemy.dialects import postgresql

import eval_routes
from tests.sqlcapture import render


class FakeResult:
    def __init__(self, row=None):
        self._row = row

    def one_or_none(self):
        return self._row


class FakeSession:
    """Records every statement; returns a configurable "did the lock get acquired" row."""

    def __init__(self, *, acquired=True):
        self.statements = []
        # Raw statement objects too, alongside sqlcapture's rendered form — the release
        # test needs literal_binds to tell "SET to NULL" apart from "SET to eval_id" (both
        # spell the same bound-param name after render()'s suffix-stripping, so the merged
        # dict alone can't distinguish them).
        self.raw_statements = []
        self._row = ("acquired-dataset-id",) if acquired else None
        self.commit = AsyncMock()

    async def execute(self, stmt, params=None):
        self.statements.append(render(stmt, params))
        self.raw_statements.append(stmt)
        return FakeResult(row=self._row)


# ── acquire ────────────────────────────────────────────────────────────────────


async def test_acquire_is_a_single_insert_on_conflict_statement():
    db = FakeSession(acquired=True)
    eval_id = str(uuid.uuid4())

    got_it = await eval_routes._acquire_dataset_lock(db, dataset_id="ds-1", eval_id=eval_id)

    assert got_it is True
    assert len(db.statements) == 1
    sql, bound = db.statements[0]
    assert "INSERT INTO studio_datasets" in sql
    assert "ON CONFLICT" in sql
    assert "DO UPDATE" in sql
    # The WHERE clause is "nobody alive holds it" — an EXISTS-against-eval_jobs subquery
    # correlated on studio_datasets.locked_by_eval_id, not a bare IS NULL check — see the
    # stale-lock-reclaim tests below for why.
    assert "NOT (EXISTS" in sql or "NOT EXISTS" in sql
    assert "eval_jobs" in sql
    assert bound["dataset_id"] == "ds-1"
    assert bound["locked_by_eval_id"] == eval_id


async def test_acquire_where_clause_checks_status_and_recency():
    """Pins the two conditions that make a holder "still alive" — both must appear, or a
    reclaim could fire on a holder that's merely slow rather than actually dead."""
    db = FakeSession(acquired=True)

    await eval_routes._acquire_dataset_lock(db, dataset_id="ds-1", eval_id=str(uuid.uuid4()))

    sql, _ = db.statements[0]
    assert "eval_jobs.status" in sql
    assert "eval_jobs.updated_at" in sql


async def test_acquire_returns_false_when_already_locked():
    """The fake's execute() stands in for Postgres evaluating the WHERE clause and finding
    no match — RETURNING yields no row, exactly what a real conflicting acquire produces."""
    db = FakeSession(acquired=False)

    got_it = await eval_routes._acquire_dataset_lock(
        db, dataset_id="ds-1", eval_id=str(uuid.uuid4())
    )

    assert got_it is False


async def test_acquire_seeds_placeholder_fields_for_a_dataset_with_no_prior_row():
    """A dataset created before this feature shipped has no StudioDataset row — the INSERT
    half of ON CONFLICT must still let it become lockable, with empty (not fabricated)
    name/uploaded_by as the documented not-yet-backfilled sentinel."""
    db = FakeSession(acquired=True)

    await eval_routes._acquire_dataset_lock(
        db, dataset_id="pre-existing-ds", eval_id=str(uuid.uuid4())
    )

    _, bound = db.statements[0]
    assert bound["name"] == ""
    assert bound["uploaded_by"] == ""
    assert bound["description"] == ""


async def test_acquire_does_not_commit_itself():
    """The caller's transaction owns commit — same convention as _record_dataset — so the
    lock is only real once the eval_jobs insert alongside it commits too."""
    db = FakeSession(acquired=True)

    await eval_routes._acquire_dataset_lock(db, dataset_id="ds-1", eval_id=str(uuid.uuid4()))

    db.commit.assert_not_called()


# ── release ────────────────────────────────────────────────────────────────────


async def test_release_only_clears_the_lock_if_this_eval_id_still_holds_it():
    """The load-bearing guard: even though eval_cancel no longer calls this directly (only
    _run_eval_background's own finally-block release does, post-review), the guard still
    matters — a slow-to-notice-cancellation task's eventual release must not clear whatever a
    DIFFERENT, newer run has since acquired via the stale-lock reclaim path.
    _release_dataset_lock opens its own AsyncSessionLocal (unlike _acquire_dataset_lock, which
    is handed a session), so that's patched here rather than passed in."""
    eval_id = str(uuid.uuid4())
    db = FakeSession()

    class _SessionCM:
        async def __aenter__(self):
            return db

        async def __aexit__(self, *exc):
            return False

    original = eval_routes.AsyncSessionLocal
    eval_routes.AsyncSessionLocal = lambda: _SessionCM()
    try:
        await eval_routes._release_dataset_lock("ds-1", eval_id)
    finally:
        eval_routes.AsyncSessionLocal = original

    sql, bound = db.statements[0]
    assert "UPDATE studio_datasets" in sql
    assert bound["dataset_id"] == "ds-1"

    # render()'s bound-param dict collapses the SET target and the WHERE guard onto one name
    # here (both are spelled locked_by_eval_id), so "SET to NULL" vs "SET to eval_id" can't be
    # told apart from that dict alone — compile with literal_binds instead, which inlines the
    # actual values into the SQL text.
    literal_sql = str(
        db.raw_statements[0].compile(
            dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
        )
    )
    assert "SET locked_by_eval_id=NULL" in literal_sql
    assert f"studio_datasets.locked_by_eval_id = '{eval_id}'" in literal_sql
    db.commit.assert_awaited()
