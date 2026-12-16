"""The queue worker's own SQL (BTGAI-3366), checked by statement against a fake session."""
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.dialects import postgresql

import eval_queue_worker as worker
import eval_routes
import eval_storage


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def first(self):
        return self._rows[0] if self._rows else None


class FakeSession:
    def __init__(self, rows=()):
        self.rows = list(rows)
        self.raw = []
        self.commit = AsyncMock()

    async def execute(self, stmt, params=None):
        self.raw.append(stmt)
        return _Result(self.rows)


def literal(stmt) -> str:
    return " ".join(
        str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})).split()
    )


@pytest.fixture
def db(monkeypatch):
    holder = {}

    def make(rows=()):
        holder["db"] = FakeSession(rows)

        @asynccontextmanager
        async def local():
            yield holder["db"]

        monkeypatch.setattr(worker, "AsyncSessionLocal", local)
        return holder["db"]

    return make


async def test_a_result_is_counted_only_into_a_live_run(db):
    session = db(rows=[])

    assert await worker._count_result("e1", matched=True) is None
    sql = literal(session.raw[0])
    assert "eval_jobs.status IN ('queued', 'running')" in sql


async def test_a_counted_result_returns_progress(db):
    db(rows=[(3, 5)])

    assert await worker._count_result("e1", matched=False) == (3, 5)


async def test_progress_repair_never_lowers_the_counters(db):
    session = db()

    await worker._sync_progress("e1", 4)

    sql = literal(session.raw[0])
    assert "eval_jobs.progress_done < 4" in sql and "status IN ('queued', 'running')" in sql


async def test_a_result_that_lost_the_race_to_a_cancel_is_neither_counted_nor_published():
    job = SimpleNamespace(eval_id="e1", answers_prefix="p/", eval_type="routing_quality",
                          experiment_id="x", dataset_id="d", created_by="a")
    publish = AsyncMock()
    with patch.object(eval_storage, "put_json_if_absent", AsyncMock(return_value=True)), \
         patch.object(worker, "_count_result", AsyncMock(return_value=None)), \
         patch.object(worker, "finalize", AsyncMock()) as finalize, \
         patch.object(eval_routes, "_publish_to_langsmith", publish):
        await worker._record(job, 0, {}, {"run_start": None}, {"match": True})

    publish.assert_not_called()
    finalize.assert_not_called()


async def test_a_result_already_stored_triggers_a_reconcile():
    job = SimpleNamespace(eval_id="e1", answers_prefix="p/", created_by="a", dataset_id="d")
    with patch.object(eval_storage, "put_json_if_absent", AsyncMock(return_value=False)), \
         patch.object(worker, "_reconcile", AsyncMock()) as reconcile, \
         patch.object(worker, "_count_result", AsyncMock()) as count:
        await worker._record(job, 0, {}, None, {"match": True})

    reconcile.assert_awaited_once_with(job)
    count.assert_not_called()
