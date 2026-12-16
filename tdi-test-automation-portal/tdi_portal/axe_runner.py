"""Axe runner: takes accessibility scans off the queue and runs them.

Its own ECS service (terraform/axe_runner.tf), so Chromium never shares the
portal's CPU and memory. Each task runs one scan at a time; capacity is the
number of tasks (axe_runner_count), scaled up or down without touching the
portal.

    python -m tdi_portal.axe_runner

The portal only queues (axe_store.enqueue) and follows the job row. Here:
claim the oldest job, run axe_scan.run_scan on a thread, write its progress
and a heartbeat to the row every second (picking up a cancel the same way),
save the scan, mark the job done. A runner that dies mid-scan stops
heartbeating, and the next runner to look (idle, or between progress writes)
fails that job with a clear message.

While it holds a job the task turns on ECS task scale-in protection, so a
deployment or a lower desired_count waits for the scan instead of stopping the
task part-way (stopTimeout alone is capped at 120 s, and a 10-page scan can
take longer). It's turned off again when the job ends.

Locally the portal starts one of these on a thread (start_embedded), so no
second process is needed.
"""

import logging
import os
import signal
import socket
import threading
import time

from tdi_portal import axe_scan as ax
from tdi_portal import axe_store

log = logging.getLogger("tdi_portal.axe_runner")

POLL_S = 2.0
PROGRESS_S = 1.0
REAP_EVERY_S = 30.0
DB_BACKOFF_S = 10.0
# Longer than any scan can take (10 pages × navigation, settle, axe, screenshot),
# so protection never lapses mid-scan, yet a hung task is freed eventually.
PROTECT_MINUTES = 45
OPTION_KEYS = ("pages", "viewport", "wait", "screenshots", "standard", "best_practice", "sign_in")


def _saved_options(cfg: dict) -> dict:
    """What's stored with the scan: its settings, and for pasted cookies only
    which names and hosts were used, never the values."""
    opts = {k: cfg[k] for k in OPTION_KEYS}
    if cfg.get("cookies"):
        opts["cookies"] = [{"name": c["name"], "host": c["host"]} for c in cfg["cookies"]]
        # Who ran it is the scan's email; this records that they confirmed a
        # dedicated test account, not a personal or admin one.
        opts["test_account_confirmed"] = bool(cfg.get("test_account_confirmed"))
    return opts


def runner_id() -> str:
    """The ECS task id when there is one, else the host name, plus the pid."""
    task = os.environ.get("ECS_CONTAINER_METADATA_URI_V4", "").rstrip("/").rsplit("/", 1)[-1]
    return f"{task or socket.gethostname()}:{os.getpid()}"


def set_protection(on: bool) -> None:
    """ECS task scale-in protection for this task (no-op outside ECS). Needs
    ecs:UpdateTaskProtection on the task role. A failure is logged, not fatal:
    the scan still runs, it's just not shielded from a rollout."""
    agent = os.environ.get("ECS_AGENT_URI")
    if not agent:
        return
    import httpx
    body = {"ProtectionEnabled": on, **({"ExpiresInMinutes": PROTECT_MINUTES} if on else {})}
    try:
        r = httpx.put(f"{agent}/task-protection/v1/state", json=body, timeout=5)
        if r.status_code != 200 or "failure" in r.text.lower():
            log.warning("task protection %s: HTTP %s %s", "on" if on else "off", r.status_code, r.text[:200])
    except httpx.HTTPError as e:
        log.warning("task protection %s failed: %s", "on" if on else "off", e)


def _snapshot(progress: ax.ScanProgress) -> dict:
    return {"steps": list(progress.steps), "log": progress.log[-8:],
            "elapsed": int(time.monotonic() - progress.started)}


def run_job(job: dict) -> None:
    """Run one claimed job to the end and record the outcome on its row."""
    cfg = job["cfg"]
    progress = ax.ScanProgress(steps=ax.plan_steps(cfg["pages"], cfg["sign_in"]))
    started = time.time()
    outcome: dict = {}

    def scan():
        try:
            outcome["result"] = ax.run_scan(cfg, progress)
        except BaseException as e:  # noqa: BLE001 - reported on the row below
            outcome["error"] = e

    worker = threading.Thread(target=scan, name=f"axe-scan-{job['id']}", daemon=True)
    worker.start()
    last_reap = time.monotonic()
    while worker.is_alive():
        worker.join(PROGRESS_S)
        try:
            if axe_store.update_progress(job["id"], _snapshot(progress)):
                progress.cancel.set()
            # Busy runners clean up too: with every runner on a long scan, a
            # crashed runner's job would otherwise wait for one to go idle.
            if time.monotonic() - last_reap >= REAP_EVERY_S:
                last_reap = time.monotonic()
                if reaped := axe_store.reap_stale():
                    log.warning("failed %s scan(s) whose runner stopped", reaped)
        except Exception:  # the database blinked; keep scanning, try again in a second
            log.exception("couldn't write progress for job %s", job["id"])

    err = outcome.get("error")
    if isinstance(err, ax.Cancelled):
        axe_store.finish(job["id"], "cancelled", progress=_snapshot(progress))
        return
    if err is not None:
        if isinstance(err, ax.ScanError):
            text = str(err)
        else:  # Chromium missing, crashed, axe failed to load...
            log.error("accessibility scan %s failed", job["id"], exc_info=err)
            text = f"The scan failed: {type(err).__name__}: {str(err).splitlines()[0][:200] if str(err) else ''}"
        axe_store.finish(job["id"], "error", error=text, progress=_snapshot(progress))
        return

    result = outcome["result"]
    try:
        scan_id = axe_store.save_scan(job["email"], job["project"], job["env"], job["standard"],
                                      _saved_options(cfg), ax.summarize(result), result,
                                      int(time.time() - started), job_id=job["id"], progress=_snapshot(progress))
    except Exception as e:  # database down, full, locked...
        log.exception("couldn't save the accessibility scan for job %s", job["id"])
        axe_store.finish(job["id"], "error", progress=_snapshot(progress),
                         error=f"The scan finished but couldn't be saved ({type(e).__name__}). Try again in a moment.")
        return
    if not scan_id:
        log.warning("job %s is no longer running (reaped or cancelled); its scan was not saved", job["id"])


def run_forever(stop: threading.Event, name: str | None = None) -> None:
    """Claim and run jobs until `stop` is set. A scan in progress is finished
    first; ECS gives the task stopTimeout (120 s) after SIGTERM."""
    name = name or runner_id()
    log.info("axe runner %s ready", name)
    while not stop.is_set():
        try:
            if reaped := axe_store.reap_stale():
                log.warning("failed %s scan(s) whose runner stopped", reaped)
            job = axe_store.claim(name)
        except Exception:
            log.exception("couldn't reach the queue")
            stop.wait(DB_BACKOFF_S)
            continue
        if job is None:
            stop.wait(POLL_S)
            continue
        if stop.is_set():  # told to stop just as it claimed: let another runner have it
            _safe(axe_store.release, job["id"])
            break
        log.info("job %s: %s %s for %s, %d page(s)", job["id"], job["project"], job["env"], job["email"],
                 len(job["cfg"].get("pages", [])))
        set_protection(True)
        try:
            run_job(job)
        except Exception:  # never let one job take the runner down
            log.exception("job %s", job["id"])
            # Likely the database (saving or finishing failed). If this write
            # fails too, the job stops heartbeating and the reaper fails it once
            # the database is back; meanwhile back off rather than spin.
            if not _safe(axe_store.finish, job["id"], "error",
                         error="The scan failed on the runner. Try again in a moment."):
                stop.wait(DB_BACKOFF_S)
        finally:
            set_protection(False)
    log.info("axe runner %s stopped", name)


def _safe(fn, *args, **kwargs) -> bool:
    try:
        fn(*args, **kwargs)
        return True
    except Exception:
        log.exception("%s failed", getattr(fn, "__name__", "database write"))
        return False


_embedded: threading.Thread | None = None
_embedded_lock = threading.Lock()


def embedded_enabled() -> bool:
    """On by default only where there's no shared database (local dev);
    TDI_AXE_EMBEDDED_RUNNER=1/0 forces it either way."""
    flag = os.environ.get("TDI_AXE_EMBEDDED_RUNNER", "")
    return flag == "1" if flag else not os.environ.get("TDI_DB_HOST")


def start_embedded() -> None:
    """Run one runner on a daemon thread inside this process (local dev)."""
    global _embedded
    with _embedded_lock:
        if _embedded is None or not _embedded.is_alive():
            _embedded = threading.Thread(target=run_forever, args=(threading.Event(), f"embedded:{runner_id()}"),
                                         name="axe-runner", daemon=True)
            _embedded.start()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    stop = threading.Event()

    def on_signal(signum, _frame):
        log.info("signal %s: finishing the current scan, then stopping", signum)
        stop.set()
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    run_forever(stop)


if __name__ == "__main__":
    main()
