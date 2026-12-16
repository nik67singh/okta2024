"""The queue pipeline's handlers (BTGAI-3366): start fan-out, one question per message, finalize.

S3 is an in-memory dict with the same write-once rule as the real bucket, SQS is a list of sent bodies,
and the job row is a SimpleNamespace changed by fakes of the worker's own small DB functions. The agent
and the judges are the real eval_routes steps with the BFF and Bedrock calls faked, so these tests
also prove that a queue question is scored exactly like an in-process one.
"""
import asyncio
import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

import eval_lifecycle
import eval_queue
import eval_queue_worker as worker
import eval_results
import eval_routes
import eval_storage

PREFIX = "eval-answers/ds-1/user-1/run/"


def _example(n, expected="IT Support", reference="the answer"):
    return {
        "id": str(uuid.uuid4()),
        "inputs": {"question": f"question {n}"},
        "outputs": {"expected_skill": expected, "final_answer": reference},
        "metadata": {},
    }


class FakeStore:
    def __init__(self):
        self.objects = {}
        self.puts = []

    async def put_json(self, key, value, metadata=None):
        self.puts.append(key)
        self.objects[key] = json.loads(json.dumps(value, default=str))

    async def put_json_if_absent(self, key, value, metadata=None):
        if key in self.objects:
            return False
        await self.put_json(key, value, metadata)
        return True

    async def put_gzip_json(self, key, value, metadata=None):
        await self.put_json(key, value, metadata)

    async def get_json(self, key):
        return self.objects.get(key)

    async def list_keys(self, prefix):
        return sorted(k for k in self.objects if k.startswith(prefix))


class World:
    """One run: its row, its storage, the messages sent, and how often the agent was called."""

    def __init__(self, examples, *, status="running", bff=None):
        self.store = FakeStore()
        self.eval_id = str(uuid.uuid4())
        self.job = SimpleNamespace(
            eval_id=self.eval_id,
            status=status,
            skill_ids=["11111111-1111-1111-1111-111111111111"],
            dataset_id="ds-1",
            eval_type="routing_quality",
            created_by="alice@okta.com",
            experiment_id=None,
            answers_prefix=PREFIX,
            results_key=None,
            bff_session_enc=b"x" * 40,
            total=len(examples),
            progress_done=0,
            completed=0,
            correct=0,
            results=[],
        )
        self.examples = examples
        self.store.objects[f"{PREFIX}examples.json"] = examples
        self.sent = []
        self.agent_calls = 0
        self.finished = []
        self.bff = bff or (lambda message: {"response_metadata": {"skills": ["IT Support"]},
                                            "messages": [{"type": "ai", "content": "an answer"}]})

    def patches(self):
        world = self

        async def load_job(_eval_id):
            return world.job

        async def count_result(_eval_id, *, matched):
            if world.job.status not in ("queued", "running"):
                return None
            world.job.progress_done += 1
            world.job.completed += 1
            world.job.correct += 1 if matched else 0
            return world.job.progress_done, world.job.total

        async def mark_started(_eval_id, *, skill_names, total):
            world.job.total = total
            if world.job.status == "queued":
                world.job.status = "running"

        async def finish_job(_eval_id, outcome, *, error=None, unarchived_only=False, **fields):
            if world.job.status in ("completed", "error"):
                return False
            if unarchived_only and world.job.results_key:
                return False
            world.finished.append((outcome, fields))
            world.job.status = "cancelled" if world.job.status in ("cancelled", "cancelling") else outcome
            for key, value in fields.items():
                setattr(world.job, key, value)
            return True

        async def sync_progress(_eval_id, done):
            if world.job.status in ("queued", "running") and world.job.progress_done < done:
                world.job.progress_done = done
                world.job.completed = done

        async def send_questions(_eval_id, indexes):
            world.sent.extend(indexes)

        async def answer(ctx, idx, example):
            world.agent_calls += 1
            capture = {
                "question": eval_routes._question_of(example),
                "expected_skill": eval_routes._expected_skill_of(example),
                "followup_message": "",
                "routed_skills": world.bff(example)["response_metadata"]["skills"],
                "turn1_routed_skills": [],
                "turn2_routed_skills": [],
                "turn2_hitl_type": "",
                "turn2_hitl_form": "",
                "turn2_hitl_form_id": "",
                "turn2_hitl_category": "",
                "hitl_turn": 0,
                "error": None,
                "thread_id": None,
                "agent_answer": "an answer",
                "citations": [],
                "hitl_response": "",
                "kendra_context": None,
                "run_start": None,
                "run_end": None,
            }
            return capture

        async def judge(*_a, **_k):
            return {**eval_routes._EMPTY_JUDGEMENT, "correctness_score": 0.5}

        return [
            patch.object(eval_storage, "put_json", self.store.put_json),
            patch.object(eval_storage, "put_json_if_absent", self.store.put_json_if_absent),
            patch.object(eval_storage, "put_gzip_json", self.store.put_gzip_json),
            patch.object(eval_storage, "get_json", self.store.get_json),
            patch.object(eval_storage, "list_keys", self.store.list_keys),
            patch.object(worker, "_load_job", load_job),
            patch.object(worker, "_count_result", count_result),
            patch.object(worker, "_mark_started", mark_started),
            patch.object(worker, "_sync_progress", sync_progress),
            patch.object(eval_lifecycle, "finish_job", finish_job),
            patch.object(eval_lifecycle, "renew_lease", AsyncMock()),
            patch.object(eval_queue, "send_questions", send_questions),
            patch.object(worker.eval_secrets, "decrypt_session", lambda *_a: "cookie"),
            patch.object(eval_routes, "_answer_question", answer),
            patch.object(eval_routes, "_judge_question", judge),
            patch.object(eval_routes, "_publish_to_langsmith", AsyncMock()),
            patch.object(eval_routes, "_create_experiment", AsyncMock(return_value=None)),
        ]


@pytest.fixture
def world():
    holder = {}

    def make(examples, **kw):
        w = World(examples, **kw)
        holder["w"] = w
        patches = w.patches()
        for p in patches:
            p.start()
        holder["patches"] = patches
        worker._examples_cache.clear()
        eval_results.clear_cache()
        return w

    yield make
    for p in holder.get("patches", []):
        p.stop()


async def test_every_question_is_answered_judged_and_the_run_finalized_once(world):
    w = world([_example(0), _example(1), _example(2, expected="HR")])

    for index in range(3):
        await worker.handle_question(w.eval_id, index, attempt=1)

    assert w.agent_calls == 3
    assert w.job.status == "completed"
    assert len(w.finished) == 1
    outcome, fields = w.finished[0]
    assert fields["completed"] == 3 and fields["correct"] == 2
    assert fields["results_key"].startswith(f"{PREFIX}results-")
    archived = w.store.objects[fields["results_key"]]
    assert [row["question"] for row in archived] == ["question 0", "question 1", "question 2"]
    assert fields["avg_correctness"] == 0.5


async def test_a_second_delivery_of_a_finished_question_does_nothing(world):
    w = world([_example(0), _example(1)])

    await worker.handle_question(w.eval_id, 0, attempt=1)
    await worker.handle_question(w.eval_id, 0, attempt=2)

    assert w.agent_calls == 1
    assert w.job.progress_done == 1
    assert w.job.status == "running"


async def test_a_retry_after_the_answer_was_saved_does_not_call_the_agent_again(world):
    w = world([_example(0), _example(1)])
    judge_calls = []

    async def failing_judge(*_a, **_k):
        judge_calls.append(1)
        if len(judge_calls) == 1:
            raise RuntimeError("bedrock blinked")
        return dict(eval_routes._EMPTY_JUDGEMENT)

    with patch.object(eval_routes, "_judge_question", failing_judge):
        with pytest.raises(RuntimeError):
            await worker.handle_question(w.eval_id, 0, attempt=1)
        assert eval_storage.answer_key(PREFIX, 0) in w.store.objects
        await worker.handle_question(w.eval_id, 0, attempt=2)

    assert w.agent_calls == 1
    assert w.job.progress_done == 1


async def test_two_pods_racing_on_one_question_count_it_once(world):
    w = world([_example(0), _example(1)])

    await asyncio.gather(
        worker.handle_question(w.eval_id, 0, attempt=1),
        worker.handle_question(w.eval_id, 0, attempt=1),
    )

    assert w.job.progress_done == 1


async def test_a_question_that_keeps_failing_is_recorded_as_an_error_not_dropped(world):
    w = world([_example(0)])

    # The DLQ takes the message after 3 receives, so the 3rd is the last chance to record it.
    await worker.handle_question(w.eval_id, 0, attempt=3)

    assert w.agent_calls == 0
    row = w.store.objects[eval_storage.result_key(PREFIX, 0)]
    assert row["error"] and row["match"] is False
    assert w.job.status == "completed"


async def test_a_run_without_a_usable_session_records_why_per_question(world):
    w = world([_example(0)])

    def broken(*_a):
        raise worker.eval_secrets.SessionCryptoError("stored session cannot be decrypted")

    with patch.object(worker.eval_secrets, "decrypt_session", broken):
        await worker.handle_question(w.eval_id, 0, attempt=1)

    assert w.agent_calls == 0
    assert "session" in w.store.objects[eval_storage.result_key(PREFIX, 0)]["error"]


@pytest.mark.parametrize("status", ["cancelling", "cancelled", "completed", "error"])
async def test_a_run_that_is_not_live_drops_its_questions(world, status):
    w = world([_example(0)], status=status)

    await worker.handle_question(w.eval_id, 0, attempt=1)

    assert w.agent_calls == 0
    assert eval_storage.result_key(PREFIX, 0) not in w.store.objects


async def test_start_saves_the_questions_and_sends_one_message_per_runnable_question(world):
    w = world([])
    del w.store.objects[f"{PREFIX}examples.json"]
    w.job.status = "queued"
    fetched = [_example(0), {"inputs": {"question": "no expected skill"}, "outputs": {}}, _example(2)]
    skill = SimpleNamespace(skill_name="IT Support", status="active")

    with patch.object(eval_routes, "_fetch_all_dataset_examples", AsyncMock(return_value=fetched)), \
         patch.object(worker, "_skills", AsyncMock(return_value=[skill])):
        await worker.handle_start(w.eval_id)

    saved = w.store.objects[f"{PREFIX}examples.json"]
    assert len(saved) == 2
    assert w.sent == [0, 1]
    assert w.job.total == 2 and w.job.status == "running"
    manifest = w.store.objects[f"{PREFIX}manifest.json"]
    assert manifest["created_by"] == "alice@okta.com" and manifest["total"] == 2


async def test_a_second_start_delivery_reuses_the_saved_questions(world):
    w = world([_example(0)])
    w.job.status = "queued"
    skill = SimpleNamespace(skill_name="IT Support", status="active")
    fetch = AsyncMock()

    with patch.object(eval_routes, "_fetch_all_dataset_examples", fetch), \
         patch.object(worker, "_skills", AsyncMock(return_value=[skill])):
        await worker.handle_start(w.eval_id)

    fetch.assert_not_called()
    assert w.sent == [0]


async def test_start_refuses_a_deactivated_agent(world):
    w = world([_example(0)], status="queued")
    skill = SimpleNamespace(skill_name="Old Agent", status="deactivated")

    with patch.object(worker, "_skills", AsyncMock(return_value=[skill])):
        await worker.handle_start(w.eval_id)

    assert w.finished and w.finished[0][0] == "error"
    assert w.sent == []


async def test_start_with_an_empty_dataset_fails_the_run(world):
    w = world([], status="queued")
    del w.store.objects[f"{PREFIX}examples.json"]
    skill = SimpleNamespace(skill_name="IT Support", status="active")

    with patch.object(eval_routes, "_fetch_all_dataset_examples", AsyncMock(return_value=[])), \
         patch.object(worker, "_skills", AsyncMock(return_value=[skill])):
        await worker.handle_start(w.eval_id)

    assert w.finished[0][0] == "error"
    assert w.sent == []


async def test_a_cancelled_run_is_finalized_with_what_it_finished_and_stays_cancelled(world):
    w = world([_example(0), _example(1), _example(2)])
    await worker.handle_question(w.eval_id, 0, attempt=1)
    w.job.status = "cancelled"

    assert await worker.finalize(w.eval_id) is True
    assert w.job.status == "cancelled"
    assert w.finished[0][1]["completed"] == 1
    # Finalizing again (the sweeper, or a second cancel) does nothing.
    assert await worker.finalize(w.eval_id) is False


async def test_the_stall_sweeper_fills_in_the_missing_questions(world):
    w = world([_example(0), _example(1), _example(2)])
    await worker.handle_question(w.eval_id, 1, attempt=1)

    with patch.object(worker, "_stalled_run_ids", AsyncMock(return_value=[w.eval_id])):
        assert await worker.sweep_stalled_runs() == 1

    rows = w.store.objects[w.job.results_key]
    assert [row["error"] is None for row in rows] == [False, True, False]
    assert all(row["error"] == worker.STALLED_MESSAGE for row in (rows[0], rows[2]))
    assert w.job.status == "completed"


async def test_a_queue_question_scores_like_an_in_process_one(world):
    """The same capture judged through the queue and through _judge_answer directly gives the same row."""
    w = world([_example(0)])
    await worker.handle_question(w.eval_id, 0, attempt=1)

    capture = w.store.objects[eval_storage.answer_key(PREFIX, 0)]
    direct = await eval_routes._judge_answer("routing_quality", w.examples[0], capture)
    assert w.store.objects[eval_storage.result_key(PREFIX, 0)] == json.loads(json.dumps(direct))


async def test_handle_message_ignores_junk_and_keeps_failed_work_on_the_queue():
    assert await worker.handle_message({"Body": "not json", "ReceiptHandle": "r"}) is True
    assert await worker.handle_message({"Body": json.dumps({"kind": "?"}), "ReceiptHandle": "r"}) is True

    async def boom(*_a, **_k):
        raise RuntimeError("db down")

    message = {
        "Body": json.dumps({"kind": "question", "eval_id": "e", "index": 0}),
        "ReceiptHandle": "r",
        "Attributes": {"ApproximateReceiveCount": "2"},
    }
    with patch.object(worker, "handle_question", boom), patch.object(eval_queue, "extend", AsyncMock()):
        assert await worker.handle_message(message) is False


async def test_handle_message_passes_the_delivery_count_through():
    seen = []

    async def record(eval_id, index, attempt):
        seen.append((eval_id, index, attempt))

    message = {
        "Body": json.dumps({"kind": "question", "eval_id": "e", "index": 4}),
        "ReceiptHandle": "r",
        "Attributes": {"ApproximateReceiveCount": "3"},
    }
    with patch.object(worker, "handle_question", record), patch.object(eval_queue, "extend", AsyncMock()):
        assert await worker.handle_message(message) is True
    assert seen == [("e", 4, 3)]


async def test_a_redelivered_finished_question_is_not_judged_again(world):
    w = world([_example(0), _example(1)])
    judge_calls = []

    async def counting_judge(*_a, **_k):
        judge_calls.append(1)
        return dict(eval_routes._EMPTY_JUDGEMENT)

    with patch.object(eval_routes, "_judge_question", counting_judge):
        await worker.handle_question(w.eval_id, 0, attempt=1)
        await worker.handle_question(w.eval_id, 0, attempt=2)

    assert len(judge_calls) == 1


async def test_recording_a_result_twice_counts_it_once(world):
    """Two pods can both get past the "already done?" read; the write-once result decides."""
    # Three questions, so the second count cannot reach the total and finalize (which recounts).
    w = world([_example(0), _example(1), _example(2)])
    row = eval_routes._error_result(w.examples[0], "x")

    await worker._record(w.job, 0, w.examples[0], None, row)
    await worker._record(w.job, 0, w.examples[0], None, {**row, "match": True})

    assert w.job.progress_done == 1 and w.job.correct == 0


def _http_error(code):
    import httpx

    request = httpx.Request("GET", "https://ls.example/examples")
    return httpx.HTTPStatusError("x", request=request, response=httpx.Response(code, request=request))


async def test_a_start_that_cannot_succeed_fails_the_run_at_once(world):
    w = world([], status="queued")
    del w.store.objects[f"{PREFIX}examples.json"]
    skill = SimpleNamespace(skill_name="IT Support", status="active")

    with patch.object(eval_routes, "_fetch_all_dataset_examples", AsyncMock(side_effect=_http_error(422))), \
         patch.object(worker, "_skills", AsyncMock(return_value=[skill])):
        await worker.handle_start(w.eval_id, attempt=1)

    assert w.finished and w.finished[0][0] == "error"


async def test_a_passing_start_failure_is_retried_then_fails_the_run_on_the_last_attempt(world):
    w = world([], status="queued")
    del w.store.objects[f"{PREFIX}examples.json"]
    skill = SimpleNamespace(skill_name="IT Support", status="active")

    with patch.object(eval_routes, "_fetch_all_dataset_examples", AsyncMock(side_effect=_http_error(503))), \
         patch.object(worker, "_skills", AsyncMock(return_value=[skill])):
        with pytest.raises(Exception):
            await worker.handle_start(w.eval_id, attempt=1)
        assert not w.finished
        await worker.handle_start(w.eval_id, attempt=worker.config.EVAL_QUEUE_MAX_ATTEMPTS)

    assert w.finished[0][0] == "error"


async def test_the_sweeper_fails_a_run_whose_start_never_finished(world):
    w = world([], status="queued")
    del w.store.objects[f"{PREFIX}examples.json"]
    w.job.total = 0

    assert await worker.finalize(w.eval_id, fill_missing=worker.STALLED_MESSAGE) is True
    assert w.finished[0][0] == "error"



async def test_a_delivery_before_the_last_one_still_runs_the_question(world):
    w = world([_example(0)])

    await worker.handle_question(w.eval_id, 0, attempt=2)

    assert w.agent_calls == 1
    assert w.store.objects[eval_storage.result_key(PREFIX, 0)]["error"] is None


async def test_a_late_result_after_cancellation_is_not_counted(world):
    w = world([_example(0), _example(1)])
    await worker.handle_question(w.eval_id, 0, attempt=1)
    w.job.status = "cancelled"
    row = eval_routes._error_result(w.examples[1], "x")

    await worker._record(w.job, 1, w.examples[1], None, {**row, "match": True})

    assert w.job.progress_done == 1 and w.job.correct == 1


async def test_a_redelivery_repairs_a_lost_counter_update_and_finalizes(world):
    """The result was written, then the pod died before counting it: a later delivery fixes it."""
    w = world([_example(0), _example(1)])
    await worker.handle_question(w.eval_id, 0, attempt=1)
    w.store.objects[eval_storage.result_key(PREFIX, 1)] = eval_routes._error_result(w.examples[1], "x")
    assert w.job.progress_done == 1

    await worker.handle_question(w.eval_id, 1, attempt=2)

    assert w.job.status == "completed"
    assert w.finished[0][1]["completed"] == 2


async def test_two_finalizers_publish_one_archive(world):
    w = world([_example(0)])
    await worker.handle_question(w.eval_id, 0, attempt=1)
    first_key = w.job.results_key
    w.job.status = "running"  # a sweeper that read the row before the worker finished

    assert await worker.finalize(w.eval_id, fill_missing=worker.STALLED_MESSAGE) is False
    assert w.job.results_key == first_key
    assert len(w.finished) == 1


async def test_two_start_deliveries_agree_on_one_set_of_questions(world):
    w = world([], status="queued")
    del w.store.objects[f"{PREFIX}examples.json"]
    skill = SimpleNamespace(skill_name="IT Support", status="active")
    first, second = [_example(0)], [_example(0), _example(1)]
    fetch = AsyncMock(side_effect=[first, second])
    original_get = w.store.get_json
    async def racing_get(key):
        # Each delivery's first look at examples.json finds nothing (as if both looked before
        # either wrote); its read-back after writing sees what is really stored.
        if key.endswith("examples.json") and racing_get.fresh:
            racing_get.fresh = False
            return None
        return await original_get(key)

    racing_get.fresh = True

    async def start_once():
        racing_get.fresh = True
        await worker.handle_start(w.eval_id)

    with patch.object(eval_routes, "_fetch_all_dataset_examples", fetch), \
         patch.object(worker, "_skills", AsyncMock(return_value=[skill])), \
         patch.object(eval_storage, "get_json", racing_get):
        await start_once()
        await start_once()

    assert fetch.await_count == 2
    assert w.store.objects[f"{PREFIX}examples.json"] == json.loads(json.dumps(first))
    assert w.sent == [0, 0]
    assert w.job.total == 1


async def test_a_question_cancelled_while_waiting_for_an_agent_slot_makes_no_agent_call(world):
    w = world([_example(0)])
    worker._agent_slots = asyncio.Semaphore(0)
    task = asyncio.create_task(worker.handle_question(w.eval_id, 0, attempt=1))
    await asyncio.sleep(0.05)
    w.job.status = "cancelled"
    worker._agent_slots.release()
    await task
    worker._agent_slots = None

    assert w.agent_calls == 0


async def test_a_cancelled_run_whose_archive_was_never_written_is_cleaned_up_by_the_sweeper(world):
    w = world([_example(0), _example(1)])
    await worker.handle_question(w.eval_id, 0, attempt=1)
    w.job.status = "cancelled"

    with patch.object(worker, "_stalled_run_ids", AsyncMock(return_value=[])), \
         patch.object(worker, "_unarchived_cancelled_run_ids", AsyncMock(return_value=[w.eval_id])):
        assert await worker.sweep_stalled_runs() == 1

    assert w.job.status == "cancelled" and w.job.results_key
