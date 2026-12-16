"""Starting and cancelling a run on the queue pipeline, and the SQS client (BTGAI-3366)."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

import config
import eval_lifecycle
import eval_queue
import eval_routes
import eval_secrets
import eval_storage
from tests.sqlcapture import render

KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="  # base64 of 32 bytes


class _Rows:
    def __init__(self, first=None):
        self._first = first

    def first(self):
        return self._first


class LaunchSession:
    def __init__(self, *, already_running=False):
        self.already_running = already_running
        self.statements = []
        self.added = []
        self.committed = False
        self.rolled_back = False

    async def execute(self, stmt, params=None):
        sql, bound = render(stmt, params)
        self.statements.append(f"{sql} {bound}")
        if "eval_jobs" in sql:
            return _Rows(("existing",) if self.already_running else None)
        return _Rows()

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        pass

    async def commit(self):
        self.committed = True

    async def rollback(self):
        self.rolled_back = True

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def _queue_on():
    return patch.multiple(
        config,
        EVAL_QUEUE_ENABLED=True,
        EVAL_QUEUE_URL="https://sqs.example/q",
        EVAL_BUCKET="bucket",
        EVAL_SESSION_KEY=KEY,
    )


async def _launch(session, columns_ready=True, **overrides):
    arguments = dict(
        skill_ids=["s1"],
        dataset_id="ds-1",
        eval_type="routing_quality",
        okta_one_session="the-cookie",
        created_by="alice@okta.com",
        created_by_id="user-1",
    )
    arguments.update(overrides)
    with patch.object(eval_routes, "AsyncSessionLocal", lambda: session), \
         patch.object(eval_lifecycle, "columns_ready", AsyncMock(return_value=columns_ready)), \
         patch.object(eval_routes, "_fetch_dataset_name", AsyncMock(return_value="DS")), \
         patch.object(eval_routes, "_audit"):
        return await eval_routes._launch_eval_run(**arguments)


def test_the_queue_is_off_unless_every_piece_is_set():
    with _queue_on():
        assert eval_queue.is_enabled()
    for missing in ("EVAL_QUEUE_ENABLED", "EVAL_QUEUE_URL", "EVAL_BUCKET", "EVAL_SESSION_KEY"):
        with _queue_on(), patch.object(config, missing, "" if missing != "EVAL_QUEUE_ENABLED" else False):
            assert not eval_queue.is_enabled(), missing


async def test_flag_off_starts_the_in_process_runner_as_before():
    session = LaunchSession()
    with patch.object(eval_routes, "_acquire_dataset_lock", AsyncMock(return_value=True)), \
         patch.object(eval_routes, "_run_eval_background", MagicMock()), \
         patch.object(eval_routes.asyncio, "create_task") as create_task, \
         patch.object(eval_queue, "send_start", AsyncMock()) as send_start:
        await _launch(session)

    create_task.assert_called_once()
    send_start.assert_not_called()
    # The in-process launcher inserts with a Core statement naming only the original columns.
    insert_sql = next(sql for sql in session.statements if sql.startswith("INSERT INTO eval_jobs"))
    assert "'running'" in insert_sql or "running" in insert_sql
    assert "answers_prefix" not in insert_sql and "bff_session_enc" not in insert_sql


async def test_a_queued_run_stores_an_encrypted_cookie_and_sends_one_start_message():
    session = LaunchSession()
    with _queue_on(), patch.object(eval_queue, "send_start", AsyncMock()) as send_start, \
         patch.object(eval_routes, "_acquire_dataset_lock", AsyncMock()) as lock:
        eval_id = await _launch(session)

    job = session.added[0]
    assert job.status == "queued"
    assert job.answers_prefix == f"eval-answers/ds-1/user-1/{eval_id}/"
    assert b"the-cookie" not in job.bff_session_enc
    with _queue_on():
        assert eval_secrets.decrypt_session(eval_id, job.bff_session_enc) == "the-cookie"
    send_start.assert_awaited_once_with(eval_id)
    # No dataset lock on the queue path: other users may run the same dataset.
    lock.assert_not_called()
    assert session.committed


async def test_the_same_user_cannot_start_a_second_run_on_the_dataset():
    session = LaunchSession(already_running=True)
    with _queue_on(), patch.object(eval_queue, "send_start", AsyncMock()) as send_start:
        with pytest.raises(HTTPException) as raised:
            await _launch(session)

    assert raised.value.status_code == 409
    assert session.rolled_back and not session.added
    send_start.assert_not_called()


async def test_the_per_user_check_is_serialized_and_scoped_to_that_user_and_dataset():
    session = LaunchSession()
    with _queue_on(), patch.object(eval_queue, "send_start", AsyncMock()):
        await _launch(session)

    lock_sql, check_sql = session.statements[0], session.statements[1]
    assert "pg_advisory_xact_lock" in lock_sql
    assert "eval_jobs.created_by" in check_sql and "eval_jobs.dataset_id" in check_sql
    assert "queued" in check_sql and "running" in check_sql and "cancelling" in check_sql


async def test_a_run_that_cannot_be_queued_is_closed_not_left_waiting():
    session = LaunchSession()
    with _queue_on(), \
         patch.object(eval_queue, "send_start", AsyncMock(side_effect=RuntimeError("sqs down"))), \
         patch.object(eval_lifecycle, "finish_job", AsyncMock()) as finish:
        with pytest.raises(HTTPException) as raised:
            await _launch(session)

    assert raised.value.status_code == 503
    finish.assert_awaited_once()
    assert finish.await_args.args[1] == "error"


async def test_cancelling_a_queue_run_finalizes_it_in_the_background():
    job = {"status": "running", "queued_run": True, "dataset_id": "ds-1"}
    with patch.object(eval_routes, "_get_eval_job", AsyncMock(return_value=job)), \
         patch.object(eval_routes, "_update_eval_job", AsyncMock()) as update, \
         patch.object(eval_routes, "_fetch_dataset_name", AsyncMock(return_value="DS")), \
         patch.object(eval_routes, "_audit"), \
         patch.object(eval_routes, "_spawn") as spawn, \
         patch.object(eval_routes.eval_queue_worker, "finalize", MagicMock(return_value="coro")):
        result = await eval_routes.eval_cancel("e-1", principal=SimpleNamespace(email="a@x"))

    assert result["status"] == "cancelled"
    update.assert_awaited_once_with("e-1", status="cancelled")
    spawn.assert_called_once_with("coro")


async def test_cancelling_an_in_process_run_does_not_touch_the_queue():
    job = {"status": "running", "queued_run": False, "dataset_id": "ds-1"}
    with patch.object(eval_routes, "_get_eval_job", AsyncMock(return_value=job)), \
         patch.object(eval_routes, "_update_eval_job", AsyncMock()), \
         patch.object(eval_routes, "_fetch_dataset_name", AsyncMock(return_value="DS")), \
         patch.object(eval_routes, "_audit"), \
         patch.object(eval_routes, "_spawn") as spawn:
        await eval_routes.eval_cancel("e-1", principal=SimpleNamespace(email="a@x"))

    spawn.assert_not_called()


# ── the SQS client ───────────────────────────────────────────────────────────────


class FakeSqs:
    def __init__(self, fail_first=0):
        self.batches = []
        self.fail_first = fail_first

    def send_message_batch(self, QueueUrl, Entries):
        self.batches.append(Entries)
        if self.fail_first:
            self.fail_first -= 1
            return {"Failed": [{"Id": Entries[0]["Id"]}]}
        return {"Successful": [{"Id": e["Id"]} for e in Entries]}


async def test_questions_go_out_in_batches_of_ten_grouped_by_run():
    sqs = FakeSqs()
    with patch.object(eval_queue, "_sqs", lambda: sqs), patch.object(config, "EVAL_QUEUE_FAIR", True):
        await eval_queue.send_questions("e-1", list(range(23)))

    assert [len(batch) for batch in sqs.batches] == [10, 10, 3]
    bodies = [json.loads(e["MessageBody"]) for batch in sqs.batches for e in batch]
    assert [b["index"] for b in bodies] == list(range(23))
    assert all(b == {"kind": "question", "eval_id": "e-1", "index": b["index"]} for b in bodies)
    assert all(e["MessageGroupId"] == "e-1" for batch in sqs.batches for e in batch)


async def test_fair_grouping_can_be_turned_off():
    sqs = FakeSqs()
    with patch.object(eval_queue, "_sqs", lambda: sqs), patch.object(config, "EVAL_QUEUE_FAIR", False):
        await eval_queue.send_start("e-1")

    assert "MessageGroupId" not in sqs.batches[0][0]


async def test_only_the_failed_entries_of_a_batch_are_retried():
    sqs = FakeSqs(fail_first=1)
    with patch.object(eval_queue, "_sqs", lambda: sqs):
        await eval_queue.send_questions("e-1", [0, 1, 2])

    assert len(sqs.batches[0]) == 3 and len(sqs.batches[1]) == 1


async def test_a_batch_that_keeps_failing_raises():
    sqs = FakeSqs(fail_first=99)
    with patch.object(eval_queue, "_sqs", lambda: sqs), pytest.raises(RuntimeError):
        await eval_queue.send_start("e-1")


def test_no_message_ever_carries_the_cookie_or_the_question():
    entry = eval_queue._entry({"kind": "question", "eval_id": "e", "index": 1}, "0")
    assert set(json.loads(entry["MessageBody"])) == {"kind", "eval_id", "index"}


def test_the_storage_prefix_uses_the_user_id_not_the_email():
    with patch.object(config, "EVAL_S3_PREFIX", "eval-answers"):
        assert "@" not in eval_storage.run_prefix("ds-1", "user-1", "e-1")


async def test_queue_on_but_columns_missing_falls_back_to_the_in_process_runner():
    session = LaunchSession()
    with _queue_on(), \
         patch.object(eval_routes, "_acquire_dataset_lock", AsyncMock(return_value=True)), \
         patch.object(eval_routes, "_run_eval_background", MagicMock()), \
         patch.object(eval_routes.asyncio, "create_task") as create_task, \
         patch.object(eval_queue, "send_start", AsyncMock()) as send_start:
        await _launch(session, columns_ready=False)

    create_task.assert_called_once()
    send_start.assert_not_called()
    # The in-process launcher inserts with a Core statement naming only the original columns.
    insert_sql = next(sql for sql in session.statements if sql.startswith("INSERT INTO eval_jobs"))
    assert "'running'" in insert_sql or "running" in insert_sql
    assert "answers_prefix" not in insert_sql and "bff_session_enc" not in insert_sql
