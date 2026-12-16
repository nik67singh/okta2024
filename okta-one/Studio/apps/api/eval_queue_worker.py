"""The queue-based eval pipeline (BTGAI-3366): the consumer that runs inside every API pod.

A run that goes through the queue never depends on one pod staying up:

* ``POST /run-routing`` stores the job as ``queued`` with the caller's cookie encrypted, and sends one
  ``start`` message.
* **start** (any pod): resolve the agents, read the dataset from LangSmith, save the questions to S3,
  create the LangSmith experiment, and send one ``question`` message per question.
* **question** (any pod): ask the agent (or reuse the saved answer, the checkpoint in ``a/``), judge
  it, and write the result once to ``r/`` (put-if-absent, so a second delivery cannot double count).
  The job's counters move only when that write wins.
* **finalize** (whoever writes the last result, or the sweeper): compact ``r/*`` into
  ``results.json.gz``, store the scores, and end the run through ``eval_lifecycle.finish_job``.

A pod that dies mid-question leaves its message to reappear after the visibility timeout; another pod
picks it up and finds whatever the first one saved. A run whose messages are all lost stops making
progress, and ``sweep_stalled_runs`` closes it with error rows for the questions that never finished.
"""
import asyncio
import contextlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set

import httpx
from sqlalchemy import case, select, update

import config
import eval_lifecycle
import eval_queue
import eval_results
import eval_secrets
import eval_storage
from database import AsyncSessionLocal, EvalJob, Skill
from enums import SKILL_STATUS_DEACTIVATED
from observability import emit_metric, get_logger

logger = get_logger(__name__)

# Bounded by the pod, not by a run: several runs on one pod share these.
_agent_slots: Optional[asyncio.Semaphore] = None
_bff_http: Optional[httpx.AsyncClient] = None
_ls_http: Optional[httpx.AsyncClient] = None
# The questions of a run never change once saved; parsed once per pod.
_examples_cache: Dict[str, List[dict]] = {}
_EXAMPLES_CACHE_SIZE = 32


def _routes():
    # eval_routes imports this module's entry points lazily too; import it here at call time.
    import eval_routes

    return eval_routes


def _agent_semaphore() -> asyncio.Semaphore:
    global _agent_slots
    if _agent_slots is None:
        _agent_slots = asyncio.Semaphore(config.EVAL_AGENT_CONCURRENCY)
    return _agent_slots


def _http() -> tuple:
    global _bff_http, _ls_http
    if _bff_http is None:
        _bff_http = httpx.AsyncClient(timeout=120)
        _ls_http = httpx.AsyncClient(timeout=10)
    return _bff_http, _ls_http


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _metric(name: str, value: float, unit: str = "Count") -> None:
    try:
        emit_metric(name, value, unit=unit)
    except Exception:
        # Metrics never break the pipeline.
        logger.debug("eval_metric_failed", metric=name, exc_info=True)


def _owner_metadata(job: EvalJob) -> Dict[str, str]:
    return {
        "eval-id": str(job.eval_id),
        "dataset-id": job.dataset_id or "",
        "created-by": job.created_by or "",
    }


async def _load_job(eval_id: str) -> Optional[EvalJob]:
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(EvalJob).where(EvalJob.eval_id == eval_id))
        return result.scalar_one_or_none()


async def _mark_started(eval_id: str, *, skill_names: List[str], total: int) -> None:
    """Record what the start step found. Only a queued run moves to running; a run cancelled in the
    meantime keeps its status."""
    values: Dict[str, Any] = {"skill_names": skill_names, "total": total, "last_progress_at": _now()}
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(EvalJob)
            .where(EvalJob.eval_id == eval_id)
            .values(
                status=case((EvalJob.status == "queued", "running"), else_=EvalJob.status),
                **values,
            )
        )
        await db.commit()


async def _count_result(eval_id: str, *, matched: bool) -> Optional[tuple]:
    """Count one more finished question, in one statement so pods cannot lose an increment.
    Returns (done, total) after it, or None when the run is no longer live (cancelled or closed in
    the meantime): its counters then belong to whoever finalized it."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            update(EvalJob)
            .where(EvalJob.eval_id == eval_id, EvalJob.status.in_(("queued", "running")))
            .values(
                progress_done=EvalJob.progress_done + 1,
                completed=EvalJob.completed + 1,
                correct=EvalJob.correct + (1 if matched else 0),
                last_progress_at=_now(),
            )
            .returning(EvalJob.progress_done, EvalJob.total)
        )
        row = result.first()
        await db.commit()
    return None if row is None else (row[0], row[1])


async def _sync_progress(eval_id: str, done: int) -> None:
    """Set the counters from the results actually stored. Used when a counter update was lost (the
    result was written, then the pod died), so the run still reaches its total."""
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(EvalJob)
            .where(
                EvalJob.eval_id == eval_id,
                EvalJob.status.in_(("queued", "running")),
                EvalJob.progress_done < done,
            )
            .values(progress_done=done, completed=done, last_progress_at=_now())
        )
        await db.commit()


async def _skills(skill_ids: List[Any]) -> List[Any]:
    """The run's agents, in order; None in place of one that no longer exists."""
    async with AsyncSessionLocal() as db:
        found = []
        for sid in skill_ids:
            found.append(
                (await db.execute(select(Skill).where(Skill.skill_id == sid))).scalar_one_or_none()
            )
        return found


async def _stalled_run_ids() -> List[str]:
    cutoff = _now() - timedelta(minutes=config.EVAL_STALL_MINUTES)
    async with AsyncSessionLocal() as db:
        if not await eval_lifecycle.columns_ready(db):
            return []
        rows = await db.execute(
            select(EvalJob.eval_id).where(
                EvalJob.status.in_(eval_lifecycle.ACTIVE_STATUSES),
                EvalJob.answers_prefix.is_not(None),
                EvalJob.last_progress_at < cutoff,
            )
        )
        return [str(eval_id) for (eval_id,) in rows.all()]


async def _unarchived_cancelled_run_ids() -> List[str]:
    """Queue runs that were cancelled but whose finished results were never saved (the pod that
    took the cancel went away, or S3 failed). Their cleanup is retried until it succeeds."""
    async with AsyncSessionLocal() as db:
        if not await eval_lifecycle.columns_ready(db):
            return []
        rows = await db.execute(
            select(EvalJob.eval_id).where(
                EvalJob.status == "cancelled",
                EvalJob.answers_prefix.is_not(None),
                EvalJob.results_key.is_(None),
            )
        )
        return [str(eval_id) for (eval_id,) in rows.all()]


async def _fail(eval_id: str, error: str) -> None:
    await eval_lifecycle.finish_job(eval_id, "error", error=error)
    logger.warning("eval_queue_run_failed", eval_id=eval_id, error=error)


async def _examples(job: EvalJob) -> List[dict]:
    eval_id = str(job.eval_id)
    cached = _examples_cache.get(eval_id)
    if cached is not None:
        return cached
    rows = await eval_storage.get_json(f"{job.answers_prefix}examples.json")
    if rows is None:
        raise RuntimeError("the run's questions are not in S3")
    if len(_examples_cache) >= _EXAMPLES_CACHE_SIZE:
        _examples_cache.pop(next(iter(_examples_cache)))
    _examples_cache[eval_id] = rows
    return rows


# ---------------------------------------------------------------------------
# start
# ---------------------------------------------------------------------------


def _is_permanent(error: Exception) -> bool:
    """A failure that a retry cannot fix: LangSmith rejected the request itself (a 4xx other than
    rate limiting), for example a dataset that no longer exists."""
    if isinstance(error, httpx.HTTPStatusError):
        code = error.response.status_code
        return 400 <= code < 500 and code not in (408, 429)
    return False


async def handle_start(eval_id: str, attempt: int = 1) -> None:
    """Prepare a queued run and fan it out. Safe to run twice: a second delivery after the questions
    were sent sends them again, and the question handler ignores what is already done.

    A failure is retried by the queue, but a failure no retry can fix, or one that keeps happening,
    ends the run with the reason instead of leaving it queued."""
    try:
        await _start(eval_id)
    except Exception as error:
        if _is_permanent(error) or attempt >= config.EVAL_QUEUE_MAX_ATTEMPTS:
            logger.warning("eval_queue_start_failed", eval_id=eval_id, attempt=attempt, exc_info=True)
            await _fail(eval_id, f"The experiment could not start: {_routes()._safe_log(error)[:300]}")
            return
        raise


async def _start(eval_id: str) -> None:
    routes = _routes()
    job = await _load_job(eval_id)
    if job is None or job.status not in eval_lifecycle.ACTIVE_STATUSES:
        return
    if job.status == "cancelling":
        await finalize(eval_id)
        return

    skill_ids = list(job.skill_ids or [])
    skills = await _skills(skill_ids)
    for sid, skill in zip(skill_ids, skills):
        if skill is None:
            await _fail(eval_id, f"Skill {sid} not found")
            return
        # Retired agents are not evaluated (BTGAI-3776), same as the in-process runner.
        if (skill.status or "").strip().lower() == SKILL_STATUS_DEACTIVATED:
            await _fail(
                eval_id, f"Expert Agent {skill.skill_name} is deactivated and cannot be evaluated"
            )
            return
    skill_names = [s.skill_name for s in skills]

    prefix = job.answers_prefix
    examples = await eval_storage.get_json(f"{prefix}examples.json")
    if examples is None:
        fetched = await routes._fetch_all_dataset_examples(job.dataset_id)
        # Skipped rows (no question or no expected skill) are left out up front, so the total is
        # exactly the number of results the run will produce.
        examples = [example for example in fetched if routes._is_runnable(example)]
        if not examples:
            await _fail(eval_id, "Dataset has no examples")
            return
        metadata = _owner_metadata(job)
        # Two deliveries of the start message can both get here. The questions are written once and
        # every delivery then reads back the one that won, so a run never mixes two dataset versions.
        await eval_storage.put_json_if_absent(f"{prefix}examples.json", examples, metadata)
        examples = await eval_storage.get_json(f"{prefix}examples.json")
        await eval_storage.put_json_if_absent(
            f"{prefix}manifest.json",
            {
                "schema": 1,
                "eval_id": eval_id,
                "dataset_id": job.dataset_id,
                "created_by": job.created_by,
                "eval_type": job.eval_type,
                "skill_ids": [str(s) for s in job.skill_ids or []],
                "skill_names": skill_names,
                "total": len(examples),
                "created_at": _now().isoformat(),
            },
            metadata,
        )

    await _mark_started(eval_id, skill_names=skill_names, total=len(examples))

    if not job.experiment_id:
        await routes._create_experiment(eval_id, skill_names, job.dataset_id)
    await eval_queue.send_questions(eval_id, list(range(len(examples))))
    logger.info("eval_queue_run_started", eval_id=eval_id, total=len(examples))


# ---------------------------------------------------------------------------
# question
# ---------------------------------------------------------------------------


async def _record(job: EvalJob, index: int, example: dict, capture: Optional[dict], row: dict) -> None:
    """Write the result once and move the counters; finalize when it was the last one."""
    eval_id = str(job.eval_id)
    written = await eval_storage.put_json_if_absent(
        eval_storage.result_key(job.answers_prefix, index), row, _owner_metadata(job)
    )
    if not written:
        await _reconcile(job)
        return
    counted = await _count_result(eval_id, matched=bool(row.get("match")))
    if counted is None:
        # The run was cancelled or closed while this question ran: not counted, not published.
        return
    done, total = counted

    routes = _routes()
    if capture is not None:
        bff_http, ls_http = _http()
        ctx = routes._RunContext(
            eval_id=eval_id,
            eval_type=job.eval_type,
            pinned_skill_ids=[],
            bff_auth={},
            bff_chat_url="",
            bff_http=bff_http,
            ls_http=ls_http,
            experiment_id=job.experiment_id,
            total=total,
        )
        routes._log_question_result(ctx, index, row)
        await routes._publish_to_langsmith(ctx, example, capture, row)
    if total and done >= total:
        await finalize(eval_id)


async def _reconcile(job: EvalJob) -> None:
    """A redelivered question whose result is already stored. If the counter update after that
    write was lost, the counters are behind and the run would never reach its total; and if the
    pod died before finalizing, nobody would. Repair both from what S3 holds."""
    if not job.total or job.status not in ("queued", "running"):
        return
    stored = len(await eval_storage.list_keys(f"{job.answers_prefix}r/"))
    if stored > (job.progress_done or 0):
        await _sync_progress(str(job.eval_id), stored)
    if stored >= job.total:
        await finalize(str(job.eval_id))


async def handle_question(eval_id: str, index: int, attempt: int) -> None:
    routes = _routes()
    job = await _load_job(eval_id)
    if job is None or job.status not in eval_lifecycle.ACTIVE_STATUSES:
        return
    if job.status == "cancelling":
        return
    examples = await _examples(job)
    if not 0 <= index < len(examples):
        logger.warning("eval_queue_bad_index", eval_id=eval_id, index=index)
        return
    example = examples[index]
    prefix = job.answers_prefix
    if await eval_storage.get_json(eval_storage.result_key(prefix, index)) is not None:
        await _reconcile(job)
        return

    # The last delivery the queue makes before the DLQ is spent recording the failure, not retrying.
    if attempt >= config.EVAL_QUEUE_MAX_ATTEMPTS:
        # Earlier deliveries kept failing; record the question rather than let it vanish into the DLQ.
        await _record(
            job, index, example, None,
            routes._error_result(example, "This question failed repeatedly and was not evaluated."),
        )
        return

    await eval_lifecycle.renew_lease(eval_id, worker=routes._WORKER_ID)
    answer_key = eval_storage.answer_key(prefix, index)
    capture = await eval_storage.get_json(answer_key)
    if capture is None:
        try:
            cookie = eval_secrets.decrypt_session(eval_id, job.bff_session_enc)
        except eval_secrets.SessionCryptoError as error:
            await _record(
                job, index, example, None,
                routes._error_result(example, f"The run has no usable session: {error}"),
            )
            return
        bff_http, ls_http = _http()

        async def cancelled() -> bool:
            current = await _load_job(eval_id)
            return current is None or current.status in eval_lifecycle.CANCEL_REQUESTED

        ctx = routes._RunContext(
            eval_id=eval_id,
            eval_type=job.eval_type,
            pinned_skill_ids=[str(s) for s in job.skill_ids or []],
            bff_auth=routes._bff_cookie_headers(cookie),
            bff_chat_url=routes._eval_bff_url("/threads/runs/eval"),
            bff_http=bff_http,
            ls_http=ls_http,
            experiment_id=job.experiment_id,
            total=job.total,
            is_cancelled=cancelled,
        )
        started = _now()
        async with _agent_semaphore():
            # Waiting for a slot can take a while; a run cancelled meanwhile makes no agent call.
            if await cancelled():
                return
            try:
                capture = await routes._answer_question(ctx, index, example)
            except routes._RunCancelled:
                return
        _metric("EvalAnswerSeconds", (_now() - started).total_seconds(), unit="Seconds")
        # The checkpoint: a judge retry after this point never calls the agent again.
        await eval_storage.put_json_if_absent(answer_key, capture, _owner_metadata(job))

    started = _now()
    row = await routes._judge_answer(job.eval_type, example, capture)
    _metric("EvalJudgeSeconds", (_now() - started).total_seconds(), unit="Seconds")
    await _record(job, index, example, capture, row)


# ---------------------------------------------------------------------------
# finalize and the stall sweeper
# ---------------------------------------------------------------------------


async def _results_so_far(prefix: str) -> Dict[int, dict]:
    keys = [key for key in await eval_storage.list_keys(f"{prefix}r/") if key.endswith(".json")]
    limit = asyncio.Semaphore(16)

    async def load(key: str):
        async with limit:
            return int(key.rsplit("/", 1)[1].split(".")[0]), await eval_storage.get_json(key)

    loaded = await asyncio.gather(*(load(key) for key in keys))
    return {index: row for index, row in loaded if row is not None}


async def finalize(eval_id: str, *, fill_missing: Optional[str] = None) -> bool:
    """Compact the run's results and end it. ``fill_missing`` records an error row (with that text)
    for every question that has none, for a run the sweeper is closing. True if this call ended it."""
    routes = _routes()
    job = await _load_job(eval_id)
    if job is None or not job.answers_prefix:
        return False
    # A finished run is not finalized again. A cancelled one is, once, to save what it finished.
    if job.status in eval_results.FINAL_STATUSES and (job.status != "cancelled" or job.results_key):
        return False
    prefix = job.answers_prefix
    if fill_missing and not job.total and job.status not in eval_lifecycle.CANCEL_REQUESTED:
        # The start step never finished (no questions were saved): nothing ran, so it failed.
        return await eval_lifecycle.finish_job(
            eval_id, "error", error="The experiment did not start. Rerun it."
        )
    found = await _results_so_far(prefix)
    if fill_missing and job.total:
        examples = await eval_storage.get_json(f"{prefix}examples.json") or []
        for index, example in enumerate(examples):
            if index not in found:
                found[index] = routes._error_result(example, fill_missing)
    rows = [found[index] for index in sorted(found)]
    key = await eval_results.archive_results(
        prefix, rows, _owner_metadata(job), attempt=uuid.uuid4().hex[:12]
    )
    scores = routes._aggregate_results(rows)
    fields = dict(
        results_key=key,
        completed=len(rows),
        correct=sum(1 for row in rows if row.get("match")),
        progress_done=len(rows),
        **scores,
    )
    # A cancelled run keeps what it finished: finish_job leaves its status "cancelled". The update
    # only lands on a run with no archive recorded yet, so of two finalizers exactly one publishes.
    ended = await eval_lifecycle.finish_job(eval_id, "completed", unarchived_only=True, **fields)
    _examples_cache.pop(eval_id, None)
    if ended:
        logger.info(
            "eval_job_completed",
            eval_id=eval_id,
            correct=fields["correct"],
            total=len(rows),
            accuracy_pct=scores["accuracy_pct"],
            pipeline="queue",
        )
    return ended


STALLED_MESSAGE = (
    "This question was not evaluated: the experiment stopped making progress (its work was lost, "
    "for example during a deployment)."
)


async def sweep_stalled_runs() -> int:
    """Close queue runs that stopped making progress, keeping every result they have."""
    closed = 0
    for eval_id in await _stalled_run_ids():
        try:
            if await finalize(eval_id, fill_missing=STALLED_MESSAGE):
                closed += 1
                logger.warning("eval_queue_run_stalled", eval_id=eval_id)
        except Exception:
            logger.warning("eval_queue_stall_close_failed", eval_id=eval_id, exc_info=True)
    for eval_id in await _unarchived_cancelled_run_ids():
        try:
            if await finalize(eval_id):
                closed += 1
        except Exception:
            logger.warning("eval_queue_cancel_cleanup_failed", eval_id=eval_id, exc_info=True)
    return closed


# ---------------------------------------------------------------------------
# the consumer
# ---------------------------------------------------------------------------


async def _keep_hidden(receipt_handle: str) -> None:
    interval = max(10, config.EVAL_QUEUE_VISIBILITY_SECONDS // 3)
    while True:
        await asyncio.sleep(interval)
        try:
            await eval_queue.extend(receipt_handle)
        except Exception:
            logger.warning("eval_queue_extend_failed", exc_info=True)


async def handle_message(message: Dict[str, Any]) -> bool:
    """Run one message. True when it is done and may be deleted."""
    try:
        body = json.loads(message.get("Body") or "{}")
    except ValueError:
        logger.warning("eval_queue_bad_message", message_id=message.get("MessageId"))
        return True
    kind, eval_id = body.get("kind"), body.get("eval_id")
    if not eval_id or kind not in (eval_queue.START, eval_queue.QUESTION):
        logger.warning("eval_queue_bad_message", message_id=message.get("MessageId"))
        return True
    attempt = int((message.get("Attributes") or {}).get("ApproximateReceiveCount") or 1)
    heartbeat = asyncio.create_task(_keep_hidden(message["ReceiptHandle"]))
    try:
        if kind == eval_queue.START:
            await asyncio.wait_for(
                handle_start(eval_id, attempt), config.EVAL_QUESTION_TIMEOUT_SECONDS
            )
        else:
            await asyncio.wait_for(
                handle_question(eval_id, int(body.get("index", -1)), attempt),
                config.EVAL_QUESTION_TIMEOUT_SECONDS,
            )
        return True
    except asyncio.TimeoutError:
        logger.warning("eval_queue_message_timeout", eval_id=eval_id, kind=kind, attempt=attempt)
        return False
    except Exception:
        # Left on the queue: it reappears after the visibility timeout and is retried.
        logger.warning("eval_queue_message_failed", eval_id=eval_id, kind=kind, attempt=attempt, exc_info=True)
        return False
    finally:
        heartbeat.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat


async def consume_forever() -> None:
    """Receive and run messages, never holding more than EVAL_MAX_INFLIGHT at once."""
    inflight = asyncio.Semaphore(config.EVAL_MAX_INFLIGHT)
    running: Set[asyncio.Task] = set()
    logger.info("eval_queue_consumer_started", max_inflight=config.EVAL_MAX_INFLIGHT)

    async def run(message: Dict[str, Any]) -> None:
        try:
            if await handle_message(message):
                await eval_queue.delete(message["ReceiptHandle"])
        except Exception:
            logger.warning("eval_queue_delete_failed", exc_info=True)
        finally:
            inflight.release()

    try:
        while True:
            await inflight.acquire()
            free = 1
            # Take as many slots as are free right now (up to a batch), without waiting for more.
            while free < 10 and not inflight.locked():
                await inflight.acquire()
                free += 1
            try:
                messages = await eval_queue.receive(free)
            except Exception:
                logger.warning("eval_queue_receive_failed", exc_info=True)
                messages = []
                await asyncio.sleep(5)
            for _ in range(free - len(messages)):
                inflight.release()
            for message in messages:
                task = asyncio.create_task(run(message))
                running.add(task)
                task.add_done_callback(running.discard)
    finally:
        # Shutting down: in-flight messages are abandoned and reappear for another pod.
        for task in running:
            task.cancel()


async def sweep_forever() -> None:
    while True:
        try:
            await sweep_stalled_runs()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("eval_queue_sweep_failed", exc_info=True)
        await asyncio.sleep(config.EVAL_SWEEP_INTERVAL_SECONDS)
