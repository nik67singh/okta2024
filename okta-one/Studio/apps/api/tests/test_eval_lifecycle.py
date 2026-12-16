"""How a run reaches a final state, and how an abandoned run is closed (BTGAI-3366).

The statements are checked against a fake session by their SQL, as in test_eval_dataset_lock.py. What
Postgres does with them (the CASE on a cancelled row, a second sweep finding nothing) was proven
against a real database during development and is not re-provable with a fake.
"""
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.dialects import postgresql

import eval_lifecycle
import eval_routes
from tests.sqlcapture import render


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._rows)


class FakeSession:
    def __init__(self, *, rows=(), columns_ready=True):
        self.statements = []
        self.raw = []
        self.rows = list(rows)
        self.commit = AsyncMock()
        self.columns_ready = columns_ready

    async def execute(self, stmt, params=None):
        self.statements.append(render(stmt, params))
        self.raw.append(stmt)
        return _Result(self.rows)


def literal(stmt) -> str:
    """The statement with its values inline, for asserting on what it matches and what it sets."""
    return " ".join(
        str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})).split()
    )


@pytest.fixture
def session(monkeypatch):
    holder = {}

    def make(**kw):
        holder["db"] = FakeSession(**kw)

        @asynccontextmanager
        async def local():
            yield holder["db"]

        monkeypatch.setattr(eval_lifecycle, "AsyncSessionLocal", local)

        async def ready(db):
            return db.columns_ready

        monkeypatch.setattr(eval_lifecycle, "columns_ready", ready)
        return holder["db"]

    return make


async def test_finishing_is_one_guarded_update_that_never_touches_a_closed_run(session):
    db = session(rows=[("completed",)])

    assert await eval_lifecycle.finish_job("e1", "completed", accuracy_pct=50.0) is True

    assert len(db.raw) == 1
    sql = literal(db.raw[0])
    assert sql.startswith("UPDATE eval_jobs SET")
    where = sql.split(" WHERE ")[1].split(" RETURNING")[0]
    # Only a live run, or one cancelled while its worker was still going, can be finished: a run
    # that is already completed or errored (say, closed by the sweeper) is never reopened.
    assert "'queued'" in where and "'running'" in where and "'cancelling'" in where
    assert "'cancelled'" in where
    assert "'completed'" not in where and "'error'" not in where
    assert "CASE WHEN (eval_jobs.status IN" in sql  # a cancelled run stays cancelled


async def test_a_run_that_was_already_closed_reports_that_it_was_not_finished_again(session):
    session(rows=[])

    assert await eval_lifecycle.finish_job("e1", "completed") is False


async def test_finishing_wipes_the_cookie_and_the_lease(session):
    db = session(rows=[("completed",)])

    await eval_lifecycle.finish_job("e1", "completed")

    sql, _ = db.statements[0]
    assert "bff_session_enc=" in sql.replace(" ", "") and "lease_expires_at=" in sql.replace(" ", "")


async def test_finishing_against_a_database_without_the_new_columns_leaves_them_out(session):
    db = session(rows=[("completed",)], columns_ready=False)

    await eval_lifecycle.finish_job("e1", "completed")

    sql, _ = db.statements[0]
    assert "bff_session_enc" not in sql and "lease_expires_at" not in sql


async def test_renewing_a_lease_does_nothing_before_the_migration(session):
    db = session(columns_ready=False)

    await eval_lifecycle.renew_lease("e1", worker="pod-1")

    assert db.statements == []


async def test_renewing_names_the_worker_and_only_touches_live_runs(session):
    db = session()

    await eval_lifecycle.renew_lease("e1", worker="pod-1", progress=True)

    sql, bound = db.statements[0]
    assert bound["claimed_by"] == "pod-1" and "last_progress_at" in sql
    assert "eval_jobs.status IN" in sql


async def test_the_sweeper_does_nothing_before_the_migration(session):
    db = session(columns_ready=False)

    assert await eval_lifecycle.reap_abandoned_runs() == 0
    assert db.statements == []


async def test_the_sweeper_closes_lapsed_runs_and_frees_their_datasets(session):
    db = session(rows=[("e1", "ds-1", "error"), ("e2", "ds-2", "cancelled")])

    assert await eval_lifecycle.reap_abandoned_runs() == 2

    sqls = [s for s, _ in db.statements]
    assert sqls[0].startswith("UPDATE eval_jobs") and "lease_expires_at <" in sqls[0]
    assert "updated_at <" in sqls[0]  # a run with no lease is judged by its last update
    reaped = literal(db.raw[0])
    # a run nobody works on any more must not keep the user's cookie, or its lease
    assert "bff_session_enc=NULL" in reaped.replace(" ", "")
    assert "lease_expires_at=NULL" in reaped.replace(" ", "")
    # Literal binds, because the SET value and the WHERE value share a bind name once normalised.
    unlock = [
        str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
        for stmt in db.raw[1:]
        if str(stmt).startswith("UPDATE studio_datasets")
    ]
    assert len(unlock) == 2
    # each clears the lock, and only if that run still holds it
    assert all("SET locked_by_eval_id=NULL" in sql for sql in unlock)
    assert "locked_by_eval_id = 'e1'" in unlock[0] and "dataset_id = 'ds-1'" in unlock[0]


async def test_update_eval_job_sends_final_statuses_through_the_one_guarded_finisher():
    finish = AsyncMock()
    with patch.object(eval_lifecycle, "finish_job", finish):
        await eval_routes._update_eval_job("e1", status="completed", accuracy_pct=10.0, results=[])
        await eval_routes._update_eval_job("e1", status="error", error="boom")

    assert finish.await_args_list[0].args == ("e1", "completed")
    assert finish.await_args_list[0].kwargs == {"error": None, "accuracy_pct": 10.0, "results": []}
    assert finish.await_args_list[1].args == ("e1", "error")
    assert finish.await_args_list[1].kwargs["error"] == "boom"


async def test_cancelling_a_queued_run_is_allowed():
    cancelled = AsyncMock()
    job = {"status": "queued", "dataset_id": "d"}
    with (
        patch.object(eval_routes, "_get_eval_job", AsyncMock(return_value=job)),
        patch.object(eval_routes, "_update_eval_job", cancelled),
        patch.object(eval_routes, "_fetch_dataset_name", AsyncMock(return_value="n")),
        patch.object(eval_routes, "_audit"),
    ):
        out = await eval_routes.eval_cancel("e1", principal=type("P", (), {"email": "a@x"})())

    assert out["status"] == "cancelled"
    cancelled.assert_awaited_once_with("e1", status="cancelled")


async def test_the_lease_sweeper_leaves_queue_runs_to_the_queue(session):
    """A queue run's lease lapses whenever its pod goes away, but its messages come back for another
    pod; only the queue's stall sweeper may close it."""
    db = session(rows=[])

    await eval_lifecycle.reap_abandoned_runs()

    assert "eval_jobs.answers_prefix IS NULL" in literal(db.raw[0])


async def test_a_queue_finalizer_only_publishes_onto_a_run_without_an_archive(session):
    db = session(rows=[("completed",)])

    await eval_lifecycle.finish_job("e1", "completed", unarchived_only=True, results_key="k")

    assert "eval_jobs.results_key IS NULL" in literal(db.raw[0])


async def test_an_in_process_finisher_does_not_require_a_missing_archive(session):
    db = session(rows=[("completed",)])

    await eval_lifecycle.finish_job("e1", "completed")

    assert "results_key IS NULL" not in literal(db.raw[0])
