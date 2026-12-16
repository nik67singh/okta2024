"""Bound worker-owned background work and direct-completion event buffers."""

import asyncio
from collections import Counter, deque
import gc
import json
import logging
import os
from pathlib import Path
import sys
import time
from types import CoroutineType

log = logging.getLogger("open_webui.lifecycle")
log.setLevel(logging.WARNING)
# Upstream's Loguru sink filters WARNING even when this logger enables it.
# These sanitized operational records need a dedicated sink at production ERROR.
if not any(handler.get_name() == "openwebui-recovery" for handler in log.handlers):
    diagnostic_handler = logging.StreamHandler(sys.stdout)
    diagnostic_handler.set_name("openwebui-recovery")
    diagnostic_handler.setLevel(logging.WARNING)
    log.addHandler(diagnostic_handler)
log.propagate = False
BACKGROUND = set()
CHANNELS = {}
COUNTERS = Counter()
QUEUED_BYTES = 0
EVENT_LIMIT = 256
CHANNEL_BYTE_LIMIT = 4 * 1024 * 1024
WORKER_BYTE_LIMIT = 256 * 1024 * 1024
CLEANUP_SECONDS = 5
LOOP_LAG = 0.0
PROVIDER_CODE_PATHS = {
    "aiohttp/client.py",
    "aiohttp/client_reqrep.py",
    "aiohttp/connector.py",
    "aiohttp/streams.py",
    "aiohttp/helpers.py",
    "aiohttp/resolver.py",
    "aiohttp/tracing.py",
}


def report_background_failure(name, error):
    COUNTERS["background_failures"] += 1
    log.warning(
        "OPENWEBUI_BACKGROUND_FAILURE name=%s error_type=%s", name, type(error).__name__
    )


def report_cleanup_failure(name, error_type):
    COUNTERS["cleanup_failures"] += 1
    log.warning("OPENWEBUI_CLEANUP_FAILURE name=%s error_type=%s", name, error_type)


def report_pending_cancellation(task):
    # Read code locations only: never locals, arguments, exceptions or payloads.
    pending = task.get_coro()
    locations = []
    for _ in range(24):
        if pending is None:
            break
        # aiohttp.__await__ returns CPython's opaque coroutine iterator. Follow
        # only its coroutine reference, never frame locals or payload objects.
        if (
            type(pending).__module__ == "builtins"
            and type(pending).__name__ == "coroutine_wrapper"
        ):
            pending = next(
                (item for item in gc.get_referents(pending)
                 if type(item) is CoroutineType),
                None,
            )
            continue
        code = getattr(pending, "cr_code", None) or getattr(pending, "gi_code", None)
        if code is not None:
            filename = code.co_filename
            relative = filename.split("/open_webui/", 1)[-1]
            provider_relative = filename.split("/site-packages/", 1)[-1]
            if provider_relative in PROVIDER_CODE_PATHS:
                relative = provider_relative
            if relative in {
                "main.py",
                "tasks.py",
                "utils/middleware.py",
                "utils/chat.py",
                "utils/session_pool.py",
                "routers/openai.py",
                "socket/main.py",
            } or relative in PROVIDER_CODE_PATHS:
                frame = getattr(pending, "cr_frame", None) or getattr(
                    pending, "gi_frame", None
                )
                locations.append(
                    relative
                    + ":"
                    + str(frame.f_lineno if frame is not None else code.co_firstlineno)
                )
            else:
                locations.append("dependency")
        pending = getattr(pending, "cr_await", None) or getattr(
            pending, "gi_yieldfrom", None
        )
    log.warning(
        "OPENWEBUI_CANCELLATION_PENDING cancel_requests=%d done=%s locations=%s",
        task.cancelling(),
        task.done(),
        json.dumps(locations),
    )


def spawn(coroutine, name):
    task = asyncio.create_task(coroutine, name=name)
    BACKGROUND.add(task)

    def done(completed):
        BACKGROUND.discard(completed)
        if not completed.cancelled() and completed.exception() is not None:
            report_background_failure(name, completed.exception())

    task.add_done_callback(done)
    return task


async def bounded_cleanup(coroutine, name):
    task = spawn(coroutine, name)
    try:
        done, _ = await asyncio.wait({task}, timeout=CLEANUP_SECONDS)
        if not done:
            task.cancel()
            report_cleanup_failure(name, "TimeoutError")
            return False
        if task.cancelled() or task.exception() is not None:
            report_cleanup_failure(
                name,
                "CancelledError"
                if task.cancelled()
                else type(task.exception()).__name__,
            )
            return False
        return True
    except asyncio.CancelledError:
        task.cancel()
        report_cleanup_failure(name, "CancelledError")
        raise


class EventBuffer:
    """Nonblocking byte-accounted queue with terminal state outside its buffer."""

    def __init__(self, channel, deadline):
        self.channel = channel
        self.items = deque()
        self.bytes = 0
        self.ready = asyncio.Event()
        self.terminal = None
        self.closed = False
        self.timer = asyncio.get_running_loop().call_later(
            deadline, self.fail, "Direct completion deadline exceeded"
        )
        CHANNELS[channel] = self

    def _clear(self):
        global QUEUED_BYTES
        QUEUED_BYTES -= self.bytes
        self.bytes = 0
        self.items.clear()

    def close(self):
        self._clear()
        self.closed = True
        self.timer.cancel()
        if CHANNELS.get(self.channel) is self:
            del CHANNELS[self.channel]
        if self.terminal is None:
            self.terminal = {"done": True}
        self.ready.set()

    def fail(self, reason):
        self.terminal = {"error": {"message": reason, "type": "stream_terminated"}}
        COUNTERS["channel_failures"] += 1
        self.close()

    async def put(self, data):
        global QUEUED_BYTES
        if self.closed or self.terminal is not None:
            return
        if isinstance(data, dict) and (data.get("done") or data.get("error")):
            self.terminal = (
                {
                    "error": {
                        "message": "Direct completion failed",
                        "type": "stream_terminated",
                    }
                }
                if data.get("error")
                else {"done": True}
            )
            self.ready.set()
            return
        raw = json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode()
        size = len(raw)
        if (
            len(self.items) >= EVENT_LIMIT
            or self.bytes + size > CHANNEL_BYTE_LIMIT
            or QUEUED_BYTES + size > WORKER_BYTE_LIMIT
        ):
            self.fail("Direct completion event buffer exceeded")
            return
        self.items.append(raw)
        self.bytes += size
        QUEUED_BYTES += size
        self.ready.set()

    async def get(self):
        global QUEUED_BYTES
        while True:
            if self.items:
                raw = self.items.popleft()
                self.bytes -= len(raw)
                QUEUED_BYTES -= len(raw)
                return json.loads(raw)
            if self.terminal is not None:
                terminal = self.terminal
                self.close()
                self.terminal = {"done": True}
                return terminal
            self.ready.clear()
            await self.ready.wait()


def release_channel(channel):
    queue = CHANNELS.pop(channel, None)
    if queue is not None:
        queue.close()


def disconnect_channels(sid):
    for channel, queue in list(CHANNELS.items()):
        if channel.split(":")[1] == sid:
            queue.fail("Direct completion socket disconnected")


def _number(path):
    try:
        value = Path(path).read_text().strip()
        return None if value == "max" else int(value)
    except (OSError, ValueError):
        return None


def stats():
    rss = threads = fds = None
    try:
        fields = dict(
            line.split(":", 1)
            for line in Path("/proc/self/status").read_text().splitlines()
        )
        rss = int(fields["VmRSS"].split()[0]) * 1024
        threads = int(fields["Threads"])
        fds = len(os.listdir("/proc/self/fd"))
    except (OSError, KeyError, ValueError):
        pass  # Null means unavailable, not zero usage, on non-Linux hosts.
    return {
        "rss_bytes": rss,
        "cgroup_usage_bytes": _number("/sys/fs/cgroup/memory.current"),
        "cgroup_limit_bytes": _number("/sys/fs/cgroup/memory.max"),
        "threads": threads,
        "file_descriptors": fds,
        "background_tasks": dict(Counter(task.get_name() for task in BACKGROUND)),
        "event_channels": len(CHANNELS),
        "queued_bytes": QUEUED_BYTES,
        "queued_events": sum(len(queue.items) for queue in CHANNELS.values()),
        "cleanup_failures": COUNTERS["cleanup_failures"],
        "background_failures": COUNTERS["background_failures"],
        "channel_failures": COUNTERS["channel_failures"],
        "event_loop_lag_seconds": LOOP_LAG,
    }


async def telemetry(task_counts):
    global LOOP_LAG
    while True:
        due = time.monotonic() + 60
        await asyncio.sleep(60)
        LOOP_LAG = max(0, time.monotonic() - due)
        log.warning(
            "OPENWEBUI_LIFECYCLE_STATS %s", json.dumps(task_counts(), sort_keys=True)
        )
