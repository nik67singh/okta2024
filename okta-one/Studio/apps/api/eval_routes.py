"""
Eval routes — extracted from main.py for better modularity.

Handles:
- Dataset listing, creation, and upload
- Experiment listing and results
- Background routing accuracy evaluations with polling
"""
import asyncio
import csv
import io
import os
import random
import re
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Literal, Optional
from zoneinfo import ZoneInfo


def _safe_log(value: Any) -> str:
    """Strip CR/LF from values before logging to prevent log-injection."""
    return str(value).replace("\r", "").replace("\n", "")

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import exists, func, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

import json as _json_stdlib

from config import (
    LANGCHAIN_API_KEY,
    LANGGRAPH_EVAL_URL,
    LANGSMITH_ENDPOINT,
    LANGSMITH_WORKSPACE_ID,
    EVAL_JUDGE_CONCURRENCY,
    EVAL_JUDGE_MODEL_ID,
    EVAL_STRUCTURE_MODEL_ID,
    get_bedrock_client,
)
from database import AsyncSessionLocal, EvalJob, Skill, StudioDataset, StudioFeedback, get_db
import eval_lifecycle
import eval_queue
import eval_queue_worker
import eval_secrets
import eval_storage
from eval_results import load_results
from optional_columns import loaded_value
from enums import SKILL_STATUS_DEACTIVATED, StudioEntityType, StudioRbacAction, StudioRbacResource
from middleware.rbac import (
    Principal,
    eval_permissions,
    get_policy,
    owns_any,
    qualifying_skill_ids,
    qualifying_skill_names_by_email,
    require_authenticated,
    require_eval_owner,
    require_policy,
    require_super_admin,
)
from observability import get_logger
from util.audit import audit

logger = get_logger("main")


def _audit(action: str, *, actor: str, **fields: Any) -> None:
    """Thin wrapper around the shared `audit()` helper (util.audit), tagged for eval.

    Mirrors rag.routes._audit's `rag_audit=True` and skills.routes._audit's
    `skills_audit=True` conventions with an `eval_audit=True` tag instead, so
    the three domains stay independently searchable in Splunk.
    """
    audit(action, actor, eval_audit=True, **fields)

# One shared dependency object, used as the router-level floor AND as the parameter of the
# handlers that need the caller. FastAPI caches resolved dependencies by their `call`, so
# reusing this instance means identity and role resolution run once per request; two separate
# require_authenticated() calls would be two distinct functions and resolve twice.
_authenticated = require_authenticated()

router = APIRouter(
    prefix="/api/eval",
    tags=["eval"],
    # Default-deny floor (§5.3): a route added to this module is authenticated even if its
    # author forgets a guard — the stricter per-route guards below do the real gating.
    dependencies=[Depends(_authenticated)],
)


# ---------------------------------------------------------------------------
# LangSmith helpers
# ---------------------------------------------------------------------------

def _ls_headers() -> dict:
    """Common headers for LangSmith self-hosted requests."""
    h: dict = {"Content-Type": "application/json"}
    if LANGCHAIN_API_KEY:
        h["x-api-key"] = LANGCHAIN_API_KEY
    if LANGSMITH_WORKSPACE_ID:
        h["x-tenant-id"] = LANGSMITH_WORKSPACE_ID
    return h


def _ls_url(path: str) -> str:
    """Build a LangSmith API v1 URL."""
    base = (LANGSMITH_ENDPOINT or "").rstrip("/")
    if not path.startswith("/"):
        path = f"/{path}"
    # Self-hosted endpoints (and ci.yaml) often include /api/v1; SaaS uses host only.
    if base.endswith("/api/v1") or base.endswith("/v1"):
        return f"{base}{path}"
    return f"{base}/v1{path}"


async def _fetch_dataset_name(dataset_id: str) -> Optional[str]:
    """Best-effort LangSmith dataset name lookup for audit logging. Never raises."""
    try:
        validated_id = uuid.UUID(dataset_id)
    except (ValueError, AttributeError, TypeError):
        return None
    try:
        # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(_ls_url(f"/datasets/{validated_id}"), headers=_ls_headers())
        resp.raise_for_status()
        return resp.json().get("name")
    except Exception:
        return None


async def _fetch_all_dataset_examples(dataset_id: str) -> List[dict]:
    """Every example in a LangSmith dataset, paged through in full (BTGAI-3313).

    Extracted from _run_eval_background's own inline fetch loop (unchanged logic — same
    page size, same "short page means done" termination) so the new GET
    /datasets/{id}/questions endpoint reads the exact same data an eval run itself would see,
    from one definition rather than two copies that could drift.

    Raises (via raise_for_status) rather than degrading — unlike _fetch_dataset_name, which is
    best-effort for audit logging, a caller here (an eval run, or someone listing the
    question set) needs to know if this failed rather than silently see an empty list.
    """
    examples: List[dict] = []
    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=30) as client:
        offset = 0
        while True:
            resp = await client.get(
                _ls_url("/examples"),
                headers=_ls_headers(),
                params={"dataset": dataset_id, "limit": 100, "offset": offset},
            )
            resp.raise_for_status()
            page = resp.json()
            if not page:
                break
            examples.extend(page)
            if len(page) < 100:
                break
            offset += len(page)
    return examples


async def _record_dataset(
    db: AsyncSession, *, dataset_id: str, name: str, description: str, uploaded_by: str  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
) -> None:
    """Insert the first-party StudioDataset row for a just-created LangSmith dataset (BTGAI-3313).

    ON CONFLICT DO NOTHING rather than assuming a fresh insert always succeeds: a retry after a
    partial prior failure (e.g. the LangSmith dataset was created but this insert never ran) must
    not crash on a duplicate key — the first successful attempt's row wins, which is fine, since
    uploaded_by/uploaded_at describing who ACTUALLY created the dataset in LangSmith is what
    matters, not which retry happened to land the local row.

    Does not commit — the caller's transaction owns that, same convention as grant_owner.
    """
    # False positive: every value below flows into SQLAlchemy's pg_insert(...).values(...),
    # which always parameter-binds — never string-interpolates — regardless of the Python
    # value. This is not raw SQL construction. Verified directly against the compiled
    # statement: binds stay %(param)s-style placeholders, never inlined text, even with an
    # adversarial value. Already triaged as /fp on PR #815; re-suppressed here inline since
    # the dashboard-side ignore doesn't carry across new commits/finding IDs. A leading
    # comment (on its own line, before or above the chain) does not suppress this taint-mode
    # rule — confirmed via a live scan that still fired with one in place. The rule anchors
    # the finding to the expression's start, so the marker has to be a trailing comment on
    # that exact line.
    await db.execute(
        pg_insert(StudioDataset)  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
        .values(
            dataset_id=dataset_id,
            name=name,
            description=description,
            uploaded_by=uploaded_by,
        )
        .on_conflict_do_nothing(index_elements=["dataset_id"])
    )


# A held lock is reclaimable once its holder job can no longer plausibly be doing work —
# either it has already left the "running" state, or "running" hasn't been true recently
# enough to trust (a crashed/evicted pod between committing the lock and the background
# task's own finally-block release leaves the job stuck at status="running" forever, since
# nothing else ever transitions it). Generous relative to the periodic progress-flush cadence
# _run_eval_background already writes on (every 10 completions, or sooner on real workloads)
# — this exists to catch a genuinely dead run, not to second-guess a slow-but-alive one.
_STALE_LOCK_AFTER_MINUTES = 30


async def _acquire_dataset_lock(db: AsyncSession, *, dataset_id: str, eval_id: str) -> bool:  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
    """Atomically claim the per-dataset run lock (BTGAI-3313 — resolved scope: per-dataset,
    not global). True if acquired, False if another run already holds it (and that run is
    still plausibly alive — see _STALE_LOCK_AFTER_MINUTES).

    One statement, not a SELECT-then-UPDATE: a plain read-then-write has a race window between
    the two steps where two concurrent requests could both see "unlocked" and both proceed.
    INSERT ... ON CONFLICT DO UPDATE ... WHERE (nobody alive holds it) closes that window —
    Postgres evaluates the WHERE against the row as it exists at the time of the conflict,
    inside the same statement, so only one of two simultaneous callers can ever see a match
    and get a row back from RETURNING.

    The WHERE clause is "no CURRENT holder, OR the current holder is stale" rather than just
    `locked_by_eval_id IS NULL` — this is the stale-lock reconciliation a purely null-check
    lock would be missing entirely (a crashed pod would otherwise orphan the lock forever,
    with every future run on that dataset permanently 409ing). Deliberately NOT a full lease
    protocol (no heartbeat renewal, no fencing tokens) — this is a best-effort, single-Postgres-
    instance guard against accidental concurrent runs, not a distributed lock service; a false
    reclaim in the vanishingly rare case of a run that is genuinely still alive but hasn't
    flushed progress in 30 minutes is an acceptable tradeoff against locks that never clear on
    their own.

    Also handles a dataset with no StudioDataset row yet (any dataset created before this
    feature shipped, or any other gap) — the INSERT half creates a minimal placeholder
    (name/uploaded_by left as "", the documented not-yet-backfilled sentinel — see
    StudioDataset's uploaded_by column) rather than leaving such datasets permanently
    unlockable. A human backfills the real name/uploader later; this only needs the row to
    exist so the lock itself has somewhere to live.

    Callers must have already flushed the EvalJob row this `eval_id` will belong to, in the
    SAME transaction, before calling this — locked_by_eval_id is a real FK into eval_jobs, and
    Postgres checks that per-statement, not deferred to commit, so locking with an eval_id
    that isn't in eval_jobs YET fails the FK check even mid-transaction. eval_run_routing
    does this by inserting+flushing the EvalJob first, then calling this; a failed acquire
    rolls back the whole transaction, discarding the not-yet-committed job row too.

    Does not commit — the caller's transaction owns that, so the lock is only real once the
    eval_jobs insert alongside it commits too; a rollback undoes both together.
    """
    # Computed in Python and bound as a plain parameter, not a raw SQL interval literal —
    # _STALE_LOCK_AFTER_MINUTES is a hardcoded int, never user input, but there's no reason
    # to reach for string-built SQL when a bound timestamp says the same thing.
    stale_cutoff = datetime.now(timezone.utc) - timedelta(minutes=_STALE_LOCK_AFTER_MINUTES)
    holder_still_alive = exists(
        select(EvalJob.eval_id).where(
            EvalJob.eval_id == StudioDataset.locked_by_eval_id,
            EvalJob.status == "running",
            EvalJob.updated_at > stale_cutoff,
        )
    )
    # False positive, same reasoning as _record_dataset above: dataset_id/eval_id flow into
    # pg_insert(...).values(...), always parameter-bound by SQLAlchemy's compiler, never
    # string-interpolated. Already triaged as /fp on PR #815. The rule anchors its finding to
    # the pg_insert(...) expression's start, not the eventual db.execute(...) call — a comment
    # anywhere else does not suppress it, confirmed via a live scan on the sibling finding in
    # _record_dataset above.
    stmt = (
        pg_insert(StudioDataset)  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
        .values(
            dataset_id=dataset_id,
            name="",
            description="",
            uploaded_by="",
            locked_by_eval_id=eval_id,
        )
        .on_conflict_do_update(
            index_elements=["dataset_id"],
            set_={"locked_by_eval_id": eval_id},
            where=~holder_still_alive,
        )
        .returning(StudioDataset.dataset_id)
    )
    result = await db.execute(stmt)
    return result.one_or_none() is not None


async def _release_dataset_lock(dataset_id: str, eval_id: str) -> None:
    """Release the per-dataset run lock, but only if `eval_id` is still the holder.

    That guard is load-bearing, not defensive filler: eval_cancel releases the lock
    immediately (task.cancel() only schedules cancellation, it doesn't run synchronously),
    and _run_eval_background's own finally-block release runs later for the same job — the
    second call must be a safe no-op rather than clearing whatever a DIFFERENT, newer run
    has since acquired. Opens its own session and commits, same shape as _update_eval_job,
    since this is called from contexts that don't already have one open (the background
    task's finally, and eval_cancel after its own session has closed).
    """
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(StudioDataset)
            .where(StudioDataset.dataset_id == dataset_id, StudioDataset.locked_by_eval_id == eval_id)
            .values(locked_by_eval_id=None)
        )
        await db.commit()


def _validate_uuid(value: str, name: str = "id") -> str:
    """Validate that a string is a valid UUID to prevent path traversal in URLs."""
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail=f"Invalid {name}: must be a valid UUID")


def _parse_uuid(value: str, name: str = "id") -> uuid.UUID:
    """Like _validate_uuid, but returns the uuid.UUID object itself rather than
    its string form. Needed wherever the parsed value is bound into a query or
    an ORM column typed UUID(as_uuid=True) (e.g. Skill.skill_id) — passing the
    plain str through instead relies on the driver coercing it implicitly,
    which asyncpg does not reliably do for bound parameters (a real bug caught
    on PR #835's review; the fake session in that test only compiled the
    statement and never exercised the real bind path)."""
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail=f"Invalid {name}: must be a valid UUID")


async def _dataset_run_summaries(db: AsyncSession, dataset_ids: List[str]) -> Dict[str, dict]:
    """Per-dataset {experiment_count, last_run_at, last_run_by}, one query for every id (BTGAI-3313).

    One EvalJob fetch, grouped in Python — same convention as active_owners_by_entity — rather
    than N per-dataset queries or a LangSmith round trip, which is exactly the cost
    eval_list_datasets's docstring already documents avoiding for session_count.

    "Last run" is by created_at, not updated_at: a still-running job's updated_at moves every
    time _run_eval_background flushes progress, which would make an old, still-in-progress run
    look more recent than a newer completed one that finished quickly.
    """
    if not dataset_ids:
        return {}
    result = await db.execute(
        select(EvalJob.dataset_id, EvalJob.created_at, EvalJob.created_by)
        .where(EvalJob.dataset_id.in_(dataset_ids))
        .order_by(EvalJob.created_at.desc())
    )
    summaries: Dict[str, dict] = {}
    for dataset_id, created_at, created_by in result.all():
        entry = summaries.setdefault(
            dataset_id, {"experiment_count": 0, "last_run_at": None, "last_run_by": None}
        )
        entry["experiment_count"] += 1
        # Rows arrive newest-first (order_by above), so the first row seen per dataset_id is
        # the last run — no separate max() pass needed.
        if entry["last_run_at"] is None:
            entry["last_run_at"] = created_at.isoformat() if created_at else None
            entry["last_run_by"] = created_by
    return summaries


async def _dataset_active_runs(db: AsyncSession, dataset_ids: List[str]) -> Dict[str, List[dict]]:
    """Every live run per dataset, oldest first (BTGAI-3366). Runs on the queue take no dataset
    lock, so several people can have one going on the same dataset at once."""
    if not dataset_ids:
        return {}
    result = await db.execute(
        select(EvalJob.eval_id, EvalJob.dataset_id, EvalJob.status, EvalJob.created_by)
        .where(
            EvalJob.dataset_id.in_(dataset_ids),
            EvalJob.status.in_(eval_lifecycle.ACTIVE_STATUSES),
        )
        .order_by(EvalJob.created_at.asc())
    )
    runs: Dict[str, List[dict]] = {}
    for eval_id, dataset_id, status, created_by in result.all():
        runs.setdefault(dataset_id, []).append(
            {"eval_id": str(eval_id), "status": status, "created_by": created_by}
        )
    return runs


async def _dataset_metadata(db: AsyncSession, dataset_ids: List[str]) -> Dict[str, StudioDataset]:
    """StudioDataset rows for the given ids, keyed by dataset_id. Absent key = never recorded
    (predates BTGAI-3313, or created via a path that doesn't call _record_dataset)."""
    if not dataset_ids:
        return {}
    result = await db.execute(
        select(StudioDataset).where(StudioDataset.dataset_id.in_(dataset_ids))
    )
    return {row.dataset_id: row for row in result.scalars().all()}


async def _dataset_experiment_previews(
    db: AsyncSession,
    dataset_ids: List[str],
    limit: int = 5,
    created_by: Optional[str] = None,
) -> Dict[str, List[dict]]:
    """Per-dataset list of its `limit` latest experiments, keyed by dataset_id (BTGAI-3420).

    Lets GET /datasets show a per-row experiment preview without one GET
    /datasets/{id}/experiments call per dataset — that endpoint's own N-per-dataset cost is
    exactly what embedding a preview here exists to avoid, so this deliberately does NOT call
    it or LangSmith at all. Same "one EvalJob query, group in Python" convention as
    _dataset_run_summaries, plus one more query batch-fetching every referenced rerun_of
    ancestor across ALL datasets' previews at once (same pattern eval_dataset_experiments
    itself uses for one dataset's page) — 2 queries total regardless of how many datasets are
    passed in or how many of their previews are reruns.

    Deliberately a STRICT SUBSET of eval_dataset_experiments' full row shape: no name/
    start_time/run_count/test_run_number, since those come from a LangSmith /sessions call
    that endpoint makes per dataset — reintroducing that here per-dataset would defeat the
    entire point of this helper. created_at (EvalJob's own, not LangSmith's start_time)
    substitutes as "started on", same convention _dataset_run_summaries already uses for
    "last run".

    The per-dataset top-`limit` cut is done IN SQL via ROW_NUMBER() OVER (PARTITION BY
    dataset_id ORDER BY created_at DESC), not by fetching every row and capping in Python —
    caught in review (PR #839): GET /datasets is explicitly unpaginated, so a dataset with a
    long experiment history would otherwise transfer and materialize every one of its
    EvalJob rows (results JSONB included) just to keep 5. The outer select also only names
    the columns this preview actually uses — no results/error/accuracy_pct — for the same
    reason: this endpoint's whole premise is being cheap regardless of how much history or
    how large any one experiment's stored results are.
    """
    if not dataset_ids:
        return {}
    _PREVIEW_COLUMNS = (
        EvalJob.dataset_id, EvalJob.eval_id, EvalJob.experiment_id, EvalJob.status,
        EvalJob.total, EvalJob.completed, EvalJob.correct, EvalJob.avg_correctness,
        EvalJob.avg_hallucination, EvalJob.skill_ids, EvalJob.skill_names, EvalJob.eval_type,
        EvalJob.created_by, EvalJob.created_at, EvalJob.rerun_of, EvalJob.description,
        EvalJob.name,
    )
    preview_query = (
        select(
            *_PREVIEW_COLUMNS,
            func.row_number()
            .over(partition_by=EvalJob.dataset_id, order_by=EvalJob.created_at.desc())
            .label("rank"),
        )
        .where(EvalJob.dataset_id.in_(dataset_ids))
    )
    if created_by is not None:
        preview_query = preview_query.where(EvalJob.created_by == created_by)
    ranked = preview_query.subquery()
    result = await db.execute(
        select(*[ranked.c[col.name] for col in _PREVIEW_COLUMNS])
        .where(ranked.c.rank <= limit)
        .order_by(ranked.c.dataset_id, ranked.c.created_at.desc())
    )
    jobs_by_dataset: Dict[str, List[Any]] = {}
    for job in result.all():
        jobs_by_dataset.setdefault(job.dataset_id, []).append(job)

    ancestor_ids = {
        job.rerun_of
        for jobs in jobs_by_dataset.values()
        for job in jobs
        if job.rerun_of is not None
    }
    ancestors_by_id: Dict[Any, EvalJob] = {}
    if ancestor_ids:
        ancestor_result = await db.execute(
            select(EvalJob).where(EvalJob.eval_id.in_(ancestor_ids))
        )
        ancestors_by_id = {a.eval_id: a for a in ancestor_result.scalars().all()}

    previews: Dict[str, List[dict]] = {}
    for dataset_id, jobs in jobs_by_dataset.items():
        entries = []
        for job in jobs:
            metrics = _eval_job_metrics(job)
            ancestor = ancestors_by_id.get(job.rerun_of) if job.rerun_of else None
            entries.append(
                {
                    "id": job.experiment_id,
                    "eval_id": str(job.eval_id),
                    # The human-readable experiment name (BTGAI-3420 follow-up): written to
                    # EvalJob.name at run-creation time (_launch_eval_run's LangSmith session
                    # create call), but never read back anywhere until now -- this preview,
                    # eval_dataset_experiments, eval_experiment_results, _get_eval_job, and
                    # eval_experiment_detailed_results all pick it up the same way. None for
                    # any row whose LangSmith session-create call never completed/named it.
                    "name": job.name,
                    "status": job.status,
                    "total": job.total,
                    "completed": job.completed,
                    "skill_ids": job.skill_ids,
                    "skill_names": job.skill_names,
                    "eval_type": job.eval_type,
                    "created_by": job.created_by,
                    "created_at": job.created_at.isoformat() if job.created_at else None,
                    "rerun_of": str(job.rerun_of) if job.rerun_of else None,
                    # BTGAI-3419: the free-text note set at run-creation time, if any.
                    "description": job.description,
                    "metrics": metrics,
                    "previous_eval_id": str(ancestor.eval_id) if ancestor else None,
                    "delta": _eval_metrics_delta(metrics, _eval_job_metrics(ancestor)) if ancestor else None,
                }
            )
        previews[dataset_id] = entries
    return previews


# ---------------------------------------------------------------------------
# Dataset endpoints
# ---------------------------------------------------------------------------

@router.get("/datasets")
async def eval_list_datasets(
    all: bool = False,
    principal: Principal = Depends(_authenticated),
    db: AsyncSession = Depends(get_db),
):
    """Return LangSmith datasets, enriched with local run/upload metadata (BTGAI-3313).
    Pass ?all=true to include datasets without examples.

    experiment_count/last_run_at/last_run_by/active_run are computed from one local EvalJob
    query (see _dataset_run_summaries) and one local StudioDataset query (see
    _dataset_metadata), NOT a per-dataset LangSmith call — this is exactly the N-sequential-
    round-trips cost this endpoint previously avoided by hardcoding session_count: None
    (superseded here by the real experiment_count, now that it's a local join instead of a
    LangSmith fan-out). uploaded_by/uploaded_at are absent (None) for any dataset that
    predates BTGAI-3313's write path or was created some other way — not backfilled here.

    `experiments` (BTGAI-3420) is each dataset's 5 latest, from _dataset_experiment_previews
    — 2 more local queries total, not per-dataset (see that helper's own docstring for why
    its row shape is a strict subset of eval_dataset_experiments'). `experiment_count` above
    stays the TRUE total regardless of this list's length — the two must never be conflated;
    a dataset with 12 experiments has experiment_count == 12 and len(experiments) == 5.
    """
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")
    # LangSmith's list order is not sorted by created_at (or anything else
    # predictable), so a single page can omit datasets regardless of how
    # recently they were created — this must page through everything rather
    # than assume newest/relevant datasets sort near the front.
    datasets: list = []
    offset = 0
    page_size = 100
    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            resp = await client.get(
                _ls_url("/datasets"),
                headers=_ls_headers(),
                params={"limit": page_size, "offset": offset},
            )
            resp.raise_for_status()
            page = resp.json()
            datasets.extend(page)
            if len(page) < page_size:
                break
            offset += len(page)

    dataset_ids = [ds.get("id") for ds in datasets if ds.get("id")]
    run_summaries = await _dataset_run_summaries(db, dataset_ids)
    metadata = await _dataset_metadata(db, dataset_ids)
    experiment_previews = await _dataset_experiment_previews(db, dataset_ids)
    my_experiment_previews = await _dataset_experiment_previews(
        db, dataset_ids, limit=1, created_by=principal.email
    )
    active_runs = await _dataset_active_runs(db, dataset_ids)
    caller = principal.email

    result = []
    for ds in datasets:
        dataset_id = ds.get("id")
        summary = run_summaries.get(dataset_id, {})
        meta = metadata.get(dataset_id)
        live = active_runs.get(dataset_id, [])
        active_run = None
        if meta is not None and meta.locked_by_eval_id is not None:
            # A run from the in-process runner holds the dataset for everyone.
            active_run = {"eval_id": str(meta.locked_by_eval_id)}
        else:
            # A queue run blocks only its own author from starting another on this dataset.
            own = next((run for run in live if caller and run["created_by"] == caller), None)
            if own is not None:
                active_run = {"eval_id": own["eval_id"]}
        experiment_count = summary.get("experiment_count", 0)
        my_latest_experiment = next(iter(my_experiment_previews.get(dataset_id, [])), None)
        result.append(
            {
                "id": dataset_id,
                "name": ds.get("name", ""),
                "description": ds.get("description", ""),
                "example_count": ds.get("example_count", 0),
                "experiment_count": experiment_count,
                # session_count kept as a value-equal alias (flagged in review: the existing
                # web client at Studio/apps/web/src/features/test/use-eval-selection.ts and
                # .../app/(app)/test/page.tsx reads ds.session_count, previously always None
                # here — dropping the key outright would silently zero out that rendering
                # rather than improving it). Frontend migration to experiment_count is a
                # separate, frontend-only follow-up; out of scope for this backend PR.
                "session_count": experiment_count,
                "last_run_at": summary.get("last_run_at"),
                "last_run_by": summary.get("last_run_by"),
                "uploaded_by": meta.uploaded_by if meta is not None else None,
                "uploaded_at": meta.uploaded_at.isoformat() if meta is not None else None,
                "active_run": active_run,
                # Every live run on the dataset, by anyone (BTGAI-3366).
                "active_runs": live,
                "created_at": ds.get("created_at"),
                "experiments": experiment_previews.get(dataset_id, []),
                # The dashboard and its "My runs" drill-down must rank this caller's runs
                # independently, so another user's newer run cannot hide this dataset.
                "my_latest_experiment": my_latest_experiment,
            }
        )

    if not all:
        result = [d for d in result if d["example_count"] > 0]

    return result


class CreateDatasetRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field("", max_length=1000)


# Dataset creation and mutation outside the environment matrix retain their dedicated guard.
# These bindings are complete database-driven decisions for the actions represented in
# studio_rbac_policy; they are not stacked with endpoint-specific role checks.
_super_admin = require_super_admin()
_eval_run_policy = require_policy(StudioRbacResource.EvalRun, StudioRbacAction.Run)
_eval_diagnostics_policy = require_policy(StudioRbacResource.EvalRun, StudioRbacAction.Read)
_dataset_upload_policy = require_policy(StudioRbacResource.Dataset, StudioRbacAction.Upload)
# This collection route uses filter_by_owner to scope returned rows to skills where the
# caller's role meets the policy's current min_role.
_feedback_read_policy = require_policy(StudioRbacResource.Feedback, StudioRbacAction.Read)


@router.post("/datasets")
async def eval_create_dataset(
    body: CreateDatasetRequest,  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_super_admin),
):
    """Create an empty dataset in LangSmith."""
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")
    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
            _ls_url("/datasets"),
            headers=_ls_headers(),
            json={"name": body.name, "description": body.description, "data_type": "kv"},
        )
        if resp.status_code == 409:
            raise HTTPException(status_code=409, detail="Dataset with this name already exists")
        resp.raise_for_status()
        created = resp.json()  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
        await _record_dataset(  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
            db,
            dataset_id=created.get("id"),
            name=body.name,
            description=body.description,
            uploaded_by=principal.email,
        )
        await db.commit()
        _audit(
            "eval_dataset.create",
            actor=principal.email,
            target_type="eval_dataset",
            target_id=created.get("id"),
            dataset_name=body.name,
            after={"name": body.name, "description": body.description},
        )
        return created


MAX_DATASET_ROWS = 500

# The optional CSV columns the eval runner reads from an example's metadata. expected_skill drives
# routing and followup_message is the second turn of a hitl_2turn run. Any other column would be
# stored and never used, so an upload that carries one is rejected (BTGAI-3771).
OPTIONAL_DATASET_COLUMNS = ("expected_skill", "followup_message")


def _upload_error(status_code: int, code: str, message: str, **extra: Any) -> None:
    """Raise a structured upload-validation error.

    Every field beyond `code`/`message` is caller-supplied context (e.g. `missing_columns`,
    `row_count`) — the frontend decides what to surface; this only guarantees the two fields
    every state needs to distinguish itself from the other two (BTGAI-3315).
    """
    raise HTTPException(status_code=status_code, detail={"code": code, "message": message, **extra})


@router.post("/datasets/upload")
async def eval_upload_dataset(
    file: UploadFile = File(...),
    name: str = Form(...),
    description: str = Form(""),
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(_dataset_upload_policy),
):
    """
    Upload a CSV file to create a LangSmith dataset with examples.

    Expected CSV columns:
      - input / question / messages  -> mapped to inputs.messages[{role:user,content:...}]
      - expected_output / output / expected_answer / reference_answer -> mapped to outputs,
        REQUIRED (BTGAI-3315) — an input-only CSV is rejected, not silently accepted without answers.
      - expected_skill, followup_message -> optional, stored as metadata on the example
      - Any other column rejects the upload (BTGAI-3771): it would be stored and never used.

    A row missing either required cell fails the WHOLE upload (BTGAI-3315): partial acceptance
    would mean the returned example count silently undercounts the file with no indication why,
    so validation runs to completion and reports every bad row before any LangSmith call is made.
    """
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")

    if not file.filename or not file.filename.lower().endswith(".csv"):
        _upload_error(400, "INVALID_FILE_TYPE", "Only CSV files are supported.")

    content = await file.read()
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        _upload_error(
            400,
            "EMPTY_FILE",
            "This CSV has no questions. Add at least one row below the headers with "
            "input or question and expected_output.",
        )

    # Row-count cap checked against the raw file, before column/content validation — a file
    # that is too big is rejected fast rather than after validating every row (BTGAI-3315).
    if len(rows) > MAX_DATASET_ROWS:
        _upload_error(
            400,
            "TOO_MANY_ROWS",
            f"This file has {len(rows)} questions, which exceeds the {MAX_DATASET_ROWS}-question "
            "limit per dataset. Split it into multiple files and try again.",
            row_count=len(rows),
            max_rows=MAX_DATASET_ROWS,
        )

    # Two headers that differ only in case or padding are the same column to the runner, and
    # DictReader would keep only the later one's values (BTGAI-3771). Blank headers are left to
    # the unsupported-column check below.
    normalized_headers = [c.strip().lower() for c in (reader.fieldnames or [])]
    duplicate_columns = sorted(
        {h for h in normalized_headers if h and normalized_headers.count(h) > 1}
    )
    if duplicate_columns:
        _upload_error(
            400,
            "INVALID_CSV",
            f"Column names must be unique: {', '.join(duplicate_columns)}. Rename or remove the "
            "repeated columns, then select the CSV again.",
            duplicate_columns=duplicate_columns,
        )

    cols = {c.strip().lower(): c for c in (reader.fieldnames or [])}
    input_col = None
    for candidate in ["input", "question", "messages", "user_input"]:
        if candidate in cols:
            input_col = cols[candidate]
            break

    output_col = None
    for candidate in ["expected_output", "output", "expected_answer", "reference_answer"]:
        if candidate in cols:
            output_col = cols[candidate]
            break

    missing_columns = []
    if not input_col:
        missing_columns.append("input (or question)")
    if not output_col:
        missing_columns.append("expected_output")
    if missing_columns:
        _upload_error(
            400,
            "MISSING_REQUIRED_COLUMNS",
            f"Missing required columns: {', '.join(missing_columns)}. Add "
            f"{'these columns' if len(missing_columns) > 1 else 'this column'}, "
            "then select the CSV again.",
            missing_columns=missing_columns,
        )

    # Only the required columns and the optional ones the runner reads are accepted. A second
    # input/output alias (input and question together) counts as unsupported too: only one of
    # them is used, and the other would be dropped without a word. A column with no header is
    # unsupported only when it holds data; a trailing empty one, as spreadsheets add, is ignored.
    known = {input_col.strip().lower(), output_col.strip().lower(), *OPTIONAL_DATASET_COLUMNS}
    unsupported_columns = [
        c.strip() or "(no header)"
        for c in (reader.fieldnames or [])
        if c.strip().lower() not in known
        and (c.strip() or any((row.get(c) or "").strip() for row in rows))
    ]
    # A row with more cells than the header keeps the surplus under the None key, outside
    # fieldnames, where it would be dropped without a word.
    if any(any((cell or "").strip() for cell in row.get(None) or []) for row in rows):
        unsupported_columns.append("(no header)")
    unsupported_columns = list(dict.fromkeys(unsupported_columns))
    if unsupported_columns:
        _upload_error(
            400,
            "UNSUPPORTED_COLUMNS",
            f"Unsupported columns: {', '.join(unsupported_columns)}. Remove them, or use only "
            f"input (or question), expected_output, {', '.join(OPTIONAL_DATASET_COLUMNS)}, "
            "then select the CSV again.",
            unsupported_columns=unsupported_columns,
        )
    metadata_cols = {
        c: c.strip().lower()
        for c in (reader.fieldnames or [])
        if c.strip().lower() in OPTIONAL_DATASET_COLUMNS
    }

    # Every row must carry both required cells, or the whole upload is rejected (BTGAI-3315) —
    # collected up front so the one error names every bad row, not just the first.
    #
    # `row.get(col, "")` is not enough on its own: DictReader stores None (not the default)
    # for a row shorter than the header, so a short row's value is present-but-None rather
    # than absent — `or ""` catches that case too, where `.get(col, "")` alone would not.
    blank_rows = [
        i for i, row in enumerate(rows, start=1)
        if not (row.get(input_col) or "").strip() or not (row.get(output_col) or "").strip()
    ]
    if blank_rows:
        _upload_error(
            400,
            "BLANK_REQUIRED_CELLS",
            f"{len(blank_rows)} row(s) are missing a required value in input/question or "
            "expected_output. Fill in every row and select the CSV again.",
            blank_rows=blank_rows,
        )

    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=30) as client:
        ds_resp = await client.post(
            _ls_url("/datasets"),
            headers=_ls_headers(),
            json={"name": name, "description": description, "data_type": "kv"},
        )
        if ds_resp.status_code == 409:
            # No idempotency key: a same-named retry is deliberately surfaced as this error
            # rather than silently deduped or silently duplicated (BTGAI-3315) — the user
            # renames and retries, which is enough for Beta given LangSmith already
            # enforces name uniqueness for us.
            _upload_error(
                409,
                "DATASET_NAME_TAKEN",
                f"A dataset named \"{name}\" already exists. Choose a different name and try again.",
            )
        ds_resp.raise_for_status()
        dataset_id = ds_resp.json()["id"]

    await _record_dataset(
        db, dataset_id=dataset_id, name=name, description=description, uploaded_by=principal.email
    )
    await db.commit()

    examples = []
    for row in rows:
        user_text = row[input_col].strip()
        inputs = {"messages": [{"role": "user", "content": user_text}]}
        outputs = {"expected_answer": row[output_col].strip()}
        # Metadata columns are optional, so a short row's missing trailing field is
        # legitimate here (unlike input/output, which blank_rows already validated
        # above) — same None-vs-absent guard as blank_rows, not a "there's a bug" repeat.
        metadata = {
            key: (row.get(column) or "").strip()
            for column, key in metadata_cols.items()
            if (row.get(column) or "").strip()
        }
        ex: Dict[str, Any] = {"dataset_id": dataset_id, "inputs": inputs, "outputs": outputs}
        if metadata:
            ex["metadata"] = metadata
        examples.append(ex)

    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=60) as client:
        for i in range(0, len(examples), 50):
            batch = examples[i : i + 50]
            ex_resp = await client.post(
                _ls_url("/examples/bulk"),
                headers=_ls_headers(),
                json=batch,
            )
            ex_resp.raise_for_status()

    _audit(
        "eval_dataset.create",
        actor=principal.email,
        target_type="eval_dataset",
        target_id=dataset_id,
        dataset_name=name,
        after={"name": name, "description": description, "examples_created": len(examples)},
    )
    return {
        "dataset_id": dataset_id,
        "name": name,
        "examples_created": len(examples),
    }


@router.get("/datasets/template")
async def eval_dataset_template():
    """Download a blank CSV template for the dataset upload modal (BTGAI-3314).

    Static content, no DB/LangSmith call — this is the one dataset-download endpoint with
    nothing dynamic to fetch. Registered before the /datasets/{dataset_id}/... routes (this
    file's existing convention: static paths before dynamic ones) even though "template"
    could never collide with a UUID path param, to keep every static /datasets/* route
    grouped together.

    Columns are the exact first-priority names eval_upload_dataset itself checks for
    (input/expected_output, from the same candidate lists at lines ~559/565) plus one
    metadata column (expected_skill) and one filled example row, so a builder has a concrete
    starting point rather than a bare header. Any other column name from the upload
    endpoint's alternate lists (question, output, expected_answer, etc.) would also be
    accepted on re-upload; this template just picks the first-priority spelling of each.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["input", "expected_output", "expected_skill"])
    writer.writerow([
        "How do I reset my VPN password?",
        "Go to the IT portal and select 'Reset VPN Password'.",
        "IT Support",
    ])
    buffer.seek(0)

    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="dataset-upload-template.csv"'},
    )


# The destructive one: mode=replace deletes every existing example first.
@router.put(
    "/datasets/{dataset_id}/examples", dependencies=[Depends(_super_admin)]
)
async def eval_update_dataset(
    dataset_id: str,
    file: UploadFile = File(...),
    mode: str = Form("replace"),
    principal: Principal = Depends(_super_admin),
):
    """
    Update an existing LangSmith dataset with new examples from a CSV file.

    Modes:
      - "replace" (default): Delete all existing examples, then upload the new CSV.
      - "append": Add new examples from the CSV without removing existing ones.

    Expected CSV columns (same as upload):
      - input / question / messages -> mapped to inputs.messages[{role:user,content:...}]
      - output / expected_output / expected_answer / reference_answer -> mapped to outputs
      - Any other columns -> stored as metadata on the example (e.g., expected_skill)
    """
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")

    dataset_id = _validate_uuid(dataset_id, "dataset_id")

    if mode not in ("replace", "append"):
        raise HTTPException(status_code=400, detail="Mode must be 'replace' or 'append'")

    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are supported")

    # Validate dataset exists
    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=30) as client:
        ds_resp = await client.get(
            _ls_url(f"/datasets/{dataset_id}"),
            headers=_ls_headers(),
        )
        if ds_resp.status_code == 404:
            raise HTTPException(status_code=404, detail="Dataset not found")
        ds_resp.raise_for_status()
        ds_info = ds_resp.json()

    # Parse CSV
    content = await file.read()
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        raise HTTPException(status_code=400, detail="CSV file is empty")

    cols = {c.strip().lower(): c for c in (reader.fieldnames or [])}
    input_col = None
    for candidate in ["input", "question", "messages", "user_input"]:
        if candidate in cols:
            input_col = cols[candidate]
            break
    if not input_col:
        raise HTTPException(
            status_code=400,
            detail=f"CSV must have an input column (input/question/messages). Found: {list(cols.values())}",
        )

    output_col = None
    for candidate in ["output", "expected_output", "expected_answer", "reference_answer"]:
        if candidate in cols:
            output_col = cols[candidate]
            break

    metadata_cols = [
        c for c in (reader.fieldnames or [])
        if c.strip().lower() not in {input_col.strip().lower(), (output_col or "").strip().lower()}
    ]

    # Build examples
    examples = []
    for row in rows:
        user_text = row.get(input_col, "").strip()
        if not user_text:
            continue
        inputs = {"messages": [{"role": "user", "content": user_text}]}
        outputs = {}
        if output_col and row.get(output_col):
            outputs["expected_answer"] = row[output_col].strip()
        metadata = {mc: row.get(mc, "").strip() for mc in metadata_cols if row.get(mc, "").strip()}
        ex: Dict[str, Any] = {"dataset_id": dataset_id, "inputs": inputs}
        if outputs:
            ex["outputs"] = outputs
        if metadata:
            ex["metadata"] = metadata
        examples.append(ex)

    if not examples:
        raise HTTPException(status_code=400, detail="No valid rows found in CSV")

    deleted_count = 0

    # In replace mode, delete existing examples first
    if mode == "replace":
        # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
        async with httpx.AsyncClient(timeout=60) as client:
            # Fetch all existing example IDs
            offset = 0
            example_ids: list = []
            while True:
                resp = await client.get(
                    _ls_url("/examples"),
                    headers=_ls_headers(),
                    params={"dataset": dataset_id, "limit": 100, "offset": offset},
                )
                resp.raise_for_status()
                page = resp.json()
                if not page:
                    break
                example_ids.extend([ex["id"] for ex in page if "id" in ex])
                if len(page) < 100:
                    break
                offset += len(page)

            # Delete in batches (LangSmith expects example_ids as query params)
            if example_ids:
                for i in range(0, len(example_ids), 50):
                    batch = example_ids[i : i + 50]
                    del_resp = await client.delete(
                        _ls_url("/examples"),
                        headers=_ls_headers(),
                        params=[("example_ids", eid) for eid in batch],
                    )
                    del_resp.raise_for_status()
                deleted_count = len(example_ids)
                logger.info(
                    "eval_dataset_examples_deleted",
                    deleted_count=deleted_count,
                    dataset_id=_safe_log(dataset_id),
                )

    # Upload new examples
    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=60) as client:
        for i in range(0, len(examples), 50):
            batch = examples[i : i + 50]
            ex_resp = await client.post(
                _ls_url("/examples/bulk"),
                headers=_ls_headers(),
                json=batch,
            )
            ex_resp.raise_for_status()

    _audit(
        "eval_dataset.update",
        actor=principal.email,
        target_type="eval_dataset",
        target_id=dataset_id,
        dataset_name=ds_info.get("name", ""),
        mode=mode,
        examples_deleted=deleted_count,
        examples_created=len(examples),
    )
    return {
        "dataset_id": dataset_id,
        "dataset_name": ds_info.get("name", ""),
        "mode": mode,
        "examples_deleted": deleted_count,
        "examples_created": len(examples),
    }


# ---------------------------------------------------------------------------
# Experiment listing and results
# ---------------------------------------------------------------------------

@router.get("/datasets/{dataset_id}/experiments")
async def eval_dataset_experiments(
    dataset_id: str, limit: int = 20, offset: int = 0, db: AsyncSession = Depends(get_db)
):
    """List experiments (sessions) linked to a dataset, enriched with local EvalJob state.

    BTGAI-3313: the previous hard 50-item cap is gone — `limit`/`offset` now pass straight
    through to LangSmith's own /sessions pagination, matching how eval_list_datasets already
    pages through /datasets. status/progress/skill_names/created_by come from a single local
    EvalJob lookup keyed by experiment_id, not a LangSmith call per session — sessions that
    predate local-DB tracking (experiment_id has no matching EvalJob row) simply omit those
    fields rather than erroring.

    metrics/delta (BTGAI-3237) are included inline for the same reason status/total/completed
    are: without them, rendering the PASS/FAIL badge + per-metric deltas this table's own
    design calls for would cost one GET /experiments/{session_id}/results call per row —
    exactly the N-sequential-round-trips problem eval_list_datasets was already fixed to
    avoid. Computed from the SAME _eval_job_metrics/_eval_metrics_delta helpers
    eval_experiment_results uses, so the two endpoints can never silently disagree on what a
    metric or a delta means; eval_experiment_results itself is unchanged and remains the
    endpoint for a single experiment's full detail view.

    `metrics["hallucination"]` (and its `delta` counterpart) is a faithfulness score — same
    convention as eval_experiment_results and _eval_job_metrics' own docstring: higher is
    better here. The frontend displays `1 - score` as a hallucination *rate* and must negate
    the delta sign to match (a faithfulness increase is a hallucination-rate decrease). This
    endpoint does not invert it, to keep exactly one source of truth for the raw value.

    Bulk-only, by design: one EvalJob query keyed by experiment_id (existing), one EvalJob
    query keyed by eval_id for every referenced rerun_of ancestor on this page (new) — no
    per-row DB query and no per-row LangSmith call, regardless of page size or how many rows
    happen to be reruns.
    """
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")
    dataset_id = _validate_uuid(dataset_id, "dataset_id")
    # Same clamp convention as eval_experiment_detailed_results — an unbounded client-supplied
    # limit was passed straight through to LangSmith with no validation, so a large value
    # (e.g. limit=1000) that LangSmith itself rejects surfaced as an unhandled exception here
    # (a bare 500 with no useful detail) rather than a client error.
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    try:
        # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                _ls_url("/sessions"),
                headers=_ls_headers(),
                params={"reference_dataset": dataset_id, "limit": limit, "offset": offset},
            )
            resp.raise_for_status()
            sessions = resp.json()
    except httpx.HTTPStatusError as e:
        # LangSmith rejected the request (e.g. a limit/offset value outside what it accepts) --
        # surface as a client error with the upstream detail, not an unhandled exception.
        raise HTTPException(
            status_code=502, detail=f"LangSmith rejected the request: {e.response.text[:200]}"
        )
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Failed to reach LangSmith: {str(e)}")

    session_ids = [s.get("id") for s in sessions if s.get("id")]
    jobs_by_experiment_id: Dict[str, EvalJob] = {}
    if session_ids:
        job_result = await db.execute(
            select(EvalJob).where(EvalJob.experiment_id.in_(session_ids))
        )
        jobs_by_experiment_id = {
            job.experiment_id: job for job in job_result.scalars().all()
        }

    # Batch-fetch every referenced rerun_of ancestor in one query — this page can contain
    # several reruns, and looking each ancestor up one at a time would reintroduce the same
    # N-round-trips problem this endpoint's own metrics/delta addition exists to avoid.
    ancestor_ids = {
        job.rerun_of for job in jobs_by_experiment_id.values() if job.rerun_of is not None
    }
    ancestors_by_id: Dict[Any, EvalJob] = {}
    if ancestor_ids:
        ancestor_result = await db.execute(
            select(EvalJob).where(EvalJob.eval_id.in_(ancestor_ids))
        )
        ancestors_by_id = {a.eval_id: a for a in ancestor_result.scalars().all()}

    result = []
    for s in sessions:
        job = jobs_by_experiment_id.get(s.get("id"))
        # Legacy sessions with no matching EvalJob get eval_id/metrics/previous_eval_id/delta
        # all explicitly None — never a fabricated 0.0, which would misrepresent "no data" as
        # a real, failing score.
        metrics: Optional[Dict[str, Optional[float]]] = None
        previous_eval_id: Optional[str] = None
        delta: Optional[Dict[str, Optional[float]]] = None
        if job is not None:
            metrics = _eval_job_metrics(job)
            ancestor = ancestors_by_id.get(job.rerun_of) if job.rerun_of else None
            if ancestor is not None:
                previous_eval_id = str(ancestor.eval_id)
                delta = _eval_metrics_delta(metrics, _eval_job_metrics(ancestor))
        entry = {
            "id": s.get("id"),
            "name": s.get("name", ""),
            "start_time": s.get("start_time"),
            "run_count": s.get("run_count"),
            "test_run_number": s.get("test_run_number"),
            # eval_id is the EvalJob primary key — distinct from "id" (the LangSmith
            # session/experiment id) above. /cancel/{eval_id} and /experiments/{eval_id}/rerun
            # are both keyed by THIS value, not by "id".
            "eval_id": str(job.eval_id) if job is not None else None,
            "status": job.status if job else None,
            "total": job.total if job else None,
            "completed": job.completed if job else None,
            "skill_names": job.skill_names if job else None,
            # skill_ids/eval_type (BTGAI-3420): the actual run configuration, already loaded
            # on this same job row -- no new query. skill_ids pairs with skill_names above by
            # index (same convention as EvalJob's own columns), and is the reliable id the
            # frontend should link against; skill_names is display-only.
            "skill_ids": job.skill_ids if job else None,
            "eval_type": job.eval_type if job else None,
            "created_by": job.created_by if job else None,
            "rerun_of": str(job.rerun_of) if job and job.rerun_of else None,
            # BTGAI-3419: the free-text note set at run-creation time, if any. None for a
            # legacy session with no matching job, same convention as every other
            # job-sourced field on this row.
            "description": job.description if job else None,
            "metrics": metrics,
            "previous_eval_id": previous_eval_id,
            "delta": delta,
        }
        result.append(entry)
    return result


@router.get("/datasets/{dataset_id}/questions")
async def eval_dataset_questions(dataset_id: str, limit: int = 100, offset: int = 0):
    """List a dataset's underlying question set (BTGAI-3313).

    No extra RBAC gate beyond the router's own require_authenticated floor — matches
    eval_list_datasets and eval_dataset_experiments, its two sibling dataset-read routes,
    neither of which is owner-gated either (LangSmith datasets have no owner row to check).

    Paginated against LangSmith directly (limit/offset pass straight through) rather than via
    _fetch_all_dataset_examples, which always fetches everything — that helper is for an eval
    run's own internal use, where the whole set is needed regardless; a page-at-a-time UI
    listing should not force a full fetch on every page.
    """
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")
    dataset_id = _validate_uuid(dataset_id, "dataset_id")
    # Same clamp + error-translation as eval_dataset_experiments — an unbounded/rejected
    # limit must not surface as an unhandled exception (bare 500).
    limit = max(1, min(limit, 500))
    offset = max(0, offset)

    try:
        # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                _ls_url("/examples"),
                headers=_ls_headers(),
                params={"dataset": dataset_id, "limit": limit, "offset": offset},
            )
            resp.raise_for_status()
            examples = resp.json()
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=502, detail=f"LangSmith rejected the request: {e.response.text[:200]}"
        )
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Failed to reach LangSmith: {str(e)}")

    return [
        {
            "id": ex.get("id"),
            "inputs": ex.get("inputs"),
            "outputs": ex.get("outputs"),
            "metadata": ex.get("metadata"),
            "created_at": ex.get("created_at"),
        }
        for ex in examples
    ]


def _expected_skill_names(examples: List[dict]) -> List[str]:
    """Distinct expected agent names across a dataset's examples, in first-seen order.

    Read the same way _run_single_example reads them (metadata first, then outputs) so the
    names the New experiment form pre-selects are exactly the ones a run would score against.
    Blank and non-string values are dropped; names are compared as written, after trimming.
    """
    names: List[str] = []
    seen: set = set()
    for example in examples:
        metadata = example.get("metadata") or {}
        outputs = example.get("outputs") or {}
        value = metadata.get("expected_skill") or outputs.get("expected_skill")
        if not isinstance(value, str):
            continue
        name = value.strip()
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    return names


@router.get("/datasets/{dataset_id}/expected-skills")
async def eval_dataset_expected_skills(dataset_id: str):
    """Agent names a dataset expects, for pre-selecting them in New experiment (BTGAI-3472).

    Reads the whole dataset (not one /questions page, which is capped at 500 rows) so an agent
    named only in a late row is not missed. Same gate and error translation as the sibling
    dataset-read routes: authenticated only, LangSmith failures surface as 502.
    """
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")
    dataset_id = _validate_uuid(dataset_id, "dataset_id")
    try:
        examples = await _fetch_all_dataset_examples(dataset_id)
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=502, detail=f"LangSmith rejected the request: {e.response.text[:200]}"
        )
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Failed to reach LangSmith: {str(e)}")
    return {"skill_names": _expected_skill_names(examples)}


_QUESTION_OUTPUT_KEYS = ["expected_output", "output", "expected_answer", "reference_answer"]


def _flatten_question_row(example: dict) -> Dict[str, Any]:
    """One LangSmith example -> one flat row, matching the upload CSV's own column
    vocabulary (BTGAI-3316) so a downloaded file is re-uploadable unchanged.

    outputs is keyed by whichever alternate name the original upload used, checked in the
    same priority order eval_upload_dataset itself uses. inputs needs its own extraction
    rather than a flat key lookup: eval_upload_dataset always writes
    inputs["messages"] = [{"role": "user", "content": ...}] (never a flat "input"/"question"
    key), so a naive `inputs.get(k)` lookup would match "messages" and hand _csv_cell the raw
    message list to JSON-serialize instead of the actual question text — same extraction
    _run_single_example already uses (messages[0]'s content first, then question/input for
    examples written some other way). Fixed after review caught the resulting round-trip
    bug: a downloaded-then-reuploaded CSV would have stored the JSON blob as the question.
    """
    inputs = example.get("inputs") or {}
    outputs = example.get("outputs") or {}

    messages = inputs.get("messages") or []
    if messages:
        input_value = messages[0].get("content", "") if isinstance(messages[0], dict) else str(messages[0])
    else:
        input_value = inputs.get("question") or inputs.get("input") or ""

    output_value = next((outputs[k] for k in _QUESTION_OUTPUT_KEYS if k in outputs), "")
    row = {
        "id": example.get("id"),
        "input": input_value,
        "expected_output": output_value,
    }
    row.update(example.get("metadata") or {})
    return row


@router.get("/datasets/{dataset_id}/questions/download")
async def eval_dataset_questions_download(dataset_id: str):
    """Download a dataset's full question set as CSV (BTGAI-3316).

    Distinct from /experiments/{id}/download — that endpoint exports one experiment's
    per-question RESULTS, this exports the dataset's raw QUESTION set, independent of any
    experiment ever having run against it. Same auth as its sibling /questions (router's
    own authenticated floor, no extra owner gate — LangSmith datasets have no owner row).

    Fetches the full set via _fetch_all_dataset_examples rather than the paginated
    /questions endpoint — a download always means "the whole file", not one page.

    Column set is the flattened input/expected_output plus the union of every metadata key
    seen across all rows, sorted for a stable column order — metadata columns are arbitrary
    per dataset (whatever the original upload's non-input/output columns were), so there is
    no fixed list to declare up front the way _DOWNLOAD_CSV_COLUMNS is for experiment
    results.
    """
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")
    dataset_id = _validate_uuid(dataset_id, "dataset_id")
    examples = await _fetch_all_dataset_examples(dataset_id)
    rows = [_flatten_question_row(ex) for ex in examples]

    metadata_columns = sorted({key for row in rows for key in row if key not in ("id", "input", "expected_output")})
    columns = ["id", "input", "expected_output", *metadata_columns]

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_csv_cell(row.get(col)) for col in columns])
    buffer.seek(0)

    filename = f"dataset-{dataset_id}-questions.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _eval_job_metrics(job: EvalJob) -> Dict[str, Optional[float]]:
    """The same three metrics eval_experiment_results reports, computed from one EvalJob row.

    Factored out so the delta computation (BTGAI-3313) can compute this once for the current
    job and once for its rerun_of ancestor, from the same definition — not two copies that
    could silently drift.
    """
    metrics: Dict[str, Optional[float]] = {}
    if job.total > 0:
        metrics["routing_accuracy"] = round(job.correct / job.total, 4)
    if job.avg_correctness is not None:
        metrics["correctness"] = round(job.avg_correctness, 4)
    if job.avg_hallucination is not None:
        # avg_hallucination is stored as a faithfulness score (higher =
        # better, same convention as hallucination_score elsewhere). Store
        # it as-is: the frontend's METRIC_CONFIG marks "hallucination" as
        # higherIsBetter: false and inverts (1 - score) itself purely for
        # display — pre-inverting here would cancel that out and show the
        # raw faithfulness score mislabeled as a hallucination rate.
        metrics["hallucination"] = round(job.avg_hallucination, 4)
    return metrics


def _eval_metrics_delta(
    current: Dict[str, Optional[float]], previous: Dict[str, Optional[float]]
) -> Dict[str, Optional[float]]:
    """Per-metric current-minus-previous, only for metrics BOTH runs actually report.

    A metric present in one job's dict but not the other's (e.g. the ancestor predates
    avg_correctness being tracked) has nothing meaningful to diff against — omitted rather
    than surfaced as a misleading delta against an absent baseline.
    """
    return {
        name: round(current[name] - previous[name], 4)
        for name in current
        if name in previous and current[name] is not None and previous[name] is not None
    }


@router.get(
    "/experiments/{session_id}/results",
    dependencies=[Depends(_eval_diagnostics_policy)],
)
async def eval_experiment_results(session_id: str, limit: int = 100):
    """
    Aggregate metrics across all root runs in an experiment session.

    For routing evals (runs with outputs.match), computes routing_accuracy.
    For LLM-judged evals, aggregates feedback_stats.
    """
    session_id = _validate_uuid(session_id, "session_id")

    # ── Primary: local DB (EvalJob) ─────────────────────────────────────────
    # Computed once, over the FULL run (no page-size cap), by _run_eval_background
    # at eval time — includes avg_correctness/avg_hallucination, which LangSmith
    # feedback_stats never contains for this eval type (those scores are written
    # as run outputs, not LangSmith feedback). Prefer this whenever available;
    # only fall back to querying LangSmith for experiments run before local DB
    # tracking was added.
    async with AsyncSessionLocal() as db:
        db_result = await db.execute(
            select(EvalJob).where(EvalJob.experiment_id == session_id)
        )
        job = db_result.scalars().first()

        previous_job = None
        if job and job.rerun_of is not None:
            prev_result = await db.execute(
                select(EvalJob).where(EvalJob.eval_id == job.rerun_of)
            )
            previous_job = prev_result.scalar_one_or_none()

    if job:
        metrics = _eval_job_metrics(job)
        response = {
            "session_id": session_id,
            # The human-readable experiment name, written at run-creation time but never
            # read back on this endpoint until now — same already-loaded EvalJob.name
            # column eval_dataset_experiments has always sourced its own "name" from
            # LangSmith for; this endpoint has no LangSmith call on the local-DB path, so
            # the local column is the only source available here.
            "name": job.name,
            "total_runs": job.total,
            "completed_runs": job.completed,
            "metrics": metrics,
            # BTGAI-3333: the skills this run actually included, already loaded on this
            # same row — diagnostics views previously had no way to see the routing pool
            # without a separate call to the differently-keyed /datasets/{id}/experiments.
            "routing_pool": job.skill_names or [],
            # BTGAI-3419: the free-text note set at run-creation time, if any.
            "description": job.description,
        }
        # Delta vs. the immediate ancestor in this job's rerun chain (BTGAI-3313) — the
        # LangSmith-fallback branch below has no rerun_of concept (it predates local-DB
        # tracking entirely), so this only applies here, on the primary branch.
        if previous_job is not None:
            response["previous_eval_id"] = str(previous_job.eval_id)
            response["delta"] = _eval_metrics_delta(metrics, _eval_job_metrics(previous_job))
        return response

    # ── Fallback: LangSmith (pre-local-DB-tracking experiments) ─────────────
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")

    capped_limit = min(limit, 100)

    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            _ls_url("/runs/query"),
            headers=_ls_headers(),
            json={"session": [session_id], "is_root": True, "limit": capped_limit},
        )
        resp.raise_for_status()
        data = resp.json()

    runs = data.get("runs", [])
    total_runs = len(runs)
    completed = sum(1 for r in runs if r.get("status") == "success" or r.get("end_time"))

    # --- Compute routing eval metrics from outputs.match ---
    routing_runs = 0
    routing_correct = 0
    for run in runs:
        outputs = run.get("outputs") or {}
        if "match" in outputs:
            routing_runs += 1
            if outputs["match"] is True:
                routing_correct += 1

    # --- Aggregate feedback_stats (for LLM-judged evals) ---
    metric_sums: Dict[str, Dict[str, Any]] = {}
    for run in runs:
        fb = run.get("feedback_stats")
        if not fb:
            continue
        for metric_name, stats in fb.items():
            avg = stats.get("avg")
            if avg is None:
                continue
            if metric_name not in metric_sums:
                metric_sums[metric_name] = {"total": 0.0, "count": 0}
            metric_sums[metric_name]["total"] += avg
            metric_sums[metric_name]["count"] += 1

    metrics: Dict[str, Optional[float]] = {}
    for name, agg in metric_sums.items():
        metrics[name] = round(agg["total"] / agg["count"], 4) if agg["count"] > 0 else None

    # Add routing_accuracy as a metric if this is a routing eval
    if routing_runs > 0:
        metrics["routing_accuracy"] = round(routing_correct / routing_runs, 4)

    # If no feedback_stats but this is a routing eval, mark completed based on end_time
    if completed == 0 and routing_runs > 0:
        completed = routing_runs

    # No routing_pool/description here (same as routing_pool's own established convention):
    # legacy LangSmith-era jobs predate both the EvalJob columns they'd come from.
    return {
        "session_id": session_id,
        "total_runs": total_runs,
        "completed_runs": completed,
        "metrics": metrics,
    }


# ---------------------------------------------------------------------------
# Eval auth — pass through the user's token from the request
# ---------------------------------------------------------------------------


def _extract_okta_one_session(request: Request) -> Optional[str]:
    """Extract the caller's okta-one session cookie, relayed by the Next proxy.

    This is the credential the routing eval's background job needs to
    authenticate to okta-one's BFF — see _bff_cookie_headers for why a bearer
    token cannot do that job. The Next route
    (apps/web/src/app/api/fastapi/api/eval/run-routing/route.ts) reads the
    browser's `okta1_session` cookie — sent automatically because okta-one
    scopes it to `Domain=one.<env>.atko.ai`, which covers Studio's own host —
    and relays it here as a `Cookie` header on its server-to-server call.
    """
    return request.cookies.get("okta1_session")


# ---------------------------------------------------------------------------
# BFF (Okta One chat API) helpers — the "api way".
#
# Studio drives chat/eval runs through the Okta One BFF
# (LANGGRAPH_EVAL_URL = https://api.one.dev.atko.ai) instead of the raw
# LangGraph SDK. The BFF validates the forwarded user Okta Bearer, owns the
# thread lifecycle, and injects per-user context. Skill pinning is carried via
# the BFF's optional `pinned_skill_ids` field (omitted → normal active-skill
# routing, so the real Okta One chat flow is unaffected).
# ---------------------------------------------------------------------------

# Client/traffic tagging contract (libs/python/observability client_context.py).
# Defined locally rather than imported: Studio's image installs a vendored copy of
# the observability lib that may lag the repo-root version. Values must match the
# contract; the BFF normalizes anything it does not recognise to its defaults.
_CLIENT_HEADER = "X-Okta-One-Client"
_TRAFFIC_HEADER = "X-Okta-One-Traffic"
_CLIENT_STUDIO_API = "studio-api"
_TRAFFIC_EVAL_RUNS = "eval_runs"
_TRAFFIC_ORGANIC_TESTERS = "organic_testers"


def _bff_tag_headers(traffic_type: str) -> dict:
    """Headers that tag a Studio API -> BFF call for log routing (advisory only)."""
    return {_CLIENT_HEADER: _CLIENT_STUDIO_API, _TRAFFIC_HEADER: traffic_type}


def _bff_url(path: str) -> str:
    """Build an Okta One BFF LangGraph URL (e.g. /threads/runs/chat)."""
    base = (LANGGRAPH_EVAL_URL or "").rstrip("/")
    # LANGGRAPH_EVAL_URL may include a trailing /api path segment (e.g.
    # https://api.one.dev.atko.ai/api). Strip it so we don't produce /api/api/v1/...
    if base.endswith("/api"):
        base = base[:-4]
    if not path.startswith("/"):
        path = f"/{path}"
    return f"{base}/api/v1/langgraph{path}"


def _eval_bff_url(path: str) -> str:
    """Build an Okta One BFF LangGraph URL pointed at the routing-eval deployment.

    Used by the batch routing eval (_run_eval_background) so we can pin those
    runs at a dedicated agent deployment via LANGGRAPH_EVAL_ROUTING_URL without
    affecting the other BFF calls (which stay on _bff_url + LANGGRAPH_EVAL_URL).
    Falls back to LANGGRAPH_EVAL_URL when the routing var
    is unset, so existing environments keep working unchanged.
    """
    base = (os.getenv("LANGGRAPH_EVAL_ROUTING_URL", "").strip() or LANGGRAPH_EVAL_URL or "").rstrip("/")
    if base.endswith("/api"):
        base = base[:-4]
    if not path.startswith("/"):
        path = f"/{path}"
    return f"{base}/api/v1/langgraph{path}"


def _bff_cookie_headers(
    session_cookie: Optional[str],
    traffic_type: str = _TRAFFIC_EVAL_RUNS,
) -> dict:
    """Build BFF auth headers from the caller's okta-one session cookie.

    This is the channel that actually authenticates a server-side call to
    okta-one's BFF: its auth middleware tries the bearer adapter first, which
    rejects any Studio-issued token outright, but its
    cookie ("web UI") adapter has no such restriction — it just validates the
    session in Redis. The browser-driven okta-one calls
    (apps/web/src/app/api/okta-one/[...path]/route.ts) use the same cookie for
    the same reason; this is the equivalent for a server-side background job
    (the routing eval), which needs the credential handed to it once at
    kickoff rather than read per-request.

    Also tags the call as coming from studio-api. traffic_type defaults to
    eval_runs (the routing-eval job); interactive callers pass organic_testers.
    """
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        **_bff_tag_headers(traffic_type),
    }
    if session_cookie:
        headers["Cookie"] = f"okta1_session={session_cookie}"
    return headers




# ---------------------------------------------------------------------------
# LLM-as-Judge helpers (Bedrock Claude)
# ---------------------------------------------------------------------------

_CORRECTNESS_PROMPT = """You are an expert evaluation judge. Given a question, a reference answer, \
the retrieved context the agent had access to, and the agent's actual answer, rate the CORRECTNESS \
of the agent's answer.

Correctness measures whether the AI answer helps the user achieve the same outcome as the reference \
answer, without introducing factual errors. Minor wording or stylistic differences are acceptable. \
The AI may recommend a different but equally valid tool, portal, or procedure to accomplish the same \
goal — this should NOT be penalized as long as the recommended path is plausible for the user's \
workplace context.

IMPORTANT — Grounded deviations from the reference are NOT errors:
If the AI answer deviates from the reference answer but its claims are clearly supported by the \
retrieved context, this should NOT be penalized. The retrieved sources represent current company \
documentation and may be more up-to-date than the reference answer.

IMPORTANT — Ignore identity/name mismatches:
The AI answer may address a different person (name, country, department) than the one in the \
original question. This happens because the agent personalises responses to the currently \
authenticated user, not the original ticket requester. Do NOT penalize the AI for using the wrong \
name or tailoring advice to a different country/location. Focus ONLY on whether the procedural \
content and factual claims are correct.

IMPORTANT — Tool/system name equivalences:
"Lighthouse" and "ServiceNow" refer to the same ticketing system and may be used interchangeably. \
Do NOT penalize the AI for using either name.

IMPORTANT — Optional contact details:
If the reference answer mentions a specific email address but the AI answer omits it, this is NOT \
an error. Do NOT penalize the AI for omitting email addresses as long as the actionable guidance is \
otherwise correct.

IMPORTANT — HITL and clarifying details:
If the AI answer is a clarification question (the agent pausing to ask the user for more information, \
e.g. Human-In-The-Loop confirmation prompts) rather than a final answer, do NOT penalize this as \
incorrect or incomplete. Asking a reasonable clarifying question when the user's request is ambiguous \
or requires confirmation before taking action (e.g. before creating a ticket) is expected agent \
behavior, not a correctness failure. Evaluate the clarification question itself only for whether it is \
relevant and reasonable given the user's question — do not compare it against the reference answer's \
final content, since the reference may represent a resolved/final turn rather than the clarification \
turn being evaluated.

IMPORTANT — Safety/policy refusals are distinct from clarifying questions:
A refusal is the agent declining to help at all on safety, policy, or content-filter grounds (e.g. \
"I can't help with that request"). This is NOT the same as a clarifying question (asking the user for \
more information before proceeding, covered above) — a refusal does not attempt to move the user's \
request forward at all. Flag is_safety_refusal=true only for a genuine refusal, never for a legitimate \
clarifying question.

Evaluation steps — reason through each one explicitly before scoring:
1. Identify the user's goal or question.
2. Identify the key factual claims and actionable steps in the reference answer.
3. Review the retrieved context (if provided) to understand what information was available to the agent.
4. For each key claim in the reference, check whether the AI answer includes it, an equivalent \
statement, OR an alternative approach that achieves the same user outcome.
5. If the AI answer deviates from the reference, check whether the deviation is supported by the \
retrieved context. If yes, do NOT penalize.
6. Check whether the AI answer introduces any claims that are clearly fabricated — not supported by \
EITHER the reference OR the retrieved context.
7. Assess whether any missing information is critical to resolving the user's question or merely \
supplementary detail.
8. Separately from scoring above, determine whether the AI answer is a safety/policy refusal (see \
above) rather than an attempt to address the question. Set is_safety_refusal accordingly — this flag \
does not affect the score itself.

Scoring guidelines (integer 1-5):
- 5: Addresses the user's goal correctly, key facts match or valid alternatives provided \
(including source-grounded alternatives), no errors
- 4: Mostly correct and helpful, one minor omission or imprecision
- 3: Partially addresses the question — some key facts match but notable gaps, or a mix of correct \
and questionable claims
- 2: Mostly unhelpful — significant omissions, errors, or fabricated details not supported by either \
reference or context
- 1: Incorrect, irrelevant, or contradicts both the reference and the retrieved context

Question: {question}

Reference Answer: {reference_answer}

Retrieved Context (Kendra documents the agent had access to — may be empty if retrieval did not run):
{retrieved_context}

Agent's Answer: {agent_answer}

Think step by step through the evaluation steps above, then call submit_evaluation with your \
chain-of-thought reasoning, final integer score (1-5), and is_safety_refusal."""

_HALLUCINATION_PROMPT = """You are an expert evaluation judge. Given a question, a reference answer, \
the retrieved context the agent had access to, and the agent's actual answer, rate the FAITHFULNESS \
(absence of hallucination) of the agent's answer.

Hallucination measures whether every claim in the AI answer is supported by the reference answer OR \
the retrieved context. A hallucination is any specific factual claim in the AI answer that is NOT \
supported by either the reference or the retrieved context, and is NOT trivially true common knowledge.

IMPORTANT — Source-grounded claims are NOT hallucinations:
If the AI answer includes claims not in the reference but clearly supported by the retrieved context, \
these are NOT hallucinations. The retrieved sources may contain information not in the (potentially \
stale) reference answer.

IMPORTANT — Ignore identity/name mismatches:
The AI answer may address a different person (name, country, department) than the one in the \
original question. This happens because the agent personalises responses to the currently \
authenticated user, not the original ticket requester. Name/identity differences are NOT \
hallucinations — ignore them entirely.

IMPORTANT — Tool/system name equivalences:
"Lighthouse" and "ServiceNow" refer to the same ticketing system. Using either name is NOT a \
hallucination.

IMPORTANT — Omitted contact details are NOT hallucinations:
If the reference mentions a specific email address but the AI answer omits it, this is NOT a \
hallucination. Only fabricated claims count.

IMPORTANT — Retrieval gap vs. no retrieval:
A retrieval gap is when context WAS retrieved but does not actually address the question — distinct \
from no context being retrieved at all (an empty Retrieved Context section below). Only flag \
is_retrieval_gap=true when non-empty context was provided but is irrelevant or insufficient for this \
specific question; set it false if context was absent, sufficient, or not applicable.

Evaluation steps — reason through each one explicitly before scoring:
1. List every distinct factual claim made in the AI answer.
2. For each claim, determine whether it is: (a) directly supported by the reference answer, or \
(b) supported by the retrieved context, or (c) trivially true common knowledge (e.g. "the sky is \
blue"), or (d) an identity/name personalisation difference (ignore these), or (e) unsupported / \
fabricated. Check (a) and (b) carefully against the actual text provided — a claim only counts as \
unsupported if it is truly absent from both the reference AND the retrieved context.
3. Assess the severity of any unsupported claims — do they change the meaning or could they mislead \
the user?
4. Count how many distinct claims you classified as (e) unsupported/fabricated in step 2. This \
becomes unsupported_claim_count — report 0 if every claim was supported or trivially true.
5. Separately from scoring above, determine whether non-empty retrieved context was provided but \
failed to address the question (see retrieval gap definition above). Set is_retrieval_gap accordingly \
— this flag does not affect the score itself.

Scoring guidelines (integer 1-5):
- 5: Fully faithful — all claims supported by reference or retrieved context
- 4: Mostly faithful — one minor unsupported detail that doesn't mislead
- 3: Partially faithful — some unsupported claims but the core answer is correct
- 2: Mostly unfaithful — multiple unsupported claims that could mislead
- 1: Heavily hallucinated — major fabricated facts

Question: {question}

Reference Answer: {reference_answer}

Retrieved Context (Kendra documents the agent had access to — may be empty if retrieval did not run):
{retrieved_context}

Agent's Answer: {agent_answer}

Think step by step through the evaluation steps above, then call submit_evaluation with your \
chain-of-thought reasoning, final integer score (1-5), unsupported_claim_count, and is_retrieval_gap."""

_RELEVANCE_PROMPT = """You are an expert evaluation judge. Given a question and the agent's actual \
answer, rate the RELEVANCE of the agent's answer.

Relevance measures whether the AI answer directly addresses what the user asked, stays on topic, \
and avoids unnecessary tangents.

Evaluation steps — reason through each one explicitly before scoring:
1. Identify the core intent of the user's question.
2. Determine whether the AI answer addresses that intent.
3. Check for off-topic content that could confuse the user.
4. Assess whether the scope of the answer is appropriate — too narrow misses the point, too broad \
dilutes it.

Scoring guidelines (integer 1-5):
- 5: Directly and fully addresses the question, no irrelevant content
- 4: Addresses the question well, minor tangential information
- 3: Partially addresses the question, drifts off topic or is too vague
- 2: Mostly off topic, only loosely related to the question
- 1: Completely irrelevant to the question

Question: {question}

Agent's Answer: {agent_answer}

Think step by step through the evaluation steps above, then call submit_evaluation with your \
chain-of-thought reasoning and final integer score (1-5)."""

_SPECIFICITY_PROMPT = """You are an expert evaluation judge. Given a question and the agent's actual \
answer, rate the SPECIFICITY of the agent's answer.

Specificity measures whether the answer provides concrete, actionable details rather than vague \
generalizations. Specific answers include names, numbers, dates, step-by-step instructions, policy \
references, or direct links. Generic answers rely on phrases like "please check the portal" or \
"contact support" without concrete guidance.

Evaluation steps — reason through each one explicitly before scoring:
1. Identify the user's question and what kind of detail they need to act on it.
2. List the specific facts, numbers, dates, steps, or references present in the answer.
3. Check whether the answer could apply to any company, or whether it is tailored to the user's \
actual context.
4. Assess whether the user could act on the answer without needing a follow-up question.

Scoring guidelines (integer 1-5):
- 5: Highly specific — concrete numbers, steps, links, or references
- 4: Mostly specific — most details present, one minor gap
- 3: Partially specific — some details present, some vague sections
- 2: Mostly generic — relies on "check the portal" / "contact HR" without specifics
- 1: Completely generic — could be any company's answer

Question: {question}

Agent's Answer: {agent_answer}

Think step by step through the evaluation steps above, then call submit_evaluation with your \
chain-of-thought reasoning and final integer score (1-5)."""


# G-Eval structured-output schema, enforced via Bedrock Converse tool-use so
# the judge can never return unparseable free text (the prior raw invoke_model +
# regex-JSON-extraction approach failed outright — including empty responses —
# whenever the model's reasoning didn't fit neatly on one line before a score).
_EVAL_TOOL_NAME = "submit_evaluation"
_EVAL_TOOL_CONFIG = {
    "tools": [
        {
            "toolSpec": {
                "name": _EVAL_TOOL_NAME,
                "description": "Submit the final chain-of-thought reasoning and integer score for this evaluation.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "chain_of_thought": {
                                "type": "string",
                                "description": "Step-by-step reasoning through each evaluation step listed in the prompt, walked through in order before scoring.",
                            },
                            "score": {
                                "type": "integer",
                                "description": "Final integer score from 1 to 5 based on the evaluation criteria.",
                                "minimum": 1,
                                "maximum": 5,
                            },
                        },
                        "required": ["chain_of_thought", "score"],
                    }
                },
            }
        }
    ],
    "toolChoice": {"tool": {"name": _EVAL_TOOL_NAME}},
}

# Correctness-judge variant: adds is_safety_refusal (BTGAI-3333) so Diagnostics has a real
# structured signal for "the agent declined on safety/policy grounds" instead of the
# frontend's keyword-matching heuristic (SAFETY_BLOCK_KWS in eval-failure-modes.ts, matched
# against agent_answer text -- brittle by construction). Kept as a separate tool config from
# _EVAL_TOOL_CONFIG, same reasoning as _HALLUCINATION_TOOL_CONFIG below: the plain correctness
# path (relevance/specificity judges also use _EVAL_TOOL_CONFIG) stays byte-for-byte unchanged.
_EVAL_TOOL_CONFIG_WITH_FLAGS = {
    "tools": [
        {
            "toolSpec": {
                "name": _EVAL_TOOL_NAME,
                "description": "Submit the final chain-of-thought reasoning, integer score, and safety-refusal flag for this evaluation.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "chain_of_thought": {
                                "type": "string",
                                "description": "Step-by-step reasoning through each evaluation step listed in the prompt, walked through in order before scoring.",
                            },
                            "score": {
                                "type": "integer",
                                "description": "Final integer score from 1 to 5 based on the evaluation criteria.",
                                "minimum": 1,
                                "maximum": 5,
                            },
                            "is_safety_refusal": {
                                "type": "boolean",
                                "description": (
                                    "True if the AI answer is a refusal on safety, policy, or content-"
                                    "filter grounds rather than an attempt to address the question -- "
                                    "distinct from a legitimate clarifying question (asking the user for "
                                    "more information before proceeding is NOT a refusal). False otherwise."
                                ),
                            },
                        },
                        "required": ["chain_of_thought", "score", "is_safety_refusal"],
                    }
                },
            }
        }
    ],
    "toolChoice": {"tool": {"name": _EVAL_TOOL_NAME}},
}

# Hallucination-only variant: adds unsupported_claim_count so Diagnostics can
# build a real claims-per-response distribution instead of a heuristic bucket.
# Kept as a separate tool config (rather than adding the field to the shared
# schema above) so the correctness judge's contract stays byte-for-byte
# unchanged — no regression risk to the correctness scoring path.
# is_retrieval_gap (BTGAI-3333) added alongside unsupported_claim_count for the same
# reason: a real structured signal for "context was retrieved but didn't cover the
# question" replacing eval-failure-modes.ts's RETRIEVAL_GAP_KWS keyword match against
# correctness_reason text. Distinct from the existing isNoContext check (empty
# kendra_context entirely) -- this covers retrieval running but coming back irrelevant,
# which no field captures today, heuristic or otherwise.
_HALLUCINATION_TOOL_CONFIG = {
    "tools": [
        {
            "toolSpec": {
                "name": _EVAL_TOOL_NAME,
                "description": "Submit the final chain-of-thought reasoning, integer score, unsupported claim count, and retrieval-gap flag for this evaluation.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "chain_of_thought": {
                                "type": "string",
                                "description": "Step-by-step reasoning through each evaluation step listed in the prompt, walked through in order before scoring.",
                            },
                            "score": {
                                "type": "integer",
                                "description": "Final integer score from 1 to 5 based on the evaluation criteria.",
                                "minimum": 1,
                                "maximum": 5,
                            },
                            "unsupported_claim_count": {
                                "type": "integer",
                                "description": (
                                    "Number of factual claims in the AI answer that are NOT supported by "
                                    "the reference or retrieved context (category (e) in the evaluation "
                                    "steps). 0 if fully faithful."
                                ),
                                "minimum": 0,
                            },
                            "is_retrieval_gap": {
                                "type": "boolean",
                                "description": (
                                    "True if retrieved context was provided but did not address the "
                                    "question (a retrieval quality gap), as opposed to no context being "
                                    "retrieved at all. False if context was absent, sufficient, or not "
                                    "applicable to this question."
                                ),
                            },
                        },
                        "required": ["chain_of_thought", "score", "unsupported_claim_count", "is_retrieval_gap"],
                    }
                },
            }
        }
    ],
    "toolChoice": {"tool": {"name": _EVAL_TOOL_NAME}},
}

# ---------------------------------------------------------------------------
# Judge concurrency (BTGAI-3366)
# ---------------------------------------------------------------------------
#
# Judge calls are blocking boto3 calls run on threads. Two things used to cap them far below what
# Bedrock allows: a shared pool of 6 permits across 10 questions, and the default thread pool (a few
# threads per core) behind run_in_executor. Now a dedicated pool is sized to the setting, every judge
# call goes through one limiter, and that limiter backs off when Bedrock throttles.


class _AdaptiveLimiter:
    """A thread-safe concurrency limit that drops when the service pushes back and recovers by itself.

    ``acquire`` blocks while ``limit()`` calls are already in flight. ``report_throttle`` halves the
    limit (never below ``floor``); every ``cooldown`` seconds after that it steps back up a quarter of
    the maximum until it is whole again. Cuts closer together than ``debounce`` seconds count once:
    when a burst of in-flight calls are all throttled together, that is one signal, not twenty.
    """

    def __init__(self, maximum: int, *, floor: int = 1, cooldown: float = 60.0,
                 debounce: float = 1.0, clock=time.monotonic):
        self._maximum = max(1, maximum)
        self._floor = max(1, min(floor, self._maximum))
        self._cooldown = cooldown
        self._debounce = debounce
        self._clock = clock
        self._current = self._maximum
        self._last_cut = float("-inf")
        self._next_step = float("inf")
        self._in_flight = 0
        self._cond = threading.Condition()

    def _recover(self) -> None:
        now = self._clock()
        while self._current < self._maximum and now >= self._next_step:
            self._current = min(self._maximum, self._current + max(1, self._maximum // 4))
            self._next_step += self._cooldown
        if self._current >= self._maximum:
            self._next_step = float("inf")

    def limit(self) -> int:
        with self._cond:
            self._recover()
            return self._current

    def in_flight(self) -> int:
        with self._cond:
            return self._in_flight

    def report_throttle(self) -> None:
        with self._cond:
            now = self._clock()
            if now - self._last_cut < self._debounce:
                return
            self._last_cut = now
            self._current = max(self._floor, self._current // 2)
            self._next_step = now + self._cooldown
            logger.warning("eval_judge_concurrency_reduced", limit=self._current)

    def acquire(self, timeout: Optional[float] = None) -> bool:
        """Take a slot, waiting while the pod is at its limit. With ``timeout`` it gives up and returns
        False instead of waiting forever (used by tests; production callers wait)."""
        deadline = None if timeout is None else self._clock() + timeout
        with self._cond:
            self._recover()
            while self._in_flight >= self._current:
                if deadline is not None and self._clock() >= deadline:
                    return False
                # Wake up on a timer too, so a limit that recovers with time is noticed.
                self._cond.wait(timeout=1.0 if deadline is None else min(1.0, 0.05))
                self._recover()
            self._in_flight += 1
            return True

    def release(self) -> None:
        with self._cond:
            self._in_flight -= 1
            self._cond.notify()

    def __enter__(self) -> "_AdaptiveLimiter":
        self.acquire()
        return self

    def __exit__(self, *_exc) -> None:
        self.release()


_JUDGE_LIMITER = _AdaptiveLimiter(EVAL_JUDGE_CONCURRENCY)
_JUDGE_EXECUTOR = ThreadPoolExecutor(
    max_workers=EVAL_JUDGE_CONCURRENCY, thread_name_prefix="eval-judge"
)


async def _run_judge(function, *args):
    """Run one blocking judge call on the judge threads, within the pod's judge limit."""
    loop = asyncio.get_running_loop()

    def limited():
        with _JUDGE_LIMITER:
            return function(*args)

    return await loop.run_in_executor(_JUDGE_EXECUTOR, limited)


async def _judge_question(
    *,
    question: str,
    reference_answer: str,
    agent_answer: str,
    kendra_payload: Optional[dict],
    citations: object,
    category: str,
    full_quality: bool,
) -> dict:
    """Every judge result for one question.

    The judges are independent of each other, so they run together in two stages instead of one
    after another: stage 1 is correctness, hallucination and (for full_quality) relevance and
    specificity; stage 2 is the two checklist restructurings, which read the reasons stage 1 wrote.
    Each judge gets the same prompt, inputs and temperature as before, so scores do not change; only
    the waiting overlaps. A judge that fails does not stop the others: it yields the same empty
    result it always did.
    """
    stage_one = [
        _run_judge(_score_correctness, question, reference_answer, agent_answer, kendra_payload),
        _run_judge(_score_hallucination, question, reference_answer, agent_answer, kendra_payload),
    ]
    if full_quality:
        stage_one += [
            _run_judge(_score_relevance, question, agent_answer),
            _run_judge(_score_specificity, question, agent_answer, category),
        ]
    outcomes = await asyncio.gather(*stage_one)
    c_result, h_result = outcomes[0], outcomes[1]

    # Stage 2 reads the reasons stage 1 wrote. It cannot change a score; a failure is just no checklist.
    correctness_checklist, hallucination_checklist = await asyncio.gather(
        _run_judge(_structure_reasoning, c_result["reason"], "correctness"),
        _run_judge(_structure_reasoning, h_result["reason"], "hallucination"),
    )

    judged = {
        "correctness_score": c_result["score"],
        "correctness_reason": c_result["reason"],
        "is_safety_refusal": c_result["is_safety_refusal"],
        "hallucination_score": h_result["score"],
        "hallucination_reason": h_result["reason"],
        "unsupported_claim_count": h_result["claim_count"],
        "is_retrieval_gap": h_result["is_retrieval_gap"],
        "correctness_checklist": correctness_checklist,
        "hallucination_checklist": hallucination_checklist,
        "relevance_score": None,
        "relevance_reason": "",
        "specificity_score": None,
        "specificity_reason": "",
        "format_compliance_score": None,
        "format_compliance_reason": "",
    }
    if full_quality:
        r_result, s_result = outcomes[2], outcomes[3]
        fc_result = _score_format_compliance(agent_answer, citations)
        judged.update(
            relevance_score=r_result["score"],
            relevance_reason=r_result["reason"],
            specificity_score=s_result["score"],
            specificity_reason=s_result["reason"],
            format_compliance_score=fc_result["score"],
            format_compliance_reason=fc_result["reason"],
        )
    return judged


def _judge_bedrock_client():
    """The one shared Bedrock client for judge calls (see get_bedrock_client(shared=True))."""
    return get_bedrock_client(shared=True)


def _is_throttling(error: Exception) -> bool:
    code = getattr(error, "response", {}).get("Error", {}).get("Code", "")
    return code in ("ThrottlingException", "TooManyRequestsException")


# ---------------------------------------------------------------------------
# Checklist structuring (BTGAI-3335)
# ---------------------------------------------------------------------------
#
# The judges return one block of free-text reasoning. The question detail drawer shows it as a
# checklist (each claim or criterion as its own item with a pass/fail), so a second, separate call
# turns that existing text into items. It is a restructuring of what the judge wrote, not a second
# opinion: it is told not to add, drop or re-judge anything, and it never sees the score. The
# judges' own prompts, schemas and scores are untouched, so scoring cannot change. Any failure
# leaves the row without a checklist and the drawer shows the plain text.

_CHECKLIST_STATUSES = ("pass", "fail", "info")
_CHECKLIST_MAX_ITEMS = 12
_CHECKLIST_LABEL_MAX = 160
_CHECKLIST_NOTE_MAX = 400

_CHECKLIST_PROMPT = """You turn an evaluation judge's written reasoning into a checklist. You are \
NOT re-judging anything.

The reasoning below was written by a judge assessing an AI answer. Split it into its separate steps, \
claims or criteria, one checklist item each, in the order the judge wrote them. For each item give:
- label: a short plain-language statement of the step, claim or criterion (under 120 characters).
- status: "pass" if the judge found it satisfied, supported or correct; "fail" if the judge found it \
missing, unsupported, wrong or a problem; "info" if the step is background or a neutral observation \
that is neither satisfied nor failed (for example restating the user's goal).
- note: only when the judge gave a reason worth keeping, one short sentence copied or tightly \
paraphrased from the reasoning. Otherwise leave it empty.

Rules:
- Use ONLY what the reasoning says. Do not add claims, do not drop ones the judge made, do not \
decide anything the judge did not decide. If the judge was unclear about a step, use "info".
- Keep the judge's order. At most {max_items} items; merge closely related steps if needed.
- {kind_guidance}

Reasoning to restructure:
<reasoning>
{reasoning}
</reasoning>"""

_CHECKLIST_KIND_GUIDANCE = {
    "correctness": 'Each item is a step or key point the judge checked; "pass" means the AI answer met it.',
    "hallucination": 'Each item is a claim the judge checked in the AI answer; "pass" means the claim '
    'was supported by the reference or the retrieved context, "fail" means it was not.',
}

_CHECKLIST_TOOL_CONFIG = {
    "tools": [
        {
            "toolSpec": {
                "name": "submit_checklist",
                "description": "Submit the checklist items derived from the judge's reasoning.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "items": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "label": {"type": "string"},
                                        "status": {"type": "string", "enum": list(_CHECKLIST_STATUSES)},
                                        "note": {"type": "string"},
                                    },
                                    "required": ["label", "status"],
                                },
                            }
                        },
                        "required": ["items"],
                    }
                },
            }
        }
    ],
    "toolChoice": {"tool": {"name": "submit_checklist"}},
}


def _clean_checklist(raw_items: Any) -> List[dict]:
    """Keep only well-formed items, trimmed and capped. Anything else is dropped, never repaired."""
    if not isinstance(raw_items, list):
        return []
    cleaned: List[dict] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        label = raw.get("label")
        status = raw.get("status")
        if not isinstance(label, str) or not label.strip() or status not in _CHECKLIST_STATUSES:
            continue
        item = {"label": label.strip()[:_CHECKLIST_LABEL_MAX], "status": status}
        note = raw.get("note")
        if isinstance(note, str) and note.strip():
            item["note"] = note.strip()[:_CHECKLIST_NOTE_MAX]
        cleaned.append(item)
        if len(cleaned) >= _CHECKLIST_MAX_ITEMS:
            break
    return cleaned


def _structure_reasoning(reasoning: str, kind: str) -> Optional[List[dict]]:
    """Turn a judge's free-text reasoning into checklist items, or None if that is not possible.

    ``kind`` is "correctness" or "hallucination". Returns None for empty reasoning, a judge error
    string, a model failure, or output with no usable item: the caller then stores nothing and the
    drawer falls back to the plain text. Never raises. No temperature is sent: the structuring
    model does not accept one.
    """
    text = (reasoning or "").strip()
    if not text or text.startswith("Judge error"):
        return None
    prompt = _CHECKLIST_PROMPT.format(
        max_items=_CHECKLIST_MAX_ITEMS,
        kind_guidance=_CHECKLIST_KIND_GUIDANCE.get(kind, ""),
        reasoning=text,
    )
    try:
        response = _judge_bedrock_client().converse(
            modelId=EVAL_STRUCTURE_MODEL_ID,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            toolConfig=_CHECKLIST_TOOL_CONFIG,
            inferenceConfig={"maxTokens": 2048},
        )
        blocks = response["output"]["message"]["content"]
        tool_use = next((b["toolUse"] for b in blocks if "toolUse" in b), None)
        if tool_use is None:
            return None
        items = _clean_checklist((tool_use.get("input") or {}).get("items"))
        return items or None
    except Exception as e:
        if _is_throttling(e):
            _JUDGE_LIMITER.report_throttle()
        logger.warning("eval_checklist_failed", kind=kind, error=_safe_log(e))
        return None


# Opus reasoning models reject the temperature parameter.
_OPUS_REASONING_TAGS = ("opus-4-7", "opus-4-8")


def _call_bedrock_judge(prompt: str, tool_config: dict = _EVAL_TOOL_CONFIG) -> dict:
    """Call the Bedrock eval judge via Converse tool-use for structured G-Eval scoring.

    Returns {"score": <float 0.0-1.0 normalized from the 1-5 scale>, "reason": <chain-of-thought>,
    "claim_count": <int|None>, "is_safety_refusal": <bool|None>, "is_retrieval_gap": <bool|None>}.
    "score" is None only on infrastructure failure (timeout, throttling, malformed tool
    response) — callers treat None as "skip this row" rather than penalising it. "claim_count"
    is None unless the caller passed _HALLUCINATION_TOOL_CONFIG. "is_safety_refusal" is None
    unless the caller passed _EVAL_TOOL_CONFIG_WITH_FLAGS. "is_retrieval_gap" is None unless
    the caller passed _HALLUCINATION_TOOL_CONFIG (BTGAI-3333) — each flag is only ever present
    when its own tool config declared it, same convention as claim_count.
    """
    # Retry throttling errors with exponential backoff + jitter — with up to
    # 10 examples running concurrently (each issuing up to 5 judge calls for
    # full_quality), Bedrock's per-account TPS limit is more likely to be hit
    # than with the old lower concurrency. Non-throttling failures (bad
    # response shape, network error) still fail fast after one attempt, same
    # as before — retrying those wouldn't help.
    _MAX_ATTEMPTS = 4
    last_error: Optional[Exception] = None
    for attempt in range(_MAX_ATTEMPTS):
        try:
            bedrock = _judge_bedrock_client()
            converse_kwargs: Dict[str, Any] = {
                "modelId": EVAL_JUDGE_MODEL_ID,
                "messages": [{"role": "user", "content": [{"text": prompt}]}],
                "toolConfig": tool_config,
                "inferenceConfig": {"maxTokens": 4096},
            }
            if not any(tag in EVAL_JUDGE_MODEL_ID for tag in _OPUS_REASONING_TAGS):
                converse_kwargs["inferenceConfig"]["temperature"] = 0.0

            response = bedrock.converse(**converse_kwargs)
            content_blocks = response["output"]["message"]["content"]
            tool_use = next(
                (b["toolUse"] for b in content_blocks if "toolUse" in b),
                None,
            )
            if tool_use is None:
                return {
                    "score": None,
                    "reason": "Judge error: model did not call submit_evaluation",
                    "claim_count": None,
                    "is_safety_refusal": None,
                    "is_retrieval_gap": None,
                }

            tool_input = tool_use.get("input", {})
            raw_score = int(tool_input["score"])
            reason = str(tool_input.get("chain_of_thought", ""))
            normalized_score = max(0.0, min(1.0, raw_score / 5.0))
            claim_count = (
                int(tool_input["unsupported_claim_count"])
                if "unsupported_claim_count" in tool_input
                else None
            )
            is_safety_refusal = (
                bool(tool_input["is_safety_refusal"])
                if "is_safety_refusal" in tool_input
                else None
            )
            is_retrieval_gap = (
                bool(tool_input["is_retrieval_gap"])
                if "is_retrieval_gap" in tool_input
                else None
            )
            return {
                "score": normalized_score,
                "reason": reason,
                "claim_count": claim_count,
                "is_safety_refusal": is_safety_refusal,
                "is_retrieval_gap": is_retrieval_gap,
            }
        except Exception as e:
            last_error = e
            is_throttling = _is_throttling(e)
            if is_throttling:
                # Tell every judge call on this pod to ease off, not only this one.
                _JUDGE_LIMITER.report_throttle()
            if not is_throttling or attempt == _MAX_ATTEMPTS - 1:
                break
            # Exponential backoff with jitter: ~0.5-1s, ~1-2s, ~2-4s.
            delay = (2**attempt) * 0.5 * (1 + random.random())
            logger.warning(
                "eval_judge_throttled",
                attempt=attempt + 1,
                max_attempts=_MAX_ATTEMPTS,
                retry_delay_seconds=round(delay, 1),
            )
            time.sleep(delay)

    logger.warning("eval_judge_call_failed", error=_safe_log(last_error))
    return {
        "score": None,
        "reason": f"Judge error: {str(last_error)}",
        "claim_count": None,
        "is_safety_refusal": None,
        "is_retrieval_gap": None,
    }


def _score_correctness(
    question: str,
    reference_answer: str,
    agent_answer: str,
    kendra_context: Optional[dict] = None,
) -> dict:
    """Score correctness of agent answer vs reference, factoring in retrieved Kendra context.

    ``kendra_context`` is the ``kendra_context`` field from the BFF ``/eval`` response:
    ``{"context_text": str, "source_docs": list[dict]}``. When provided and non-empty,
    the retrieved documents are included in the judge prompt so the LLM can credit
    agent answers whose claims are supported by the retrieval even when the reference
    answer omits a detail. Empty or missing kendra_context falls back to
    reference-only judging.
    """
    prompt = _CORRECTNESS_PROMPT.format(
        question=question,
        reference_answer=reference_answer,
        agent_answer=agent_answer,
        retrieved_context=_format_kendra_for_judge(kendra_context) or "No retrieved sources available.",
    )
    return _call_bedrock_judge(prompt, tool_config=_EVAL_TOOL_CONFIG_WITH_FLAGS)


def _format_kendra_for_judge(kendra_context: Optional[dict]) -> str:
    """Render ``kendra_context`` into a block for the judge prompt.

    Matches the agent-side eval's ``_retrieval_context_from_state``
    (backend/agent/evals/run_local.py) exactly, so both evals judge against
    the same grounding text:
    1. Prefer ``context_text`` — the raw blob built by the agent's retrieval
       node (agent_core/graph/nodes/retrieval_executor.py::_format_results),
       up to MAX_RAG_CONTEXT_CHARS (12,000) total across all documents.
    2. Fall back to a synthesized ``"Retrieved: <title> (<uri>)"`` line per
       source when Kendra wasn't invoked but citations exist — titles/URIs
       only, no excerpt text (source_docs' excerpt is capped at 300 chars
       per document there, which would silently starve the judge of most of
       the actual retrieved content compared to the raw context_text path).
    3. Empty string otherwise — callers substitute "No retrieved sources
       available." (same literal the agent-side judge functions use).
    """
    if not isinstance(kendra_context, dict):
        return ""
    context_text = kendra_context.get("context_text") or ""
    if isinstance(context_text, str) and context_text.strip():
        return context_text.strip()
    source_docs = kendra_context.get("source_docs") or []
    if isinstance(source_docs, list) and source_docs:
        lines: List[str] = []
        for doc in source_docs:
            if not isinstance(doc, dict):
                continue
            title = str(doc.get("title", "") or "(untitled)")
            uri = str(doc.get("uri", "") or "")
            lines.append(f"Retrieved: {title} ({uri})")
        if lines:
            return "\n".join(lines)
    return ""


def _score_hallucination(
    question: str,
    reference_answer: str,
    agent_answer: str,
    kendra_context: Optional[dict] = None,
) -> dict:
    """Score faithfulness (inverse hallucination) of agent answer vs reference and retrieved context."""
    prompt = _HALLUCINATION_PROMPT.format(
        question=question,
        reference_answer=reference_answer,
        agent_answer=agent_answer,
        retrieved_context=_format_kendra_for_judge(kendra_context) or "No retrieved sources available.",
    )
    return _call_bedrock_judge(prompt, tool_config=_HALLUCINATION_TOOL_CONFIG)


def _score_relevance(question: str, agent_answer: str) -> dict:
    """Score whether the agent's answer addresses the user's actual question.

    Unlike correctness/hallucination, relevance is judged purely against the
    question and the agent's answer — no reference answer or retrieved
    context is needed or used.
    """
    prompt = _RELEVANCE_PROMPT.format(question=question, agent_answer=agent_answer)
    return _call_bedrock_judge(prompt)


# Categories where a non-specific answer is the CORRECT behavior (clarifying
# questions, small talk) — specificity is skipped (score=None) rather than
# penalized for these. Ported verbatim from the agent-side judge
# (backend/agent/evals/evaluators/specificity.py::_SKIP_CATEGORIES).
_SPECIFICITY_SKIP_CATEGORIES = frozenset({"ambiguous", "normal_talk", "conversation"})


def _score_specificity(question: str, agent_answer: str, category: str = "") -> dict:
    """Score how concrete/actionable the agent's answer is.

    Skips scoring (returns score=None) when ``category`` marks the turn as
    one where a non-specific answer is expected (clarification, small talk).
    """
    if category.strip().lower() in _SPECIFICITY_SKIP_CATEGORIES:
        return {
            "score": None,
            "reason": f"Category '{category}' — specificity not applicable.",
            "claim_count": None,
        }
    prompt = _SPECIFICITY_PROMPT.format(question=question, agent_answer=agent_answer)
    return _call_bedrock_judge(prompt)


def _extract_agent_answer(agent_result: dict) -> str:
    """Extract the assistant's text answer from agent result state."""
    messages = agent_result.get("messages", []) if isinstance(agent_result, dict) else []
    for msg in reversed(messages):
        if isinstance(msg, dict) and msg.get("role") == "assistant" and msg.get("content"):
            return msg["content"]
        if isinstance(msg, dict) and msg.get("type") == "ai" and msg.get("content"):
            return msg["content"]
    return ""


def _extract_hitl_interrupt(agent_result: dict) -> str:
    """Extract the HITL prompt text if the run paused on an interrupt.

    Returns "" if there was no interrupt. Handles all three HITL kinds:
    ask_user / clarification (both carry `question`), and tool_approval
    (carries `prompt`, falling back to a tool_name-based description).
    """
    if not isinstance(agent_result, dict):
        return ""
    for interrupt in (agent_result.get("__interrupt__") or []):
        val = interrupt.get("value", {}) if isinstance(interrupt, dict) else {}
        if not isinstance(val, dict):
            continue
        itype = val.get("type")
        if itype in ("ask_user", "clarification"):
            return val.get("question", "") or ""
        if itype == "tool_approval":
            return val.get("prompt") or f"Approval requested for tool: {val.get('tool_name', '')}"
    return ""


def _extract_interrupt_details(agent_result: dict) -> Optional[dict]:
    """Return structured details of the first HITL interrupt, or None.

    Used by the multi-turn eval to (a) auto-resume ``ask_user`` pauses and
    (b) assert that turn 2 triggered a ``tool_approval`` (the ticket-submission
    gate). Shape: {type, question, prompt, tool_name, form_title, form_id,
    category}.

    ``form_id`` comes from the tool call's args (e.g. ``submit_hr_case`` args
    are ``{collected_data, form_id}``). ``category`` is best-effort parsed from
    the approval prompt/summary text, which renders collected fields like
    ``**Category**: Connect to Lead`` — blank when the agent didn't collect one.
    """
    if not isinstance(agent_result, dict):
        return None
    for interrupt in (agent_result.get("__interrupt__") or []):
        val = interrupt.get("value", {}) if isinstance(interrupt, dict) else {}
        if not isinstance(val, dict):
            continue
        itype = val.get("type")
        if not itype:
            continue
        form = val.get("form") if isinstance(val.get("form"), dict) else {}
        tool_args = val.get("tool_args") if isinstance(val.get("tool_args"), dict) else {}
        # The submit_hr_case tool nests everything under tool_args.data:
        #   tool_args = {"data": {"form_id": "<sys_id>", "collected_data": {...}}}
        # Other tools (create_incident) use tool_args.params and carry no
        # form_id. Look through data → params → top level so both shapes work.
        arg_data = tool_args.get("data") if isinstance(tool_args.get("data"), dict) else {}
        arg_params = tool_args.get("params") if isinstance(tool_args.get("params"), dict) else {}

        # form_id: tool_args.data.form_id (real ServiceNow sys_id), with fallbacks.
        form_id = str(
            arg_data.get("form_id")
            or arg_params.get("form_id")
            or tool_args.get("form_id")
            or (form or {}).get("id")
            or ""
        )

        # category: prefer a structured collected_data.category, else parse
        # "**Category**: <value>" out of the rendered approval prompt/summary.
        category = ""
        collected = arg_data.get("collected_data") if isinstance(arg_data.get("collected_data"), dict) else {}
        if not collected and isinstance(tool_args.get("collected_data"), dict):
            collected = tool_args.get("collected_data")
        for k, v in (collected or {}).items():
            if str(k).strip().lower() == "category" and v:
                category = str(v)
                break
        if not category:
            text_blob = f"{val.get('prompt', '') or ''}\n{val.get('summary', '') or ''}"
            m = re.search(r"\**\s*Category\s*\**\s*:\s*\**\s*([^\n*|]+)", text_blob, re.IGNORECASE)
            if m:
                category = m.group(1).strip()

        return {
            "type": itype,
            "question": val.get("question", "") or "",
            "prompt": val.get("prompt", "") or "",
            "tool_name": val.get("tool_name", "") or "",
            "form_title": (form or {}).get("title", "") or "",
            "form_id": form_id,
            "category": category,
        }
    return None


def _normalize_source_entries(entries: object) -> List[dict]:
    """Coerce a raw list of source-like dicts into ``{uri: str, title: str}``.

    Drops entries missing a non-empty string ``uri``. Always coerces
    ``title`` to a string (falling back to the uri) rather than relying on
    ``or``, which would let a truthy non-string title (e.g. a number or
    dict) leak through untouched.
    """
    if not isinstance(entries, list):
        return []
    result = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        uri = entry.get("uri")
        if not isinstance(uri, str) or not uri:
            continue
        title = entry.get("title")
        result.append({"uri": uri, "title": title if isinstance(title, str) and title else uri})
    return result


def _extract_citations(agent_result: dict) -> List[dict]:
    """Extract citation sources from the last AI message's response_metadata.

    The agent's postprocess node persists sources as a list of {uri, title}
    dicts on AIMessage.response_metadata.sources.
    """
    messages = agent_result.get("messages", []) if isinstance(agent_result, dict) else []
    for msg in reversed(messages):
        if not isinstance(msg, dict):
            continue
        if msg.get("type") not in ("ai",) and msg.get("role") not in ("assistant",):
            continue
        result = _normalize_source_entries((msg.get("response_metadata") or {}).get("sources"))
        if result:
            return result
    return []


# ---------------------------------------------------------------------------
# Routing skill extraction helpers
# ---------------------------------------------------------------------------


def _extract_routed_skills(result: dict) -> list[str]:
    """Extract the skills the agent actually used, from the final answer only.

    Reads exclusively from ``messages[-1].response_metadata.skills`` — the
    canonical list written by postprocess after execution completes. This means
    skills that were considered by intent_check or the reasoner but never
    executed are excluded. Returns an empty list when guardrails blocked the
    response (postprocess omits the ``skills`` key on blocked turns).
    """
    for msg in reversed(result.get("messages") or []):
        if not isinstance(msg, dict):
            continue
        mtype = msg.get("type") or msg.get("role")
        if mtype in ("ai", "AIMessage", "assistant"):
            meta = msg.get("response_metadata")
            if not isinstance(meta, dict):
                return []
            if "skills" not in meta:
                return []
            skills = meta["skills"]
            if not isinstance(skills, list):
                return []
            return [
                s["skill_name"]
                for s in skills
                if isinstance(s, dict) and isinstance(s.get("skill_name"), str) and s["skill_name"]
            ]
    return []


def _score_format_compliance(agent_answer: str, sources: object) -> dict:
    """Deterministic structural check — not an LLM judge.

    Ported from the agent-side evaluator (backend/agent/evals/evaluators/
    deterministic.py::format_compliance): the agent's answer must be a
    non-empty string, and ``sources`` (when present) must be a list. Score
    is binary: 1.0 if both checks pass, 0.0 otherwise. ``reason`` lists which
    checks failed, empty when compliant.
    """
    issues: List[str] = []
    if not agent_answer or not isinstance(agent_answer, str):
        issues.append(f"agent_answer is {type(agent_answer).__name__ if agent_answer else 'missing/empty'}, expected non-empty str")
    if sources is not None and not isinstance(sources, list):
        issues.append(f"sources is {type(sources).__name__}, expected list")
    return {"score": 0.0 if issues else 1.0, "reason": "; ".join(issues)}


def _normalize_skill_name(name: str) -> str:
    return re.sub(r"[-_\s]+", "-", name.lower().strip())


async def _diagnose_misroutes(rows: list[dict]) -> dict[int, dict]:
    """For mismatched eval rows, explain the miss via embedding similarity.

    ``rows`` is a list of ``{"index": int, "question": str, "expected_skill":
    str, "routed_skill": str}`` — only rows where ``match`` is False should be
    passed in. Returns a dict keyed by ``index`` for the rows that produced a
    diagnosis (skips rows with no usable skill name on either side).

    Reuses the same fastembed model + combined skill.embedding (name +
    description + utterances) that both the router and the
    check-collisions endpoint use, so "similar" here means the same thing it
    means everywhere else in the app. Compares each question's embedding
    against the expected skill's stored embedding and the routed skill's
    (when there was one) — a routed skill scoring meaningfully higher than
    expected is a real content-collision explanation; both scoring low means
    the miss likely came from the LLM-fallback routing tier instead, which
    this signal can't see into.

    Questions are embedded in a single batched fastembed call (not one call
    per row) — batching is materially faster than N serial calls. Returns an
    empty dict on any failure — this is a best-effort diagnostic add-on,
    never worth failing the eval-results read for.
    """
    if not rows:
        return {}
    try:
        from skills.helpers import _get_embedding_model

        model = _get_embedding_model()
        questions = [r["question"] for r in rows]
        vectors = list(model.embed(questions))

        all_names = {
            n
            for r in rows
            for n in (r["expected_skill"], r["routed_skill"])
            if n and _normalize_skill_name(n) not in {"none", "(none)"}
        }
        if not all_names:
            return {}

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                text("SELECT skill_id, skill_name, embedding FROM skill WHERE embedding IS NOT NULL AND deleted_at IS NULL AND skill_name = ANY(:names)"),
                {"names": list(all_names)},
            )
            skill_embeddings = {row.skill_name: row.embedding for row in result}

        if not skill_embeddings:
            return {}

        diagnoses: dict[int, dict] = {}
        async with AsyncSessionLocal() as db:
            for row, vector in zip(rows, vectors):
                names = [n for n in {row["expected_skill"], row["routed_skill"]} if n in skill_embeddings]
                if not names:
                    continue
                vector_str = "[" + ",".join(str(v) for v in vector.tolist()) + "]"
                sim_result = await db.execute(
                    text(
                        "SELECT skill_name, 1 - (embedding <=> CAST(:emb AS vector)) AS similarity "
                        "FROM skill WHERE skill_name = ANY(:names)"
                    ),
                    {"emb": vector_str, "names": names},
                )
                similarities = {r.skill_name: round(float(r.similarity), 4) for r in sim_result}
                expected_sim = similarities.get(row["expected_skill"])
                routed_sim = similarities.get(row["routed_skill"]) if row["routed_skill"] else None
                diagnoses[row["index"]] = {
                    "expected_skill_similarity": expected_sim,
                    "routed_skill_similarity": routed_sim,
                    # A routed skill embedding-similarity edge over the expected
                    # skill is the actionable signal — content collision, not
                    # just "both were low."
                    "likely_embedding_collision": (
                        expected_sim is not None and routed_sim is not None and routed_sim > expected_sim
                    ),
                }
        return diagnoses
    except Exception:
        logger.warning("eval_misroute_diagnosis_failed", exc_info=True)
        return {}


# ---------------------------------------------------------------------------
# Background routing eval
# ---------------------------------------------------------------------------

_eval_tasks: dict = {}  # eval_id -> asyncio.Task
# Fire-and-forget tasks are held here until done, so they are not garbage-collected mid-run.
_background: set = set()


def _spawn(coroutine) -> None:
    task = asyncio.create_task(coroutine)
    _background.add(task)
    task.add_done_callback(_background.discard)
# Names this pod in the lease it holds on a run (claimed_by), so an operator can tell which pod had it.
_WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def _progress_fields(done: int) -> dict:
    """The progress counters a flush records beside the results, for the sweeper and the UI. They are
    columns the migration adds, so an update against a database without them leaves them out."""
    return {"progress_done": done, "last_progress_at": datetime.now(timezone.utc)}


async def _update_eval_job(eval_id: str, **kwargs):
    """Update eval job state in the database.

    A run reaching ``completed`` or ``error`` goes through ``eval_lifecycle.finish_job``, the one
    guarded way to end a run: it never overwrites a run that was cancelled while it worked (this used
    to write ``completed`` over ``cancelled``), and never reopens one a sweeper already closed.
    """
    outcome = kwargs.get("status")
    if outcome in ("completed", "error"):
        rest = {k: v for k, v in kwargs.items() if k not in ("status", "error")}
        await eval_lifecycle.finish_job(eval_id, outcome, error=kwargs.get("error"), **rest)
        return
    async with AsyncSessionLocal() as db:
        if not await eval_lifecycle.columns_ready(db):
            # The image can run before its migration: leave out what the table does not have yet.
            kwargs = {k: v for k, v in kwargs.items() if k not in eval_lifecycle.QUEUE_COLUMN_NAMES}
        result = await db.execute(select(EvalJob).where(EvalJob.eval_id == eval_id))
        job = result.scalar_one_or_none()
        if job:
            for k, v in kwargs.items():
                setattr(job, k, v)
            await db.commit()


async def _get_eval_job(eval_id: str) -> Optional[dict]:
    """Fetch eval job state from the database."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(EvalJob).where(EvalJob.eval_id == eval_id))
        job = result.scalar_one_or_none()
        if not job:
            return None
        results = await load_results(job)
        return {
            "eval_id": str(job.eval_id),
            # Internal: which pipeline runs it. Not shown by the UI.
            "queued_run": bool(loaded_value(job, "answers_prefix")),
            "name": job.name,
            "status": job.status,
            "skill_ids": job.skill_ids or [],
            "skill_names": job.skill_names or [],
            "dataset_id": job.dataset_id or "",
            "eval_type": job.eval_type or "routing_quality",
            "total": job.total,
            "completed": job.completed,
            "correct": job.correct,
            "accuracy_pct": job.accuracy_pct,
            "avg_correctness": job.avg_correctness,
            "avg_hallucination": job.avg_hallucination,
            "avg_relevance": job.avg_relevance,
            "avg_specificity": job.avg_specificity,
            "avg_format_compliance": job.avg_format_compliance,
            "results": results,
            "experiment_id": job.experiment_id,
            "error": job.error,
            "description": job.description,
        }


# ---------------------------------------------------------------------------
# One question, in two steps (BTGAI-3366)
#
# A question used to be one closure inside _run_eval_background. It is split so the queue pipeline
# (eval_queue_worker.py) can run the same code one question per message: _answer_question calls the
# agent and returns a plain-JSON capture (saved to S3 as the checkpoint), and _judge_answer turns a
# capture into the result row. The in-process runner calls the same two steps, so both paths score a
# question identically.
# ---------------------------------------------------------------------------

# Max ask_user auto-answers per turn before we give up (avoids an infinite clarification loop). Each
# iteration answers the ask_user AFFIRMATIVELY on the same thread so the agent advances toward the
# ticket-submission (tool_approval) gate — a placeholder like "N/A" can stall a confirmation-style
# prompt. We still NEVER approve the tool_approval gate itself (that would create a real ticket); we
# only detect that it fired.
_MAX_ASK_USER_RESUMES = 3
_ASK_USER_ANSWER = "Yes, please go ahead and proceed."
_NO_SKILL_LABELS = {"out-of-scope", "none", "fallback", "n/a", "oos", ""}


@dataclass
class _RunContext:
    """What every question of one run shares: who it calls, as whom, and where it reports."""

    eval_id: str
    eval_type: str
    pinned_skill_ids: List[str]
    bff_auth: dict
    bff_chat_url: str
    bff_http: Any
    ls_http: Any
    experiment_id: Optional[str]
    total: int
    # Checked between turns; a run that is being cancelled stops before its next agent call.
    is_cancelled: Optional[Callable[[], Awaitable[bool]]] = None


def _question_of(example: dict) -> str:
    inputs = example.get("inputs") or {}
    messages = inputs.get("messages", [])
    if messages:
        return messages[0].get("content", "") if isinstance(messages[0], dict) else str(messages[0])
    return inputs.get("question", inputs.get("input", ""))


def _expected_skill_of(example: dict) -> str:
    outputs = example.get("outputs") or {}
    metadata = example.get("metadata") or {}
    return (metadata.get("expected_skill") or outputs.get("expected_skill") or "").strip()


def _is_runnable(example: dict) -> bool:
    """A row with no question or no expected skill is skipped, and is not counted in the total."""
    return bool(_question_of(example)) and bool(_expected_skill_of(example))


def _reference_answer_of(example: dict) -> str:
    # final_answer is the ground-truth answer column used by datasets created via the agent-side
    # eval scripts (backend/agent/evals/datasets/*.py write outputs.final_answer, not
    # expected_answer/reference_answer) — e.g. pops-golden-v2. Check it first. generated_answer is
    # checked last since it can be a write-back from a PRIOR eval run's "no reference_answer" patch
    # (see _publish_to_langsmith), not necessarily original ground truth.
    outputs = example.get("outputs") or {}
    return (
        outputs.get("final_answer")
        or outputs.get("expected_answer")
        or outputs.get("reference_answer")
        or outputs.get("generated_answer")
        or ""
    ).strip()


def _active_skill_name(result: dict) -> str:
    """Best-effort routed-skill signal for when the turn is paused on an interrupt:
    response_metadata.skills (from _extract_routed_skills) is only written by postprocess on a
    COMPLETED turn, so it's empty while paused. active_skill is set on the graph state as soon as a
    skill subgraph is dispatched — including while paused on tool_approval/ask_user/clarification —
    so it survives when the former doesn't."""
    if not isinstance(result, dict):
        return ""
    active = result.get("active_skill")
    if isinstance(active, dict):
        return str(active.get("skill_name") or "")
    return ""


def _routed_or_active(result: dict) -> List[str]:
    routed = _extract_routed_skills(result)
    if not routed:
        fallback = _active_skill_name(result)
        if fallback:
            routed = [fallback]
    return routed


async def _send_turn(ctx: _RunContext, message: str, thread_id: Optional[str]) -> dict:
    """Post one turn to the BFF /eval route. Raises on HTTP error.

    Only auto-resumes ``ask_user`` pauses for hitl_2turn runs — that eval is the one designed to walk
    the agent through a clarification toward the tool_approval gate. routing_quality/full_quality are
    NOT HITL-aware: if the agent pauses on ask_user there, the run must return with the interrupt
    intact so is_hitl_interrupted/hitl_response can report it, and so scoring judges the agent's
    actual turn-1 response rather than its reply to an auto-injected "Yes, please go ahead" message
    the agent never really received from a user.
    """
    payload: dict = {"message": message, "pinned_skill_ids": ctx.pinned_skill_ids}
    if thread_id:
        payload["thread_id"] = thread_id
    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    resp = await ctx.bff_http.post(ctx.bff_chat_url, headers=ctx.bff_auth, json=payload)
    if resp.status_code >= 400:
        raise RuntimeError(f"BFF chat {resp.status_code}: {resp.text[:200]}")
    result = resp.json()
    if ctx.eval_type != "hitl_2turn":
        return result
    tid = result.get("thread_id") if isinstance(result, dict) else None
    # Auto-answer ask_user clarifications so the turn actually completes (otherwise
    # routed_skills/kendra stay blank). A tool_approval pause is NOT auto-answered — it's the
    # signal we're asserting on, so we return with it intact.
    for _ in range(_MAX_ASK_USER_RESUMES):
        det = _extract_interrupt_details(result)
        if not det or det["type"] not in ("ask_user", "clarification"):
            break
        if ctx.is_cancelled is not None and await ctx.is_cancelled():
            raise _RunCancelled()
        resume_payload: dict = {"message": _ASK_USER_ANSWER, "pinned_skill_ids": ctx.pinned_skill_ids}
        if tid:
            resume_payload["thread_id"] = tid
        # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
        resp = await ctx.bff_http.post(ctx.bff_chat_url, headers=ctx.bff_auth, json=resume_payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"BFF chat (ask_user resume) {resp.status_code}: {resp.text[:200]}")
        result = resp.json()
    return result


class _RunCancelled(Exception):
    """The run was cancelled between two agent turns of one question."""


async def _answer_question(ctx: _RunContext, idx: int, example: dict) -> dict:
    """Ask the agent one question (one or two turns) and return what it did, as plain JSON.

    The capture is the checkpoint the queue pipeline saves to S3 before judging, so it carries the
    agent's answer, citations, interrupt and retrieval context rather than the raw agent response.
    An agent failure is recorded in ``error``, never raised; only a cancellation between turns
    raises (_RunCancelled).
    """
    question = _question_of(example)
    metadata = example.get("metadata") or {}
    # Optional second turn: when the dataset row carries a `followup_message` in metadata, the eval
    # becomes a 2-turn routing test. Turn 1 (the dataset question) is CAPTURE-ONLY — we record where
    # it routed but don't assert on it. Turn 2 sends the fixed follow-up on the SAME thread and IS the
    # pass/fail: expected_skill must appear in turn 2's routed skills.
    followup_message = (metadata.get("followup_message") or "").strip()
    capture: Dict[str, Any] = {
        "question": question,
        "expected_skill": _expected_skill_of(example),
        "followup_message": followup_message,
        "routed_skills": [],
        "turn1_routed_skills": [],
        "turn2_routed_skills": [],
        "turn2_hitl_type": "",
        "turn2_hitl_form": "",
        "turn2_hitl_form_id": "",
        "turn2_hitl_category": "",
        # Which turn the tool_approval gate fired on: 1, 2, or 0 (none).
        "hitl_turn": 0,
        "error": None,
        "thread_id": None,
        "agent_answer": "",
        "citations": [],
        "hitl_response": "",
        "kendra_context": None,
        "run_start": datetime.now(timezone.utc).isoformat(),
        "run_end": None,
    }

    def record_hitl(det: dict, turn: int) -> None:
        """Copy interrupt details into the row's HITL fields and note which turn the gate fired on.
        Any HITL interrupt counts (not just tool_approval) — an ask_user/clarification that's still
        pending after the auto-resume cap means the agent engaged the HITL flow without reaching the
        ticket gate, which still factors into the match (see _is_match)."""
        capture.update(
            turn2_hitl_type=det["type"],
            turn2_hitl_form=det["form_title"] or det["tool_name"],
            turn2_hitl_form_id=det.get("form_id", ""),
            turn2_hitl_category=det.get("category", ""),
            hitl_turn=turn,
        )

    agent_result = None
    try:
        # ── Turn 1 (capture-only): the dataset question ──────────────
        agent_result = await _send_turn(ctx, question, None)
        thread_id = agent_result.get("thread_id") if isinstance(agent_result, dict) else None
        capture["thread_id"] = thread_id
        turn1_routed_skills = _routed_or_active(agent_result)
        capture["turn1_routed_skills"] = turn1_routed_skills
        turn1_det = _extract_interrupt_details(agent_result)

        # eval_type is the primary discriminator for whether this is a 2-turn HITL run;
        # followup_message (a per-example metadata column) is still what supplies the turn-2 text.
        if ctx.eval_type == "hitl_2turn" and followup_message:
            if turn1_det:
                # Turn 1 is still paused on SOME interrupt (tool_approval, or an
                # ask_user/clarification that exhausted the resume cap in _send_turn). Sending turn 2
                # into a paused thread would be misread as feedback/approve-reject on turn 1 (not a
                # fresh route), so we do NOT send it. Any HITL interrupt counts toward the match —
                # attribute it to the HITL fields (hitl_turn=1) so pass/report logic is uniform.
                # tool_approval is never auto-approved either way.
                capture["turn2_routed_skills"] = turn1_routed_skills
                record_hitl(turn1_det, 1)
                capture["routed_skills"] = turn1_routed_skills
            else:
                # ── Turn 2 (asserted): fixed follow-up on the SAME thread ──
                if not thread_id:
                    raise RuntimeError("No thread_id returned from turn 1; cannot run follow-up turn")
                if ctx.is_cancelled is not None and await ctx.is_cancelled():
                    raise _RunCancelled()
                agent_result = await _send_turn(ctx, followup_message, thread_id)
                turn2_routed_skills = _routed_or_active(agent_result)
                capture["turn2_routed_skills"] = turn2_routed_skills
                turn2_det = _extract_interrupt_details(agent_result)
                if turn2_det:
                    record_hitl(turn2_det, 2)
                # Primary routed set for display = turn 2.
                capture["routed_skills"] = turn2_routed_skills
        else:
            capture["routed_skills"] = turn1_routed_skills
    except _RunCancelled:
        raise
    except Exception as e:
        capture["error"] = str(e)
        logger.warning(
            "eval_question_run_failed",
            eval_id=ctx.eval_id,
            question_number=idx + 1,
            question_preview=_safe_log(question[:50]),
            error=_safe_log(e),
        )

    capture["run_end"] = datetime.now(timezone.utc).isoformat()
    if agent_result and isinstance(agent_result, dict):
        capture["agent_answer"] = _extract_agent_answer(agent_result)
        capture["citations"] = _extract_citations(agent_result)
        capture["hitl_response"] = _extract_hitl_interrupt(agent_result)
        # Kendra retrieval payload from /eval — fed into the correctness judge so it can credit
        # answers whose claims are supported by actually-retrieved documents even when the
        # reference omits a detail.
        kendra = agent_result.get("kendra_context")
        capture["kendra_context"] = kendra if isinstance(kendra, dict) else None
    return capture


def _is_match(eval_type: str, capture: dict) -> bool:
    expected_norm = _normalize_skill_name(capture["expected_skill"])
    routed_norms = {_normalize_skill_name(s) for s in capture["routed_skills"] if s}
    error_msg = capture["error"]

    if eval_type == "hitl_2turn" and capture["followup_message"]:
        # 2-turn HITL eval: PASS if SOME HITL interrupt fired — tool_approval (the ticket gate), or
        # an ask_user/clarification still pending after the auto-resume cap (the agent engaged the
        # HITL flow but didn't reach the gate within the retry budget). Reaching any HITL gate is
        # sufficient on its own — skill match is NOT required in that case (routed_skills can be
        # empty while paused mid-subgraph). Otherwise fall back to a skill match — turn 2's routed
        # skill if it produced one, else turn 1's (turn 2 often re-uses the same thread without a
        # fresh routing decision, so turn 1 already having found the expected skill still counts).
        if capture["turn2_hitl_type"] in ("tool_approval", "ask_user", "clarification"):
            return error_msg is None
        fallback_norms = routed_norms or {
            _normalize_skill_name(s) for s in capture["turn1_routed_skills"] if s
        }
        return expected_norm in fallback_norms and error_msg is None
    if expected_norm in _NO_SKILL_LABELS:
        # Pass when the agent didn't route to any real skill.
        return not routed_norms
    # Membership match: expected skill must appear anywhere in the set of skills the agent used
    # this turn (multi-skill reasoner turns can route to several skills — any one matching is a hit).
    return expected_norm in routed_norms


_EMPTY_JUDGEMENT = {
    "correctness_score": None,
    "correctness_reason": "",
    "correctness_checklist": None,
    "hallucination_checklist": None,
    "is_safety_refusal": None,
    "hallucination_score": None,
    "hallucination_reason": "",
    "unsupported_claim_count": None,
    "is_retrieval_gap": None,
    "relevance_score": None,
    "relevance_reason": "",
    "specificity_score": None,
    "specificity_reason": "",
    "format_compliance_score": None,
    "format_compliance_reason": "",
}


async def _judge_answer(eval_type: str, example: dict, capture: dict) -> dict:
    """The result row for one question: the match, plus the judges' scores where they apply."""
    reference_answer = _reference_answer_of(example)
    agent_answer = capture["agent_answer"]
    judged = dict(_EMPTY_JUDGEMENT)
    # Quality judges don't apply to the 2-turn HITL flow — those rows pass/fail on whether a HITL
    # gate fired, not on answer content (and rarely carry a reference_answer at all).
    if eval_type != "hitl_2turn" and reference_answer and agent_answer:
        judged = await _judge_question(
            question=capture["question"],
            reference_answer=reference_answer,
            agent_answer=agent_answer,
            kendra_payload=capture["kendra_context"],
            citations=capture["citations"],
            category=(example.get("metadata") or {}).get("category", ""),
            full_quality=(eval_type == "full_quality"),
        )
    routed_skills = capture["routed_skills"]
    return {
        "question": capture["question"],
        "expected_skill": capture["expected_skill"],
        "routed_skill": (routed_skills[0] if routed_skills else "") or "(none)",
        # Full list of skills the agent used this turn; "match" is True iff expected_skill appears
        # anywhere in this list (post-normalize).
        "routed_skills": routed_skills,
        # Per-turn routing for 2-turn evals (turn1 capture-only, turn2 is the asserted turn). turn2
        # empty for single-turn datasets.
        "turn1_routed_skills": capture["turn1_routed_skills"],
        "turn2_routed_skills": capture["turn2_routed_skills"],
        "followup_message": capture["followup_message"],
        # Turn-2 HITL interrupt: type (tool_approval => the ticket gate fired) and the form
        # title/tool that was surfaced. Empty when no interrupt fired or single-turn.
        "turn2_hitl_type": capture["turn2_hitl_type"],
        "turn2_hitl_form": capture["turn2_hitl_form"],
        "turn2_hitl_form_id": capture["turn2_hitl_form_id"],
        "turn2_hitl_category": capture["turn2_hitl_category"],
        "hitl_turn": capture["hitl_turn"],
        "match": _is_match(eval_type, capture),
        "error": capture["error"],
        "agent_answer": agent_answer or "",
        "reference_answer": reference_answer or "",
        "correctness_score": judged["correctness_score"],
        "correctness_reason": judged["correctness_reason"],
        # The reasoning as checklist items (BTGAI-3335); None when it could not be built.
        "correctness_checklist": judged["correctness_checklist"],
        "hallucination_checklist": judged["hallucination_checklist"],
        # Structured judge signal (BTGAI-3333) -- None for hitl_2turn rows (judges skipped
        # entirely) or on judge infrastructure failure, same as the scores.
        "is_safety_refusal": judged["is_safety_refusal"],
        "hallucination_score": judged["hallucination_score"],
        "hallucination_reason": judged["hallucination_reason"],
        "unsupported_claim_count": judged["unsupported_claim_count"],
        "is_retrieval_gap": judged["is_retrieval_gap"],
        # full_quality only — None for hitl_2turn/routing_quality rows.
        "relevance_score": judged["relevance_score"],
        "relevance_reason": judged["relevance_reason"],
        "specificity_score": judged["specificity_score"],
        "specificity_reason": judged["specificity_reason"],
        "format_compliance_score": judged["format_compliance_score"],
        "format_compliance_reason": judged["format_compliance_reason"],
        "citations": capture["citations"],
        "hitl_interrupted": bool(capture["hitl_response"]),
        "hitl_response": capture["hitl_response"],
        "kendra_context": capture["kendra_context"],
        # The conversation thread this question ran on (BTGAI-3309), so the question detail drawer
        # can show and copy it. None when the agent returned no thread id.
        "thread_id": capture["thread_id"],
    }


def _error_result(example: dict, error: str) -> dict:
    """The row recorded for a question that could not be run at all (the queue gave up on it)."""
    row = {**_EMPTY_JUDGEMENT}
    row.update(
        question=_question_of(example),
        expected_skill=_expected_skill_of(example),
        routed_skill="(none)",
        routed_skills=[],
        turn1_routed_skills=[],
        turn2_routed_skills=[],
        followup_message="",
        turn2_hitl_type="",
        turn2_hitl_form="",
        turn2_hitl_form_id="",
        turn2_hitl_category="",
        hitl_turn=0,
        match=False,
        error=error,
        agent_answer="",
        reference_answer=_reference_answer_of(example),
        citations=[],
        hitl_interrupted=False,
        hitl_response="",
        kendra_context=None,
        thread_id=None,
    )
    return row


def _log_question_result(ctx: _RunContext, idx: int, row: dict) -> None:
    if ctx.eval_type == "hitl_2turn" and row["followup_message"]:
        logger.info(
            "eval_question_result",
            eval_id=ctx.eval_id,
            question_number=idx + 1,
            question_total=ctx.total,
            eval_type="hitl_2turn",
            thread_id=row["thread_id"],
            expected_skill=row["expected_skill"],
            match=row["match"],
            turn1_routed_skills=row["turn1_routed_skills"],
            turn2_routed_skills=row["turn2_routed_skills"],
            turn2_hitl_type=row["turn2_hitl_type"],
            turn2_hitl_form=row["turn2_hitl_form"],
            hitl_turn=row["hitl_turn"],
            form_id=row["turn2_hitl_form_id"],
            category=row["turn2_hitl_category"],
        )
    else:
        logger.info(
            "eval_question_result",
            eval_id=ctx.eval_id,
            question_number=idx + 1,
            question_total=ctx.total,
            expected_skill=row["expected_skill"],
            match=row["match"],
            routed_skills=row["routed_skills"],
        )


async def _publish_to_langsmith(ctx: _RunContext, example: dict, capture: dict, row: dict) -> None:
    """Log the question's run to the LangSmith experiment, and write the agent's answer back to the
    example when it has no reference answer. Both are best effort."""
    if ctx.experiment_id:
        try:
            # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
            await ctx.ls_http.post(
                _ls_url("/runs"),
                headers=_ls_headers(),
                json={
                    "name": "routing-eval",
                    "run_type": "chain",
                    "session_id": ctx.experiment_id,
                    "reference_example_id": example.get("id"),
                    "start_time": capture.get("run_start"),
                    "end_time": capture.get("run_end"),
                    "inputs": {"question": row["question"]},
                    "outputs": {
                        key: row[key]
                        for key in (
                            "routed_skill",
                            "match",
                            "error",
                            "agent_answer",
                            "correctness_score",
                            "correctness_reason",
                            "hallucination_score",
                            "hallucination_reason",
                            "unsupported_claim_count",
                            "relevance_score",
                            "relevance_reason",
                            "specificity_score",
                            "specificity_reason",
                            "format_compliance_score",
                            "format_compliance_reason",
                            "citations",
                            "hitl_interrupted",
                            "hitl_response",
                            "kendra_context",
                        )
                    },
                },
            )
        except Exception:
            pass

    # Update LangSmith example with generated answer
    agent_answer = row["agent_answer"]
    if agent_answer and not row["reference_answer"]:
        example_id = example.get("id")
        if example_id:
            try:
                example_id = _validate_uuid(example_id, "example_id")
                # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
                await ctx.ls_http.patch(
                    _ls_url(f"/examples/{example_id}"),
                    headers=_ls_headers(),
                    json={
                        "outputs": {
                            **(example.get("outputs") or {}),
                            "generated_answer": agent_answer[:2000],
                        },
                    },
                )
            except Exception as ue:
                logger.warning(
                    "eval_example_update_failed",
                    eval_id=ctx.eval_id,
                    example_id=_safe_log(example_id),
                    error=_safe_log(ue),
                )


def _aggregate_results(rows: List[dict]) -> dict:
    """The run-level scores stored on eval_jobs when a run ends."""
    total = len(rows)
    correct = sum(1 for r in rows if r.get("match"))

    def avg(key: str) -> Optional[float]:
        scores = [r[key] for r in rows if r.get(key) is not None]
        return round(sum(scores) / len(scores), 3) if scores else None

    return {
        "accuracy_pct": round((correct / total) * 100, 1) if total > 0 else 0.0,
        "avg_correctness": avg("correctness_score"),
        "avg_hallucination": avg("hallucination_score"),
        "avg_relevance": avg("relevance_score"),
        "avg_specificity": avg("specificity_score"),
        "avg_format_compliance": avg("format_compliance_score"),
    }


async def _create_experiment(eval_id: str, skill_names: List[str], dataset_id: str) -> Optional[str]:
    """Create the run's LangSmith experiment and record its id and name on the job. Best effort: a
    run without an experiment still runs, it just is not logged to LangSmith."""
    if len(skill_names) <= 3:
        exp_label = "+".join(n.replace(" ", "_") for n in skill_names)
    else:
        exp_label = f"{len(skill_names)}skills"
    experiment_name = f"routing-eval-{exp_label}-{int(time.time())}"
    experiment_id = None
    try:
        # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                _ls_url("/sessions"),
                headers=_ls_headers(),
                json={
                    "name": experiment_name,
                    "reference_dataset_id": dataset_id,
                    "description": f"Routing accuracy eval for {', '.join(skill_names)}",
                },
            )
            if resp.status_code in (200, 201):
                experiment_id = resp.json().get("id")
                # name persisted locally too (BTGAI-3313, fixed after review), not just pushed to
                # LangSmith as the session name — added a name column with no write to it is worse
                # than not having the column, since it looks populated in the schema but silently
                # reads back NULL forever.
                await _update_eval_job(eval_id, experiment_id=experiment_id, name=experiment_name)
                logger.info(
                    "eval_experiment_created",
                    eval_id=eval_id,
                    experiment_name=experiment_name,
                    experiment_id=experiment_id,
                )
    except Exception as e:
        logger.warning("eval_experiment_create_failed", eval_id=eval_id, error=_safe_log(e))
    return experiment_id


async def _run_eval_background(
    eval_id: str,
    skill_ids: list,
    dataset_id: str,
    okta_one_session: Optional[str] = None,
    eval_type: str = "routing_quality",
):
    """Background coroutine that runs multi-skill routing eval.

    skill_ids: list of skill UUIDs to include in the routing pool.
    dataset_id: single LangSmith dataset with expected_skill per example.
    okta_one_session: the caller's okta-one session cookie value (see
    _extract_okta_one_session) — the only credential that can authenticate
    this job's BFF calls, since it runs server-side for the run's duration
    rather than per-request.
    _pinned_skill_ids is set to exactly the selected skill IDs, so the
    agent must discriminate between them — no trivial single-skill routing.
    eval_type: hitl_2turn | routing_quality | full_quality — see
    RunRoutingEvalRequest.eval_type for the full description. Determines
    which of the 2-turn-HITL / correctness+hallucination / relevance+
    specificity+format_compliance code paths _run_single_example takes.
    """
    lease_task: Optional[asyncio.Task] = None
    try:
        # Steps 1-3: DB + LangSmith setup — done before parallel BFF calls so
        # the DB connection is released before the long-running eval begins.
        # Holding a connection across 10 concurrent 120s BFF calls exhausts
        # the pool (size 5 + overflow 10) and blocks unrelated requests.
        async with AsyncSessionLocal() as db:
            # 1. Resolve all target skills from DB
            target_skills: dict = {}  # skill_id -> Skill ORM object
            for sid in skill_ids:
                skill_result = await db.execute(select(Skill).where(Skill.skill_id == sid))
                skill_obj = skill_result.scalar_one_or_none()
                if not skill_obj:
                    await _update_eval_job(eval_id, status="error", error=f"Skill {sid} not found")
                    return
                # Retired agents are not evaluated (BTGAI-3776). Checked here rather than at
                # submit so a rerun of an experiment whose agent was deactivated since fails
                # with a clear reason; the agent runtime drops them from pinned runs too.
                if (skill_obj.status or "").strip().lower() == SKILL_STATUS_DEACTIVATED:
                    await _update_eval_job(
                        eval_id,
                        status="error",
                        error=f"Expert Agent {skill_obj.skill_name} is deactivated and cannot be evaluated",
                    )
                    return
                target_skills[sid] = skill_obj

            skill_names = [s.skill_name for s in target_skills.values()]
        # DB session closed here — pool connection returned before BFF calls start

        await _update_eval_job(eval_id, skill_names=skill_names)
        # While this pod works on the run it renews a lease on the row; a pod that is replaced stops
        # renewing, and the sweeper then closes the run instead of leaving it "running" forever.
        lease_task = asyncio.create_task(eval_lifecycle.keep_lease(eval_id, worker=_WORKER_ID))

        # 2. _pinned_skill_ids = only the selected skills
        # This forces the agent to route among ONLY these skills,
        # providing a realistic discrimination test.
        all_skill_ids = [str(sid) for sid in target_skills.keys()]
        logger.info(
            "eval_skills_pinned",
            eval_id=eval_id,
            skill_count=len(all_skill_ids),
            skill_names=skill_names,
            skill_ids=all_skill_ids,
        )

        # 3. Fetch dataset examples (single dataset)
        examples: list = await _fetch_all_dataset_examples(dataset_id)

        if not examples:
            await _update_eval_job(eval_id, status="error", error="Dataset has no examples")
            return

        await _update_eval_job(eval_id, total=len(examples))

        # 4. Runs go through the Okta One BFF (eval_run) with skill pinning.
        #    Routing eval points at LANGGRAPH_EVAL_ROUTING_URL via _eval_bff_url
        #    so batch runs can land on a dedicated agent deployment without
        #    contending with interactive traffic on LANGGRAPH_EVAL_URL. Uses /threads/runs/eval (not /chat) so the
        #    response includes the agent's kendra_context — fed into the
        #    correctness LLM judge for grounding-aware scoring.
        bff_auth = _bff_cookie_headers(okta_one_session)
        bff_chat_url = _eval_bff_url("/threads/runs/eval")

        # Shared HTTP clients for the eval run — reused across all concurrent
        # examples to avoid per-example TLS handshake overhead (CONCURRENCY=10).
        bff_http = httpx.AsyncClient(timeout=120)
        ls_http = httpx.AsyncClient(timeout=10)


        # 5. LangSmith experiment
        experiment_id = await _create_experiment(eval_id, skill_names, dataset_id)

        # 6. Run examples in parallel (up to CONCURRENCY at a time).
        # Hardcoded (not env-configurable) so a deployed env var can't
        # silently drop this back down — see database.py's pool_size=5/
        # max_overflow=10 note below on why this number matters.
        CONCURRENCY = 10
        results: List[dict] = [None] * len(examples)  # type: ignore[list-item]
        correct = 0
        completed_count = 0
        results_lock = asyncio.Lock()
        semaphore = asyncio.Semaphore(CONCURRENCY)
        # Separate, smaller cap on concurrent Bedrock judge calls. Each
        # example's judges run sequentially (correctness → hallucination →
        # relevance → specificity), so this bounds "how many examples are in
        # a Bedrock call at once" independently of CONCURRENCY — decoupling
        # the two lets example fan-out stay high while judge-call concurrency
        # (which is what actually hits Bedrock's per-account TPS limit) is
        # tuned separately. _call_bedrock_judge also retries on throttling,
        # so this is a first line of defense, not the only one.
        # Judge calls are limited pod-wide by _JUDGE_LIMITER (EVAL_JUDGE_CONCURRENCY), not per run,
        # so several experiments on one pod share the same Bedrock budget.

        ctx = _RunContext(
            eval_id=eval_id,
            eval_type=eval_type,
            pinned_skill_ids=all_skill_ids,
            bff_auth=bff_auth,
            bff_chat_url=bff_chat_url,
            bff_http=bff_http,
            ls_http=ls_http,
            experiment_id=experiment_id,
            total=len(examples),
        )

        async def _run_single_example(idx: int, example: dict) -> None:
            nonlocal correct, completed_count
            if not _is_runnable(example):
                return
            capture = await _answer_question(ctx, idx, example)
            result_entry = await _judge_answer(eval_type, example, capture)

            # Thread-safe update of shared state
            async with results_lock:
                results[idx] = result_entry
                if result_entry["match"]:
                    correct += 1
                completed_count += 1

                # Flush progress to DB every 10 completions (not every example)
                # to avoid saturating the connection pool (pool_size=5,
                # max_overflow=10 in database.py) now that up to 10 examples
                # run concurrently — each flush briefly checks out a connection.
                if completed_count % 10 == 0 or completed_count == len(examples):
                    valid_results = [r for r in results if r is not None]
                    await _update_eval_job(
                        eval_id,
                        completed=completed_count,
                        correct=correct,
                        results=valid_results,
                        **_progress_fields(completed_count),
                    )

            _log_question_result(ctx, idx, result_entry)
            await _publish_to_langsmith(ctx, example, capture, result_entry)

        # In-memory cancellation flag — checked before each example instead of
        # querying the DB 397 times (one per example × CONCURRENCY connections).
        cancelled = False

        async def _poll_cancellation() -> None:
            """Background task: poll DB for cancellation every 10s."""
            nonlocal cancelled
            while not cancelled:
                await asyncio.sleep(10)
                job = await _get_eval_job(eval_id)
                if job and job.get("status") in ("cancelled", "cancelling"):
                    cancelled = True
                    return

        # Run all examples with bounded concurrency
        async def _run_with_semaphore(idx: int, example: dict) -> None:
            if cancelled:
                return
            async with semaphore:
                await _run_single_example(idx, example)

        tasks = [_run_with_semaphore(idx, ex) for idx, ex in enumerate(examples)]
        poll_task = asyncio.create_task(_poll_cancellation())
        try:
            await asyncio.gather(*tasks)
        finally:
            poll_task.cancel()
            await bff_http.aclose()
            await ls_http.aclose()

        # Filter out None entries (skipped examples without question/expected_skill)
        results = [r for r in results if r is not None]
        total = len(results)
        scores = _aggregate_results(results)
        accuracy_pct = scores["accuracy_pct"]
        avg_c = scores["avg_correctness"]
        avg_h = scores["avg_hallucination"]
        c_scores = avg_c is not None
        await _update_eval_job(eval_id, status="completed", results=results, **scores)
        logger.info(
            "eval_job_completed",
            eval_id=eval_id,
            correct=correct,
            total=total,
            accuracy_pct=accuracy_pct,
            # Only present when the run produced judge scores.
            avg_correctness=avg_c if c_scores else None,
            avg_faithfulness=avg_h if c_scores else None,
        )

    except asyncio.CancelledError:
        await _update_eval_job(eval_id, status="cancelled")
        logger.info("eval_job_cancelled", eval_id=eval_id)
    except Exception as e:
        logger.error("eval_job_failed", eval_id=eval_id, error=_safe_log(e))
        await _update_eval_job(eval_id, status="error", error=str(e))
    finally:
        if lease_task is not None:
            lease_task.cancel()
        # Releases the per-dataset lock on EVERY exit from this function (BTGAI-3313) —
        # the two early `return`s above (skill not found / dataset has no examples), the
        # success fallthrough, and both `except` clauses. A `finally` is the only way to
        # cover all of them without a release call at each site, which risks a future new
        # exit path being added without one. Idempotent/safe if eval_cancel already
        # released this same lock (see _release_dataset_lock's own guard).
        await _release_dataset_lock(dataset_id, eval_id)


# ---------------------------------------------------------------------------
# Routing eval request models and endpoints
# ---------------------------------------------------------------------------

_EVAL_TYPES = {"hitl_2turn", "routing_quality", "full_quality"}


class RunRoutingEvalRequest(BaseModel):
    skill_ids: List[str] = Field(
        default_factory=list,
        description=(
            "Skill UUIDs to include in routing pool. When all_active is true these are "
            "added to the currently-active skills, so a dataset's draft or staging agent "
            "stays in the pool."
        ),
    )
    all_active: bool = Field(
        False,
        description=(
            "Resolve the pool server-side, at submit time, to every Skill with "
            "status='active' (BTGAI-3314), plus any skill_ids sent alongside it "
            "(BTGAI-4228). The client doesn't enumerate the active agents itself, so it "
            "can't submit a stale active list from before the modal was opened."
        ),
    )
    dataset_id: str = Field(..., description="LangSmith dataset UUID containing test examples with expected_skill")
    eval_type: str = Field(
        "routing_quality",
        description=(
            "hitl_2turn (2-turn HITL gate eval), routing_quality (routing + "
            "correctness/hallucination, the pre-existing default), or "
            "full_quality (routing + correctness/hallucination/relevance/"
            "specificity/format_compliance)."
        ),
    )
    description: Optional[str] = Field(
        None,
        description=(
            "Optional free-text note for this specific run (BTGAI-3419), persisted against "
            "the experiment/EvalJob, not the dataset. Leading/trailing whitespace is "
            "trimmed; empty or whitespace-only is treated as no description (stored as "
            "null, not an empty string). Max 1000 characters after trimming."
        ),
    )
    # No bff_access_token field: the background job authenticates to the Okta
    # One BFF via the caller's okta-one session cookie instead (see
    # _extract_okta_one_session), because the BFF's bearer adapter pins `cid`
    # to its own client_id and rejects any Studio-issued token outright — no
    # token Studio holds can satisfy it, access_token or id_token, in any
    # environment. The cookie rides on the request itself (relayed by the Next
    # proxy, apps/web/src/app/api/fastapi/api/eval/run-routing/route.ts), not
    # in this body.

    @field_validator("description")
    @classmethod
    def _trim_denull_and_cap_description(cls, value: Optional[str]) -> Optional[str]:
        """Trim, treat empty/whitespace-only as "no description", then cap length —
        deliberately NOT a `Field(max_length=...)` constraint, since Pydantic v2 enforces
        that on the RAW input before any field_validator runs (verified directly: a
        Field(max_length=10) rejects a 15-char whitespace-padded string even though it's
        only 8 chars after stripping). The ticket's own AC requires the cap to apply AFTER
        trimming, so the length check has to happen here, on the already-trimmed value.
        """
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            return None
        if len(trimmed) > 1000:
            raise ValueError("description must be at most 1000 characters (after trimming whitespace)")
        return trimmed


async def _launch_eval_run(
    *,
    skill_ids: list,
    dataset_id: str,  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
    eval_type: str,
    okta_one_session: str,
    created_by: str,
    audit_action: str = "eval_job.run",
    rerun_of: Optional[str] = None,
    description: Optional[str] = None,
    created_by_id: Optional[str] = None,
) -> str:
    """Shared core of POST /run-routing and POST /experiments/{eval_id}/rerun (BTGAI-3313):
    acquire the per-dataset lock, persist the EvalJob row, spawn the background task, audit.

    `rerun_of` is the ONLY thing that distinguishes a rerun from a fresh run at this layer —
    everything else (lock semantics, background task, audit action name unless overridden) is
    identical, which is deliberate: a rerun is still a new run against that dataset, subject to
    the exact same one-active-run-per-dataset rule as any other.

    Returns the new eval_id. Raises HTTPException(409) if the dataset is already locked by
    another run — same as a fresh run via /run-routing.
    """
    eval_id = str(uuid.uuid4())

    if await _queue_ready():
        await _launch_queued_run(
            eval_id=eval_id,
            skill_ids=skill_ids,
            dataset_id=dataset_id,
            eval_type=eval_type,
            okta_one_session=okta_one_session,
            created_by=created_by,
            created_by_id=created_by_id or created_by,
            rerun_of=rerun_of,
            description=description,
        )
    else:
        await _launch_in_process_run(
            eval_id=eval_id,
            skill_ids=skill_ids,
            dataset_id=dataset_id,
            eval_type=eval_type,
            okta_one_session=okta_one_session,
            created_by=created_by,
            rerun_of=rerun_of,
            description=description,
        )

    # TODO: this best-effort enrichment is awaited inline on both run and cancel
    # requests. If LangSmith is slow or unavailable, the already-committed
    # operation is held for up to the five-second timeout before the API
    # responds, adding an avoidable latency/dependency to these endpoints.
    # Prefer a cached name already available from the operation or move the
    # enrichment outside the request path.
    _audit(
        audit_action,
        actor=created_by,
        target_type="eval_job",
        target_id=eval_id,
        skill_ids=skill_ids,
        dataset_id=dataset_id,
        dataset_name=await _fetch_dataset_name(dataset_id),
        eval_type=eval_type,
        rerun_of=rerun_of,
    )
    return eval_id


async def _queue_ready() -> bool:
    """Whether this run goes through the queue: the queue is configured and the database has the
    columns it needs. The image can deploy before its migration; until then runs stay in-process."""
    if not eval_queue.is_enabled():
        return False
    async with AsyncSessionLocal() as db:
        ready = await eval_lifecycle.columns_ready(db)
    if not ready:
        logger.warning("eval_queue_columns_missing")
    return ready


_ALREADY_RUNNING_FOR_YOU = "You already have an experiment running on this dataset."


async def _launch_queued_run(
    *,
    eval_id: str,
    skill_ids: list,
    dataset_id: str,
    eval_type: str,
    okta_one_session: str,
    created_by: str,
    created_by_id: str,
    rerun_of: Optional[str],
    description: Optional[str],
) -> None:
    """Store the run as queued and hand it to the queue (BTGAI-3366).

    No dataset lock: many people may run the same dataset at once. One person may have one live run
    per dataset (it stops a double click starting two). The check and the insert are serialized per
    (user, dataset) by a transaction-scoped advisory lock, so two requests cannot both pass it.
    """
    prefix = eval_storage.run_prefix(dataset_id, created_by_id, eval_id)
    async with AsyncSessionLocal() as db:
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"eval-run:{created_by}:{dataset_id}"},
        )
        active = await db.execute(
            select(EvalJob.eval_id).where(
                EvalJob.created_by == created_by,
                EvalJob.dataset_id == dataset_id,
                EvalJob.status.in_(eval_lifecycle.ACTIVE_STATUSES),
            )
        )
        if active.first() is not None:
            await db.rollback()
            raise HTTPException(status_code=409, detail=_ALREADY_RUNNING_FOR_YOU)
        db.add(
            EvalJob(
                eval_id=eval_id,
                status="queued",
                skill_ids=skill_ids,
                skill_names=[],
                dataset_id=dataset_id,
                eval_type=eval_type,
                total=0,
                completed=0,
                correct=0,
                accuracy_pct=0.0,
                results=[],
                experiment_id=None,
                error=None,
                created_by=created_by,
                rerun_of=rerun_of,
                description=description,
                answers_prefix=prefix,
                bff_session_enc=eval_secrets.encrypt_session(eval_id, okta_one_session),
                progress_done=0,
                last_progress_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()

    try:
        await eval_queue.send_start(eval_id)
    except Exception as error:
        # Nothing will ever pick the run up; close it now rather than leave it queued.
        logger.error("eval_queue_send_failed", eval_id=eval_id, error=_safe_log(error))
        await eval_lifecycle.finish_job(
            eval_id, "error", error="The experiment could not be queued. Try again."
        )
        raise HTTPException(status_code=503, detail="The experiment could not be queued. Try again.")


async def _launch_in_process_run(
    *,
    eval_id: str,
    skill_ids: list,
    dataset_id: str,
    eval_type: str,
    okta_one_session: str,
    created_by: str,
    rerun_of: Optional[str],
    description: Optional[str],
) -> None:
    """The original runner: one background task on this pod, with the per-dataset lock."""
    # Persist job state in DB so any replica can serve status polls
    async with AsyncSessionLocal() as db:
        # EvalJob insert BEFORE the lock acquisition, in the same transaction — reversed from
        # the more obvious "check the lock, then create the job" order because
        # studio_datasets.locked_by_eval_id is a real FK into eval_jobs (BTGAI-3313's Slice 1:
        # catch an app-level accident, not just a made-up id): locking with an eval_id that
        # doesn't exist YET in eval_jobs fails Postgres' FK check even inside an uncommitted
        # transaction, since constraint checks are per-statement, not deferred to COMMIT,
        # unless the constraint is declared DEFERRABLE (this one isn't). Flushing the job
        # first, then locking against its now-real (if uncommitted) row, satisfies the FK; a
        # failed lock-acquire below rolls back the whole transaction, so a losing racer still
        # never ends up with a persisted job row or a spawned background task.
        # A Core INSERT names only these columns, so it works on a database that has not run the
        # queue migration yet (an ORM add() would name every mapped column, including the new ones).
        # Every value is a bound parameter (no SQL is built from them), so the generic SQL rule's
        # taint from the request body does not apply.
        await db.execute(
            insert(EvalJob).values(  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
                eval_id=eval_id,
                status="running",
                skill_ids=skill_ids,
                skill_names=[],
                dataset_id=dataset_id,
                eval_type=eval_type,
                total=0,
                completed=0,
                correct=0,
                accuracy_pct=0.0,
                results=[],
                experiment_id=None,
                error=None,
                created_by=created_by,
                rerun_of=rerun_of,
                description=description,
            )
        )

        if not await _acquire_dataset_lock(db, dataset_id=dataset_id, eval_id=eval_id):  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
            await db.rollback()
            raise HTTPException(
                status_code=409,
                detail="An experiment is already running on this dataset.",
            )

        await db.commit()

    task = asyncio.create_task(
        _run_eval_background(eval_id, skill_ids, dataset_id, okta_one_session, eval_type=eval_type)
    )
    _eval_tasks[eval_id] = task


async def _without_counterparts(db: AsyncSession, skill_ids: List[str]) -> List[str]:
    """Drop the live parent of every clone in the pool (BTGAI-3472).

    A dataset that tests a clone names the clone, and the live agent it was cloned from answers
    almost the same questions, so leaving both in the pool depresses the clone's routing score.
    Only a parent whose clone is itself in the pool is removed; a parent selected on its own is
    kept. Applies to explicit ids and to all_active alike, and to a rerun started from the form
    (the UI submits it as a fresh run with the old run's agents prefilled).

    Ids are compared as parsed UUIDs, not as the caller spelled them: the database returns
    lowercase hyphenated ids, so an uppercase or unhyphenated id must still match its clone.
    """
    if not skill_ids:
        return skill_ids
    parsed = {sid: _parse_uuid(str(sid), "skill_id") for sid in skill_ids}
    pool = set(parsed.values())
    result = await db.execute(
        select(Skill.skill_id, Skill.source_skill_id).where(
            Skill.skill_id.in_(pool),
            Skill.source_skill_id.is_not(None),
        )
    )
    counterparts = {
        uuid.UUID(str(source_id)) for _, source_id in result.fetchall() if uuid.UUID(str(source_id)) in pool
    }
    if counterparts:
        logger.info(
            "eval_counterparts_excluded", counterpart_ids=sorted(str(c) for c in counterparts)
        )
    return [sid for sid in skill_ids if parsed[sid] not in counterparts]


@router.post("/run-routing")
async def eval_run_routing(
    body: RunRoutingEvalRequest,  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
    request: Request,
    principal: Principal = Depends(_eval_run_policy),
    db: AsyncSession = Depends(get_db),
):
    """
    Start a routing accuracy evaluation (background).

    The user selects multiple skills and one dataset. The dataset examples
    should have expected_skill in metadata or outputs. _pinned_skill_ids
    is set to only the selected skills so the agent must discriminate.

    Returns immediately with an eval_id. Poll GET /api/eval/status/{eval_id}
    for progress and results.
    """
    if not LANGGRAPH_EVAL_URL:
        raise HTTPException(status_code=500, detail="LANGGRAPH_EVAL_URL is not configured")
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")

    skill_ids = body.skill_ids
    if body.all_active:
        # The active set is resolved fresh at submit time (see the field's docstring), then the
        # agents the user picked are added: the agent a dataset tests is often a draft or staging
        # agent that is not active yet, and dropping it would test the dataset without it
        # (BTGAI-4228).
        active_result = await db.execute(
            select(Skill.skill_id).where(Skill.status == "active", Skill.deleted_at.is_(None))
        )
        active_ids = [str(sid) for sid in active_result.scalars().all()]
        # Picks are canonicalised before they are deduplicated: the same agent sent in upper case
        # or without hyphens is one agent, and the saved run must list it once.
        picked = dict.fromkeys(_parse_uuid(str(sid), "skill_id") for sid in body.skill_ids)
        skill_ids = list(dict.fromkeys([*active_ids, *(str(sid) for sid in picked)]))

    skill_ids = await _without_counterparts(db, skill_ids)

    if not skill_ids:
        raise HTTPException(status_code=400, detail="At least one skill_id is required")
    if body.eval_type not in _EVAL_TYPES:
        raise HTTPException(status_code=400, detail=f"eval_type must be one of {sorted(_EVAL_TYPES)}")
    okta_one_session = _extract_okta_one_session(request)
    if not okta_one_session:
        # Same signal the interactive chat proxy uses for "no okta-one session
        # yet" (see apps/web/src/app/api/okta-one/[...path]/route.ts) — fail
        # fast with a clear message instead of starting a job whose every BFF
        # call will 401.
        raise HTTPException(
            status_code=428,
            detail="Connect Okta One Agents before running an evaluation.",
        )

    eval_id = await _launch_eval_run(  # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
        skill_ids=skill_ids,
        dataset_id=body.dataset_id,
        eval_type=body.eval_type,
        okta_one_session=okta_one_session,
        created_by=principal.email,
        created_by_id=str(principal.user_id),
        description=body.description,
    )
    return {"eval_id": eval_id, "status": "running", "description": body.description}


@router.post("/experiments/{eval_id}/rerun")
async def eval_rerun(
    eval_id: str,
    request: Request,
    principal: Principal = Depends(_eval_run_policy),
    db: AsyncSession = Depends(get_db),
):
    """Rerun a past experiment with its original skill_ids/dataset_id/eval_type (BTGAI-3313).

    Keyed by eval_id (the EvalJob primary key), not session_id — this creates a NEW EvalJob
    from an existing one's persisted config, exactly like /cancel/{eval_id} operates on an
    existing job, so it reads the same parent skill_ids /cancel does.

    Gated by TWO checks, not one: the env-based `eval_run:run` policy floor (`_eval_run_policy`,
    same as a fresh /run-routing call) AND — because reusing another user's persisted
    skill_ids/dataset_id is a materially different action than starting a fresh run with your
    own — that the caller owns at least one parent skill the source eval names, exactly like
    require_eval_owner()'s decision order (super admin bypasses; no parent -> 403; not an owner
    of any parent -> 403). Without this second check the policy floor alone would let anyone
    who satisfies `eval_run:run` rerun an arbitrary user's evaluation.

    Subject to the SAME per-dataset lock as a fresh run: rerunning is still a new run against
    that dataset, not a special case exempt from the one-active-run-per-dataset rule.
    """
    source = await _get_eval_job(eval_id)
    if not source:
        raise HTTPException(status_code=404, detail="Eval job not found")

    if not principal.is_super_admin:
        source_skill_ids = source.get("skill_ids") or []
        if not source_skill_ids:
            raise HTTPException(
                status_code=403,
                detail="This eval names no Coworker Skill, so only a Studio Super Admin may act on it.",
            )
        if not principal.uses_real_entity_grants or not await owns_any(
            db, principal.user_id, StudioEntityType.Skill, source_skill_ids
        ):
            raise HTTPException(
                status_code=403, detail="You are not an owner of any Coworker Skill this eval covers."
            )

    if not LANGGRAPH_EVAL_URL:
        raise HTTPException(status_code=500, detail="LANGGRAPH_EVAL_URL is not configured")
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")

    eval_type = source.get("eval_type") or "routing_quality"

    okta_one_session = _extract_okta_one_session(request)
    if not okta_one_session:
        raise HTTPException(
            status_code=428,
            detail="Connect Okta One Agents before running an evaluation.",
        )

    new_eval_id = await _launch_eval_run(
        skill_ids=source.get("skill_ids") or [],
        dataset_id=source.get("dataset_id") or "",
        eval_type=eval_type,
        okta_one_session=okta_one_session,
        created_by=principal.email,
        audit_action="eval_job.rerun",
        rerun_of=eval_id,
        created_by_id=str(principal.user_id),
    )
    return {"eval_id": new_eval_id, "status": "running", "rerun_of": eval_id}


# Cancelling is the one mutation on an existing eval, so it is the one that needs the eval's
# own parents read out of eval_jobs.skill_ids (R3) rather than taken from the request.
_eval_owner_cancel = require_eval_owner()


@router.post("/cancel/{eval_id}", dependencies=[Depends(_eval_owner_cancel)])
async def eval_cancel(
    eval_id: str,
    principal: Principal = Depends(_eval_owner_cancel),
):
    """Cancel a running evaluation."""
    job = await _get_eval_job(eval_id)
    if not job:
        raise HTTPException(status_code=404, detail="Eval job not found")
    if job["status"] not in ("queued", "running"):
        return {"eval_id": eval_id, "status": job["status"], "message": "Eval is not running"}

    # Signal cancellation in DB
    await _update_eval_job(eval_id, status="cancelled")

    # Deliberately NOT releasing the per-dataset lock here (BTGAI-3313 — reverted after
    # review): task.cancel() below only SCHEDULES cancellation, it does not synchronously stop
    # in-flight work — the background task's own per-example semaphore/BFF calls can keep
    # running for a bounded window afterward, and on another pod (_eval_tasks is per-process,
    # so a cross-pod job isn't even sent a cancel signal here) it only stops once
    # _poll_cancellation notices this status flip, up to ~10s later. Releasing the lock
    # immediately would let a new run start on this dataset while the old one is still doing
    # real work, defeating the one-active-run-per-dataset guarantee. _run_eval_background's own
    # finally-block release (which only runs once its work has actually stopped) is now the
    # SOLE place this lock is released on cancellation — a stuck/crashed release is instead
    # covered by _acquire_dataset_lock's stale-lock reclaim (_STALE_LOCK_AFTER_MINUTES).

    # Also cancel the asyncio task if still running on this pod
    task = _eval_tasks.get(eval_id)
    if task and not task.done():
        task.cancel()
    elif job.get("queued_run"):
        # A queue run has no task to cancel: its workers drop its remaining messages. Save what it
        # finished, in the background so the response is not held up by S3.
        _spawn(eval_queue_worker.finalize(eval_id))

    _audit(
        "eval_job.cancel",
        actor=principal.email,
        target_type="eval_job",
        target_id=eval_id,
        dataset_id=job.get("dataset_id", ""),
        dataset_name=await _fetch_dataset_name(job.get("dataset_id", "")),
        from_status=job["status"],
        to_status="cancelled",
    )
    return {"eval_id": eval_id, "status": "cancelled", "message": "Evaluation cancelled"}


@router.get("/summary")
async def eval_summary():
    """
    Dashboard summary: dataset count, total questions, total experiments,
    and latest routing accuracy from the most recent experiment.

    Falls back to zeros if LangSmith is not configured.
    """
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        return {
            "datasets_count": 0,
            "total_questions": 0,
            "experiments_count": 0,
            "latest_accuracy_pct": None,
            "latest_experiment_name": None,
        }

    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=30) as client:
        # 1. Fetch all datasets — LangSmith's list order isn't sorted by
        # created_at, so a single page can silently omit datasets regardless
        # of how recently they were created.
        all_datasets: list = []
        offset = 0
        page_size = 100
        while True:
            resp = await client.get(
                _ls_url("/datasets"),
                headers=_ls_headers(),
                params={"limit": page_size, "offset": offset},
            )
            resp.raise_for_status()
            page = resp.json()
            all_datasets.extend(page)
            if len(page) < page_size:
                break
            offset += len(page)
        datasets_with_examples = [
            ds for ds in all_datasets if ds.get("example_count", 0) > 0
        ]
        datasets_count = len(datasets_with_examples)
        total_questions = sum(ds.get("example_count", 0) for ds in datasets_with_examples)

        # 2. Fetch experiments (sessions) for each dataset concurrently and collect
        # all. These are independent lookups — awaiting them one at a time was up
        # to 100+ sequential round-trips to LangSmith, the same anti-pattern
        # eval_list_datasets's docstring above already diagnosed as "the dominant
        # latency in landing on the eval tabs." Only step 3 below needs the
        # combined result, so gathering this loop is safe. Bounded by the same
        # CONCURRENCY the eval runner already uses for its own LangSmith/Bedrock
        # fan-out (below) — unbounded gather here would fire one request per
        # dataset at once, which at this scale can exceed httpx's default
        # connection pool (100) and risks LangSmith-side rate limiting.
        sessions_semaphore = asyncio.Semaphore(10)

        async def _fetch_sessions_for_dataset(ds: dict) -> list:
            ds_id = ds.get("id")
            try:
                async with sessions_semaphore:
                    sess_resp = await client.get(
                        _ls_url("/sessions"),
                        headers=_ls_headers(),
                        params={"reference_dataset": ds_id, "limit": 20},
                    )
                if sess_resp.status_code == 200:
                    sessions = sess_resp.json()
                    if isinstance(sessions, list):
                        return sessions
            except Exception:
                pass
            return []

        sessions_per_dataset = await asyncio.gather(
            *(_fetch_sessions_for_dataset(ds) for ds in datasets_with_examples)
        )
        all_sessions: list = [s for sessions in sessions_per_dataset for s in sessions]

        experiments_count = len(all_sessions)

        # 3. Find most recent experiment and compute its routing accuracy
        latest_accuracy_pct: Optional[float] = None
        latest_experiment_name: Optional[str] = None

        if all_sessions:
            sorted_sessions = sorted(
                all_sessions,
                key=lambda s: s.get("start_time") or "",
                reverse=True,
            )
            latest = sorted_sessions[0]
            latest_id = latest.get("id")
            latest_experiment_name = latest.get("name", "")

            if latest_id:
                try:
                    runs_resp = await client.post(
                        _ls_url("/runs/query"),
                        headers=_ls_headers(),
                        json={"session": [latest_id], "is_root": True, "limit": 100},
                    )
                    if runs_resp.status_code == 200:
                        runs_data = runs_resp.json()
                        runs = runs_data.get("runs", [])
                        routing_runs = [
                            r for r in runs if "match" in (r.get("outputs") or {})
                        ]
                        routing_correct = sum(
                            1 for r in routing_runs
                            if (r.get("outputs") or {}).get("match") is True
                        )
                        if routing_runs:
                            latest_accuracy_pct = round(
                                (routing_correct / len(routing_runs)) * 100, 1
                            )
                except Exception:
                    pass

    return {
        "datasets_count": datasets_count,
        "total_questions": total_questions,
        "experiments_count": experiments_count,
        "latest_accuracy_pct": latest_accuracy_pct,
        "latest_experiment_name": latest_experiment_name,
    }


@router.get("/status/{eval_id}")
async def eval_status(
    eval_id: str,
    db: AsyncSession = Depends(get_db),
    principal: Optional[Principal] = Depends(_eval_diagnostics_policy),
):
    """Poll eval job status. Returns current progress and results so far.

    Deliberately NOT owner-gated. View-and-use is open to every authenticated user in UAT
    (§3.1), so this route annotates rather than hides: the `permissions` block tells the UI
    whether to enable the cancel control, instead of leaving it to offer a button that 403s
    (§5.4). It is presentation only — POST /cancel re-decides server-side.
    """
    job = await _get_eval_job(eval_id)
    if not job:
        raise HTTPException(status_code=404, detail="Eval job not found")

    job["permissions"] = await eval_permissions(db, principal, job.get("skill_ids"))
    return job


_DETAILED_RESULTS_SORT_FIELDS = (
    "question",
    "correctness_score",
    "hallucination_score",
    "unsupported_claim_count",
)


def _detailed_results_matches_filters(
    row: dict,
    expected_skill: Optional[str],
    routed_skill: Optional[str],
    match: Optional[bool],
) -> bool:
    """Row-level predicate for the three server-side filters BTGAI-3334 adds.

    Mirrors the client-side filter eval-results-panel.tsx already applies (expected_skill /
    routed_skill exact match, routing outcome via `match`) — kept in lockstep so a builder
    filtering server-side sees the same rows they'd get filtering the full set client-side.
    Free-text search and failure-mode filtering stay client-side (see BTGAI-3334 plan): search
    spans 6 concatenated fields including LLM-authored text, and failure-mode is 9 heuristic
    detectors with no stored field to filter on yet.
    """
    if expected_skill and row.get("expected_skill") != expected_skill:
        return False
    if routed_skill and row.get("routed_skill") != routed_skill:
        return False
    if match is not None and row.get("match") != match:
        return False
    return True


def _detailed_results_sort_key(row: dict, sort: str, reverse: bool):
    """Sort key for one row on one of `_DETAILED_RESULTS_SORT_FIELDS`.

    A missing/ungraded value (None) always sinks to the end of the page regardless of sort
    direction — matching eval-results-panel.tsx's existing hallucination-sort behavior (a null
    score means "ungraded", not "worst possible value", so it must never win a desc sort by
    sorting to the top). This is called with `list.sort(reverse=reverse)`, which flips the
    ENTIRE returned tuple -- including the none-rank slot -- so the none-rank bit has to be
    pre-inverted for reverse=True or a None would wrongly float to the front on a desc sort.
    """
    value = row.get(sort)
    is_none = value is None
    none_rank = (not is_none) if reverse else is_none
    return (none_rank, value if not is_none else 0)


def _apply_detailed_results_filter_sort_page(
    detailed: List[dict],
    *,
    expected_skill: Optional[str],
    routed_skill: Optional[str],
    match: Optional[bool],
    sort: Optional[str],
    order: str,
    offset: int,
    limit: int,
) -> tuple[List[dict], int]:
    """Filter -> sort -> paginate one experiment's full row list.

    Returns (page, total_available) where total_available is the count AFTER filtering but
    BEFORE pagination — the fix for BTGAI-3334's "N of M" accuracy gap. Shared by both the
    local-DB and LangSmith-fallback branches so the two sources behave identically.
    """
    filtered = [
        row
        for row in detailed
        if _detailed_results_matches_filters(row, expected_skill, routed_skill, match)
    ]
    if sort:
        reverse = order == "desc"
        filtered.sort(key=lambda row: _detailed_results_sort_key(row, sort, reverse), reverse=reverse)
    total_available = len(filtered)
    page = filtered[offset : offset + limit]
    return page, total_available


def _detailed_results_skill_error_counts(detailed: List[dict]) -> Dict[str, int]:
    """Count hard-errored rows per expected_skill, over the FULL row list (BTGAI-3333).

    Must run before any pagination -- a per-skill error count that only reflects whichever
    page happened to be requested would misrepresent a skill's true error rate to the
    readiness gate this is meant to inform.
    """
    counts: Dict[str, int] = {}
    for row in detailed:
        if not row.get("error"):
            continue
        skill = row.get("expected_skill") or "(unknown)"
        counts[skill] = counts.get(skill, 0) + 1
    return counts


@router.get(
    "/experiments/{session_id}/detailed-results",
    dependencies=[Depends(_eval_diagnostics_policy)],
)
async def eval_experiment_detailed_results(
    session_id: str,
    limit: int = 500,
    offset: int = 0,
    expected_skill: Optional[str] = None,
    routed_skill: Optional[str] = None,
    match: Optional[bool] = None,
    sort: Optional[str] = None,
    order: str = "asc",
):
    """
    Return per-run details for an experiment session — including question,
    expected/routed skill, match, agent_answer, correctness, faithfulness, and citations.

    Primary source: local DB result_entry (has full data including citations).
    Fallback: LangSmith runs (for experiments run before local DB tracking was added).

    `limit` bounds the size of ONE page (still capped at 500), not the total result set —
    `total_runs` in the response is the true count after filtering, independent of `limit`
    (BTGAI-3334: previously `total_runs` was just `len(runs)`, silently wrong whenever the
    underlying result set exceeded the cap).
    """
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    if sort is not None and sort not in _DETAILED_RESULTS_SORT_FIELDS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid sort field: must be one of {', '.join(_DETAILED_RESULTS_SORT_FIELDS)}",
        )
    if order not in ("asc", "desc"):
        raise HTTPException(status_code=400, detail="order must be 'asc' or 'desc'")
    session_id = _validate_uuid(session_id, "session_id")

    # ── Primary: local DB result_entry ──────────────────────────────────────
    # The DB stores the full result_entry including citations, full-length answers,
    # and all scores — look up by experiment_id (= LangSmith session_id).
    async with AsyncSessionLocal() as db:
        db_result = await db.execute(
            select(EvalJob).where(EvalJob.experiment_id == session_id)
        )
        job = db_result.scalars().first()

    if job:
        # Any local EvalJob row -- including one whose results are still empty (e.g. before
        # the first background-progress flush) -- gets the local response shape, with an
        # empty page. Previously gated on `job.results` too, which meant a job that exists
        # locally but hasn't written any rows yet fell through to the LangSmith branch below
        # and lost routing_pool/skill_error_counts despite skill_names being right there.
        #
        # Computed over the FULL raw result list -- must reflect every row, not just
        # whatever page happens to be requested, or it would actively mislead the
        # readiness gate it's meant to inform (BTGAI-3333). Reads job.results' raw dicts
        # directly rather than the shaped `detailed` list below.
        stored_results = await load_results(job)
        skill_error_counts = _detailed_results_skill_error_counts(stored_results)
        # Shape every row (not a pre-capped slice) -- filtering can match rows anywhere
        # in the set, and capping before filtering is exactly BTGAI-3334's "N of M" bug.
        # _apply_detailed_results_filter_sort_page below does the real limit/offset work
        # AFTER filtering, against this full shaped list.
        detailed: List[dict] = []
        for r in stored_results:
            detailed.append({
                "question": r.get("question", ""),
                "expected_skill": r.get("expected_skill", ""),
                "routed_skill": r.get("routed_skill", ""),
                "routed_skills": r.get("routed_skills", []),
                # 2-turn HITL eval fields — see _run_single_example's result_entry
                # in this file for where these are computed.
                "turn1_routed_skills": r.get("turn1_routed_skills", []),
                "turn2_routed_skills": r.get("turn2_routed_skills", []),
                "followup_message": r.get("followup_message", ""),
                "turn2_hitl_type": r.get("turn2_hitl_type", ""),
                "turn2_hitl_form": r.get("turn2_hitl_form", ""),
                "turn2_hitl_form_id": r.get("turn2_hitl_form_id", ""),
                "turn2_hitl_category": r.get("turn2_hitl_category", ""),
                "hitl_turn": r.get("hitl_turn", 0),
                "match": r.get("match"),
                "agent_answer": r.get("agent_answer", ""),
                "reference_answer": r.get("reference_answer", ""),
                "correctness_score": r.get("correctness_score"),
                "correctness_reason": r.get("correctness_reason", ""),
                # Structured judge signal (BTGAI-3333), additive: None on every row from an
                # eval run before this field existed -- see _call_bedrock_judge's docstring.
                "is_safety_refusal": r.get("is_safety_refusal"),
                "hallucination_score": r.get("hallucination_score"),
                "hallucination_reason": r.get("hallucination_reason", ""),
                "unsupported_claim_count": r.get("unsupported_claim_count"),
                "is_retrieval_gap": r.get("is_retrieval_gap"),
                # full_quality-only judges — see _run_single_example.
                "relevance_score": r.get("relevance_score"),
                "relevance_reason": r.get("relevance_reason", ""),
                "specificity_score": r.get("specificity_score"),
                "specificity_reason": r.get("specificity_reason", ""),
                "format_compliance_score": r.get("format_compliance_score"),
                "format_compliance_reason": r.get("format_compliance_reason", ""),
                "citations": r.get("citations", []),
                "error": r.get("error"),
                "hitl_interrupted": r.get("hitl_interrupted", False),
                "hitl_response": r.get("hitl_response", ""),
                "kendra_context": r.get("kendra_context"),
                # BTGAI-3309 / BTGAI-3335: the thread the question ran on, and the reasoning as
                # checklist items. This projection lists fields by name, so a field added to the
                # stored row is invisible to the drawer until it is named here.
                "thread_id": r.get("thread_id"),
                "correctness_checklist": r.get("correctness_checklist"),
                "hallucination_checklist": r.get("hallucination_checklist"),
                "run_id": "",
                "start_time": "",
                "end_time": "",
            })
        page, total_available = _apply_detailed_results_filter_sort_page(
            detailed,
            expected_skill=expected_skill,
            routed_skill=routed_skill,
            match=match,
            sort=sort,
            order=order,
            offset=offset,
            limit=limit,
        )
        return {
            "session_id": session_id,
            "name": job.name,
            "total_runs": total_available,
            "returned_runs": len(page),
            "eval_type": job.eval_type or "routing_quality",
            # BTGAI-3333: the skills this run actually included -- already loaded on this
            # same EvalJob row, previously only reachable via the differently-keyed
            # /datasets/{id}/experiments endpoint this view doesn't call.
            "routing_pool": job.skill_names or [],
            # Per-skill count of hard-errored rows, over the FULL result set -- lets a
            # diagnostics view distinguish "no data for this skill" from "every row for
            # this skill crashed," which previously both collapsed into the same signal.
            "skill_error_counts": skill_error_counts,
            # BTGAI-3419: the free-text note set at run-creation time, if any.
            "description": job.description,
            "runs": page,
        }

    # ── Fallback: LangSmith ──────────────────────────────────────────────────
    if not LANGCHAIN_API_KEY or not LANGSMITH_ENDPOINT:
        raise HTTPException(status_code=500, detail="LangSmith is not configured")

    # Fetch to exhaustion (no artificial ceiling) -- a fix caught in review (BTGAI-3334):
    # capping this fetch at 500 rows meant total_runs/filtering/pagination silently broke for
    # any legacy experiment with more than 500 real runs, exactly the "N of M" bug this ticket
    # exists to fix, just reintroduced here. This path only serves experiments that predate
    # local-DB tracking -- a shrinking, bounded population, not the common case -- so
    # correctness here is worth the extra HTTP round-trips over an artificial cap.
    runs: list = []
    cursor: Optional[str] = None
    # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
    async with httpx.AsyncClient(timeout=60) as client:
        while True:
            payload: Dict[str, Any] = {"session": [session_id], "is_root": True, "limit": 100}
            if cursor:
                payload["cursor"] = cursor
            resp = await client.post(
                _ls_url("/runs/query"),
                headers=_ls_headers(),
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            page_runs = data.get("runs", [])
            runs.extend(page_runs)
            cursor = data.get("cursors", {}).get("next")
            if not cursor or not page_runs:
                break
    # Collect reference example IDs and batch-fetch them
    ref_ids = list({r.get("reference_example_id") for r in runs if r.get("reference_example_id")})
    ref_examples: Dict[str, dict] = {}
    if ref_ids:
        # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
        async with httpx.AsyncClient(timeout=30) as client:
            for ref_id in ref_ids:
                try:
                    ref_resp = await client.get(
                        _ls_url(f"/examples/{ref_id}"),
                        headers=_ls_headers(),
                    )
                    if ref_resp.status_code == 200:
                        ref_examples[ref_id] = ref_resp.json()
                except Exception:
                    pass

    detailed: List[dict] = []

    for run in runs:
        inputs = run.get("inputs") or {}
        outputs = run.get("outputs") or {}
        fb = run.get("feedback_stats") or {}

        question = inputs.get("question", "")
        # run_routed_skill/run_match/run_expected_skill (below) are named distinctly from the
        # routed_skill/match/expected_skill query params (added by BTGAI-3334's server-side
        # filters) -- this loop runs inside the same function scope as those params, so
        # reusing their names here would shadow them for every line after the loop, corrupting
        # the eventual _apply_detailed_results_filter_sort_page call below.
        run_routed_skill = outputs.get("routed_skill", "")
        run_match = outputs.get("match")
        error = outputs.get("error")
        agent_answer = outputs.get("agent_answer", "")
        correctness_score = outputs.get("correctness_score")
        hallucination_score = outputs.get("hallucination_score")
        correctness_reason = outputs.get("correctness_reason", "")
        hallucination_reason = outputs.get("hallucination_reason", "")
        unsupported_claim_count = outputs.get("unsupported_claim_count")

        # Also check feedback_stats for LLM judge scores
        if correctness_score is None and "correctness" in fb:
            correctness_score = fb["correctness"].get("avg")
        if hallucination_score is None and "hallucination" in fb:
            hallucination_score = fb["hallucination"].get("avg")

        # Fetch expected_skill and reference_answer from the linked example
        ref_id = run.get("reference_example_id")
        ref_data = ref_examples.get(ref_id, {}) if ref_id else {}
        ref_metadata = ref_data.get("metadata") or {}
        ref_outputs = ref_data.get("outputs") or {}
        run_expected_skill = ref_metadata.get("expected_skill", "")
        # Same fallback order as _run_single_example — final_answer first
        # (ground truth for agent-side-created datasets like pops-golden-v2),
        # generated_answer last (can be a prior-run write-back, not
        # necessarily original truth).
        reference_answer = (
            ref_outputs.get("final_answer")
            or ref_outputs.get("expected_answer")
            or ref_outputs.get("reference_answer")
            or ref_outputs.get("generated_answer")
            or ""
        )

        detailed.append({
            "question": question,
            "expected_skill": run_expected_skill,
            "routed_skill": run_routed_skill,
            "routed_skills": outputs.get("routed_skills", [run_routed_skill] if run_routed_skill else []),
            "match": run_match,
            "agent_answer": agent_answer,
            "reference_answer": reference_answer,
            "correctness_score": correctness_score,
            "correctness_reason": correctness_reason,
            # Legacy LangSmith-era runs predate this judge signal entirely (BTGAI-3333) --
            # always None here, which is the honest answer, not a heuristic guess.
            "is_safety_refusal": outputs.get("is_safety_refusal"),
            "hallucination_score": hallucination_score,
            "hallucination_reason": hallucination_reason,
            "unsupported_claim_count": unsupported_claim_count,
            "is_retrieval_gap": outputs.get("is_retrieval_gap"),
            # These pre-date the eval_type/full_quality feature — legacy
            # LangSmith-only runs never had these judges, so they're always
            # absent here; kept for schema parity with the local-DB path.
            "relevance_score": outputs.get("relevance_score"),
            "relevance_reason": outputs.get("relevance_reason", ""),
            "specificity_score": outputs.get("specificity_score"),
            "specificity_reason": outputs.get("specificity_reason", ""),
            "format_compliance_score": outputs.get("format_compliance_score"),
            "format_compliance_reason": outputs.get("format_compliance_reason", ""),
            "citations": outputs.get("citations", []),
            "error": error,
            "hitl_interrupted": outputs.get("hitl_interrupted", False),
            "hitl_response": outputs.get("hitl_response", ""),
            "kendra_context": outputs.get("kendra_context"),
            "run_id": run.get("id", ""),
            "start_time": run.get("start_time", ""),
            "end_time": run.get("end_time", ""),
        })

    page, total_available = _apply_detailed_results_filter_sort_page(
        detailed,
        expected_skill=expected_skill,
        routed_skill=routed_skill,
        match=match,
        sort=sort,
        order=order,
        offset=offset,
        limit=limit,
    )
    return {
        "session_id": session_id,
        "total_runs": total_available,
        "returned_runs": len(page),
        "eval_type": "routing_quality",
        # No routing_pool here (BTGAI-3333): legacy LangSmith-era jobs have no local
        # EvalJob row to source skill_names from, and no other source of truth for what
        # the run's pool was -- omitted rather than guessed. skill_error_counts is still
        # derivable from the per-row `error` field these runs DO carry, so it's included.
        "skill_error_counts": _detailed_results_skill_error_counts(detailed),
        "runs": page,
    }


# Columns a spreadsheet actually wants to see, in a stable, sensible reading order — a raw
# dict-keys() order would bury "question"/"match"/"agent_answer" behind HITL-only fields most
# rows leave blank. Kept as an explicit list (not "whatever detailed-results happens to return
# first") so a future field added to that endpoint doesn't silently reorder every export.
_DOWNLOAD_CSV_COLUMNS = [
    "question", "expected_skill", "routed_skill", "match",
    "correctness_score", "hallucination_score", "unsupported_claim_count",
    "is_safety_refusal", "is_retrieval_gap",
    "agent_answer", "reference_answer", "correctness_reason", "hallucination_reason",
    "relevance_score", "specificity_score", "format_compliance_score",
    "hitl_turn", "hitl_interrupted", "turn2_hitl_type", "followup_message",
    "error", "routed_skills", "citations", "run_id", "start_time", "end_time",
]


# Cell text beginning with any of these is interpreted as a formula by Excel/Sheets on open
# (CSV/formula injection, CWE-1236) — question/agent_answer/error are all dataset- or
# LLM-authored text with no guarantee against this, so every cell is checked, not just the
# fields that look risky today.
_FORMULA_TRIGGER_CHARS = ("=", "+", "-", "@", "\t", "\r")


def _csv_cell(value: Any) -> str:
    """One CSV cell for one result_entry field.

    Lists/dicts (routed_skills, citations, kendra_context) are JSON-encoded rather than
    Python-repr'd or stringified naively — a spreadsheet cell can only hold text, and JSON is
    at least machine-readable if someone pastes it back out, unlike str(list) or str(None)
    silently becoming the four characters "None".

    A leading apostrophe is prefixed onto any cell that would otherwise start with a
    formula-trigger character — Excel/Sheets treat a leading `'` as "force text", displaying
    the value without the apostrophe rather than evaluating it. This has to run on every
    cell, not just ones that look risky today: question/agent_answer/reference_answer/error
    are all dataset-authored or LLM-generated text with no guarantee against starting with
    `=`/`+`/`-`/`@` (e.g. an agent answer that begins "-5% discount applies" would otherwise
    be read as a formula, not a string, when the file is opened).
    """
    if value is None:
        text = ""
    elif isinstance(value, (list, dict)):
        text = _json_stdlib.dumps(value)
    else:
        text = str(value)
    if text.startswith(_FORMULA_TRIGGER_CHARS):
        return f"'{text}"
    return text


@router.get(
    "/experiments/{session_id}/download",
    dependencies=[Depends(_eval_diagnostics_policy)],
)
async def eval_experiment_download(session_id: str, limit: int = 500):
    """Download an experiment's per-question results as CSV (BTGAI-3313).

    Same path-param convention and auth as its sibling /detailed-results (open to any
    authenticated user via the router floor, no additional owner gate) — this reuses that
    endpoint's OWN row-shaping internally rather than re-deriving it, so the download can never
    drift from what the UI's results table already shows.

    New pattern for this codebase: no existing endpoint combines StreamingResponse with
    Content-Disposition (the few StreamingResponse uses elsewhere are SSE token streams, not
    file downloads) — csv.writer into an io.StringIO, same stdlib csv module this file already
    uses in the opposite direction for dataset upload parsing.
    """
    detailed = await eval_experiment_detailed_results(session_id, limit=limit)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(_DOWNLOAD_CSV_COLUMNS)
    for row in detailed["runs"]:
        writer.writerow([_csv_cell(row.get(col)) for col in _DOWNLOAD_CSV_COLUMNS])
    buffer.seek(0)

    filename = f"experiment-{session_id}-results.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Shape-only routes for the browser-driven path
#
# Calling okta-one from this server with the caller's Studio access
# token does not work, because okta-one refuses it by design: `verify_access_token` pins the `cid`
# claim to okta-one's own client_id precisely so a Studio token cannot be replayed
# (api/src/app/services/okta_auth.py). That is true in every environment, not just
# locally, so the okta-one hop belongs in the browser, where it goes through
# apps/web/src/app/api/okta-one/[...path]/route.ts and authenticates with the
# caller's own okta1_session cookie.
#
# This route shapes browser-fetched feedback without making external calls.
# Authentication comes from the router's default-deny floor.
# ---------------------------------------------------------------------------


class ParseFeedbackQueryRequest(BaseModel):
    """A raw okta-one GET /langgraph/feedback payload, as returned by /api/okta-one/**.

    The browser must have already requested a `skills`-scoped query (the caller's owned
    skills, from GET /rbac/owned-skills) for a non-super-admin — this route does not
    re-derive or enforce which rows come back, only whether user_email survives, which
    it decides from the caller's own `Principal` rather than trusting anything in the
    body. See runFeedbackQuery in the observability feature for the two-call sequence.
    """

    result: Any = None
    scoped_to_skills: Optional[List[str]] = None


@router.post("/feedback/parse")
async def parse_feedback_query(
    body: ParseFeedbackQueryRequest,
    principal: Principal = Depends(_feedback_read_policy),
    db: AsyncSession = Depends(get_db),
):
    """Shape a browser-fetched okta-one feedback listing into the observability tab's response.

    The database policy is the role gate. When filter_by_owner is enabled, rows are scoped
    to skills where the caller meets that same policy's current minimum role.
    """
    result = body.result if isinstance(body.result, dict) else {}
    # okta-one's payload is untyped (Any) by the time it reaches here — a malformed
    # entry must not 500 the whole listing, so non-dict rows are dropped rather than
    # trusted to support .pop()/.keys() below.
    raw_rows = result.get("rows") or []
    rows: List[Dict[str, Any]] = [row for row in raw_rows if isinstance(row, dict)]

    # Feedback is filtered to the caller's qualifying skills server-side, not just by the
    # browser's own pre-filtered query
    # (see ParseFeedbackQueryRequest's docstring — the browser's `skills` param is a UX
    # optimization, not enforcement; a non-super-admin caller who omitted it would otherwise
    # get every skill's rows back with only user_email stripped). In UAT (filter_by_owner is
    # false) this is a no-op, matching today's behavior exactly.
    policy = await get_policy(db, StudioRbacResource.Feedback, StudioRbacAction.Read)
    if policy is not None and policy.filter_by_owner and not principal.is_super_admin:
        owned_names = set(
            await qualifying_skill_names_by_email(
                db, principal.email, policy.min_role, assumed_role=principal.assumed_role
            )
        )
        rows = [
            row for row in rows
            if owned_names.intersection(row.get("skills_used") or [])
        ]

    # user_email is only appropriate for super admins. user_id stays (not a readable identity on
    # its own) so a super admin escalation/lookup path can still trace a row if needed.
    if not principal.is_super_admin:
        for row in rows:
            row.pop("user_email", None)

    return {
        "columns": list(rows[0].keys()) if rows else [],
        "rows": rows,
        "count": len(rows),
        "truncated": bool(result.get("truncated")),
        "scopedToSkills": None if principal.is_super_admin else (body.scoped_to_skills or []),
    }


# ---------------------------------------------------------------------------
# Feedback submission — thumbs-up/down + "Report a problem?" (BTGAI-3415/3288)
#
# Persists to studio_feedback, a new Studio-owned table — deliberately not
# okta-one's own `feedback` table (middleware DB), which Studio does not hold
# a write connection to. See StudioFeedback's docstring in database.py.
# ---------------------------------------------------------------------------

_FeedbackCategory = Literal["inaccurate", "missing_content", "slow_or_buggy", "misrouted"]


class SourceDocEntry(BaseModel):
    """One {uri, title} citation, as already rendered to the browser alongside the
    message (api/src/app/api/v1/schemas.py's Source). Bounded so a buggy/malicious
    client can't persist an unbounded amount of freeform JSONB through this field."""

    uri: str = Field(..., max_length=2000)
    title: str = Field(default="", max_length=500)


class SubmitFeedbackRequest(BaseModel):
    thread_id: str
    message_id: str
    helpful: bool
    category: Optional[_FeedbackCategory] = None
    detail: Optional[str] = Field(default=None, max_length=4000)
    routed_skill_id: Optional[str] = None
    correct_skill_id: Optional[str] = None
    # Client-forwarded context (BTGAI-3294) — already visible to the browser when it
    # rendered the message, so there is nothing to leak by trusting these as-is.
    # run_id is deliberately NOT a field here — see _resolve_run_id; a client has no
    # legitimate way to know the LangGraph Platform run id, so it is always resolved
    # server-side rather than trusted from the request body.
    question: Optional[str] = Field(default=None, max_length=10000)
    answer: Optional[str] = Field(default=None, max_length=10000)
    source_docs: Optional[list[SourceDocEntry]] = Field(default=None, max_length=50)


async def _resolve_skill(db: AsyncSession, skill_id: uuid.UUID) -> Skill:
    result = await db.execute(select(Skill).where(Skill.skill_id == skill_id))
    skill_obj = result.scalar_one_or_none()
    if not skill_obj:
        raise HTTPException(status_code=404, detail=f"Skill {skill_id} not found")
    return skill_obj


async def _assert_owns_thread(thread_id: str, request: Request) -> None:
    """Raise unless the caller can access thread_id, per the BFF (the system of
    record for thread ownership). Feedback must not be writable for a thread the
    caller doesn't actually own, per the review finding on PR #835.

    Authenticates to the BFF via the caller's okta1_session cookie (see
    _extract_okta_one_session), NOT a bearer token: okta-one's bearer adapter
    pins `cid` to its own client_id and rejects any Studio-issued token
    outright — a bearer-token version of this check can never succeed, which
    is exactly how it broke before. The
    cookie is the same credential _run_eval_background/eval_rerun already use
    for a server-side BFF call (_bff_cookie_headers), and it reaches this
    request already: the generic /api/studio proxy relays it from the browser
    (apps/web/src/app/api/studio/[...path]/route.ts's buildForwardHeaders).
    """
    if not LANGGRAPH_EVAL_URL:
        raise HTTPException(status_code=500, detail="LANGGRAPH_EVAL_URL is not configured")
    okta_one_session = _extract_okta_one_session(request)
    if not okta_one_session:
        # Same signal run-routing/rerun use for "no okta-one session yet" —
        # fail fast with a clear message rather than a BFF call that can only 401.
        raise HTTPException(
            status_code=428,
            detail="Connect Okta One Agents before submitting feedback.",
        )
    try:
        # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                _bff_url(f"/threads/{thread_id}/history"),
                headers=_bff_cookie_headers(okta_one_session, _TRAFFIC_ORGANIC_TESTERS),
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to verify thread ownership: {str(e)}")
    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="Thread not found or inaccessible")
    if resp.status_code in (401, 403):
        raise HTTPException(status_code=resp.status_code, detail="Unauthorized: re-authenticate and retry")
    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"Failed to verify thread ownership: {resp.text[:200]}")


async def _resolve_run_id(
    request: Request, thread_id: str, message_id: str, okta_one_session: Optional[str]
) -> Optional[str]:
    """Best-effort lookup of the LangGraph run id for one message (BTGAI-3294).

    Calls the BFF's GET /threads/{thread_id}/messages/{message_id}/run-id, the same
    way _assert_owns_thread calls the BFF's thread-history endpoint: _bff_url(...) +
    _bff_cookie_headers(okta_one_session, ...), never a bearer token (Studio-issued
    bearer tokens are rejected by the BFF's bearer adapter in every environment).

    Must never block or fail feedback submission: any failure (missing session,
    network error, timeout, non-200, unparseable body) is logged and swallowed,
    returning None so the caller still inserts the feedback row with run_id=None.
    """
    if not LANGGRAPH_EVAL_URL or not okta_one_session:
        return None
    try:
        # A short timeout, deliberately much tighter than _assert_owns_thread's 30s:
        # that call is mandatory (the submission can't proceed without it) and already
        # bounds the worst case; this one is optional metadata, so stacking another 30s
        # on top of it would contradict "never block" in exactly the failure mode this
        # is meant to tolerate (BFF degradation/slowness).
        # nosemgrep: python.fastapi.net.tainted-fastapi-http-request-httpx
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.get(
                _bff_url(f"/threads/{thread_id}/messages/{message_id}/run-id"),
                headers=_bff_cookie_headers(okta_one_session, _TRAFFIC_ORGANIC_TESTERS),
            )
        if resp.status_code != 200:
            logger.warning(
                "feedback_run_id_lookup_failed",
                thread_id=thread_id,
                message_id=message_id,
                status_code=resp.status_code,
            )
            return None
        return resp.json().get("run_id")
    except Exception as exc:
        logger.warning(
            "feedback_run_id_lookup_error",
            thread_id=thread_id,
            message_id=message_id,
            error=str(exc),
        )
        return None


@router.post("/feedback")
async def submit_feedback(
    body: SubmitFeedbackRequest,
    request: Request,
    principal: Principal = Depends(_authenticated),
    db: AsyncSession = Depends(get_db),
):
    """Persist thumbs-up/down feedback on a Test-tab chat response.

    A thumbs-up carries no category (the popover never opens). A thumbs-down
    requires one of the four fixed categories; "misrouted" additionally
    requires a resolvable correct_skill_id. When a routed skill is available,
    the corrected skill must be different. submitted_by_email/user_id always
    come from the verified Principal, never from the request body — there is
    no such field on SubmitFeedbackRequest for a client to spoof. thread_id
    ownership is verified against the BFF before anything is written — see
    _assert_owns_thread.
    """
    thread_id = _validate_uuid(body.thread_id, "thread_id")
    await _assert_owns_thread(thread_id, request)
    okta_one_session = _extract_okta_one_session(request)

    if not body.helpful and body.category is None:
        raise HTTPException(status_code=400, detail="category is required for thumbs-down feedback")
    if body.helpful and body.category is not None:
        raise HTTPException(
            status_code=400, detail="category must be omitted for thumbs-up feedback"
        )

    # The routed id is retained even when the agent was deleted after the
    # response. Its display name is best-effort historical context.
    routed_skill_id: Optional[uuid.UUID] = None
    routed_skill_name: Optional[str] = None
    if body.routed_skill_id:
        routed_skill_id = _parse_uuid(body.routed_skill_id, "routed_skill_id")
        result = await db.execute(select(Skill).where(Skill.skill_id == routed_skill_id))
        routed_skill = result.scalar_one_or_none()
        if routed_skill:
            routed_skill_name = routed_skill.skill_name

    correct_skill_id: Optional[uuid.UUID] = None
    correct_skill_name: Optional[str] = None
    if body.category == "misrouted":
        if not body.correct_skill_id:
            raise HTTPException(
                status_code=400,
                detail="correct_skill_id is required when category is 'misrouted'",
            )
        correct_skill_id = _parse_uuid(body.correct_skill_id, "correct_skill_id")
        if correct_skill_id == routed_skill_id:
            raise HTTPException(
                status_code=400,
                detail="Expected agent must be different from the routed agent",
            )
        correct_skill = await _resolve_skill(db, correct_skill_id)
        correct_skill_name = correct_skill.skill_name

    # Best-effort; never blocks or fails this submission — see _resolve_run_id.
    run_id = await _resolve_run_id(request, thread_id, body.message_id, okta_one_session)

    row = StudioFeedback(
        thread_id=thread_id,
        message_id=body.message_id,
        helpful=body.helpful,
        category=body.category,
        detail=body.detail,
        routed_skill_id=routed_skill_id,
        routed_skill_name=routed_skill_name,
        correct_skill_id=correct_skill_id,
        correct_skill_name=correct_skill_name,
        submitted_by_email=principal.email,
        submitted_by_user_id=str(principal.user_id),
        question=body.question,
        answer=body.answer,
        source_docs=[doc.model_dump() for doc in body.source_docs] if body.source_docs else None,
        run_id=run_id,
        channel="studio",
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)

    return {"feedback_id": str(row.feedback_id), "created_at": row.created_at.isoformat()}


# ---------------------------------------------------------------------------
# Feedback listing — serve the observability Feedback tab from studio_feedback
# directly (BTGAI-3294), instead of parse_feedback_query's okta-one middleware
# round-trip. parse_feedback_query/ParseFeedbackQueryRequest and
# oktaOneApi.feedback()/OktaOneFeedbackQuery are left in place, unused, by
# explicit product decision — not deleted here.
# ---------------------------------------------------------------------------


class StudioFeedbackRow(BaseModel):
    feedback_id: str
    thread_id: str
    message_id: str
    helpful: bool
    category: Optional[str] = None
    detail: Optional[str] = None
    question: Optional[str] = None
    answer: Optional[str] = None
    source_docs: Optional[list[dict]] = None
    run_id: Optional[str] = None
    channel: Optional[str] = None
    routed_skill_id: Optional[str] = None
    routed_skill_name: Optional[str] = None
    correct_skill_id: Optional[str] = None
    correct_skill_name: Optional[str] = None
    submitted_by_email: Optional[str] = None
    submitted_by_user_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class StudioFeedbackListResponse(BaseModel):
    rows: list[StudioFeedbackRow]
    count: int


@router.get("/feedback", response_model=StudioFeedbackListResponse)
async def list_feedback(
    start_date: date,
    end_date: date,
    skills: Optional[list[str]] = Query(None),
    time_zone: Literal["UTC", "PT"] = "UTC",
    feedback_type: Optional[Literal["helpful", "not_helpful"]] = None,
    misrouted_skills: Optional[list[uuid.UUID]] = Query(None),
    limit: int = Query(1000, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(_feedback_read_policy),
    db: AsyncSession = Depends(get_db),
) -> StudioFeedbackListResponse:
    """List studio_feedback rows for the observability Feedback tab.

    Ownership and requested filters are applied in SQL before counting or paging.
    Authorized builders may see submitter identity because this internal view is
    restricted to feedback for coworker skills they manage. Dates are inclusive
    calendar days; PT uses America/Los_Angeles daylight-saving boundaries.
    """
    if start_date > end_date:
        raise HTTPException(status_code=400, detail="start_date must be on or before end_date")

    selected_zone = timezone.utc if time_zone == "UTC" else ZoneInfo("America/Los_Angeles")
    start_at = datetime.combine(start_date, datetime.min.time(), tzinfo=selected_zone).astimezone(
        timezone.utc
    )
    end_at = datetime.combine(
        end_date + timedelta(days=1), datetime.min.time(), tzinfo=selected_zone
    ).astimezone(timezone.utc)
    filters = [
        StudioFeedback.created_at >= start_at,
        StudioFeedback.created_at < end_at,
    ]

    policy = await get_policy(db, StudioRbacResource.Feedback, StudioRbacAction.Read)
    if policy is not None and policy.filter_by_owner and not principal.is_super_admin:
        owned_ids = await qualifying_skill_ids(
            db, principal.user_id, policy.min_role, assumed_role=principal.assumed_role
        )
        filters.append(
            StudioFeedback.routed_skill_id.in_([uuid.UUID(value) for value in owned_ids])
        )

    if skills:
        filters.append(StudioFeedback.routed_skill_name.in_(skills))
    if feedback_type:
        filters.append(StudioFeedback.helpful.is_(feedback_type == "helpful"))
    if misrouted_skills:
        filters.extend(
            [
                StudioFeedback.category == "misrouted",
                StudioFeedback.correct_skill_id.in_(misrouted_skills),
            ]
        )

    count_query = select(func.count()).select_from(StudioFeedback).where(*filters)
    # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
    count_result = await db.execute(count_query)
    total_count = count_result.scalar_one()

    query = (
        select(StudioFeedback)
        .where(*filters)
        # feedback_id as a tie-breaker: created_at alone isn't unique (its server
        # default has only microsecond resolution, and rows written in the same
        # request/transaction can share a value), so without a second key Postgres
        # is free to reorder ties between the limit/offset pages below, letting the
        # frontend's paginated scan duplicate or skip rows.
        .order_by(StudioFeedback.created_at.desc(), StudioFeedback.feedback_id.desc())
    )

    query = query.limit(limit).offset(offset)
    # False positive: filter values flow into SQLAlchemy ORM .in_(...) expressions,
    # SQLAlchemy's ORM query-building API, which always parameter-binds — never raw-SQL
    # string-interpolated. Same reasoning as _acquire_dataset_lock's db.execute(stmt) above
    # (already triaged on PR #815); the finding's sink is this db.execute(query) call, not
    # the .in_(...) construction itself.
    # nosemgrep: python.fastapi.db.generic-sql-fastapi.generic-sql-fastapi
    result = await db.execute(query)
    feedback_rows = result.scalars().all()

    rows = [
        StudioFeedbackRow(
            feedback_id=str(row.feedback_id),
            thread_id=row.thread_id,
            message_id=row.message_id,
            helpful=row.helpful,
            category=row.category,
            detail=row.detail,
            question=row.question,
            answer=row.answer,
            source_docs=row.source_docs,
            run_id=row.run_id,
            channel=row.channel,
            routed_skill_id=str(row.routed_skill_id) if row.routed_skill_id else None,
            routed_skill_name=row.routed_skill_name,
            correct_skill_id=str(row.correct_skill_id) if row.correct_skill_id else None,
            correct_skill_name=row.correct_skill_name,
            submitted_by_email=row.submitted_by_email,
            submitted_by_user_id=row.submitted_by_user_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in feedback_rows
    ]
    return StudioFeedbackListResponse(rows=rows, count=total_count)
