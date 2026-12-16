"""Read Locust load-test runs from S3. Plain boto3 — no Reflex imports.

Each project's Locust stack writes to its own bucket (tdi-sdet-ia:
tdi_ai_testing/locust/locustfile.py), under {prefix}/{run_id}/:
  results.json  the run record: host, mode, totals and one entry per stage
  report.html   the human-readable report
  logs.json     filtered log lines of that run
results.json feeds the table. report.html and logs.json are read only to show
one run's report or logs in the portal, after its access check. A project
without a bucket, or with no runs yet, simply has no rows.

The bucket names are Locust's defaults (tdi-test-locust-reports-<slug>). Set
TDI_LOCUST_BUCKETS="okta_one=bucket-a,external_cs=bucket-b" to override them.
"""

import html
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

REGION = "us-west-2"
PREFIX = "test-results"
URL_EXPIRY_SECONDS = 3600
READ_WORKERS = 16

# A run counts as degraded below this success rate. It is Locust's own default
# failure_threshold (20% failures); results.json doesn't carry the profile's value.
HEALTHY_MIN_SUCCESS = 80.0

DEFAULT_BUCKETS = {
    "okta_one": "tdi-test-locust-reports-okta-one",
    "external_cs": "tdi-test-locust-reports-external-cs",
}

# Where each project's own Locust page is (start and stop runs there). The host
# pattern is <slug>.tdi-locust.atko.ai from the Locust Terraform; whether a
# project has a certificate (https) isn't known from the code.
LOCUST_UI = {
    "okta_one": "https://okta-one.tdi-locust.atko.ai",
    "external_cs": "https://external-cs.tdi-locust.atko.ai",
}

_LINK = re.compile(r'<a href="[^"]*"([^>]*)>(View in History ↗|View Logs ↗)</a>')
_LOG_LEVEL = re.compile(r"\b(DEBUG|INFO|WARNING|ERROR|CRITICAL)\b")
_LOG_TIME = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:,\d+)?)")

# One run's results.json never changes, so each is read once per server process.
_run_cache: dict[tuple[str, str], dict] = {}
# The key listing per project, reused for a few minutes across users.
LISTING_TTL_SECONDS = 120
_listings: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def buckets() -> dict[str, str]:
    """project -> bucket, from the defaults or TDI_LOCUST_BUCKETS."""
    override = os.environ.get("TDI_LOCUST_BUCKETS", "").strip()
    if not override:
        return dict(DEFAULT_BUCKETS)
    pairs = (item.split("=", 1) for item in override.split(",") if "=" in item)
    return {project.strip(): bucket.strip() for project, bucket in pairs if project.strip() and bucket.strip()}


def _client():
    # Created per call, not at import: a missing AWS profile raises here, and at
    # import time that would crash the whole app.
    return boto3.client("s3", region_name=REGION, config=Config(signature_version="s3v4", max_pool_connections=READ_WORKERS))


def _list(project: str, bucket: str, force: bool) -> list[dict]:
    """The results.json objects of one bucket, newest key first."""
    with _lock:
        cached = _listings.get(project)
        if cached and not force and time.time() - cached[0] < LISTING_TTL_SECONDS:
            return cached[1]
    found: list[dict] = []
    for page in _client().get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX + "/"):
        found += [o for o in page.get("Contents", []) if o["Key"].endswith("/results.json")]
    found.sort(key=lambda o: o["LastModified"], reverse=True)
    with _lock:
        _listings[project] = (time.time(), found)
    return found


def _read(client, bucket: str, obj: dict) -> dict | None:
    key = (bucket + "/" + obj["Key"], obj["ETag"])
    if key in _run_cache:
        return _run_cache[key]
    try:
        record = json.loads(client.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read())
        record = record if isinstance(record, dict) else None
    except ValueError:
        record = None  # not valid JSON: skipped, not fatal. S3 errors reach get_runs, which reports the project.
    if record is not None:
        _run_cache[key] = record
    return record


def summarize(record: dict, project: str) -> dict | None:
    """One flat row for the table, or None if the record has no run id."""
    run_id = record.get("run_id")
    if not run_id:
        return None
    stages = [s for s in record.get("results") or [] if isinstance(s, dict)]
    sent = int(record.get("total_sent") or 0)
    ok = int(record.get("total_ok") or 0)
    success = round(100 * ok / sent, 1) if sent else 0.0
    return {
        "run_id": str(run_id),
        "project": project,
        "env": str(record.get("environment") or "—"),
        "host": str(record.get("host") or ""),
        "mode": str(record.get("mode") or ""),
        "started": str(record.get("timestamp") or ""),
        # elapsed_sec is how long each stage really ran. duration_sec is the planned
        # length, and one-shot runs plan 86400 (a day) as a placeholder.
        "duration_s": int(sum(s.get("elapsed_sec") or 0 for s in stages)),
        "total_sent": sent,
        "total_failures": int(record.get("total_failures") or 0),
        "success_rate": success,
        "peak_rps": round(max((s.get("actual_rps") or 0 for s in stages), default=0), 1),
        "p95_ms": int(max((s.get("p95_ms") or 0 for s in stages), default=0)),
        "ttft_p95_ms": int(max((s.get("ttft_p95_ms") or 0 for s in stages), default=0)),
        # Not `success`, which is rounded for display: 79.96% would pass as 80.0.
        "healthy": sent > 0 and 100 * ok >= HEALTHY_MIN_SUCCESS * sent,
    }


def get_runs(since: str = "", force: bool = False) -> tuple[list[dict], dict[str, str]]:
    """(runs, errors): every project's runs at or after `since` (a UTC
    "YYYY-MM-DDTHH:MM:SS"; "" = all), newest first, and a message per project
    whose bucket couldn't be read. One failing bucket doesn't hide the others."""
    runs: list[dict] = []
    errors: dict[str, str] = {}
    client = _client()
    for project, bucket in buckets().items():
        try:
            objects = _list(project, bucket, force)
            # LastModified is never earlier than the run's own timestamp, so this
            # picks up every run in the range (and a few just before it, dated
            # outside it once read).
            wanted = [o for o in objects if o["LastModified"].strftime("%Y-%m-%dT%H:%M:%S") >= since]
            with ThreadPoolExecutor(max_workers=READ_WORKERS) as pool:
                records = list(pool.map(lambda o: _read(client, bucket, o), wanted))
        except (ClientError, BotoCoreError) as e:
            errors[project] = f"{type(e).__name__}"
            continue
        for record in records:
            try:
                row = summarize(record, project) if record else None
            except (TypeError, ValueError, OverflowError):
                row = None  # fields that aren't numbers: this run is skipped, the others still load
            if row and row["started"][:19] >= since:
                runs.append(row)
    runs.sort(key=lambda r: r["started"], reverse=True)
    return runs, errors


# Every run's report and logs are tens to a few hundred KB; refuse anything far larger.
MAX_REPORT_BYTES = 2 * 1024 * 1024
MAX_LOG_BYTES = 4 * 1024 * 1024


def logs_key(run_id: str) -> str:
    return f"{PREFIX}/{run_id}/logs.json"


def history_link(project: str, run_id: str) -> str:
    """This run's own page (stages, endpoints, charts), like the Locust console's /history/<run>."""
    return f"/reports/performance/{quote(project, safe='')}/{quote(run_id, safe='')}/history"


def tab_link(run_id: str) -> str:
    """This run's row on the Performance tab, opened with its report."""
    return f"/performance/?run={quote(run_id, safe='')}"


def logs_link(project: str, run_id: str) -> str:
    return f"/reports/performance/{quote(project, safe='')}/{quote(run_id, safe='')}/logs"


def _read_object(project: str, key: str, limit: int) -> bytes:
    obj = _client().get_object(Bucket=buckets()[project], Key=key)
    if obj.get("ContentLength", 0) > limit:
        raise ValueError("object too large")
    body = obj["Body"].read(limit + 1)
    if len(body) > limit:
        raise ValueError("object too large")
    return body


def report_html(project: str, run_id: str) -> str:
    """The run's report with its History and Logs links pointed at the portal.

    Locust writes those links to its own console (a full URL or a bare path,
    which would land on the portal and fail). Only those two hrefs change;
    Grafana/Splunk links are left alone. The caller checks access first."""
    html_text = _read_object(project, report_key(run_id), MAX_REPORT_BYTES).decode("utf-8", "replace")
    targets = {"View in History ↗": history_link(project, run_id), "View Logs ↗": logs_link(project, run_id)}

    def rewrite(match):
        label = match.group(2)
        return f'<a href="{targets[label]}"{match.group(1)}>{label}</a>' if label in targets else match.group(0)

    return _LINK.sub(rewrite, html_text)


def run_record(project: str, run_id: str) -> dict:
    """The run's full results.json, for its own page. The caller checks access first."""
    record = json.loads(_read_object(project, results_key(run_id), MAX_REPORT_BYTES))
    if not isinstance(record, dict):
        raise ValueError("not a run record")
    return record


def dashboard_links(project: str, run_id: str) -> dict[str, str]:
    """Grafana/Splunk links for the run window, as its report has them.

    The Locust page builds these from the runner's environment list, which the
    portal doesn't have; the report saved with the run already holds them."""
    try:
        html_text = _read_object(project, report_key(run_id), MAX_REPORT_BYTES).decode("utf-8", "replace")
    except (ClientError, ValueError):
        return {}
    links = {}
    for name in ("Grafana", "Splunk"):
        match = re.search(r'<a href="(https://[^"]+)"[^>]*>View ' + name + r" Dashboard ↗</a>", html_text)
        if match:
            links[name.lower()] = html.unescape(match.group(1))
    return links


def run_logs(project: str, run_id: str) -> list[dict]:
    """The run's saved log lines, oldest first. The caller checks access first."""
    data = json.loads(_read_object(project, logs_key(run_id), MAX_LOG_BYTES))
    lines = [("master", line) for line in data.get("master") or [] if isinstance(line, str)]
    for _, worker_lines in sorted((data.get("workers") or {}).items()):
        lines += [("worker", line) for line in worker_lines or [] if isinstance(line, str)]
    out = []
    for source, line in lines:
        level = _LOG_LEVEL.search(line)
        when = _LOG_TIME.search(line)
        out.append({"time": when.group(1) if when else "", "level": level.group(1) if level else "INFO",
                    "source": source, "text": "".join(c for c in line if c.isprintable())[:2000]})
    out.sort(key=lambda row: row["time"])
    return out


def results_key(run_id: str) -> str:
    return f"{PREFIX}/{run_id}/results.json"


def report_key(run_id: str) -> str:
    return f"{PREFIX}/{run_id}/report.html"


def is_run_id(run_id: str) -> bool:
    """A run id is one safe path segment, so it can't point outside its folder."""
    return (bool(run_id) and run_id != "." and "/" not in run_id and ".." not in run_id
            and "\\" not in run_id and len(run_id) <= 120
            and not any(ord(c) < 32 or ord(c) == 127 for c in run_id))


def report_link(project: str, run_id: str) -> str:
    """A shareable portal URL, independent of the lifetime of an S3 signature."""
    return f"/reports/performance/{quote(project, safe='')}/{quote(run_id, safe='')}.html"


def report_url(project: str, run_id: str) -> str:
    """A signed link to the run's HTML report. The caller checks access first."""
    bucket = buckets()[project]
    return _client().generate_presigned_url(
        "get_object", Params={"Bucket": bucket, "Key": report_key(run_id)}, ExpiresIn=URL_EXPIRY_SECONDS
    )
