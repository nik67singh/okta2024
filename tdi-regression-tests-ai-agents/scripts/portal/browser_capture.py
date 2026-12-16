"""pytest plugin: Playwright traces, videos and a live view for the TDI portal.

Loaded with `-p browser_capture` (PYTHONPATH=scripts/portal) by
run-selected-tests.yml and local_runner.py only. The suites create their own
browsers (no pytest-playwright fixtures), so pytest-playwright's
--tracing/--video options don't reach them. This hooks Playwright's internal
layer (playwright._impl), which the sync and async APIs and Browser.new_page
all go through, so every suite is covered without changing its conftest, and
a conftest's own Browser.close wrapper (screenshots, thread ids) still runs
first. A context shared by several tests (a module-scoped page) is followed
test by test: its trace is cut into one chunk per test.

PORTAL_TRACE=1 (the portal's "Trace + video of failed tests"): each context
records a trace (screenshots, DOM snapshots, sources) and a video. When the
test that owns the context fails, both are kept and uploaded:

    s3://<bucket>/_portal/runs/<run id>/traces/<name>.zip
    s3://<bucket>/_portal/runs/<run id>/videos/<name>.webm
    s3://<bucket>/_portal/runs/<run id>/artifacts.json   {node id: {"trace", "video"}}

A passing test's are thrown away. PORTAL_TRACE=all keeps every test's. A
context is often closed inside the test body, before its outcome is known, so
each one's files are held until the test's last report and decided then.
The portal opens a trace in Playwright's own trace viewer, which it hosts.

PORTAL_LIVE=1 (the portal's "Live view"): about every LIVE_EVERY_S seconds,
the newest page under test is screenshotted (JPEG, CSS pixels) and uploaded to
_portal/runs/<run id>/live.jpg, with the test's node id and the page's URL as
object metadata, so the portal can show what the browser is doing while it
runs. Async API only (the sync API can't be driven from a second task).

With pytest-xdist, each worker writes its own files (artifacts.<worker>.json,
page_state.<worker>.json) so no worker overwrites another's; the portal and
local_runner.py merge them.

A copy of everything is also written to reports/portal_capture/ for the job's
artifact. Nothing here ever fails a test: errors are printed once and skipped.
"""

import json
import os
import queue
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

import pytest

TRACE = os.environ.get("PORTAL_TRACE", "").strip().lower()
# PORTAL_PAGE_STATE=1 (laptop runs): when a test fails, what its page showed
# (URL, title, accessibility tree) goes to <capture dir>/page_state.json, for
# the portal's fixer: a locator timeout alone doesn't say what's on the page.
PAGE_STATE = os.environ.get("PORTAL_PAGE_STATE", "").strip() == "1"
MAX_ARIA_CHARS = 20000
LIVE = os.environ.get("PORTAL_LIVE", "").strip() == "1"
RUN_ID = os.environ.get("GITHUB_RUN_ID", "local")
BUCKET = os.environ.get("S3_REPORT_BUCKET", "")
PREFIX = f"_portal/runs/{RUN_ID}"
OUT = Path(os.environ.get("PORTAL_CAPTURE_DIR") or "reports/portal_capture")
LIVE_EVERY_S = 2.0
LIVE_QUALITY = 55
MAX_UPLOAD_BYTES = 200 * 1024 * 1024
# "gw0", "gw1" … under xdist; "" in a single process.
WORKER = os.environ.get("PYTEST_XDIST_WORKER", "")
SUFFIX = f".{WORKER}" if WORKER else ""

_TMP = Path(tempfile.mkdtemp(prefix="pw-trace-"))
_state = {"open": set(), "test": "", "outcomes": {}, "artifacts": {}, "warned": set(), "pending": {}}
_lock = threading.Lock()


def _warn(what: str, e: Exception) -> None:
    if what not in _state["warned"]:
        _state["warned"].add(what)
        print(f"\n⚠️  portal capture: {what} failed ({type(e).__name__}: {str(e)[:120]}); the tests go on.")


def _safe(nodeid: str) -> str:
    """A file name from a node id: readable, unique enough, no path parts."""
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", nodeid.split("/", 2)[-1]).strip("_")[:150]
    return f"{name}_{abs(hash(nodeid)) % 10**8:08d}"


# ---- uploading (one background thread, so a test never waits on S3) ----

_uploads: "queue.Queue[tuple]" = queue.Queue()
_live_slot: "queue.Queue[tuple]" = queue.Queue(maxsize=1)
_client = None


def _s3():
    global _client
    if _client is None:
        import boto3
        session = boto3.session.Session(profile_name=os.environ.get("AWS_PROFILE") or None,
                                        region_name=os.environ.get("AWS_REGION", "us-west-2"))
        _client = session.client("s3")
    return _client


def _uploader():
    while True:
        try:
            key, body, content_type, meta = _live_slot.get(timeout=0.5)
        except queue.Empty:
            try:
                key, body, content_type, meta = _uploads.get_nowait()
            except queue.Empty:
                continue
        if key is None:
            return  # queued after every pending upload, so nothing is left behind
        if not BUCKET or RUN_ID == "local":
            continue
        try:
            data = body.read_bytes() if isinstance(body, Path) else body
            if len(data) <= MAX_UPLOAD_BYTES:
                _s3().put_object(Bucket=BUCKET, Key=key, Body=data, ContentType=content_type,
                                 CacheControl="no-cache", Metadata=meta or {})
        except Exception as e:  # noqa: BLE001 - never fail the run
            _warn("upload", e)


_thread = threading.Thread(target=_uploader, name="portal-capture-upload", daemon=True)


def _flush(timeout: float = 60.0) -> None:
    """At the end of the session: queue the stop marker after everything
    pending, then wait (bounded) for the uploader to finish the last upload
    it has taken, not just for the queue to look empty."""
    _uploads.put((None, None, None, None))
    if _thread.is_alive():
        _thread.join(timeout)


def _record(nodeid: str, kind: str, path: Path, content_type: str) -> None:
    key = f"{PREFIX}/{kind}s/{path.name}"
    with _lock:
        _state["artifacts"].setdefault(nodeid, {})[kind] = key
        manifest = json.dumps(_state["artifacts"], separators=(",", ":")).encode()
    _uploads.put((key, path, content_type, None))
    _uploads.put((f"{PREFIX}/artifacts{SUFFIX}.json", manifest, "application/json", None))
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"artifacts{SUFFIX}.json").write_bytes(manifest)
    except OSError:
        pass


# ---- per context ----

def _keep(nodeid: str) -> bool:
    return TRACE == "all" or _state["outcomes"].get(nodeid) == "failed"


class _Capture:
    """What was started on one browser context, and how to finish it."""

    def __init__(self, nodeid: str, video: bool = True):
        self.nodeid = nodeid
        self.chunk_test = ""   # the test the current trace chunk belongs to
        self.video_dir = Path(tempfile.mkdtemp(prefix="pw-video-")) if TRACE and video else None
        self.live_task = None
        self.closed = False

    @classmethod
    def chunk(cls, nodeid: str) -> "_Capture":
        """A capture for one finished chunk of a shared context: a trace, no video."""
        return cls(nodeid, video=False)

    def context_kwargs(self, kwargs: dict, impl: bool = False) -> dict:
        """Add video recording to new_context's arguments. playwright._impl
        takes them camelCase (recordVideoDir), the public API snake_case."""
        vd, vs, vp = ("recordVideoDir", "recordVideoSize", "viewport") if impl else ("record_video_dir", "record_video_size", "viewport")
        if self.video_dir and vd not in kwargs:
            size = kwargs.get(vp) if isinstance(kwargs.get(vp), dict) else None
            kwargs = {**kwargs, vd: str(self.video_dir)}
            if size and vs not in kwargs:
                kwargs[vs] = size
        return kwargs

    def trace_path(self) -> Path:
        # Held in a temp folder until the outcome is known (settle moves it).
        n = sum(len(v) for v in _state["pending"].values())
        return _TMP / f"{_safe(self.nodeid)}{f'_{n}' if n else ''}.zip"

    def finish_files(self, trace_saved: Path | None):
        """Hold this context's files until the test's outcome is known."""
        with _lock:
            _state["pending"].setdefault(self.nodeid, []).append((self, trace_saved))
        if self.nodeid not in _state["open"]:
            _decide(self.nodeid)  # its test has already finished

    def settle(self, trace_saved: Path | None, keep: bool):
        if trace_saved is not None and trace_saved.exists():
            if keep:
                dest = OUT / "traces" / trace_saved.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(trace_saved), dest)
                _record(self.nodeid, "trace", dest, "application/zip")
            else:
                trace_saved.unlink(missing_ok=True)
        if self.video_dir and self.video_dir.exists():
            videos = sorted(self.video_dir.glob("*.webm"), key=lambda p: p.stat().st_size, reverse=True)
            if keep and videos:
                dest = OUT / "videos" / f"{_safe(self.nodeid)}.webm"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(videos[0]), dest)
                _record(self.nodeid, "video", dest, "video/webm")
            shutil.rmtree(self.video_dir, ignore_errors=True)


def _decide(nodeid: str) -> None:
    with _lock:
        held = _state["pending"].pop(nodeid, [])
    keep = _keep(nodeid)
    for cap, trace in held:
        try:
            cap.settle(trace, keep)
        except Exception as e:  # noqa: BLE001
            _warn("keeping a trace", e)


def _patch():
    """Hook playwright._impl: Browser.new_context (new_page uses it too),
    BrowserContext.close and Browser.close. The public sync and async APIs
    both call these, and a conftest that wraps the public Browser.close keeps
    running before this."""
    try:
        from playwright._impl._browser import Browser
        from playwright._impl._browser_context import BrowserContext
    except ImportError:
        return
    import asyncio

    original_new, original_close, original_browser_close = Browser.new_context, BrowserContext.close, Browser.close

    async def new_context(self, *args, **kwargs):
        cap = _Capture(_state["test"])
        ctx = await original_new(self, *args, **cap.context_kwargs(kwargs, impl=True))
        ctx._portal_capture = cap
        _live_contexts.append(ctx)
        if TRACE:
            try:
                await ctx.tracing.start(screenshots=True, snapshots=True, sources=True)
                await ctx.tracing.start_chunk(title=cap.nodeid or None)
                cap.chunk_test = cap.nodeid
            except Exception as e:  # noqa: BLE001
                _warn("starting a trace", e)
        if LIVE and BUCKET and not _is_sync(ctx):
            cap.live_task = asyncio.get_running_loop().create_task(_live_loop(ctx, cap))
        return ctx

    async def finish(ctx):
        cap = getattr(ctx, "_portal_capture", None)
        if cap is None or cap.closed:
            return None
        if PAGE_STATE and _state["outcomes"].get(cap.nodeid) == "failed" and not getattr(cap, "page_saved", False):
            await _save_page_state(ctx, cap.nodeid)
        cap.closed = True
        if ctx in _live_contexts:
            _live_contexts.remove(ctx)
        if cap.live_task is not None:
            cap.live_task.cancel()
        saved = None
        if TRACE and cap.chunk_test:
            try:
                saved = cap.trace_path()
                await ctx.tracing.stop_chunk(path=str(saved))
                await ctx.tracing.stop()
            except Exception as e:  # noqa: BLE001
                _warn("saving a trace", e)
                saved = None
        return cap, saved

    async def close(self, *args, **kwargs):
        done = await finish(self)
        result = await original_close(self, *args, **kwargs)
        if done:
            done[0].finish_files(done[1])  # the video file is complete once the context has closed
        return result

    async def browser_close(self, *args, **kwargs):
        # Closing the browser closes its contexts without context.close():
        # finish them first, so their trace and video are kept.
        for ctx in list(self.contexts):
            try:
                await ctx.close()
            except Exception:  # noqa: BLE001
                pass
        return await original_browser_close(self, *args, **kwargs)

    Browser.new_context, BrowserContext.close, Browser.close = new_context, close, browser_close


def _is_sync(ctx) -> bool:
    return bool(getattr(getattr(ctx, "_connection", None), "_is_sync", False))


async def _next_test(ctx, nodeid: str) -> None:
    """A context outliving its test (module-scoped page): close the previous
    test's trace chunk, attributed to it, and start one for the next."""
    cap = getattr(ctx, "_portal_capture", None)
    if cap is None or cap.closed or cap.nodeid == nodeid:
        return
    if TRACE and cap.chunk_test:
        try:
            saved = cap.trace_path()
            await ctx.tracing.stop_chunk(path=str(saved))
            prev = _Capture.chunk(cap.chunk_test)
            prev.finish_files(saved)
            await ctx.tracing.start_chunk(title=nodeid)
            cap.chunk_test = nodeid
        except Exception as e:  # noqa: BLE001
            _warn("splitting a shared trace", e)
    cap.nodeid = nodeid


async def _save_page_state(ctx, nodeid: str) -> None:
    pages = [p for p in ctx.pages if not p.is_closed()]
    if not pages:
        return
    page = pages[-1]
    state = {"url": page.url[:1000]}
    try:
        # A moment for a page still loading (a SPA after domcontentloaded), so
        # the snapshot shows what it renders, not a blank shell.
        try:
            await page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:  # noqa: BLE001 - a page that never goes idle: snapshot it as it is
            pass
        state["title"] = (await page.title())[:300]
        state["aria"] = (await page.locator("body").aria_snapshot(timeout=5000))[:MAX_ARIA_CHARS]
    except Exception as e:  # noqa: BLE001 - mid-navigation, closed …: keep what we have
        state.setdefault("aria", f"(not available: {type(e).__name__})")
    path = OUT / f"page_state{SUFFIX}.json"
    with _lock:
        try:
            saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except ValueError:
            saved = {}
        saved[nodeid] = state
        OUT.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(saved), encoding="utf-8")


async def _live_loop(ctx, cap: _Capture):
    import asyncio
    while True:
        await asyncio.sleep(LIVE_EVERY_S)
        pages = [p for p in ctx.pages if not p.is_closed()]
        if not pages:
            continue
        page = pages[-1]
        try:
            data = await page.screenshot(type="jpeg", quality=LIVE_QUALITY, scale="css", timeout=3000, animations="allow")
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - mid-navigation, closed, …: try again next tick
            continue
        meta = {"test": cap.nodeid[:1000], "url": page.url[:1000], "at": str(int(time.time()))}
        try:
            _live_slot.get_nowait()  # only the newest frame matters
        except queue.Empty:
            pass
        try:
            _live_slot.put_nowait((f"{PREFIX}/live.jpg", data, "image/jpeg", meta))
        except queue.Full:
            pass


# ---- hooks ----

# Patched when this plugin is imported (-p loads it before any conftest), and
# on playwright's internal layer, so a conftest's own wrapper of the public
# Browser.close (its final screenshot, the thread id) runs before ours.
if TRACE or LIVE or PAGE_STATE:
    _patch()


def pytest_configure(config):
    if (TRACE or LIVE or PAGE_STATE) and not _thread.is_alive():
        _thread.start()


def _repo_id(config, nodeid: str) -> str:
    """The node id from the repo root (see progress_plugin._repo_id)."""
    from progress_plugin import _repo_id as repo_id
    return repo_id(config, nodeid)


_config = {}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Right when a test's call fails, while its page is still as it failed,
    save what the page shows (for the fixer). A shared page stays open after
    its test, and the suites close theirs only in teardown, so waiting for
    the close would capture the wrong page, or none."""
    outcome = yield
    report = outcome.get_result()
    if not (PAGE_STATE and report.when == "call" and report.failed):
        return
    nodeid = _repo_id(item.config, item.nodeid)
    _state["outcomes"][nodeid] = "failed"
    for ctx in list(_live_contexts):
        cap = getattr(ctx, "_portal_capture", None)
        if cap is not None and not cap.closed and cap.nodeid == nodeid and not _is_sync(ctx):
            _run_between_tests(ctx, _save_page_state(ctx, nodeid))
            cap.page_saved = True


_live_contexts: list = []


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    _config["c"] = item.config
    nodeid = _repo_id(item.config, item.nodeid)
    _state["test"] = nodeid
    _state["open"].add(nodeid)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    """A shared (module/session-scoped) context still open from the previous
    test now belongs to this one: split its trace before the test body runs.
    Run on the context's own event loop (the one pytest-asyncio keeps for
    the module), between tests, when nothing else is running on it."""
    if TRACE or LIVE or PAGE_STATE:
        for ctx in list(_live_contexts):
            cap = getattr(ctx, "_portal_capture", None)
            if cap is not None and not cap.closed and cap.nodeid != _state["test"]:
                _run_between_tests(ctx, _next_test(ctx, _state["test"]))
    yield


def _run_between_tests(ctx, coro) -> None:
    """The context's loop is idle between tests (pytest-asyncio runs each
    test with run_until_complete on it), so drive the coroutine to the end."""
    try:
        loop = ctx._loop
        if loop.is_closed() or loop.is_running():
            coro.close()
            return
        if _is_sync(ctx):
            # Sync API: its greenlet-based loop runs a coroutine through the dispatcher.
            ctx._connection.call_on_object_with_known_name  # noqa: B018 - presence check
            coro.close()
            return
        loop.run_until_complete(coro)
    except Exception as e:  # noqa: BLE001
        coro.close()
        _warn("following a shared browser", e)


def pytest_runtest_logreport(report):
    # A failed setup or call is a failure (a teardown error alone doesn't keep
    # the trace). After teardown, every context the test opened is closed.
    nodeid = _repo_id(_config["c"], report.nodeid) if "c" in _config else report.nodeid
    if report.when in ("setup", "call") and report.failed:
        _state["outcomes"][nodeid] = "failed"
    if report.when == "teardown":
        _state["open"].discard(nodeid)
        _decide(nodeid)


def pytest_sessionfinish(session, exitstatus):
    if TRACE or LIVE or PAGE_STATE:
        for nodeid in list(_state["pending"]):
            _decide(nodeid)  # contexts left open past their test (session-scoped ones)
        _flush()
