"""Where an eval run's per-question results are read from (BTGAI-3366).

A run's results used to live only in ``eval_jobs.results`` (JSONB), rewritten as the run went. Runs
on the queue pipeline keep them in S3, compacted into one ``results.json.gz`` when the run ends. This
is the one place that knows both, so the status, detailed-results and download endpoints cannot
drift apart: a run with a ``results_key`` reads from S3, every older run reads the JSONB it always had.

A finished run never changes, so its parsed results are kept in a small in-process cache. A run that
is still going is never cached.
"""
from collections import OrderedDict
from typing import Any, Dict, List, Optional

import eval_storage
from observability import get_logger
from optional_columns import loaded_value

logger = get_logger(__name__)

# Terminal states: the results of a run in one of these will not change again.
FINAL_STATUSES = frozenset({"completed", "error", "cancelled"})
_CACHE_SIZE = 16

_cache: "OrderedDict[str, List[dict]]" = OrderedDict()


def _remember(eval_id: str, rows: List[dict]) -> None:
    _cache[eval_id] = rows
    _cache.move_to_end(eval_id)
    while len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)


def clear_cache() -> None:
    _cache.clear()


async def load_results(job: Any) -> List[dict]:
    """Every result row of ``job`` (an ``EvalJob`` row), whichever store holds them.

    A run with an S3 archive whose object cannot be read raises: an unreadable store must not look
    like a run with no results.
    """
    key: Optional[str] = loaded_value(job, "results_key")
    if not key:
        return list(job.results or [])
    eval_id = str(job.eval_id)

    cached = _cache.get(eval_id)
    if cached is not None:
        _cache.move_to_end(eval_id)
        return cached

    rows = await eval_storage.get_gzip_json(key)
    if rows is None:
        # The archive is written before the key is recorded, so a key with no object means the
        # object expired (the bucket's lifecycle rule) or was never written. Say so, then show
        # whatever the row itself still has.
        logger.warning("eval_results_archive_missing", eval_id=eval_id, key=key)
        return list(job.results or [])
    if not isinstance(rows, list):
        raise ValueError(f"results archive for {eval_id} is not a list")
    if job.status in FINAL_STATUSES:
        _remember(eval_id, rows)
    return rows


async def archive_results(
    prefix: str, rows: List[dict], metadata: Dict[str, str], *, attempt: Optional[str] = None
) -> str:
    """Write a compacted archive for a run; returns its key.

    With ``attempt``, the archive gets its own name. Two finalizers (the last worker and a sweeper,
    say) then never overwrite each other: each writes its own, and only the one whose database
    update wins has its key recorded, so the stored scores and the archive always match.
    """
    key = eval_storage.results_archive_key(prefix)
    if attempt:
        key = key.replace("results.json.gz", f"results-{attempt}.json.gz")
    await eval_storage.put_gzip_json(key, rows, metadata)
    return key
