"""pytest plugin: publish a run's live progress for the TDI portal's Run tests tab.

GitHub only serves a job's log once the job has finished, so the portal can't
follow a run test by test through GitHub. This plugin writes what has happened
so far to S3 every few seconds, and the portal reads it:

    s3://tdi-ai-regression-tests/_portal/runs/<GITHUB_RUN_ID>/progress.json

    {"run_id", "state": "collecting|running|finished", "total", "pass": n,
     "updated_at", "current": [node ids running now],
     "results": [{"id", "outcome": passed|failed|skipped|error, "duration_s",
                  "message", "attempt"}]}

Loaded with `-p progress_plugin` (PYTHONPATH=scripts/portal) by run-selected-tests.yml only;
no other workflow or local run sees it. Works with pytest-xdist (the
controller receives every worker's reports). Never fails the run: an upload
error is printed once and the tests go on.

PORTAL_PROGRESS_ATTEMPT=2 marks the "rerun the failures once" pass: the
earlier results are read back and the rerun's outcome replaces them.
"""

import json
import os
import threading
import time
from pathlib import Path

import pytest

KEY = "_portal/runs/{run_id}/progress.json"
EVERY_S = 5
MAX_MESSAGE = 300
# Where the progress is also written on disk; local_runner.py points each run
# at its own file.
LOCAL = os.environ.get("PORTAL_PROGRESS_FILE") or "reports/portal_progress.json"


def _repo_id(config, nodeid: str) -> str:
    """The node id from the repo root. Suites with their own pytest.ini
    (okta_one/ui_tests, servicenow_tests, okta_one_studio) make pytest's
    rootdir that folder, so their ids are relative to it
    ("suite_1_auth/test_auth.py::test_x"); the portal needs
    "bot_tests/okta_one/ui_tests/suite_1_auth/test_auth.py::test_x" to find
    the file and to run the test again."""
    if nodeid.startswith("bot_tests/"):
        return nodeid
    root = Path(str(config.rootpath)).resolve()
    repo = Path.cwd().resolve()
    try:
        prefix = root.relative_to(repo).as_posix()
    except ValueError:
        return nodeid
    return f"{prefix}/{nodeid}" if prefix not in ("", ".") else nodeid


class Progress:
    def __init__(self, config):
        self.config = config
        self.run_id = os.environ.get("GITHUB_RUN_ID", "local")
        self.bucket = os.environ.get("S3_REPORT_BUCKET", "")
        self.attempt = int(os.environ.get("PORTAL_PROGRESS_ATTEMPT", "1") or 1)
        self.lock = threading.Lock()
        self.state, self.total = "collecting", 0
        self.results: dict[str, dict] = {}
        self.current: set[str] = set()
        self.dirty, self.warned = True, False
        self.stop = threading.Event()
        if self.attempt > 1 and os.path.exists(LOCAL):
            try:
                with open(LOCAL, encoding="utf-8") as f:
                    old = json.load(f)
                self.results = {r["id"]: r for r in old.get("results", [])}
                self.total = int(old.get("total", 0))
            except (OSError, ValueError, KeyError):
                pass
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    # ---- hooks ----

    def pytest_collection_finish(self, session):
        if not hasattr(self.config, "workerinput"):
            self._collected(len(session.items))

    @pytest.hookimpl(optionalhook=True)
    def pytest_xdist_node_collection_finished(self, node, ids):
        self._collected(len(ids))

    def pytest_runtest_logstart(self, nodeid, location):
        with self.lock:
            self.current.add(_repo_id(self.config, nodeid))
            self.dirty = True

    def pytest_runtest_logreport(self, report):
        # setup: an error or a skip is the test's result. call: its outcome.
        # teardown: an error fails a test that had passed.
        if report.when == "setup":
            outcome = "error" if report.failed else "skipped" if report.skipped else None
        elif report.when == "call":
            outcome = report.outcome
        else:
            outcome = "error" if report.failed else None
        nodeid = _repo_id(self.config, report.nodeid)
        with self.lock:
            prev = self.results.get(nodeid)
            if outcome and not (report.when == "teardown" and prev and prev.get("attempt") == self.attempt
                                and prev["outcome"] != "passed"):
                self.results[nodeid] = {
                    "id": nodeid, "outcome": outcome, "duration_s": round(report.duration, 2),
                    "message": _message(report), "attempt": self.attempt,
                }
            if report.when == "teardown":
                self.current.discard(nodeid)
            self.dirty = True

    def pytest_sessionfinish(self, session, exitstatus):
        if hasattr(self.config, "workerinput"):
            return
        with self.lock:
            self.state, self.current, self.dirty = "finished", set(), True
        self.stop.set()
        self.thread.join(timeout=10)
        self._publish()

    # ---- publishing ----

    def _collected(self, n: int):
        with self.lock:
            if self.attempt == 1:
                self.total = n
            self.state, self.dirty = "running", True

    def _snapshot(self) -> dict:
        with self.lock:
            self.dirty = False
            return {"run_id": self.run_id, "state": self.state, "total": self.total, "attempt": self.attempt,
                    "updated_at": int(time.time()), "current": sorted(self.current)[:20],
                    "results": list(self.results.values())}

    def _loop(self):
        while not self.stop.wait(EVERY_S):
            if self.dirty:
                self._publish()

    def _publish(self):
        body = json.dumps(self._snapshot(), separators=(",", ":"))
        try:
            os.makedirs(os.path.dirname(LOCAL) or ".", exist_ok=True)
            # Written whole then renamed, so a reader never sees half a file.
            with open(LOCAL + ".tmp", "w", encoding="utf-8") as f:
                f.write(body)
            os.replace(LOCAL + ".tmp", LOCAL)
        except OSError:
            pass
        if not self.bucket or self.run_id == "local":
            return
        try:
            import boto3
            session = boto3.session.Session(profile_name=os.environ.get("AWS_PROFILE") or None,
                                            region_name=os.environ.get("AWS_REGION", "us-west-2"))
            session.client("s3").put_object(Bucket=self.bucket, Key=KEY.format(run_id=self.run_id), Body=body.encode(),
                                            ContentType="application/json", CacheControl="no-cache")
        except Exception as e:  # noqa: BLE001 - progress must never fail the run
            if not self.warned:
                self.warned = True
                print(f"\n⚠️  portal progress upload failed ({type(e).__name__}); the run goes on.")


def _message(report) -> str:
    """The last line of a failure (the assertion or exception), or a skip's reason."""
    if report.failed:
        crash = getattr(report.longrepr, "reprcrash", None)
        if crash is not None and crash.message:
            return crash.message.strip().splitlines()[0][:MAX_MESSAGE]
        lines = (report.longreprtext or "").strip().splitlines()
        return (lines[-1] if lines else "")[:MAX_MESSAGE]
    if report.skipped and isinstance(report.longrepr, tuple):
        return str(report.longrepr[2])[:MAX_MESSAGE]
    return ""


def pytest_configure(config):
    if hasattr(config, "workerinput"):
        return  # the controller publishes for every worker
    config.pluginmanager.register(Progress(config), "portal_progress")
