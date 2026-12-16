"""LangSmith annotation queue utilities for eval pipelines.

Provides helpers to push failing eval runs into a LangSmith annotation queue
for human review. Decoupled from test logic so it can be used as a post-run
hook or reporting step.
"""

from __future__ import annotations

import logging
import time

from langsmith import Client

logger = logging.getLogger(__name__)


def wait_for_runs(
    client: Client,
    run_ids: list[str],
    timeout: int = 30,
    poll_interval: float = 2,
) -> None:
    """Poll until all runs are available server-side.

    After client.evaluate(), runs may still be ingesting asynchronously.
    The annotation queue API returns 404 if the runs aren't persisted yet.
    """
    pending = set(str(r) for r in run_ids)
    deadline = time.time() + timeout
    while pending and time.time() < deadline:
        still_pending = set()
        for rid in pending:
            try:
                client.read_run(rid)
            except Exception:
                still_pending.add(rid)
        pending = still_pending
        if pending:
            time.sleep(poll_interval)
    if pending:
        logger.warning("%d run(s) not available after %ds", len(pending), timeout)


def get_or_create_annotation_queue(client: Client, name: str):
    """Return an existing annotation queue by name, or create a new one."""
    queues = list(client.list_annotation_queues(name=name, limit=1))
    if queues:
        return queues[0]
    return client.create_annotation_queue(
        name=name,
        description="Automatically populated with eval runs that scored below threshold.",
    )


def push_failing_runs_to_queue(
    client: Client,
    run_ids: list[str],
    queue_name: str = "Low Accuracy Reviews",
) -> None:
    """Push failing run IDs to a LangSmith annotation queue for human review.

    Waits for runs to be available before adding to the queue.
    No-op if run_ids is empty.
    """
    if not run_ids:
        return

    client.flush()
    wait_for_runs(client, run_ids)
    queue = get_or_create_annotation_queue(client, queue_name)
    client.add_runs_to_annotation_queue(queue_id=queue.id, run_ids=run_ids)
    logger.info(
        "Added %d failing run(s) to annotation queue '%s'",
        len(run_ids), queue_name,
    )
