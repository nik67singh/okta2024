"""Canary-only bounded allocation traces; never serialize object contents."""

import asyncio
import contextlib
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import tracemalloc

log = logging.getLogger("open_webui.lifecycle.memory_profile")
log.setLevel(logging.WARNING)
ARTIFACT_LIMIT = 256 * 1024 * 1024
CAPTURE_LIMIT = 64 * 1024 * 1024
SUMMARY_LIMIT = 1024 * 1024
HEADROOM = 1024 * 1024
WINDOW_SECONDS = 600


def artifact_size(path):
    stat = path.stat()
    return max(stat.st_size, stat.st_blocks * 512)


def cap_artifacts(directory, limit=ARTIFACT_LIMIT - HEADROOM):
    files = sorted(directory.glob("profile-*"), key=lambda path: path.stat().st_mtime)
    total = sum(artifact_size(path) for path in files)
    while files and (total > limit or len(files) > 64):
        path = files.pop(0)
        total -= artifact_size(path)
        path.unlink()


def reserve_capture(directory):
    cap_artifacts(directory, ARTIFACT_LIMIT - CAPTURE_LIMIT - SUMMARY_LIMIT - HEADROOM)


def copy_capture(chunks, path, limit):
    """Drain every record but never write a byte beyond the reserved budget."""
    import lz4.frame

    written = 0
    exceeded = False
    status = path.with_suffix(".status")
    # Memray reads LZ4 frames natively. Compress in the isolated writer so a
    # useful ten-minute trace need not retain every raw allocation event on disk.
    compressor = lz4.frame.LZ4FrameCompressor(
        block_size=lz4.frame.BLOCKSIZE_MAX64KB, auto_flush=True
    )
    with path.open("xb") as output:

        def write(data):
            nonlocal written, exceeded
            if written + len(data) > limit:
                exceeded = True
                output.close()
                path.unlink()
                status.write_text(json.dumps({"error": "CaptureLimitExceeded"}))
                return
            output.write(data)
            written += len(data)

        write(compressor.begin())
        for chunk in chunks:
            if not exceeded:
                write(compressor.compress(chunk))
        if not exceeded:
            write(compressor.flush())
    result = {"complete": not exceeded, "bytes": written}
    if exceeded:
        result["error"] = "CaptureLimitExceeded"
    status.write_text(json.dumps(result))


def capture_socket(port, path, limit):
    # A separate process keeps Memray's native writes from blocking on the
    # profiled interpreter's GIL while the consumer drains the socket.
    deadline = time.monotonic() + 10
    try:
        while True:
            try:
                client = socket.create_connection(("127.0.0.1", port), timeout=0.25)
                break
            except (ConnectionRefusedError, TimeoutError):
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        "Profiler connection deadline exceeded"
                    ) from None
                time.sleep(0.01)
        with client:
            client.settimeout(None)
            copy_capture(iter(lambda: client.recv(65536), b""), path, limit)
    except OSError as error:
        path.unlink(missing_ok=True)
        path.with_suffix(".status").write_text(
            json.dumps({"error": type(error).__name__})
        )
        raise SystemExit(1) from None


async def start_capture(path):
    import memray
    from open_webui import lifecycle

    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    capture = subprocess.Popen(
        [
            sys.executable,
            "-I",
            __file__,
            "--capture",
            str(port),
            str(path),
            str(CAPTURE_LIMIT),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    constructing = lifecycle.spawn(
        asyncio.to_thread(
            memray.Tracker,
            destination=memray.SocketDestination(port),
            native_traces=True,
        ),
        "memory_profile_connect",
    )
    try:
        tracker = await asyncio.wait_for(asyncio.shield(constructing), 5)
        return tracker, capture
    except BaseException:
        # Wake a constructor waiting in native accept before disposing of it.
        with contextlib.suppress(OSError):
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                pass
        capture.kill()
        await asyncio.to_thread(capture.wait, 5)
        raise


async def profile_windows():
    if os.getenv("OPENWEBUI_PROFILE_CANARY") != "true":
        raise RuntimeError("Allocation profiling requires an explicit canary")
    directory = Path(os.environ["OPENWEBUI_PROFILE_DIR"])
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    tracemalloc.start(16)
    try:
        while True:
            reserve_capture(directory)
            prefix = directory / f"profile-{os.getpid()}-{time.time_ns()}"
            path = prefix.with_suffix(".bin")
            status = path.with_suffix(".status")
            baseline = tracemalloc.take_snapshot()
            capture = None
            complete = False
            deadline = time.monotonic() + WINDOW_SECONDS
            try:
                tracker, capture = await start_capture(path)
                deadline = time.monotonic() + WINDOW_SECONDS
                with tracker:
                    while time.monotonic() < deadline:
                        await asyncio.sleep(min(0.25, deadline - time.monotonic()))
                        if status.exists() or capture.poll() is not None:
                            break
                await asyncio.to_thread(capture.wait, 5)
                result = json.loads(status.read_text())
                if result.get("error") == "CaptureLimitExceeded":
                    log.warning(
                        "OPENWEBUI_PROFILE_WINDOW_INCOMPLETE reason=artifact_limit"
                    )
                elif (
                    capture.returncode
                    or not result.get("complete")
                    or time.monotonic() < deadline
                ):
                    path.unlink(missing_ok=True)
                    raise RuntimeError(
                        "Native allocation capture ended before its deadline"
                    )
                else:
                    snapshot = tracemalloc.take_snapshot()
                    stacks = [
                        {
                            "bytes": item.size_diff,
                            "allocations": item.count_diff,
                            "stack": [
                                f"{frame.filename}:{frame.lineno}"
                                for frame in item.traceback
                            ],
                        }
                        for item in snapshot.compare_to(baseline, "traceback")[:100]
                    ]
                    encoded = json.dumps(stacks).encode()
                    while len(encoded) > SUMMARY_LIMIT:
                        stacks.pop()
                        encoded = json.dumps(stacks).encode()
                    prefix.with_suffix(".json").write_bytes(encoded)
                    del snapshot
                    complete = True
                    log.warning("OPENWEBUI_PROFILE_WINDOW_COMPLETE pid=%d", os.getpid())
            finally:
                if capture is not None and capture.poll() is None:
                    capture.kill()
                    await asyncio.to_thread(capture.wait, 5)
                if not complete:
                    path.unlink(missing_ok=True)
                    prefix.with_suffix(".json").unlink(missing_ok=True)
                status.unlink(missing_ok=True)
                del baseline
                cap_artifacts(directory)
            # An oversized trace is a failed window, not a rapid-retry loop.
            await asyncio.sleep(max(0, deadline - time.monotonic()))
    finally:
        tracemalloc.stop()


if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] != "--capture":
        raise SystemExit("Expected internal profiler capture arguments")
    capture_socket(int(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
