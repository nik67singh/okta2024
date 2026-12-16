"""Function backport inserted into open_webui.tasks at image build time.

Globals intentionally resolve in the upstream task module.
"""

# ruff: noqa: F821 -- these functions are inserted into open_webui.tasks.


def local_task_counts() -> dict[str, object]:
    return {
        "worker_pid": os.getpid(),
        "active_tasks": sum(not task.done() for task in tasks.values()),
        "retained_tasks": len(tasks),
        "response_streams": len(response_streams),
        "task_index_entries": sum(len(ids) for ids in item_tasks.values()),
        **lifecycle.stats(),
        "cleanup_failures": lifecycle.COUNTERS["cleanup_failures"] + _cleanup_failures,
    }


def report_cleanup_failure(error: Exception):
    global _last_cleanup_warning, _cleanup_failures
    _cleanup_failures += 1
    now = time.monotonic()
    if now - _last_cleanup_warning >= 60:
        _cleanup_log.warning(
            "OPENWEBUI_TASK_CLEANUP_FAILURE error_type=%s failures=%d counts=%s",
            type(error).__name__,
            _cleanup_failures,
            local_task_counts(),
        )
        _last_cleanup_warning = now


async def cleanup_task(redis, task_id: str, id=None):
    """
    Remove a completed or canceled task from the global `tasks` dictionary.
    """
    tasks.pop(task_id, None)  # Remove the task if it exists
    response_streams.pop(task_id, None)

    # Include entries left by versions that indexed tasks with no chat ID.
    for item_id in {id, None, ""}:
        if task_id in item_tasks.get(item_id, []):
            item_tasks[item_id].remove(task_id)
            if not item_tasks[item_id]:
                item_tasks.pop(item_id, None)

    if redis:
        try:
            async with asyncio.timeout(5):
                await redis_cleanup_task(redis, task_id, id)
        except (RedisError, OSError, TimeoutError) as error:
            report_cleanup_failure(error)


async def create_task(redis, coroutine, id=None, task_id=None):
    """
    Create a new asyncio task and add it to the global task dictionary.
    """
    task_id = task_id or str(uuid4())  # Generate a unique ID for the task
    task = asyncio.create_task(coroutine)  # Create the task

    # Add a done callback for cleanup
    def completed(t):
        if not t.cancelled() and t.exception() is not None:
            lifecycle.report_background_failure("application", t.exception())
        lifecycle.spawn(cleanup_task(redis, task_id, id), "task_cleanup")

    task.add_done_callback(completed)
    tasks[task_id] = task

    # If an ID is provided, associate the task with that ID
    if id:
        if item_tasks.get(id):
            item_tasks[id].append(task_id)
        else:
            item_tasks[id] = [task_id]

    if redis:
        await redis_save_task(redis, task_id, id)
        # A fast task may finish while registration waits for Redis.
        if task.done():
            await cleanup_task(redis, task_id, id)

    return task_id, task


async def clear_response_stream(redis, task_id: str | None):
    if not task_id:
        return
    response_streams.pop(task_id, None)
    if redis:
        try:
            async with asyncio.timeout(5):
                await redis.hdel(REDIS_RESPONSE_STREAMS_KEY, task_id)
        except (RedisError, OSError, TimeoutError) as error:
            report_cleanup_failure(error)


async def stop_task(redis, task_id: str):
    """
    Cancel a running task and remove it from the global task list.
    """
    local_task = tasks.pop(task_id, None)
    response_streams.pop(task_id, None)
    for item_id, ids in list(item_tasks.items()):
        if task_id in ids:
            ids.remove(task_id)
            if not ids:
                item_tasks.pop(item_id, None)
    if local_task:
        local_task.cancel()

    if redis:

        async def remote_stop():
            item_id = await redis.hget(REDIS_TASKS_KEY, task_id)
            await redis_send_command(redis, {"action": "stop", "task_id": task_id})
            await redis_cleanup_task(redis, task_id, item_id or None)

        if not await lifecycle.bounded_cleanup(remote_stop(), "redis_cancellation"):
            return {
                "status": False,
                "partial": True,
                "message": "Local cancellation requested; remote cleanup failed.",
            }
    if local_task:
        done, _ = await asyncio.wait({local_task}, timeout=5)
        if not done:
            lifecycle.report_cleanup_failure("task_cancellation", "TimeoutError")
            lifecycle.report_pending_cancellation(local_task)
            return {
                "status": False,
                "partial": True,
                "message": "Cancellation cleanup exceeded deadline.",
            }
    return {"status": bool(local_task or redis), "message": "Cancellation processed."}


async def stop_item_tasks(redis, item_id: str):
    try:
        async with asyncio.timeout(5):
            task_ids = await list_task_ids_by_item_id(redis, item_id)
    except (RedisError, OSError, TimeoutError) as error:
        report_cleanup_failure(error)
        return {"status": False, "partial": True, "message": "Task enumeration failed."}
    failed = 0
    for task_id in list(task_ids):
        result = await stop_task(redis, task_id)
        failed += bool(result.get("partial"))
    if failed:
        return {
            "status": False,
            "partial": True,
            "failed_tasks": failed,
            "message": "Some task cancellations or cleanup operations failed.",
        }
    return {"status": True, "message": "All item tasks stopped."}
