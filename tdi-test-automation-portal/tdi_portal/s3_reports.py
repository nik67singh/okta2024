"""Read test reports from S3. Plain boto3 — no Reflex imports.

Keys follow {project}/{env}/{test}/{run}/{file}.html. The run folder's
timestamp format differs between tests (20260923T195532 vs
2026-09-23T20-47-32.281Z), so reports are dated by the uploader's
generated_at_utc metadata instead, falling back to S3 LastModified. The
metadata survives a copy to a new key; LastModified does not.
Keys that don't match that shape (e.g. terraform/, _state/) are skipped.

There is no metadata or JSON sidecar for most reports, so status and duration
are read from the summary block at the top of each HTML file. Five report
formats are in use; see _parse_summary.

Reading those summaries is the slow part (~12 s for ~1,700 reports; listing
the bucket takes ~2 s), so get_reports only reads the ones the caller's date
range needs, then reads the rest on a background thread. Reports not read yet
carry only what the listing gives (summarized False).
"""

import html
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

BUCKET = "tdi-ai-regression-tests"
REGION = "us-west-2"
URL_EXPIRY_SECONDS = 3600

# Every format's summary sits in the first ~11 KB; the rest is test detail and
# base64 screenshots (up to 70 MB), so only this much of each file is fetched.
SUMMARY_BYTES = 65536

# Summaries read in parallel on a cold fetch. Each read is ~0.3 s of waiting on
# the network, so the fetch is bound by how many are in flight, not by CPU.
# Also sizes the boto3 connection pool: its default of 10 would leave the
# extra threads opening and discarding connections instead of reusing them.
SUMMARY_WORKERS = 64

# Background reads of the summaries no caller has needed yet. Fewer than a
# foreground fetch, so they don't hold up a user's own fetch.
BACKFILL_WORKERS = 16

# The newest runs of each {project}/{env}/{test} folder are always read, even
# when older than the range: the Overview shows each project's latest result.
NEWEST_RUNS_PER_FOLDER = 2

# Keyed by (key, ETag): a report's summary never changes unless the file is
# re-uploaded, so each file is fetched once per server process.
_summary_cache: dict[tuple[str, str], dict] = {}

# The bucket listing, shared by every browser tab and user of this server
# process, so opening the page doesn't re-list the bucket each time.
REPORTS_TTL_SECONDS = 300
_objects: list[dict] = []  # report objects from the last listing
_always_read: set[str] = set()  # keys in each folder's newest runs
_listed_at = 0.0
# Held while listing: a second caller waits and then reuses the listing
# instead of starting a duplicate one. Summaries are read outside it.
_fetch_lock = threading.Lock()
# Held while the background read runs, so only one runs at a time.
_backfill_lock = threading.Lock()


def _client():
    # Created per call, not at import: a missing AWS profile raises here, and at
    # import time that would crash the whole app (including /_health).
    # Credentials come from the standard chain: AWS_PROFILE locally, the task role on Fargate.
    return boto3.client(
        "s3", region_name=REGION, config=Config(signature_version="s3v4", max_pool_connections=SUMMARY_WORKERS)
    )


def is_report_key(key: str) -> bool:
    parts = key.split("/")
    return (key.endswith(".html") and len(parts) == 5
            and all(part not in ("", ".", "..") for part in parts)
            and "\\" not in key and not any(ord(c) < 32 or ord(c) == 127 for c in key))


def report_link(key: str) -> str:
    """A permanent portal link; the HTTP handler checks access and signs on click."""
    return "/reports/ci/" + quote(key, safe="/")


def get_reports(
    since: str = "", force: bool = False, progress: Callable[[int, int], None] | None = None
) -> tuple[list[dict], float]:
    """Return (reports, listed_at): every report in the bucket, newest first.

    Summaries (status, duration, failing cases) are read for reports uploaded
    at or after `since` (a UTC "YYYY-MM-DDTHH:MM:SS"; "" means all) and for each
    folder's newest runs. Older reports are listed with summarized False until
    a later call asks for them or the background read gets to them.

    The listing is reused unless it is older than REPORTS_TTL_SECONDS or force
    is set. progress(done, total) is called while summaries are being read; it
    runs on a worker thread.
    """
    started = time.time()
    # The lock covers only the listing: a second caller waits for it and reuses
    # it. Summaries are read outside it, so one user reading a long range
    # doesn't hold up another whose range is already read.
    with _fetch_lock:
        # Someone else finished a listing while we waited for the lock: reuse it.
        fresh = time.time() - _listed_at < REPORTS_TTL_SECONDS
        if not (_listed_at and (fresh and not force or _listed_at >= started)):
            _list()
        objects, always_read, listed_at = _objects, _always_read, _listed_at
    # LastModified is never earlier than the generated_at_utc a report is
    # dated by, so this picks up every report in the range (and some copied
    # reports from before it, which are dated outside it once read). Two callers
    # may read the same summary at once; both store the same value.
    wanted = [
        o for o in objects
        if (o["LastModified"].strftime("%Y-%m-%dT%H:%M:%S") >= since or o["Key"] in always_read)
        and (o["Key"], o["ETag"]) not in _summary_cache
    ]
    failed = _read_summaries(_client(), wanted, SUMMARY_WORKERS, progress)
    reports = [_report(o, failed) for o in objects]
    reports.sort(key=lambda r: r["uploaded_at"], reverse=True)
    _start_backfill()
    return reports, listed_at


def _list() -> None:
    global _objects, _always_read, _listed_at
    objects = []
    for page in _client().get_paginator("list_objects_v2").paginate(Bucket=BUCKET):
        objects += [o for o in page.get("Contents", []) if is_report_key(o["Key"])]
    newest: dict[str, dict[str, datetime]] = {}  # folder -> run folder -> newest upload in it
    for o in objects:
        folder, run = o["Key"].rsplit("/", 2)[0], o["Key"].rsplit("/", 1)[0]
        runs = newest.setdefault(folder, {})
        runs[run] = max(runs.get(run, o["LastModified"]), o["LastModified"])
    keep = {run for runs in newest.values() for run in sorted(runs, key=runs.get, reverse=True)[:NEWEST_RUNS_PER_FOLDER]}
    _objects, _listed_at = objects, time.time()
    _always_read = {o["Key"] for o in objects if o["Key"].rsplit("/", 1)[0] in keep}


def _read_summaries(s3, objects: list[dict], workers: int, progress=None) -> dict[str, dict]:
    """Read and cache each object's summary. Returns {key: summary} for the ones
    that couldn't be read: a placeholder that shows as unrecognised."""
    if progress is not None:
        # Report the total before any summary is read.
        progress(0, len(objects))
    failed: dict[str, dict] = {}
    if not objects:
        return failed
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_summary, s3, o["Key"], o["ETag"]): o for o in objects}
        for done, future in enumerate(as_completed(futures), start=1):
            obj = futures[future]
            try:
                future.result()
            except (BotoCoreError, ClientError):
                # One unreadable object (zero-byte file -> InvalidRange, deleted
                # since listing -> NoSuchKey, a transient error) must not hide the
                # rest. Show it as unrecognised; it isn't cached, so a later
                # fetch retries it.
                failed[obj["Key"]] = {**_unrecognised(), "uploaded": _format_uploaded(obj["LastModified"])}
            if progress is not None:
                progress(done, len(objects))
    return failed


def _report(obj: dict, failed: dict[str, dict]) -> dict:
    project, env, test, run, file_name = obj["Key"].split("/")
    summary = _summary_cache.get((obj["Key"], obj["ETag"])) or failed.get(obj["Key"])
    return {
        "key": obj["Key"],
        "project": project,
        "env": env,
        "test": test,
        "run": run,
        "file": file_name,
        "link": report_link(obj["Key"]),
        # Sortable/comparable UTC timestamp, used by the "Last x days" filter.
        # A read summary replaces it with the report's own generated_at_utc.
        "uploaded_at": obj["LastModified"].strftime("%Y-%m-%dT%H:%M:%S"),
        **(summary or {**_unrecognised(), "uploaded": _format_uploaded(obj["LastModified"])}),
        "summarized": (obj["Key"], obj["ETag"]) in _summary_cache,
    }


def _start_backfill() -> None:
    """Read every summary still missing, on a background thread, so a longer
    range is ready by the time someone picks it. One thread at a time."""
    if _backfill_lock.acquire(blocking=False):
        threading.Thread(target=_backfill, name="s3-reports-backfill", daemon=True).start()


def _backfill() -> None:
    try:
        objects = _objects  # a new listing replaces the list, never edits it, so this copy stays whole
        todo = [o for o in objects if (o["Key"], o["ETag"]) not in _summary_cache]
        if todo:
            # Errors are left uncached, so the next fetch that needs them retries.
            _read_summaries(_client(), todo, BACKFILL_WORKERS)
    except (BotoCoreError, ClientError):
        pass
    finally:
        _backfill_lock.release()


def report_url(key: str) -> str:
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": BUCKET, "Key": key},
        ExpiresIn=URL_EXPIRY_SECONDS,
    )


def read_text(key: str, max_bytes: int, tail: bool = False) -> str:
    """The first (or with tail, the last) max_bytes of an object, as text. For
    the AI failure analysis: a report's failing cases sit further in than its
    summary, and a pytest log's failures at its end."""
    byte_range = f"bytes=-{max_bytes}" if tail else f"bytes=0-{max_bytes - 1}"
    resp = _client().get_object(Bucket=BUCKET, Key=key, Range=byte_range)
    return resp["Body"].read().decode("utf-8", "ignore")


def metadata(key: str) -> dict[str, str]:
    """An object's user metadata. The tdi-sdet-ia uploader records the GitHub
    Actions run and job a report came from (github_run_id and the like) and
    generated_at_utc; older reports, and local uploads, have none of those."""
    return _client().head_object(Bucket=BUCKET, Key=key).get("Metadata", {})


def run_files(run_folder: str) -> list[str]:
    """Keys of every object in a run's folder ({project}/{env}/{test}/{run}/),
    e.g. the pytest .log and the test_code/ files some suites upload next to
    their reports."""
    keys = []
    for page in _client().get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=run_folder + "/"):
        keys += [o["Key"] for o in page.get("Contents", [])]
    return sorted(keys)


def _summary(s3, key: str, etag: str) -> dict:
    if (key, etag) not in _summary_cache:
        resp = s3.get_object(Bucket=BUCKET, Key=key, Range=f"bytes=0-{SUMMARY_BYTES - 1}")
        summary = _parse_summary(resp["Body"].read().decode("utf-8", "ignore"))
        when = _uploaded(resp)
        summary["uploaded"] = _format_uploaded(when)
        # Overrides the LastModified-based uploaded_at that _report() starts from.
        summary["uploaded_at"] = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        _summary_cache[(key, etag)] = summary
    return _summary_cache[(key, etag)]


def _uploaded(resp: dict) -> datetime:
    # generated_at_utc is set by the tdi-sdet-ia uploader; fall back to S3's own time.
    raw = resp.get("Metadata", {}).get("generated_at_utc")
    try:
        return datetime.fromisoformat(raw) if raw else resp["LastModified"]
    except ValueError:
        return resp["LastModified"]


def _format_uploaded(when: datetime) -> str:
    return when.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _unrecognised() -> dict:
    return {**_EMPTY_NUMBERS, "status": "", "status_detail": "", "duration": ""}


def _parse_summary(page: str) -> dict:
    """Return status ("Passed"/"Failed"/"Scored"/""), status_detail and duration for
    display, plus numeric fields for the dashboard charts (see _EMPTY_NUMBERS)
    and the names of failing test cases."""
    summary = {**_EMPTY_NUMBERS, **_parse_display(page)}
    if summary["failed"] > 0:
        summary["failed_tests"] = _failed_tests(page)
    if summary["passed"] > 0:
        summary["passed_tests"] = _passed_tests(page)
    return summary


# -1 means "not in this report": charts skip it rather than counting it as zero.
# passed_tests are the cases the report shows as passed (in its first 64 KB);
# a triage only clears on these, never on a case that's just not listed.
_EMPTY_NUMBERS = {"passed": -1, "failed": -1, "duration_s": -1.0, "score": -1.0, "failed_tests": [], "passed_tests": []}


def _passed_tests(page: str) -> list[str]:
    """Names of passing test cases, where the report says so per case. [] when
    it doesn't (or names them further in than the summary), so a triage on those
    reports never clears itself on an outcome it can't see."""
    # pytest-html: a case passed when every run of it passed (a retried
    # failure, skip or xfail isn't a pass).
    if m := re.search(r'data-jsonblob="([^"]*)"', page):
        try:
            tests = json.loads(html.unescape(m[1])).get("tests", {})
        except ValueError:
            return []
        return [tid.split("::")[-1] for tid, runs in tests.items() if runs and all(run.get("result") == "Passed" for run in runs)]
    # Card reports: <div class="card pass" …><span class="badge pass">PASS</span>…<span class="test-name">test_x</span>
    # (a "pass bypass" card doesn't count). The name is looked for in that card's
    # header only, never in the next card.
    cards = re.findall(r'<div class="card pass"[^>]*>\s*<div class="card-header">'
                       r'(?:(?!<div class="card )(?!</div>).){0,2000}?<span class="test-name">([^<]+)</span>', page, re.S)
    # Key/value-table smoke reports: <div class="test-card test-passed"><h3>✅ test_x</h3>
    cards += re.findall(r'class="test-card test-passed">\s*<h3>\W*([^<]+)</h3>', page)
    return [html.unescape(n).strip() for n in cards]


def _failed_tests(page: str) -> list[str]:
    """Names of failing test cases, from the same first 64 KB as the summary.
    Returns [] when the report puts them further in (the beacon card report lists
    cases after MBs of screenshots, but its pytest-html sibling in the same run
    folder carries the same failures)."""
    # Stat-card reports: <div class="failed-list">…<a href="#card-0">test_x</a>…
    if m := re.search(r'<div class="failed-list">(.*?)</div>', page, re.S):
        return [html.unescape(n).strip() for n in re.findall(r"<a [^>]*>([^<]+)</a>", m[1])]
    # pytest-html: per-test results live in the data-jsonblob attribute.
    if m := re.search(r'data-jsonblob="([^"]*)"', page):
        try:
            tests = json.loads(html.unescape(m[1])).get("tests", {})
        except ValueError:
            return []
        return [
            tid.split("::")[-1]
            for tid, runs in tests.items()
            if any(run.get("result") in ("Failed", "Error") for run in runs)
        ]
    # Key/value-table smoke reports: <div class="test-card test-failed"><h3>❌ test_x</h3>
    return [html.unescape(n).strip() for n in re.findall(r'class="test-card test-failed">\s*<h3>\W*([^<]+)</h3>', page)]


def _parse_display(page: str) -> dict:
    try:
        # Stat cards — <div class="num">32</div><div class="lbl">Passed (100%)</div>.
        # Used by the chatbot E2E, security, UI and UDP reports, and by eval reports.
        cards = {
            re.sub(r"\s*\(.*\)", "", label).strip().lower(): num.strip()
            for num, label in re.findall(
                r'<div class="num"[^>]*>([^<]*)</div>\s*<div class="(?:lbl|label)">([^<]+)</div>', page
            )
        }
        if "passed" in cards and "failed" in cards:
            duration = cards.get("total duration") or cards.get("duration", "")
            return _counts(int(cards["passed"]), int(cards["failed"]), _seconds(duration))
        score = next((v for k, v in cards.items() if k.startswith("agent score")), None)
        if score is not None:
            questions = cards.get("total questions", "?")
            return {
                "status": "Scored",
                "status_detail": f"score {score} · {questions} questions",
                "duration": "",
                "score": float(score),
            }

        # Key/value table — <td><strong>Passed</strong></td><td>1</td>. API smoke and jailbreak reports.
        rows = {
            k.strip().lower(): v.strip()
            for k, v in re.findall(r"<td><strong>([^<]+)</strong></td><td>([^<]*)</td>", page)
        }
        if "passed" in rows and "failed" in rows:
            return _counts(int(rows["passed"]), int(rows["failed"]), _seconds(rows.get("total run time s", "")))

        # pytest-html — "19 tests took 00:23:43." plus per-outcome counters.
        # Errors count as failures; skipped and xfailed are left out of the total.
        took = re.search(r'class="run-count">\s*\d+ tests? took ([\d:]+)', page)
        if took:
            n = {
                label.lower(): int(count)
                for count, label in re.findall(r'class="(?:passed|failed|error)">(\d+) (Passed|Failed|Errors)', page)
            }
            return _counts(n.get("passed", 0), n.get("failed", 0) + n.get("errors", 0), _seconds(took[1]))

        # Accessibility (axe-core) — one "axe-core found N violations" per page checked.
        violations = [int(v) for v in re.findall(r"axe-core found <span[^>]*>(\d+) violations?", page)]
        if violations:
            total = sum(violations)
            return {
                "status": "Passed" if total == 0 else "Failed",
                "status_detail": f"{total} violations · {len(violations)} pages",
                "duration": "",
            }
    except ValueError:
        pass
    return {"status": "", "status_detail": "", "duration": ""}


def _counts(passed: int, failed: int, seconds: float | None) -> dict:
    return {
        "status": "Failed" if failed else "Passed",
        "status_detail": f"{passed}/{passed + failed} passed",
        "duration": format_duration(seconds),
        "passed": passed,
        "failed": failed,
        "duration_s": -1.0 if seconds is None else float(seconds),
    }


def _seconds(text: str) -> float | None:
    text = text.strip()
    if m := re.fullmatch(r"(\d+):(\d{2}):(\d{2})", text):
        return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
    if m := re.fullmatch(r"([\d.]+)\s*s", text):
        return float(m[1])
    return None


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return ""
    if seconds < 60:
        # One decimal at most: averages like 55.776s otherwise show every digit.
        return f"{round(seconds, 1):g}s"
    minutes, secs = divmod(int(seconds), 60)
    if minutes < 60:
        return f"{minutes}m {secs}s"
    return f"{minutes // 60}h {minutes % 60}m"
