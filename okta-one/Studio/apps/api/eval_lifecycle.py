"""One run's lifecycle in ``eval_jobs``: finish it once, keep its lease alive, reap it when its worker
is gone (BTGAI-3366).

Before this, a run lived in one pod's memory. A deploy, an out-of-memory kill or a spot reclaim
ended that pod, and the row stayed ``running`` for good: the dataset stayed locked and the UI showed a
progress bar that never moved. Two things fix that without changing how a run executes:

* the worker renews a **lease** on its row while it works (``lease_expires_at``), and
* every pod runs a **sweeper** that closes runs whose lease has lapsed.

Closing a run is always the same guarded statement, ``finish_job``. It is the only place a run reaches
a final state, so a late "completed" can never overwrite a "cancelled", which was a real bug.

Every function here is a no-op until the columns exist (the image can deploy before its migration).
"""
import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import case, update

import config
import optional_columns
from database import AsyncSessionLocal, EVAL_JOB_QUEUE_COLUMNS, EvalJob, StudioDataset
from observability import get_logger

logger = get_logger(__name__)

ACTIVE_STATUSES = ("queued", "running", "cancelling")
# What a cancel request turns an active run into. "cancelling" is for runs a worker still holds.
CANCEL_REQUESTED = ("cancelled", "cancelling")

INTERRUPTED_MESSAGE = (
    "The service running this experiment stopped before it finished (for example during a "
    "deployment). The results so far were kept. Rerun the experiment to complete it."
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


QUEUE_COLUMN_NAMES = frozenset(column.key for column in EVAL_JOB_QUEUE_COLUMNS)


async def columns_ready(db: Any) -> bool:
    return await optional_columns.columns_available(db, EvalJob, *EVAL_JOB_QUEUE_COLUMNS)


async def finish_job(
    eval_id: str,
    outcome: str,
    *,
    error: Optional[str] = None,
    unarchived_only: bool = False,
    **fields: Any,
) -> bool:
    """Move a run to a final state, once. True if this call did it.

    ``unarchived_only`` (queue runs) also requires that no results archive is recorded yet, so a
    second finalizer cannot replace the first one's archive or scores.

    ``outcome`` is ``completed`` or ``error``. If somebody cancelled the run in the meantime the run
    ends ``cancelled`` instead, and the results this worker produced are still saved: that is what
    the user sees for a stopped run. A run that already reached a final state is never touched, so two
    finishers (the worker and the sweeper, or two pods) cannot disagree.
    """
    cancel_requested = EvalJob.status.in_(CANCEL_REQUESTED)
    final_status = case((cancel_requested, "cancelled"), else_=outcome)
    values: Dict[str, Any] = {"status": final_status, **fields}
    if error is not None:
        # Keep the reason for an error; a cancelled run has none.
        values["error"] = case((cancel_requested, None), else_=error)

    async with AsyncSessionLocal() as db:
        if await columns_ready(db):
            # The run is over: it holds no lease, and its stored cookie is not needed again.
            values.update(lease_expires_at=None, bff_session_enc=None)
        conditions = [EvalJob.eval_id == eval_id, EvalJob.status.in_(ACTIVE_STATUSES + ("cancelled",))]
        if unarchived_only:
            conditions.append(EvalJob.results_key.is_(None))
        result = await db.execute(
            update(EvalJob)
            .where(*conditions)
            .values(**values)
            # "cancelled" is in the WHERE on purpose: cancelling flips the status at once, and the
            # worker then arrives with the results it had by then. They are saved, and the status
            # stays "cancelled" (see final_status above). Only a worker calls this.
            .returning(EvalJob.status)
        )
        row = result.first()
        await db.commit()
    return row is not None


async def renew_lease(eval_id: str, *, worker: str, progress: bool = False) -> None:
    """Extend the lease on a run this worker holds; optionally record that it made progress."""
    async with AsyncSessionLocal() as db:
        if not await columns_ready(db):
            return
        now = _now()
        values: Dict[str, Any] = {
            "claimed_by": worker,
            "lease_expires_at": now + timedelta(seconds=config.EVAL_LEASE_SECONDS),
        }
        if progress:
            values["last_progress_at"] = now
        await db.execute(
            update(EvalJob)
            .where(EvalJob.eval_id == eval_id, EvalJob.status.in_(ACTIVE_STATUSES))
            .values(**values)
        )
        await db.commit()


async def keep_lease(eval_id: str, *, worker: str) -> None:
    """Renew the lease until cancelled. Run it as a task alongside the work; cancel it afterwards."""
    interval = max(5, config.EVAL_LEASE_SECONDS // 3)
    while True:
        try:
            await renew_lease(eval_id, worker=worker)
        except Exception:
            # A missed renewal is survivable (the lease is three intervals long); stopping the work
            # because the database blinked is not.
            logger.warning("eval_lease_renew_failed", eval_id=eval_id, exc_info=True)
        await asyncio.sleep(interval)


async def reap_abandoned_runs() -> int:
    """Close every active run whose lease has lapsed. Returns how many this call closed.

    Safe to run on every pod at once: each run is closed by one guarded UPDATE, so exactly one
    caller gets it. A run with no lease at all (started before the migration, or by an older image)
    is judged by its last update instead, using the same 30 minute window the dataset lock always
    used.

    Only in-process runs are reaped here. A queue run (it has ``answers_prefix``) does not die with
    a pod: its messages come back for another pod, so a lapsed lease means nothing for it. The
    queue's own stall sweeper (eval_queue_worker.sweep_stalled_runs) closes those, by progress.
    """
    now = _now()
    stale_update = now - timedelta(minutes=30)
    async with AsyncSessionLocal() as db:
        if not await columns_ready(db):
            return 0
        lapsed = EvalJob.lease_expires_at < now
        unleased_and_quiet = (EvalJob.lease_expires_at.is_(None)) & (EvalJob.updated_at < stale_update)
        result = await db.execute(
            update(EvalJob)
            .where(
                EvalJob.status.in_(ACTIVE_STATUSES),
                EvalJob.answers_prefix.is_(None),
                lapsed | unleased_and_quiet,
            )
            .values(
                # A cancel that was waiting for the worker is simply completed; anything else is
                # an interrupted run.
                status=case((EvalJob.status == "cancelling", "cancelled"), else_="error"),
                error=case(
                    (EvalJob.status == "cancelling", None), else_=INTERRUPTED_MESSAGE
                ),
                bff_session_enc=None,
                lease_expires_at=None,
            )
            .returning(EvalJob.eval_id, EvalJob.dataset_id, EvalJob.status)
        )
        reaped = result.all()
        for eval_id, dataset_id, _status in reaped:
            # The run no longer holds its dataset.
            await db.execute(
                update(StudioDataset)
                .where(
                    StudioDataset.dataset_id == dataset_id,
                    StudioDataset.locked_by_eval_id == eval_id,
                )
                .values(locked_by_eval_id=None)
            )
        await db.commit()
    for eval_id, dataset_id, status in reaped:
        logger.warning(
            "eval_run_reaped", eval_id=str(eval_id), dataset_id=dataset_id, status=status
        )
    return len(reaped)


async def sweep_forever() -> None:
    """The per-pod sweeper loop; started at application startup."""
    while True:
        try:
            await reap_abandoned_runs()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("eval_sweep_failed", exc_info=True)
        await asyncio.sleep(config.EVAL_SWEEP_INTERVAL_SECONDS)
