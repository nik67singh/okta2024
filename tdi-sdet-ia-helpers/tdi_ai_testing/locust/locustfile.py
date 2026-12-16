"""
Locust load test — dual-mode: RPS Throughput Shape + Stress Test.

Serves a landing page at /tests where users choose the test mode and configure
parameters. Both shapes run on the same Locust instance.

Run locally:
    AGENT_NAME=<AGENT_NAME> \
    locust -f tdi_ai_testing/locust/locustfile.py

Then visit http://localhost:8089/tests to pick a test mode.

Run distributed (master + N workers via Docker Compose):
    AGENT_NAME=<AGENT_NAME> \
    locust -f tdi_ai_testing/locust/locustfile.py --distributed up

    Delegates to docker_compose.py — everything after --distributed (besides
    this file's own -f/--locustfile) is passed straight through to
    `docker compose`, e.g. `up -d`, `down`, `--config-queries up`.

ECS deployment:
    Baked into Docker image at /locustfile.py — accessed via ALB.
"""

import os
import sys

if "--distributed" in sys.argv:
    import subprocess

    _wrapper = os.path.join(os.path.dirname(__file__), "docker_compose.py")
    _compose_args = []
    _skip_next = False
    for _arg in sys.argv[1:]:
        if _skip_next:
            _skip_next = False
            continue
        if _arg == "--distributed":
            continue
        if _arg in ("-f", "--locustfile"):
            _skip_next = True
            continue
        _compose_args.append(_arg)

    _result = subprocess.run([sys.executable, _wrapper, *_compose_args])
    sys.exit(_result.returncode)

import copy
import html
import json
import logging
from pathlib import Path
import random
import re
import time
import uuid
from string import Template
from functools import wraps

from tdi_ai_testing.locust.portal_api import ControlError, RunController, live_metrics, log_entries, register_portal_api

from locust import LoadTestShape, constant_throughput, events, task
from locust.stats import StatsEntry

import tdi_ai_testing.locust.auth as _auth
from tdi_ai_testing.locust.locust_user import AUTH_CHECK_NAME_SUFFIX, AuthenticatedUser

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Global config — written by YAML config and /api/configure, read by shapes
# ---------------------------------------------------------------------------

from tdi_ai_testing.locust.config_loader import load_profile, validate_profile, get_queries, load_query_module, get_slack_modes, get_auth_modes
from tdi_ai_testing.locust.http_status import summarize_by_endpoint, is_pass as _status_is_pass
from tdi_ai_testing.locust.s3 import (
    local_config_only,
    fetch_queries as s3_fetch_queries,
    save_queries as s3_save_queries,
    load_queries as s3_load_queries,
    fetch_config as s3_fetch_config,
    save_config as s3_save_config,
    load_config as s3_load_config,
)
from tdi_ai_testing.locust.query_strategies import get as get_query_module
agent_name = os.environ.get("AGENT_NAME", "external_cs")
locust_base_dir = os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent_name}/locust")
config_path = os.environ.get("LOCUST_CONFIG_PATH", f"{locust_base_dir}/load_profile.yml")
CONFIG = load_profile(config_path)

# Pristine config-file state, captured before the S3 override below can replace CONFIG
_LOCAL_CONFIG = copy.deepcopy(CONFIG)


def _probe_s3_load(bucket: str, label: str, fetch) -> tuple[bool, str]:
    """Whether `label` (config/queries) is actually being served from S3 right now, and a
    short human-readable status for the /tests page's import-status banner. Read-only —
    doesn't affect what load_config()/load_queries() actually load, since those already
    fall back to local data internally on any S3 error without raising."""
    if local_config_only():
        return True, f"Local-only mode — using local {label}; shared S3 sync disabled."
    if not bucket:
        return True, f"No S3 bucket configured — using local {label}."
    try:
        fetch(bucket)
        return True, f"{label.capitalize()} loaded from S3."
    except FileNotFoundError:
        return True, f"No {label} found in S3 yet — seeded from local defaults."
    except Exception as exc:
        return False, f"Failed to load {label} from S3, using local defaults: {exc}"


# Always prefer the S3-hosted config over the local file — falls back to the
# local config (already loaded above) on any S3 error or if S3 has none yet.
_config_bucket = CONFIG["reporting"]["bucket"]
_config_sync_ok, _config_sync_msg = _probe_s3_load(_config_bucket, "config", s3_fetch_config)
if _config_bucket:
    try:
        CONFIG = validate_profile(s3_load_config(_config_bucket, CONFIG))
    except Exception as exc:
        logger.warning(
            "S3 config invalid, falling back to local config file and re-uploading it to S3: %s", exc
        )
        try:
            s3_save_config(_config_bucket, CONFIG)
        except Exception as save_exc:
            logger.warning("Failed to upload local config to S3: %s", save_exc)

QUERIES = s3_load_queries(
    CONFIG["reporting"]["bucket"],
    get_queries(CONFIG["queries_source"], agent_name),
)
_queries_sync_ok, _queries_sync_msg = _probe_s3_load(CONFIG["reporting"]["bucket"], "queries", s3_fetch_queries)

IMPORT_STATUS_OK = _config_sync_ok and _queries_sync_ok
IMPORT_STATUS_MESSAGE = f"{_config_sync_msg} {_queries_sync_msg}"

_LOCAL_QUERIES = get_queries(_LOCAL_CONFIG["queries_source"], agent_name)

load_query_module(CONFIG, agent_name)

_auth.auth_config = CONFIG.get("auth", {})

_BASE_SECRET_NAME = _auth.auth_config.get("secret_name")
_BASE_AUTH_BASE_URL = _auth.auth_config.get("auth_base_url")
_BASE_LOGIN_URL = _auth.auth_config.get("login_url")
_BASE_COOKIE_NAME = _auth.auth_config.get("cookie_name")
_BASE_LOGIN_FLOW = _auth.auth_config.get("login_flow")

_ENV_AUTH_OVERRIDE_KEYS = {
    "secret_name": "secret",
    "auth_base_url": "auth_base_url",
    "login_url": "login_url",
    "cookie_name": "cookie_name",
    "login_flow": "login_flow",
}
_BASE_AUTH_VALUES = {
    "secret_name": _BASE_SECRET_NAME,
    "auth_base_url": _BASE_AUTH_BASE_URL,
    "login_url": _BASE_LOGIN_URL,
    "cookie_name": _BASE_COOKIE_NAME,
    "login_flow": _BASE_LOGIN_FLOW,
    "use_static_cookie": _auth.auth_config.get("use_static_cookie", False),
    "static_cookie": "",  # pasted in the web UI; session-only, never persisted
}

def _apply_env_auth_overrides(env_name: str | None) -> None:
    """Point auth at the selected environment's secret/auth_base_url/login_url/cookie_name
    (or each field's base auth.* value when the environment has no override for it).

    Mutates auth_config in place; auth._ensure_secrets_loaded() reloads from Secrets Manager
    on the next auth call whenever secret_name changes. Invalidates the cached cookie whenever
    anything changes, so switching environments re-authenticates instead of reusing a cookie
    obtained under the previous settings. Runs on the master/standalone (from _persist_fields)
    and, via the worker_config broadcast, on each worker before its users authenticate."""
    env = next((e for e in CONFIG.get("environments", []) if e.get("name") == env_name), None) if env_name else None
    changed = False
    # Not per-environment: the single "Use Static Cookie" setting applies to whichever
    # environment is selected.
    for static_key in ("use_static_cookie", "static_cookie"):
        if _auth.auth_config.get(static_key) != _BASE_AUTH_VALUES[static_key]:
            _auth.auth_config[static_key] = _BASE_AUTH_VALUES[static_key]
            changed = True
    for auth_key, env_key in _ENV_AUTH_OVERRIDE_KEYS.items():
        resolved = (env.get(env_key) if env else None) or _BASE_AUTH_VALUES[auth_key]
        if _auth.auth_config.get(auth_key) != resolved:
            _auth.auth_config[auth_key] = resolved
            changed = True
    if changed:
        logger.info(
            "Auth config updated (environment=%s, secret=%s, use_static_cookie=%s)",
            env_name or "—", _auth.auth_config.get("secret_name"),
            _auth.auth_config.get("use_static_cookie"),
        )
        _auth._invalidate_cache()


def resolve_headers(config: dict) -> dict:
    """Extra request headers for the selected environment: top-level `headers` with the
    environment's own `headers` merged over them, per key.

    Exposed for query methods (`from tdi_ai_testing.locust.locustfile import
    resolve_headers` is not needed — they receive `config` and can call
    config-independent helpers, so this is also re-exported via the config dict as
    config["resolved_headers"] by _build_worker_config for worker-side use).

    Merging per key rather than replacing wholesale means an environment only has to
    declare the headers that actually differ there — typically an id registered
    separately per environment, where silently sending uat's value at dev would
    exercise the wrong target and produce believable but meaningless numbers.
    """
    headers = dict(config.get("headers") or {})
    env_name = config.get("environment")
    if env_name:
        env = next(
            (e for e in config.get("environments", []) if e.get("name") == env_name),
            None,
        )
        if env:
            headers.update(env.get("headers") or {})
    return headers

# One-shot/burst runs end on completion, not on a clock. This sentinel is used as the
# single stage's "duration" so the collector never closes the stage on elapsed time and
# as an absolute wall-clock safety cap in StressTestShape.tick (streams carry their own
# request timeout, so all tasks always finish well before 24h).
_ONE_SHOT_MAX_DURATION = 86400

def _stages_to_list(stages: dict) -> list[list]:
    phases = []
    for s in stages:
        p = [s['target_rps'], s['ramp_seconds'], s['hold_seconds']]
        phases.append(p)
    return phases

def _expand_stages(stages: list) -> list[dict]:
    """Expand [rps, ramp, hold] into flat list of phases for shape + stats."""
    phases = []
    for s in stages:
        target_rps = s[0]
        ramp_sec = s[1] if len(s) > 2 else 30
        hold_sec = s[2] if len(s) > 2 else s[1]
        if ramp_sec > 0:
            phases.append({
                "type": "ramp",
                "target_rps": target_rps,
                "target_users": None,
                "duration": ramp_sec,
                "label": f"Ramp → {target_rps} RPS ({ramp_sec}s)",
            })
        phases.append({
            "type": "hold",
            "target_rps": target_rps,
            "target_users": None,
            "duration": hold_sec,
            "label": f"Hold {target_rps} RPS for {hold_sec}s",
        })
    return phases

def _safe_json_for_script(data) -> str:
    """JSON-encode for embedding as the raw text of a <script type="application/json"> block.

    Escaping "</" to "<\\/" prevents a literal "</script>" substring in the data
    (e.g. free-text query content) from prematurely closing the tag — "\\/" is a
    valid JSON escape for "/" and round-trips through JSON.parse unchanged.
    """
    return json.dumps(data).replace("</", "<\\/")


def _expand_stress_stages(stages: list) -> list[dict]:
    """Expand [{duration, users, spawn_rate}, ...] into flat list of phases for stats.

    Like RPS stages, stress stage "duration" is the length of that stage in
    seconds, not cumulative time-from-start — matches StressTestShape.tick()'s
    own boundary check.

    One-shot/burst mode ignores per-stage duration entirely: each stage fires its exact
    Users count once, in order, advancing to the next only after the current stage's
    requests have all completed — see StressTestShape.tick(). Each stage keeps its own
    phase (so the per-stage table still shows every burst), given the sentinel duration so
    the collector never closes it on elapsed time; the shape drives transitions instead.
    """
    if CONFIG.get("one_shot"):
        return [{
            "type": "hold",
            "target_rps": None,
            "target_users": s["users"],
            "duration": _ONE_SHOT_MAX_DURATION,
            "label": f"Fire {s['users']} users once (one-shot)",
        } for s in stages]
    phases = []
    for s in stages:
        phases.append({
            "type": "hold",
            "target_rps": None,
            "target_users": s["users"],
            "duration": s["duration"],
            "label": f"Hold {s['users']} users for {s['duration']}s",
        })
    return phases


def _estimate_test_extent(mode: str) -> tuple[float, int]:
    """Estimate (total duration in seconds, peak concurrent users) for the currently
    configured `mode` stages — used by the excessive-test-run guardrail check before a
    test starts. Mirrors the pool-sizing formulas in RpsThroughputShape.tick() and
    StressTestShape.tick(); keep in sync if those change.
    """
    if mode == "rps":
        phases = _expand_stages(CONFIG["rps_stages"])
        pool_multiplier = CONFIG["worker_pool"]["pool_multiplier"]
        max_total_users = CONFIG["guardrails"]["max_total_users"]
        duration = sum(p["duration"] for p in phases)
        peak_users = max(
            (min(max(int(p["target_rps"] * pool_multiplier), 10), max_total_users) for p in phases),
            default=0,
        )
        return duration, peak_users

    stages = CONFIG["stress_stages"]
    if CONFIG.get("one_shot"):
        return -1, max((s["users"] for s in stages), default=0)
    duration = sum(s["duration"] for s in stages)
    peak_users = max((s["users"] for s in stages), default=0)
    return duration, peak_users


CONFIG["rps_stages"] = _stages_to_list(CONFIG["rps_stages"])
CONFIG["queries"] = QUERIES
CONFIG["environment"] = None
CONFIG["host_override"] = ""

# Slack notification modes, auto-discovered from the schema's reporting/slack/mode
# enum so the Tests-page dropdown never drifts from the allowed values.
SLACK_MODES = get_slack_modes()
SLACK_MODE_LABELS = {m: m.replace("_", " ") for m in SLACK_MODES}

AUTH_MODES = get_auth_modes()

# Snapshot of the config-FILE-derived state (never the S3-hosted one — see _LOCAL_CONFIG),
# taken before any UI edits — restored by the "Reset to Default" button on the Tests page.
_DEFAULT_STATE = {
    "mode": _LOCAL_CONFIG["test_mode"],
    "rps_stages": _stages_to_list(_LOCAL_CONFIG["rps_stages"]),
    "stress_stages": copy.deepcopy(_LOCAL_CONFIG["stress_stages"]),
    "host": _LOCAL_CONFIG["agent"]["host"],
    "queries": copy.deepcopy(_LOCAL_QUERIES),
    "environment": None,
    "host_override": "",
    "environments": copy.deepcopy(_LOCAL_CONFIG.get("environments", [])),
    "endpoints": copy.deepcopy(_LOCAL_CONFIG.get("endpoints", {})),
    "headers": copy.deepcopy(_LOCAL_CONFIG.get("headers", {})),
    "retrieval_k": _LOCAL_CONFIG.get("retrieval_k", 5),
    "min_results": _LOCAL_CONFIG.get("min_results", 1),
    "ip_spoofing": copy.deepcopy(_LOCAL_CONFIG.get("ip_spoofing", {})),
    "rate_limit_phrases": copy.deepcopy(_LOCAL_CONFIG.get("rate_limit_phrases", [])),
    "prefix": _LOCAL_CONFIG.get("reporting", {}).get("prefix", "test-results"),
    "slack": copy.deepcopy(_LOCAL_CONFIG.get("reporting", {}).get("slack", {})),
    "failure_threshold": _LOCAL_CONFIG.get("reporting", {}).get("failure_threshold", 20),
    "generate_reports": _LOCAL_CONFIG.get("reporting", {}).get("generate_reports", True),
    "one_shot": _LOCAL_CONFIG.get("one_shot", False),
    "worker_pool": copy.deepcopy(_LOCAL_CONFIG.get("worker_pool", {})),
    "guardrails": copy.deepcopy(_LOCAL_CONFIG.get("guardrails", {})),
    "auth": copy.deepcopy(_LOCAL_CONFIG.get("auth", {})),
}

def _build_config_snapshot() -> dict:
    """Build a load_profile.yml-shaped dict reflecting the current effective config, for
    uploading to S3 alongside the queries. CONFIG carries rps_stages in the flat runtime
    shape ([[rps, ramp, hold], ...] — see where it's normalized, above) and a few
    session-only keys the on-disk shape has no room for (queries, which are uploaded to
    their own S3 location instead; environment/host_override, pure UI selection state) —
    both are fixed up here before this goes to disk.
    """
    snapshot = copy.deepcopy(CONFIG)
    snapshot["rps_stages"] = [
        {"target_rps": rps, "ramp_seconds": ramp, "hold_seconds": hold}
        for rps, ramp, hold in CONFIG["rps_stages"]
    ]
    snapshot.pop("queries", None)
    # A pasted session cookie is a credential — never upload it to S3.
    snapshot.get("auth", {}).pop("static_cookie", None)
    snapshot.pop("environment", None)
    snapshot.pop("host_override", None)
    return snapshot

def _sync_to_s3() -> None:
    """Push the current queries and effective config to S3 — called when Run Test is
    executed, so the S3-hosted copies (loaded back on next startup) stay current."""
    if local_config_only():
        return
    bucket = CONFIG["reporting"]["bucket"]
    if not bucket:
        return
    try:
        s3_save_queries(bucket, CONFIG["queries"])
    except Exception as exc:
        logger.warning("S3 queries save failed: %s", exc)
    try:
        s3_save_config(bucket, _build_config_snapshot())
    except Exception as exc:
        logger.warning("S3 config save failed: %s", exc)


# ---------------------------------------------------------------------------
# Stat tracking
# ---------------------------------------------------------------------------

# Stat key for the primary (final) request step — matches the name= used in query_methods
def _compute_stat_endpoint() -> str:
    return next(reversed(CONFIG.get("endpoints", {}).values()), CONFIG["agent"]["default_endpoint"])

_STAT_ENDPOINT = _compute_stat_endpoint()

# Locust method label for the synthetic per-status-code stats entries _track_status_codes()
# logs below, e.g. ("200|/v1/chat/wait", "STATUS") — kept distinct from real HTTP methods
# (GET/POST) so it never collides with an actual endpoint's own stats entry.
_STATUS_TRACK_METHOD = "STATUS"

_STATUS_KEY_SEP = "|"

def _track_status_codes(environment) -> None:
    """Log every real response's HTTP status code, per endpoint, into its own stats entry,
    independent of whatever name query_methods.py assigns to the request.
    """
    def _listener(name, response_time, response_length, **kwargs):
        if name.endswith(AUTH_CHECK_NAME_SUFFIX):
            return
        status_code = getattr(kwargs.get("response"), "status_code", None)
        if not status_code:
            return
        endpoint = name.split(" [", 1)[0]
        composite = f"{status_code}{_STATUS_KEY_SEP}{endpoint}"
        environment.stats.get(composite, _STATUS_TRACK_METHOD).log(response_time, response_length)
    environment.events.request.add_listener(_listener)

def _status_counts_from_stats(stats) -> dict[str, dict[str, int]]:
    """All-time count per endpoint per HTTP status code, read from the synthetic per-code
    stats entries logged by _track_status_codes(): {endpoint: {code: count}}."""
    result: dict[str, dict[str, int]] = {}
    for (composite, method), entry in stats.entries.items():
        if method != _STATUS_TRACK_METHOD or not entry.num_requests:
            continue
        code, _, endpoint = composite.partition(_STATUS_KEY_SEP)
        result.setdefault(endpoint, {})[code] = entry.num_requests
    return result

def _auth_check_deltas(stats) -> tuple[int, int]:
    """(num_requests, num_failures) for AuthenticatedUser's startup auth check.

    It's infrastructure, not a load-test query — issued once per user via
    self.client so Locust's connection-error handling still applies (see
    locust_user.py), but its count must not inflate "total requests/failures"
    in the Stats/History pages or the Slack failure-rate math. Callers
    subtract this from environment.stats.total before using it.
    """
    entry = stats.get(f"{CONFIG['agent']['default_endpoint']}{AUTH_CHECK_NAME_SUFFIX}", "GET")
    return (entry.num_requests, entry.num_failures) if entry else (0, 0)

_NON_RESPONSE_METHODS = {"TTFT", "COMPLETE", "EXCL"}

def _non_response_deltas(stats) -> tuple[int, int]:
    """(num_requests, num_failures) summed across every stats entry whose method
    is in _NON_RESPONSE_METHODS (synthetic timing events fired alongside a real 
    streamed request, not real HTTP calls of their own). Callers subtract this 
    from environment.stats.total (alongside _auth_check_deltas) before treating 
    the number as a real total — see _take_snapshot(), whose own ttft_entry/complete_entry 
    lookups are for latency values only and must NOT be subtracted again on top of this, 
    or a completed stream's real request gets double/triple-cancelled out 
    (undercounting the total)."""
    requests = failures = 0
    for (_, method), entry in stats.entries.items():
        if method in _NON_RESPONSE_METHODS:
            requests += entry.num_requests
            failures += entry.num_failures
    return (requests, failures)

def _completed_tasks(stats) -> int:
    """Number of task iterations (i.e. USERS) that have finished, aggregated across
    all workers. Returns a count in units of users/tasks — NEVER HTTP requests — so it can
    be compared directly against the configured user count without double-counting.

    A single user's task is a SEQUENCE of calls that counts as ONE completion. For Okta-One,
    send_query fires two calls per user: (1) create thread, then (2) run/stream
    using that thread_id — but the user only completes ONCE, at the end of the chain. The
    task terminates either with a failure at an intermediate endpoint (short-circuit return,
    e.g. thread-create fails → no stream call is made) or with any response at the FINAL
    endpoint (the streamed message). So:

        completed users = (responses at the final endpoint)
                        + (failures at any earlier endpoint that short-circuited)

    A successful intermediate call (e.g. a 201 create) is deliberately NOT counted — it is
    followed by the final-endpoint call, which is what gets counted — so each user is tallied
    exactly once even though it made multiple HTTP requests. Reads the synthetic
    per-status-code entries from _track_status_codes() (already worker-aggregated on the
    master, and already excluding auth checks and TTFT timing events)."""
    counts = _status_counts_from_stats(stats)
    endpoints = list(CONFIG.get("endpoints", {}).values())
    if not endpoints:
        return sum(sum(codes.values()) for codes in counts.values())
    final = endpoints[-1]
    completed = sum(counts.get(final, {}).values())
    for ep in endpoints[:-1]:
        completed += sum(n for code, n in counts.get(ep, {}).items() if not _status_is_pass(code))
    return completed


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

class CircularLogBuffer(logging.Handler):
    """Captures log lines in a circular buffer for the /logs page."""

    def __init__(self, max_lines=500):
        super().__init__()
        from collections import deque
        self._buffer = deque(maxlen=max_lines)
        self.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s — %(message)s"))

    def emit(self, record):
        self._buffer.append(self.format(record))

    def get_lines(self) -> list[str]:
        return list(self._buffer)


_log_buffer = CircularLogBuffer(max_lines=500)
logging.getLogger().addHandler(_log_buffer)
logging.getLogger("locust").addHandler(_log_buffer)


def _log_timestamp_now() -> str:
    """Local-clock timestamp in the same 'YYYY-MM-DD HH:MM:SS,mmm' shape
    logging.Formatter's asctime produces, so it can be compared directly
    against captured log lines to bound a run's log window."""
    from datetime import datetime

    now = datetime.now()
    return now.strftime("%Y-%m-%d %H:%M:%S,") + f"{now.microsecond // 1000:03d}"


# Mirrors extractTimestamp() in LOGS_PAGE_HTML's client-side JS, so server-side
# run-window filtering agrees with the chronological sort the page already does.
_LOG_TS_BRACKET_RE = re.compile(r"^\[([^\]]+)\]")
_LOG_TS_PREFIX_RE = re.compile(r"^([^\[]+?)\s*\[")


def _extract_log_timestamp(line: str) -> str:
    m = _LOG_TS_BRACKET_RE.match(line)
    if m:
        return m.group(1)
    m = _LOG_TS_PREFIX_RE.match(line)
    if m:
        return m.group(1).strip()
    return ""


def _filter_logs_by_window(data: dict, start_ts: str, end_ts: str | None = None) -> dict:
    """Filter the {"app": [...], "master": [...], "workers": {id: [...]}} shape
    returned by /api/logs down to lines whose timestamp falls in [start_ts, end_ts].
    end_ts=None means open-ended (live — everything from start_ts to now). Lines
    with no parseable timestamp are kept rather than silently dropped."""

    def keep(line: str) -> bool:
        ts = _extract_log_timestamp(line)
        if not ts:
            return True
        if ts < start_ts:
            return False
        if end_ts is not None and ts > end_ts:
            return False
        return True

    return {
        "app": [l for l in data.get("app", []) if keep(l)],
        "master": [l for l in data.get("master", []) if keep(l)],
        "workers": {
            worker_id: [l for l in lines if keep(l)]
            for worker_id, lines in (data.get("workers") or {}).items()
        },
    }


def _collect_run_logs(environment, start_ts: str, end_ts: str | None = None) -> dict:
    from locust.log import get_logs as get_master_logs

    data = {
        "app": _log_buffer.get_lines(),
        "master": get_master_logs(),
        "workers": environment.worker_logs,
    }
    return _filter_logs_by_window(data, start_ts, end_ts)


# ---------------------------------------------------------------------------
# Per-stage stats — uses Locust's built-in stats, snapshotted at stage transitions.
# No custom collector or worker reports needed. Master reads from environment.stats.
# ---------------------------------------------------------------------------

class StageStatsCollector:
    """
    Snapshots Locust's built-in stats at each stage boundary.
    Runs ONLY on the master — reads from environment.stats which is already
    aggregated from all workers by Locust's internal reporting.
    """

    def __init__(self):
        self.stages: list[list[int]] = []
        self.phases: list[dict] = []
        self.results: list[dict] = []
        self._current_idx = -1
        self._test_start: float = 0.0
        self._finalized = False
        self._environment = None
        self._prev_snapshot = None

    def configure(self, stages: list, environment=None, mode: str = "rps"):
        self.stages = stages
        self.phases = _expand_stress_stages(stages) if mode == "stress" else _expand_stages(stages)
        self._environment = environment
        self._current_idx = 0
        self._test_start = time.time()
        self._finalized = False
        self._prev_snapshot = self._take_snapshot()
        self.results = []
        for i, p in enumerate(self.phases):
            self.results.append({
                "stage": i + 1,
                "type": p["type"],
                "label": p["label"],
                "rps_target": p["target_rps"],
                "target_users": p["target_users"],
                "duration_sec": p["duration"],
                "elapsed_sec": 0,
                "start_time": time.time() if i == 0 else 0,
                "end_time": 0,
                "status": "active" if i == 0 else "pending",
                "requests": 0,
                "failures": 0,
                "status_counts": {},
                "endpoints": {},
                "actual_rps": 0,
                "success_rate": 0,
                # Task-flow accounting (one unit per task; see _apply_task_accounting)
                "sent": 0,
                "completed": 0,
                "fail": 0,
                "in_progress": 0,
                # Success-only (200) latency
                "avg_ms": 0,
                "p95_ms": 0,
                "p99_ms": 0,
                # All-inclusive (200 + errors) latency
                "all_avg_ms": 0,
                "all_p95_ms": 0,
                "all_p99_ms": 0,
                # Time to first token (send → first streamed SSE event)
                "ttft_avg_ms": 0,
                "ttft_p95_ms": 0,
                "ttft_p99_ms": 0,
                # Full completion (send → last streamed SSE event)
                "complete_avg_ms": 0,
                "complete_p95_ms": 0,
                "complete_p99_ms": 0,
            })

    def _take_snapshot(self) -> dict:
        if not self._environment or not self._environment.stats:
            return {"requests": 0, "failures": 0,
                    "status_counts": {},
                    "avg": 0, "p95": 0, "p99": 0,
                    "all_avg": 0, "all_p95": 0, "all_p99": 0,
                    "ttft_avg": 0, "ttft_p95": 0, "ttft_p99": 0,
                    "complete_avg": 0, "complete_p95": 0, "complete_p99": 0,
                    "by_endpoint": {}}
        total = self._environment.stats.total
        success_entry = self._environment.stats.get(_STAT_ENDPOINT, "POST")
        auth_check_requests, auth_check_failures = _auth_check_deltas(self._environment.stats)
        non_response_requests, non_response_failures = _non_response_deltas(self._environment.stats)
        # Time-to-first-token and full-completion, each fired as its own metric from query_methods.
        ttft_entry = self._environment.stats.get(f"{_STAT_ENDPOINT} [ttft]", "TTFT")
        complete_entry = self._environment.stats.get(f"{_STAT_ENDPOINT} [complete]", "COMPLETE")

        s_avg = success_entry.avg_response_time or 0 if success_entry else 0
        s_p95 = success_entry.get_response_time_percentile(0.95) or 0 if success_entry else 0
        s_p99 = success_entry.get_response_time_percentile(0.99) or 0 if success_entry else 0

        t_avg = ttft_entry.avg_response_time or 0 if ttft_entry else 0
        t_p95 = ttft_entry.get_response_time_percentile(0.95) or 0 if ttft_entry else 0
        t_p99 = ttft_entry.get_response_time_percentile(0.99) or 0 if ttft_entry else 0

        c_avg = complete_entry.avg_response_time or 0 if complete_entry else 0
        c_p95 = complete_entry.get_response_time_percentile(0.95) or 0 if complete_entry else 0
        c_p99 = complete_entry.get_response_time_percentile(0.99) or 0 if complete_entry else 0

        # TTFT and COMPLETE are fired as their own request_events, so Locust counts them in
        # stats.total.num_requests — but they're derived timing metrics, not HTTP calls.
        total_requests = total.num_requests - auth_check_requests - non_response_requests
        total_failures = total.num_failures - auth_check_failures - non_response_failures

        return {
            "requests": total_requests,
            "failures": total_failures,
            "status_counts": _status_counts_from_stats(self._environment.stats),
            # Success-only latency (200 responses)
            "avg": s_avg,
            "p95": s_p95,
            "p99": s_p99,
            # All-inclusive latency (200 + actual error times including 29s timeouts)
            "all_avg": total.avg_response_time or 0,
            "all_p95": total.get_response_time_percentile(0.95) or 0,
            "all_p99": total.get_response_time_percentile(0.99) or 0,
            # Time-to-first-token (send → first streamed SSE event)
            "ttft_avg": t_avg,
            "ttft_p95": t_p95,
            "ttft_p99": t_p99,
            # Full completion (send → last streamed SSE event = whole answer streamed)
            "complete_avg": c_avg,
            "complete_p95": c_p95,
            "complete_p99": c_p99,
            # Per-endpoint success-only + TTFT latency, keyed by the friendly name from
            # CONFIG["endpoints"] (e.g. "thread", "stream") — same success/TTFT stats entries
            # as above, just one per configured endpoint instead of only the final one.
            "by_endpoint": self._endpoint_latency_snapshot(),
        }

    def _endpoint_latency_snapshot(self) -> dict:
        stats = self._environment.stats
        out = {}
        for friendly_name, stat_name in CONFIG.get("endpoints", {}).items():
            entry = stats.get(stat_name, "POST")
            ttft_entry = stats.get(f"{stat_name} [ttft]", "TTFT")
            complete_entry = stats.get(f"{stat_name} [complete]", "COMPLETE")
            all_entry = self._merge_endpoint_entries(stats, stat_name)
            out[friendly_name] = {
                "avg": entry.avg_response_time or 0,
                "p95": entry.get_response_time_percentile(0.95) or 0,
                "p99": entry.get_response_time_percentile(0.99) or 0,
                "all_avg": all_entry.avg_response_time or 0,
                "all_p95": all_entry.get_response_time_percentile(0.95) or 0,
                "all_p99": all_entry.get_response_time_percentile(0.99) or 0,
                "ttft_avg": ttft_entry.avg_response_time or 0,
                "ttft_p95": ttft_entry.get_response_time_percentile(0.95) or 0,
                "ttft_p99": ttft_entry.get_response_time_percentile(0.99) or 0,
                "complete_avg": complete_entry.avg_response_time or 0,
                "complete_p95": complete_entry.get_response_time_percentile(0.95) or 0,
                "complete_p99": complete_entry.get_response_time_percentile(0.99) or 0,
            }
        return out

    @staticmethod
    def _merge_endpoint_entries(stats, stat_name: str) -> StatsEntry:
        """Merge every real (POST) stats entry for one endpoint — the clean-success entry
        (named exactly `stat_name`) plus every error-renamed variant (e.g. "<stat_name> [503]",
        see send_query's response.request_meta["name"] = ... failure paths) — into a
        single StatsEntry, so avg/percentile reflect ALL requests to this endpoint, not just
        the successes. Matches "POST" name.split(" [", 1)[0] == stat_name; this naturally
        excludes that endpoint's own TTFT entry (method "TTFT") and the STATUS-tracking
        synthetic entries (method "STATUS", "|"-separated composite name)."""
        merged = StatsEntry(stats, stat_name, "POST", use_response_times_cache=False)
        for (name, method), entry in stats.entries.items():
            if method == "POST" and name.split(" [", 1)[0] == stat_name:
                merged.extend(entry)
        return merged

    def _endpoint_breakdown(self, status_counts: dict, latency_snapshot: dict, duration: float) -> dict:
        """Per-endpoint requests/failures/RPS/latency for one stage, keyed by the friendly
        name from CONFIG["endpoints"] — mirrors the stage-level fields above but scoped to
        a single endpoint's own delta status counts (`status_counts`, keyed by stat name)
        and latency snapshot (`by_endpoint`, keyed by friendly name)."""
        out = {}
        prev_success = None  # None until the first endpoint; then the prior endpoint's successes
        for friendly_name, stat_name in CONFIG.get("endpoints", {}).items():
            codes = status_counts.get(stat_name, {})
            requests = sum(codes.values())
            failures = sum(count for code, count in codes.items() if not _status_is_pass(code))
            completed = requests - failures  # 2xx/3xx passes
            # Task-flow accounting (see also stage-level _apply_task_accounting): how many
            # tasks were SENT into this endpoint. The first endpoint is entered once per task
            # (= its own request count; in-flight first-calls are fast and unmeasured, ~0);
            # every later endpoint is entered once per SUCCESS at the previous endpoint (a
            # success is what triggers the next call, e.g. create-thread 201 → run/stream).
            # In-progress = sent here but not yet returned = the create/stream-style gap.
            sent = requests if prev_success is None else prev_success
            in_progress = max(sent - requests, 0)
            lat = latency_snapshot.get(friendly_name, {})
            out[friendly_name] = {
                "requests": requests,
                "failures": failures,
                "status_counts": codes,
                "success_rate": round((requests - failures) / requests * 100, 1) if requests > 0 else 0,
                "actual_rps": round(requests / duration, 1) if duration > 0 else 0,
                # Task-flow columns (one unit per task, not per HTTP request)
                "sent": sent,
                "completed": completed,
                "fail": failures,
                "in_progress": in_progress,
                "avg_ms": round(lat.get("avg", 0), 0),
                "p95_ms": round(lat.get("p95", 0), 0),
                "p99_ms": round(lat.get("p99", 0), 0),
                "all_avg_ms": round(lat.get("all_avg", 0), 0),
                "all_p95_ms": round(lat.get("all_p95", 0), 0),
                "all_p99_ms": round(lat.get("all_p99", 0), 0),
                "ttft_avg_ms": round(lat.get("ttft_avg", 0), 0),
                "ttft_p95_ms": round(lat.get("ttft_p95", 0), 0),
                "ttft_p99_ms": round(lat.get("ttft_p99", 0), 0),
                "complete_avg_ms": round(lat.get("complete_avg", 0), 0),
                "complete_p95_ms": round(lat.get("complete_p95", 0), 0),
                "complete_p99_ms": round(lat.get("complete_p99", 0), 0),
            }
            prev_success = completed
        return out

    @staticmethod
    def _apply_task_accounting(r: dict) -> None:
        """Stage-level task-flow totals from the per-endpoint breakdown (r["endpoints"]).
        One unit per TASK (not per HTTP request): a task is Sent when it starts (enters the
        first endpoint), Completed when it finishes the whole chain (final endpoint success),
        Failed if it fails at any endpoint, and In Progress otherwise (e.g. create done but
        stream still running / cut off at stop). So Sent = Completed + Fail + In Progress."""
        eps = list((r.get("endpoints") or {}).values())
        if not eps:
            r["sent"] = r["completed"] = r["fail"] = r["in_progress"] = 0
            return
        r["sent"] = eps[0]["sent"]
        r["completed"] = eps[-1]["completed"]
        r["fail"] = sum(e["fail"] for e in eps)
        r["in_progress"] = max(r["sent"] - r["completed"] - r["fail"], 0)

    def check_stage_transition(self):
        """Called from shape tick() — checks if we need to advance to next phase."""
        if self._finalized or self._test_start == 0:
            return
        # One-shot runs advance by completion, not by the clock — StressTestShape drives
        # transitions via set_active_stage(); the duration-based logic below is bypassed.
        if CONFIG.get("one_shot"):
            return
        elapsed = time.time() - self._test_start
        cumulative = 0
        for i, phase in enumerate(self.phases):
            cumulative += phase["duration"]
            if elapsed < cumulative:
                if i != self._current_idx:
                    self._close_stage(self._current_idx)
                    self._current_idx = i
                    self.results[i]["start_time"] = time.time()
                    self.results[i]["status"] = "active"
                    self._prev_snapshot = self._take_snapshot()
                return
        # Past all phases
        if self._current_idx < len(self.phases):
            self._close_stage(self._current_idx)

    def set_active_stage(self, idx: int):
        """Completion-driven stage advance for one-shot mode (no duration clock).

        Closes each stage up to `idx` and activates it, snapshotting stats at every
        boundary so each stage's numbers are its own delta. Only ever moves forward; the
        shape calls this with the index of the stage still being fired."""
        if self._finalized or idx <= self._current_idx:
            return
        while self._current_idx < idx and self._current_idx < len(self.results):
            self._close_stage(self._current_idx)
            self._current_idx += 1
            if self._current_idx < len(self.results):
                self.results[self._current_idx]["start_time"] = time.time()
                self.results[self._current_idx]["status"] = "active"
                self._prev_snapshot = self._take_snapshot()

    def _close_stage(self, idx):
        """Snapshot stats delta for the completed stage."""
        if idx < 0 or idx >= len(self.results):
            return
        now_snap = self._take_snapshot()
        r = self.results[idx]
        r["end_time"] = time.time()
        r["status"] = "done"
        r["requests"] = now_snap["requests"] - self._prev_snapshot["requests"]
        r["failures"] = now_snap["failures"] - self._prev_snapshot["failures"]
        prev_counts = self._prev_snapshot.get("status_counts", {})
        r["status_counts"] = {
            endpoint: {
                code: count - prev_counts.get(endpoint, {}).get(code, 0)
                for code, count in codes.items()
            }
            for endpoint, codes in now_snap["status_counts"].items()
        }
        duration = r["end_time"] - r["start_time"]
        r["elapsed_sec"] = round(duration, 0)
        r["actual_rps"] = round(r["requests"] / duration, 1) if duration > 0 else 0
        r["success_rate"] = round((r["requests"] - r["failures"]) / r["requests"] * 100, 1) if r["requests"] > 0 else 0
        # Success-only latency (200 responses)
        r["avg_ms"] = round(now_snap["avg"], 0)
        r["p95_ms"] = round(now_snap["p95"], 0)
        r["p99_ms"] = round(now_snap["p99"], 0)
        # All-inclusive latency (200 + errors)
        r["all_avg_ms"] = round(now_snap["all_avg"], 0)
        r["all_p95_ms"] = round(now_snap["all_p95"], 0)
        r["all_p99_ms"] = round(now_snap["all_p99"], 0)
        # Time to first token
        r["ttft_avg_ms"] = round(now_snap["ttft_avg"], 0)
        r["ttft_p95_ms"] = round(now_snap["ttft_p95"], 0)
        r["ttft_p99_ms"] = round(now_snap["ttft_p99"], 0)
        # Full completion (send → last streamed SSE event)
        r["complete_avg_ms"] = round(now_snap["complete_avg"], 0)
        r["complete_p95_ms"] = round(now_snap["complete_p95"], 0)
        r["complete_p99_ms"] = round(now_snap["complete_p99"], 0)
        r["endpoints"] = self._endpoint_breakdown(r["status_counts"], now_snap["by_endpoint"], duration)
        self._apply_task_accounting(r)

    def update_active(self):
        """Update the currently active stage with live stats."""
        if self._finalized or self._current_idx < 0:
            return
        idx = self._current_idx
        r = self.results[idx]
        now_snap = self._take_snapshot()
        r["requests"] = now_snap["requests"] - self._prev_snapshot["requests"]
        r["failures"] = now_snap["failures"] - self._prev_snapshot["failures"]
        prev_counts = self._prev_snapshot.get("status_counts", {})
        r["status_counts"] = {
            endpoint: {
                code: count - prev_counts.get(endpoint, {}).get(code, 0)
                for code, count in codes.items()
            }
            for endpoint, codes in now_snap["status_counts"].items()
        }
        duration = time.time() - r["start_time"]
        r["elapsed_sec"] = round(duration, 0)
        r["actual_rps"] = round(r["requests"] / duration, 1) if duration > 0 else 0
        r["success_rate"] = round((r["requests"] - r["failures"]) / r["requests"] * 100, 1) if r["requests"] > 0 else 0
        # Success-only latency
        r["avg_ms"] = round(now_snap["avg"], 0)
        r["p95_ms"] = round(now_snap["p95"], 0)
        r["p99_ms"] = round(now_snap["p99"], 0)
        # All-inclusive latency
        r["all_avg_ms"] = round(now_snap["all_avg"], 0)
        r["all_p95_ms"] = round(now_snap["all_p95"], 0)
        r["all_p99_ms"] = round(now_snap["all_p99"], 0)
        # Time to first token
        r["ttft_avg_ms"] = round(now_snap["ttft_avg"], 0)
        r["ttft_p95_ms"] = round(now_snap["ttft_p95"], 0)
        r["ttft_p99_ms"] = round(now_snap["ttft_p99"], 0)
        # Full completion (send → last streamed SSE event)
        r["complete_avg_ms"] = round(now_snap["complete_avg"], 0)
        r["complete_p95_ms"] = round(now_snap["complete_p95"], 0)
        r["complete_p99_ms"] = round(now_snap["complete_p99"], 0)
        r["endpoints"] = self._endpoint_breakdown(r["status_counts"], now_snap["by_endpoint"], duration)
        self._apply_task_accounting(r)

    def current_success_rate(self):
        """Live success rate (0-100) for the currently active stage, or None if there's no
        active stage yet or it hasn't seen any requests — used by the abort-on-low-success
        guardrail, which shouldn't act on a stage that has no data yet.
        """
        self.check_stage_transition()
        if self._finalized or self._current_idx < 0 or self._current_idx >= len(self.results):
            return None
        self.update_active()
        r = self.results[self._current_idx]
        if r["requests"] == 0:
            return None
        return r["success_rate"]

    def finalize(self):
        self._finalized = True
        if self._current_idx >= 0 and self._current_idx < len(self.results):
            if self.results[self._current_idx]["end_time"] == 0:
                self._close_stage(self._current_idx)
        # Close any remaining active phases
        for r in self.results:
            if r["status"] == "active":
                r["status"] = "done"
                if r["end_time"] == 0:
                    r["end_time"] = time.time()

    @property
    def finished(self) -> bool:
        return self._finalized

    def to_json(self) -> list[dict]:
        from datetime import datetime, timezone
        self.check_stage_transition()
        self.update_active()
        out = []
        for r in self.results:
            start_ts = datetime.fromtimestamp(r["start_time"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if r["start_time"] else "-"
            end_ts = datetime.fromtimestamp(r["end_time"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if r["end_time"] else ("running" if r["start_time"] else "pending")
            out.append({
                **r,
                "start_time": start_ts,
                "end_time": end_ts,
                "active": r["status"] == "active",
                "chartable": r["type"] == "hold" and (r["requests"] > 0 or r["failures"] > 0),
            })
        return out

    def print_report(self):
        print("\n" + "=" * 105)
        print("LOAD TEST RESULTS")
        print("=" * 105)
        print(f"{'Target':>10} | {'Actual':>7} | {'Reqs':>8} | {'Avg(200)':>10} | {'P95(200)':>10} | "
              f"{'P99(200)':>10} | {'Avg(all)':>10} | {'TTFT avg':>9} | {'TTFT p95':>9} | {'Success%':>9}")
        print("-" * 105)
        for r in self.results:
            if r["requests"] > 0 or r["failures"] > 0:
                target = f"{r['rps_target']}rps" if r["rps_target"] is not None else f"{r['target_users']}users"
                print(f"{target:>10} | {r['actual_rps']:>5.1f}rps | {r['requests']:>8} | "
                      f"{r['avg_ms']:>10.0f} | {r['p95_ms']:>10.0f} | {r['p99_ms']:>10.0f} | "
                      f"{r['all_avg_ms']:>10.0f} | {r['ttft_avg_ms']:>9.0f} | {r['ttft_p95_ms']:>9.0f} | "
                      f"{r['success_rate']:>8.1f}%")
        print("=" * 105 + "\n")


collector = StageStatsCollector()

# In-memory run history (persists for session, also saved to S3)
_run_history: list[dict] = []

# Runs from previous sessions fetched from S3 (cached for fast lookup)
# Separate from _run_history to avoid interfering with its 50-record cap
_s3_run_cache: dict[str, dict] = {}

_run_logs_cache: dict[str, dict] = {}

# Captured from the last /api/configure POST (a live Flask request, unlike on_test_stop)
# so the Slack notification's History link can be absolute. None until the first Run Test.
# Where users reach this console. Set from the first browser request; a portal-started run
# may happen before anyone opens the console, so the deployment can supply it
# (LOCUST_PUBLIC_URL, only when the ALB has HTTPS). Never taken from the private
# Cloud Map request origin, which is not reachable from a browser or Slack.
_last_ui_base_url: str | None = (os.environ.get("LOCUST_PUBLIC_URL") or "").rstrip("/") or None

_current_run_id: str | None = None
_current_run_start: str | None = None

# One authoritative reservation for every start path on this master process.
_portal_controller: RunController | None = None
_control_prepared_id: str | None = None


# ---------------------------------------------------------------------------
# Distributed mode: master→worker communication via custom messages
# ---------------------------------------------------------------------------

def _handle_rps_config(environment, msg, **kwargs):
    """Worker receives config from master — start/update local token bucket."""
    data = msg.data
    CONFIG["test_mode"] = data["mode"]
    CONFIG["rps_stages"] = data["stages"]

    target_rps = data["target_rps"]
    num_workers = max(data.get("num_workers", 1), 1)
    total_users = data.get("total_users", 100)

    _shape_state["target_rps"] = target_rps
    _shape_state["current_users"] = total_users

    # Each worker fires at target_rps / (num_workers * requests_per_query)
    my_rate = target_rps / (num_workers * CONFIG["requests_per_query"])
    _token_bucket.set_rate(my_rate)

    if not _token_bucket.running:
        _token_bucket.start()
        logger.info("Worker: bucket started at %.2f rps (target=%s, workers=%d)",
                    my_rate, target_rps, num_workers)
    else:
        logger.info("Worker: bucket rate → %.2f rps (target=%s, workers=%d)",
                    my_rate, target_rps, num_workers)


def _handle_rps_stop(environment, msg, **kwargs):
    """Worker receives stop signal from master — halt the token bucket immediately."""
    _token_bucket.stop()
    logger.info("Worker: bucket stopped (test ending)")


def _handle_stress_config(environment, msg, **kwargs):
    """Worker receives stress-mode signal from master — stop RPS bucket and switch mode."""
    _token_bucket.stop()
    CONFIG["test_mode"] = "stress"
    logger.info("Worker: switched to stress mode")


def _build_worker_config() -> dict:
    """The editable config that workers read at request time.

    Distributed mode runs QueryUser.post_chat on workers, which read these values from
    the worker's own CONFIG/QueryUser.host — loaded at worker startup and never touched
    by the master's /api/configure. Broadcasting them at test start is what makes UI
    edits (endpoints, host, queries, IP spoofing, rate-limit phrases) actually take
    effect for the run instead of the worker silently using its stale startup config.

    Deliberately excluded (master-only, so broadcasting would be a no-op on a worker):
      - environments / s3_prefix: only consumed on the master (host resolution, the
        Environment dropdown, Grafana matching, and report upload — "Only master writes
        files and uploads"). Workers only need the *resolved* host and secret, sent below.
      - mode / stages: already carried by the rps_config / stress_config messages.
    """
    return {
        "host": CONFIG["agent"]["host"],
        "endpoints": CONFIG.get("endpoints", {}),
        # Resolved, not raw: workers never receive `environments` (see above), so they
        # cannot merge an environment's headers themselves. Sending the merged result
        # keeps the same "workers get resolved values" contract as `host`.
        "headers": resolve_headers(CONFIG),
        "retrieval_k": CONFIG.get("retrieval_k", 5),
        "min_results": CONFIG.get("min_results", 1),
        "queries": CONFIG["queries"],
        "ip_spoofing": CONFIG.get("ip_spoofing", {}),
        "rate_limit_phrases": CONFIG.get("rate_limit_phrases", []),
        "secret_name": _auth.auth_config.get("secret_name"),
        "auth_base_url": _auth.auth_config.get("auth_base_url"),
        "login_url": _auth.auth_config.get("login_url"),
        "cookie_name": _auth.auth_config.get("cookie_name"),
        "use_static_cookie": _auth.auth_config.get("use_static_cookie", False),
        "static_cookie": _auth.auth_config.get("static_cookie", ""),
        "one_shot": CONFIG.get("one_shot", False),
    }


def _handle_worker_config(environment, msg, **kwargs):
    """Worker applies the editable config broadcast by the master at test start.

    Mutates CONFIG in place so the dicts QueryUser already holds references to (and
    passes into the query module) reflect the update. Sent from configure() before
    start_shape(), so — messages being FIFO master→worker — it lands before the RPS
    token bucket starts or stress users spawn, i.e. before the first request fires and
    before the freshly-spawned users build their HTTP client from QueryUser.host.
    """
    data = msg.data
    CONFIG["endpoints"] = data["endpoints"]
    # Already merged with the selected environment's headers by the master. Default to
    # {} rather than leaving a stale value, so deleting a header in the UI actually
    # removes it from the next run instead of persisting on the worker.
    CONFIG["headers"] = data.get("headers", {})
    CONFIG["retrieval_k"] = data.get("retrieval_k", CONFIG.get("retrieval_k", 5))
    CONFIG["min_results"] = data.get("min_results", CONFIG.get("min_results", 1))
    CONFIG["queries"] = data["queries"]
    CONFIG["ip_spoofing"] = data["ip_spoofing"]
    CONFIG["rate_limit_phrases"] = data["rate_limit_phrases"]
    CONFIG["one_shot"] = data.get("one_shot", False)
    # Point auth at the environment's secret/auth_base_url/login_url/cookie_name (resolved on
    # the master). Lands before users spawn, so _ensure_secrets_loaded() loads the right secret
    # — and authenticate_cookie() targets the right URLs/cookie — before the first auth.
    auth_changed = False
    for key in ("secret_name", "auth_base_url", "login_url", "cookie_name", "use_static_cookie", "static_cookie"):
        if key in data and _auth.auth_config.get(key) != data[key]:
            _auth.auth_config[key] = data[key]
            auth_changed = True
    if auth_changed:
        _auth._invalidate_cache()
    # Host: QueryUser.host is a class attr that shadows environment.host, so set both.
    # Users are (re)spawned by start_shape() after this message, so the class attr is
    # picked up when each new user constructs its client. Guard against an empty host.
    host = data.get("host")
    if host:
        CONFIG["agent"]["host"] = host
        QueryUser.host = host
        environment.host = host
    QueryUser._logged = 0
    logger.info("Worker: applied config from master (host=%s, %d endpoints, %d queries)",
                host, len(data["endpoints"]), len(data["queries"]))


@events.init.add_listener
def on_locust_init_messages(environment, **kwargs):
    """Register custom message handler on workers."""
    from locust.runners import WorkerRunner
    if isinstance(environment.runner, WorkerRunner):
        environment.runner.register_message("rps_config", _handle_rps_config)
        environment.runner.register_message("rps_stop", _handle_rps_stop)
        environment.runner.register_message("stress_config", _handle_stress_config)
        environment.runner.register_message("worker_config", _handle_worker_config)
        environment.runner.register_message("one_shot_advance", _handle_one_shot_advance)


@events.init.add_listener
def on_locust_init_status_tracking(environment, **kwargs):
    """Every process that can issue real HTTP requests (workers, or the standalone/local
    runner) needs its own listener — a master in distributed mode never runs Users itself,
    so registering there too is harmless (it simply never fires)."""
    _track_status_codes(environment)


# How often the master/standalone process checks whether SESSION_COOKIE needs
# republishing. Cheap to poll often — ensure_fresh_session_cookie() is a no-op
# unless the cache window has elapsed or the live check fails.
_AUTH_MASTER_CHECK_INTERVAL = int(os.environ.get("AUTH_MASTER_CHECK_INTERVAL", "60"))


def _master_auth_refresh_loop() -> None:
    import gevent

    while True:
        try:
            host = CONFIG["agent"]["host"]
            endpoint = CONFIG["agent"]["default_endpoint"]
            _auth.ensure_fresh_session_cookie(check_url=f"{host}{endpoint}")
        except Exception:
            logger.exception("[auth] Master session-cookie refresh failed")
        gevent.sleep(_AUTH_MASTER_CHECK_INTERVAL)


@events.init.add_listener
def on_locust_init_auth_refresher(environment, **kwargs):
    """Only the master (or standalone) process ever logs in to refresh the shared
    session cookie — workers only read SESSION_COOKIE back from Secrets Manager
    (see auth._get_cached_cookie), so 100+ users spawning at once never causes a
    burst of concurrent logins against the IdP."""
    import gevent
    from locust.runners import WorkerRunner
    if _auth.auth_config.get("method") == "cookie" and not isinstance(environment.runner, WorkerRunner):
        gevent.spawn(_master_auth_refresh_loop)


def _ensure_cookie_published_before_spawn() -> bool:
    """Close the window where users spawn against a secret with no SESSION_COOKIE yet.

    test_start fires on the master before any user spawns, whatever changed the
    environment, so this is the one place that catches every path into a run. See
    auth.ensure_cookie_published for why the master's polling loop alone isn't enough.
    """
    host = CONFIG["agent"]["host"]
    endpoint = CONFIG["agent"]["default_endpoint"]
    return _auth.ensure_cookie_published(check_url=f"{host}{endpoint}")


def _broadcast_worker_config(runner) -> None:
    """Push the editable config to workers right before a run starts (master only).

    No-op on a standalone LocalRunner: there post_chat runs in this same process and
    already sees the /api/configure edits directly, so there's nothing to send."""
    from locust.runners import MasterRunner
    if isinstance(runner, MasterRunner):
        runner.send_message("worker_config", _build_worker_config())


def _advance_one_shot_stage(runner) -> None:
    """One-shot mode: signal a stage transition, waking any user currently idling after
    its one-shot fire (see _one_shot_wait_time) so it fires again for the new stage.

    Without this, a user that already fired in an earlier stage would stay idle for the
    rest of the run, so growing the pool across stages (e.g. 50 users -> 100) would only
    ever produce requests from the *newly spawned* delta — the 50 already-idle users
    would never contribute another one. Bumping the shared generation on every stage
    change lets each stage's fire count match its own user target instead.

    Standalone/local runner: bump the shared counter directly (shape and users run in the
    same process). Distributed: broadcast to workers, since QueryUser instances run there,
    not on the master."""
    from locust.runners import MasterRunner
    if isinstance(runner, MasterRunner):
        runner.send_message("one_shot_advance", {})
    else:
        _one_shot_state["generation"] += 1


def _handle_one_shot_advance(environment, msg, **kwargs):
    """Worker receives a stage-advance signal from the master (one-shot mode only)."""
    _one_shot_state["generation"] += 1


# ---------------------------------------------------------------------------
# Locust User — gated by token bucket in RPS mode
#
# In RPS mode: user waits for a token (exact spacing), then fires.
# Pool of users stays idle until bucket releases a token — guarantees exact RPS.
# In stress mode: user fires with constant_throughput(1) per user, unless
# one shot mode is enabled, in which case each user fires once per stage.
# ---------------------------------------------------------------------------

def _rps_wait_time(user):
    """
    Token bucket wait: user blocks until the next token is available.
    Tokens are released at exactly target_rps / num_workers per second.
    The FIRST idle user grabs the token and fires immediately.
    This decouples send rate from response time.
    """
    # Wait until bucket is running (worker received config from master)
    while not _token_bucket.running:
        gevent.sleep(0.5)
    _token_bucket.wait()
    return 0


_stress_wait_time = constant_throughput(1)

# Shared "stage generation" counter for one-shot mode — bumped by _advance_one_shot_stage()
# whenever a shape (RPS or stress) detects a stage transition. Local to whichever process
# runs QueryUser (standalone, or each worker in distributed mode).
_one_shot_state = {"generation": 0}


def _one_shot_wait_time(user) -> float:
    """One-shot: after firing, idle until the current stage advances, then fire again
    immediately — rather than idling for the rest of the run (see _advance_one_shot_stage
    for why: a growing stage-to-stage user pool would otherwise only ever get requests
    from each stage's newly-spawned delta, never its already-idle carryover users)."""
    fired_gen = _one_shot_state["generation"]
    while _one_shot_state["generation"] == fired_gen:
        gevent.sleep(0.2)
    return 0


class QueryUser(AuthenticatedUser):
    host = CONFIG["agent"]["host"]
    auth_method = CONFIG["auth"]["method"]
    auth_check_endpoint = CONFIG["agent"]["default_endpoint"]

    def wait_time(self):
        # Burst / one-shot: fire on spawn, then idle until the shape moves to the next
        # stage, then fire again — see _one_shot_wait_time.
        if CONFIG.get("one_shot"):
            return _one_shot_wait_time(self)
        if CONFIG["test_mode"] == "rps":
            return _rps_wait_time(self)
        return _stress_wait_time(self)

    def on_start(self):
        super().on_start()
        # One-shot's first fire should happen immediately on spawn, not wait for an RPS
        # token — _one_shot_wait_time already gates subsequent fires on stage transitions.
        if CONFIG["test_mode"] == "rps" and not CONFIG.get("one_shot"):
          self.wait()  # acquire a token before the first task

    @task
    def post_chat(self):
        query = random.choice(CONFIG["queries"])
        metadata = {
            "test_type": CONFIG.get("test_mode", "unknown"),
            "session_id": str(uuid.uuid4()),
        }

        spoofed_ip = None
        if CONFIG["ip_spoofing"]["spoof"]:
            address_config = CONFIG["ip_spoofing"]["address"]
            spoofed_ip = f"{address_config['network_1']}.{address_config['network_2']}." \
                         f"{random.randint(address_config['network_3_min'],
                                           address_config['network_3_max'])}." \
                         f"{random.randint(address_config['host_min'], address_config['host_max'])}"

        if not hasattr(QueryUser, "_logged"):
            QueryUser._logged = 0

        get_query_module(CONFIG["agent"]["slug"]).send_query(
            self.client, CONFIG, query, QueryUser._logged, spoofed_ip, metadata
        )

        if QueryUser._logged < 2:
            QueryUser._logged += 1

# ---------------------------------------------------------------------------
# Shape 1: RPS Throughput — exact RPS via global rate limiter
#
# Instead of trying to tune user count adaptively, we use a fixed pool of
# users (workers) gated by a token bucket. The bucket releases exactly
# target_rps tokens per second. Each user waits for a token before sending.
# This guarantees exact send rate regardless of response time.
#
# Pool size = target_rps * POOL_MULTIPLIER (enough idle users to never starve).
# ---------------------------------------------------------------------------

import gevent
from gevent.queue import Queue, Full


def _get_ready_worker_count(runner) -> int:
    """Get total connected worker count regardless of state."""
    try:
        return len(runner.clients)
    except Exception:
        return 0

_shape_state = {
    "current_users": 0,
    "target_rps": 0,
    "abort_warning": None,
}

# How long the success rate has to stay below guardrails.fail_threshold, continuously,
# before _check_abort_on_low_success() stops the run.
_ABORT_ON_LOW_SUCCESS_GRACE_SECONDS = 10
_high_fail_state = {"since": None}


def _check_abort_on_low_success(runner) -> bool:
    """Call once per shape tick(). If guardrails.abort_on_low_success is enabled and the
    active stage's success rate stays below guardrails.fail_threshold for
    _ABORT_ON_LOW_SUCCESS_GRACE_SECONDS straight, stops the run. This isn't a rolling
    average — a single tick back above the threshold resets the timer.

    Returns True if the run was just aborted. The shape-checking greenlet takes tick()'s
    return value as the next spawn target regardless of runner.stop() having been called
    moments earlier — a caller that ignored this and returned a normal (users, spawn_rate)
    tuple anyway would immediately undo its own stop() by respawning. Callers MUST
    `return None` from tick() when this returns True.
    """
    guardrails = CONFIG.get("guardrails", {})
    if not guardrails.get("abort_on_low_success", True):
        _high_fail_state["since"] = None
        _shape_state["abort_warning"] = None
        return False

    success_rate = collector.current_success_rate()
    if success_rate is None:
        return False

    fail_threshold = guardrails.get("fail_threshold", 20)
    if success_rate >= fail_threshold:
        _high_fail_state["since"] = None
        _shape_state["abort_warning"] = None
        return False

    if _high_fail_state["since"] is None:
        _high_fail_state["since"] = time.time()
    elapsed = time.time() - _high_fail_state["since"]

    if elapsed >= _ABORT_ON_LOW_SUCCESS_GRACE_SECONDS:
        logger.warning(
            "Success rate %.1f%% stayed below the %s%% abort threshold for %.0fs — aborting test.",
            success_rate, fail_threshold, elapsed,
        )
        _high_fail_state["since"] = None
        _shape_state["abort_warning"] = None
        if _portal_controller:
            _portal_controller.abort_current("low_success_abort")
        if runner:
            runner.stop()
        return True

    remaining = _ABORT_ON_LOW_SUCCESS_GRACE_SECONDS - elapsed
    message = (
        f"Success rate is {success_rate:.1f}%, below the {fail_threshold}% abort threshold — "
        f"test will be aborted in {remaining:.0f}s if this continues."
    )
    logger.warning(message)
    _shape_state["abort_warning"] = message
    return False


class TokenBucket:
    """
    Releases exactly `rate` tokens per second, evenly spaced.
    Uses a gevent Queue so exactly one waiting user gets each token.
    Runs on EACH process (master in standalone, workers in distributed).
    """

    def __init__(self):
        self._queue = Queue(maxsize=1)
        self._rate = 1
        self._running = False
        self._greenlet = None

    def set_rate(self, rps: float):
        self._rate = max(rps, 0.01)
        if self._running:
            # block=True: wait for the emitter to die before draining so it
            # cannot place a token between kill() and _drain().
            if self._greenlet:
                self._greenlet.kill(block=True)
            self._drain()
            self._greenlet = gevent.spawn(self._emitter)

    def start(self):
        if self._running:
            return
        self._running = True
        self._greenlet = gevent.spawn(self._emitter)

    def stop(self):
        self._running = False
        if self._greenlet:
            self._greenlet.kill(block=True)
            self._greenlet = None
        self._drain()

    def _drain(self):
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except Exception:
                break

    def _emitter(self):
        # Track absolute next-emit time to prevent cumulative drift.
        interval = 1.0 / self._rate
        next_emit = time.monotonic() + interval
        while self._running:
            sleep_for = max(0.0, next_emit - time.monotonic())
            gevent.sleep(sleep_for)
            if not self._running:
                break
            try:
                self._queue.put_nowait(True)
            except Full:
                pass  # No user waiting — discard excess token to prevent burst.
            next_emit = max(next_emit + interval, time.monotonic())

    def wait(self):
        """Block until next token. Exactly one user gets each token."""
        self._queue.get()

    @property
    def running(self):
        return self._running


# Single global bucket — runs on EVERY process (master + each worker)
_token_bucket = TokenBucket()


class RpsThroughputShape(LoadTestShape):
    use_common_options = True
    _last_phase_idx = -1
    _last_worker_count = -1

    def tick(self):
        if _check_abort_on_low_success(self.runner):
            return None

        stages = CONFIG["rps_stages"]
        phases = _expand_stages(stages)
        run_time = self.get_run_time()

        from locust.runners import MasterRunner
        if isinstance(self.runner, MasterRunner):
            worker_count = max(_get_ready_worker_count(self.runner), 1)
        else:
            worker_count = 1

        elapsed = 0
        for i, phase in enumerate(phases):
            elapsed += phase["duration"]
            if run_time < elapsed:
                target_rps = phase["target_rps"]
                phase_type = phase["type"]

                # Users needed = target_rps * max_response_time_seconds
                # Use (pool_multiplier)x multiplier to handle even (pool_multiplier)s
                # response times under load
                # During ramp: gradually increase users
                # During hold: full pool for the target
                if phase_type == "ramp":
                    phase_start = elapsed - phase["duration"]
                    progress = (run_time - phase_start) / phase["duration"]
                    prev_rps = phases[i - 1]["target_rps"] if i > 0 else 0
                    current_rps = prev_rps + (target_rps - prev_rps) * progress
                    total_users = min(max(int(current_rps * CONFIG["worker_pool"]["pool_multiplier"]), 5), CONFIG["guardrails"]["max_total_users"])
                else:
                    current_rps = target_rps
                    total_users = min(max(target_rps * CONFIG["worker_pool"]["pool_multiplier"], 10), CONFIG["guardrails"]["max_total_users"])

                spawn_rate = min(total_users, 50)

                # Detect phase change or worker count change — send config to workers
                if i != self._last_phase_idx or worker_count != self._last_worker_count:
                    self._last_phase_idx = i
                    self._last_worker_count = worker_count
                    if _portal_controller:
                        _portal_controller.set_stage(f"Phase {i + 1}")
                    _shape_state["target_rps"] = target_rps
                    _shape_state["current_users"] = total_users
                    collector.check_stage_transition()
                    if CONFIG.get("one_shot"):
                        _advance_one_shot_stage(self.runner)
                    if isinstance(self.runner, MasterRunner):
                        self.runner.send_message("rps_config", {
                            "mode": "rps",
                            "target_rps": target_rps,
                            "total_users": total_users,
                            "stages": stages,
                            "num_workers": worker_count,
                        })
                        logger.info("Phase %d: %s %.2f RPS, %d users",
                                    i + 1, phase_type.upper(), target_rps, total_users)
                    else:
                        # Standalone (LocalRunner) — drive the bucket directly at the
                        # full target rate (no worker division).
                        _token_bucket.set_rate(target_rps / CONFIG["requests_per_query"])
                        if not _token_bucket.running:
                            _token_bucket.start()
                        logger.info("Phase %d: %s %.2f RPS, %d users (standalone)",
                                    i + 1, phase_type.upper(), target_rps, total_users)
                elif phase_type == "ramp":
                    # Update users during ramp (changes every tick)
                    _shape_state["current_users"] = total_users

                return (total_users, spawn_rate)

        # All phases done — stop the bucket now, before Locust kills users,
        # so completing requests don't pick up stale tokens and burst.
        if isinstance(self.runner, MasterRunner):
            self.runner.send_message("rps_stop", {})
        else:
            _token_bucket.stop()
        return None


# ---------------------------------------------------------------------------
# Shape 2: Stress Test — staged concurrent users with think time
# ---------------------------------------------------------------------------

class StressTestShape(LoadTestShape):
    use_common_options = True
    _last_phase_idx = -1

    def tick(self):
        if _check_abort_on_low_success(self.runner):
            return None

        stages = CONFIG["stress_stages"]
        run_time = self.get_run_time()

        collector.check_stage_transition()

        # One-shot/burst: fire each stage's exact Users count once, in order. Users never
        # loop (wait_time idles them after one request), so we spawn a CUMULATIVE count —
        # each stage adds `users` fresh users that fire once — and advance to the next stage
        # only after the current one's requests have all completed. The pool grows to the SUM
        # of all stages' Users (so every stage runs its full count), which is intentional.
        # Duration is ignored, so the run takes exactly as long as the requests need.
        # Completion is read from the worker-aggregated stats on the master.
        if CONFIG.get("one_shot"):
            stats = self.runner.environment.stats if self.runner else None
            # `completed` and `cumulative` are both in USER (task) units — one per user, even
            # though a user makes 2 HTTP calls (create thread → stream). Never compare against
            # stats.total.num_requests here, which would count ~2x and double-count users.
            completed = _completed_tasks(stats) if stats else 0
            cumulative = 0
            for i, stage in enumerate(stages):
                cumulative += stage["users"]
                if completed < cumulative:
                    # Stage i is still firing/draining. Hold the cumulative user count
                    # (idle earlier-stage users + this stage's fresh ones).
                    collector.set_active_stage(i)
                    if i != self._last_phase_idx:
                        self._last_phase_idx = i
                        if _portal_controller:
                            _portal_controller.set_stage(f"Stage {i + 1}")
                        _shape_state["target_rps"] = 0
                    _shape_state["current_users"] = cumulative
                    if run_time >= _ONE_SHOT_MAX_DURATION:
                        return None
                    return (cumulative, stage["spawn_rate"])
            # Every stage's users have fired and completed → end the run. Advance the
            # collector to the final stage first so any stage skipped by a fast burst (where
            # `completed` jumped past a whole stage between ticks) still gets closed with a
            # start/end time — otherwise it'd stay 'pending' and the run window (used for the
            # Grafana/Splunk links) would end early.
            if stages:
                collector.set_active_stage(len(stages) - 1)
            return None

        elapsed = 0
        for i, stage in enumerate(stages):
            elapsed += stage["duration"]
            if run_time < elapsed:
                if i != self._last_phase_idx:
                    self._last_phase_idx = i
                    if _portal_controller:
                        _portal_controller.set_stage(f"Stage {i + 1}")
                    _shape_state["target_rps"] = 0
                    _shape_state["current_users"] = stage["users"]
                    if CONFIG.get("one_shot"):
                        _advance_one_shot_stage(self.runner)
                return (stage["users"], stage["spawn_rate"])

        return None


# ---------------------------------------------------------------------------
# UI + API — served on the Locust web UI Flask app
# ---------------------------------------------------------------------------

def _control_run_id(environment, selected_environment=None):
    from datetime import datetime, timezone

    host = next((row["host"] for row in CONFIG.get("environments", [])
                 if row.get("name") == selected_environment), environment.host or "unknown")
    host_label = host.replace("https://", "").replace("http://", "").split(".")[0]
    host_label = re.sub(r"[^A-Za-z0-9_.:-]", "-", host_label)[:64] or "unknown"
    return f"{host_label}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"


# The editable base headers (what the console's Headers box edits). CONFIG["headers"] is
# overwritten with the resolved per-run headers at test start, so this is kept apart.
_BASE_HEADERS: dict = copy.deepcopy(CONFIG.get("headers") or {})


def _prepare_control_run(environment, run_id, payload):
    global _control_prepared_id
    # Reservation is already held. Even a cancelled preparation must finish before
    # another request can mutate CONFIG or launch a new shape.
    try:
        # The default Timeout is a BaseException, so best-effort S3/auth helpers
        # cannot swallow the deadline in their broad `except Exception` handlers.
        with gevent.Timeout(120):
            if payload is not None:
                # on_test_start replaces CONFIG["headers"] with the *resolved* headers of the
                # last run. Start from the editable base so this environment resolves on its
                # own and the previous run's environment-specific values never leak into it.
                CONFIG["headers"] = copy.deepcopy(_BASE_HEADERS)
                with _portal_controller.lock:
                    CONFIG["environment"] = payload["environment"]
                    CONFIG["host_override"] = ""
                    CONFIG["test_mode"] = payload["mode"]
                    CONFIG["one_shot"] = payload["one_shot"]
                    CONFIG[f"{payload['mode']}_stages"] = copy.deepcopy(payload["stages"])
                    selected = next(row for row in CONFIG["environments"] if row["name"] == payload["environment"])
                    CONFIG["agent"]["host"] = selected["host"]
                    QueryUser.host = selected["host"]
                    environment.host = selected["host"]
                # Outside the controller lock: this waits for the auth-cache lock, which the
                # background cookie refresher holds across login and secret publication, and
                # holding the controller lock here would block status reads and Stop. The
                # active reservation already prevents any competing configuration write.
                _apply_env_auth_overrides(payload["environment"])
            _sync_to_s3()
            QueryUser._logged = 0
            _token_bucket.stop()
            _shape_state.update(current_users=0, target_rps=0, abort_warning=None)
            _high_fail_state["since"] = None
            environment.stats.reset_all()
            mode = CONFIG["test_mode"]
            collector.configure(CONFIG[f"{mode}_stages"], environment=environment, mode=mode)
            environment.shape_class = RpsThroughputShape() if mode == "rps" else StressTestShape()
            environment.shape_class.runner = environment.runner
            # Native acceptance must not claim a runnable test if auth preparation failed.
            if _ensure_cookie_published_before_spawn() is False and payload is not None:
                raise RuntimeError("Run authentication preparation failed")
            _control_prepared_id = run_id
    except gevent.Timeout:
        raise RuntimeError("Run preparation timed out") from None


def _start_control_run(environment, run_id):
    _broadcast_worker_config(environment.runner)
    with _portal_controller.lock:
        if (_portal_controller._active(run_id)
                and _portal_controller.current["state"] == "spawning"):
            # Locust start_shape only schedules a greenlet; it does not wait for
            # workers/authentication/reporting while this short lock is held.
            environment.runner.start_shape()


def _read(file_name: str):
    with open(file_name, 'r') as file:
        return file.read()
    return ""

_UI_DIR = Path(__file__).parent / "web_ui"

BASE_CSS = _read(_UI_DIR / "base.css")

CHARTS_JS = _read(_UI_DIR / "charts.js")
DIALOG_JS = _read(_UI_DIR / "dialog.js")

HISTORY_DETAIL_HTML = _read(_UI_DIR / "history_detail_page.html")
HISTORY_HTML = _read(_UI_DIR / "history_page.html")
HOMEPAGE_HTML = _read(_UI_DIR / "home_page.html")
LOGS_HTML = _read(_UI_DIR / "logs_page.html")
NO_WORKERS_HTML = _read(_UI_DIR / "no_workers_page.html")
STATS_HTML = _read(_UI_DIR / "stats_page.html")
TEST_PAGE_HTML = _read(_UI_DIR / "test_page.html")
TEST_RUNNING_HTML = _read(_UI_DIR / "test_running_page.html")
TROUBLESHOOTING_HTML = _read(_UI_DIR / "troubleshoot_page.html")

@events.init.add_listener
def on_locust_init(environment, **kwargs):
    # Locust's own setup_logging() runs after this module is imported and
    # resets the root/"locust" logger handlers via dictConfig, which detaches
    # _log_buffer (attached at import time, above). Re-attach here — this
    # listener fires after setup_logging, on both master and worker processes —
    # so application-level logs keep flowing into the buffer for the whole run.
    if _log_buffer not in logging.getLogger().handlers:
        logging.getLogger().addHandler(_log_buffer)
    if _log_buffer not in logging.getLogger("locust").handlers:
        logging.getLogger("locust").addHandler(_log_buffer)

    # Pre-select the shape from the load profile so headless / automated runs
    # work without a manual form submit via the web UI.
    if CONFIG["test_mode"] == "rps":
        environment.shape_class = RpsThroughputShape()
    elif CONFIG["test_mode"] == "stress":
        environment.shape_class = StressTestShape()

    from gevent.lock import RLock
    from locust.runners import MasterRunner, WorkerRunner

    global _portal_controller
    if not isinstance(environment.runner, WorkerRunner):
        def workers():
            if isinstance(environment.runner, MasterRunner):
                return _get_ready_worker_count(environment.runner), CONFIG["worker_pool"]["expected_workers"]
            return 1, 1

        def engine_busy():
            runner = environment.runner
            return bool(runner and (runner.state in ("running", "spawning", "cleanup", "stopping")
                        or (getattr(runner, "shape_greenlet", None)
                            and not runner.shape_greenlet.dead)))

        _portal_controller = RunController(
            CONFIG, workers=workers, new_run_id=lambda selected: _control_run_id(environment, selected),
            prepare=lambda run_id, payload: _prepare_control_run(environment, run_id, payload),
            start=lambda run_id: _start_control_run(environment, run_id),
            stop=lambda run_id: environment.runner.stop(),
            spawn=gevent.spawn, sleep=gevent.sleep, lock=RLock(), engine_busy=engine_busy,
        )

    if environment.web_ui is None:
        return

    if environment.host:
      CONFIG["agent"]["host"] = environment.host

    from flask import Response, jsonify, redirect, request

    def portal_metrics():
        # Engine-owned numbers only; idle masters report the last/finished run's totals.
        return live_metrics(collector.to_json(), _shape_state["current_users"], _shape_state["abort_warning"])

    def portal_logs():
        from locust.log import get_logs as get_master_logs

        data = {"master": get_master_logs(), "workers": environment.worker_logs}
        if _current_run_start:
            data = _filter_logs_by_window(data, _current_run_start)
        elif _run_history:
            data = _run_logs_cache.get(_run_history[-1]["run_id"], data)
        return log_entries(data)

    register_portal_api(environment.web_ui.app, _portal_controller, metrics=portal_metrics, logs=portal_logs)

    def serialized_configuration(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            try:
                with _portal_controller.mutation():
                    return view(*args, **kwargs)
            except ControlError as exc:
                return Response(TEST_RUNNING_HTML, mimetype="text/html", status=exc.status)
        return guarded

    # Locust's own /swarm must not bypass a reservation or alter a running shape.
    original_swarm = environment.web_ui.app.view_functions.get("locust.swarm")
    if original_swarm is not None:
        @environment.web_ui.auth_required_if_enabled
        def guarded_swarm():
            try:
                with _portal_controller.mutation():
                    run_id = _portal_controller.reserve_legacy()
                    _portal_controller.current["state"] = "spawning"
                    try:
                        response = environment.web_ui.app.make_response(original_swarm())
                    except Exception:
                        _portal_controller.finish(run_id, "failed", "not_generated", "start_failed")
                        raise
                    if response.status_code >= 400 or (response.is_json and not response.json.get("success")):
                        _portal_controller.finish(run_id, "failed", "not_generated", "start_failed")
                    return response
            except ControlError as exc:
                return jsonify(success=False, message=str(exc)), exc.status
        environment.web_ui.app.view_functions["locust.swarm"] = guarded_swarm

    original_stop = environment.web_ui.app.view_functions.get("locust.stop")
    if original_stop is not None:
        @environment.web_ui.auth_required_if_enabled
        def guarded_stop():
            with _portal_controller.lock:
                if _portal_controller._busy():
                    _portal_controller.stop_external()
                    return jsonify(success=True, message="Test stop requested")
                return original_stop()
        environment.web_ui.app.view_functions["locust.stop"] = guarded_stop

    # Inject a nav bar into all HTML pages (Locust UI + custom pages)
    @environment.web_ui.app.after_request
    def inject_nav_bar(response):
        if response.content_type and "text/html" in response.content_type:
            nav_html = (
                '<div id="tdi-nav" style="position:fixed;top:0;left:0;right:0;z-index:99999;'
                'background:var(--border);padding:8px 20px;font-family:-apple-system,sans-serif;font-size:13px;'
                'display:flex;gap:20px;align-items:center;border-bottom:2px solid var(--accent);'
                'box-shadow:0 2px 8px rgba(0,0,0,.3);">'
                '<a href="/" style="color:var(--accent);margin-right:8px;text-decoration:none;">TDI Load Test</a>'
                '<a href="/tests" style="color:var(--text);text-decoration:none;">Run Tests</a>'
                '<a href="/stats" style="color:var(--text);text-decoration:none;">Stats</a>'
                '<a href="/history" style="color:var(--text);text-decoration:none;">History</a>'
                '<a href="/logs" style="color:var(--text);text-decoration:none;">Logs</a>'
                '</div>'
                '<style>body{padding-top:38px !important;}</style>'
            )
            data = response.get_data(as_text=True)
            if "</body>" in data:
                data = data.replace("</body>", nav_html + "</body>", 1)
                response.set_data(data)
        return response

    @environment.web_ui.app.route("/assets/base.css")
    def base_css():
        return Response(BASE_CSS, mimetype="text/css")

    @environment.web_ui.app.route("/assets/charts.js")
    def charts_js():
        return Response(CHARTS_JS, mimetype="application/javascript")

    @environment.web_ui.app.route("/assets/dialog.js")
    def dialog_js():
        return Response(DIALOG_JS, mimetype="application/javascript")

    @environment.web_ui.app.route("/troubleshoot")
    def troubleshooting_page():
        return Response(TROUBLESHOOTING_HTML, mimetype="text/html")

    # Replace Locust's built-in dashboard at "/" with our homepage — the
    # blueprint route is already registered by this point (web_ui is created
    # before events.init fires), so swap out its view function directly
    # rather than adding a second, conflicting rule for the same path.
    def homepage():
        page = Template(HOMEPAGE_HTML).substitute(
            agent_slug=html.escape(CONFIG["agent"]["slug"]),
        )
        return Response(page, mimetype="text/html")

    environment.web_ui.app.view_functions["locust.index"] = homepage

    @environment.web_ui.app.route("/tests")
    def tests_landing():
        runner = environment.runner
        test_running = bool(runner and runner.state in ("running", "spawning"))
        environments = CONFIG.get("environments", [])
        selected_env_name = CONFIG["environment"]
        if selected_env_name is None:
            current_host = CONFIG["agent"]["host"]
            selected_env_name = next((e["name"] for e in environments if e.get("host") == current_host), None)
            if selected_env_name is None and environments:
                selected_env_name = environments[0]["name"]

        env_options = ['<option value="">— none (use Host Override) —</option>']
        for e in environments:
            name = e.get("name", "")
            selected = "selected" if name == selected_env_name else ""
            env_options.append(f'<option value="{html.escape(name)}" {selected}>{html.escape(name)}</option>')

        ip_spoofing = CONFIG.get("ip_spoofing", {})
        ip_address = ip_spoofing.get("address", {})

        slack_config = CONFIG.get("reporting", {}).get("slack", {})
        selected_slack_mode = slack_config.get("mode", "")
        slack_options = [
            f'<option value="{html.escape(m)}" '
            f'{"selected" if m == selected_slack_mode else ""}>{html.escape(SLACK_MODE_LABELS[m])}</option>'
            for m in SLACK_MODES
        ]

        auth_config = CONFIG.get("auth", {})
        selected_auth_method = auth_config.get("method", "")
        auth_options = [
            f'<option value="{html.escape(m)}" '
            f'{"selected" if m == selected_auth_method else ""}>{html.escape(m.capitalize())}</option>'
            for m in AUTH_MODES
        ]

        worker_pool = CONFIG.get("worker_pool", {})

        guardrail_config = CONFIG.get("guardrails", {})

        page = Template(TEST_PAGE_HTML).substitute(
            import_status_class="good" if IMPORT_STATUS_OK else "bad",
            import_status_message=html.escape(IMPORT_STATUS_MESSAGE),
            test_running_json=json.dumps(test_running),
            test_running_banner_display="block" if test_running else "none",
            rps_selected="selected" if CONFIG["test_mode"] == "rps" else "",
            stress_selected="selected" if CONFIG["test_mode"] == "stress" else "",
            one_shot_checked="checked" if CONFIG.get("one_shot") else "",
            rps_stages_json=_safe_json_for_script(CONFIG["rps_stages"]),
            stress_stages_json=_safe_json_for_script(CONFIG["stress_stages"]),
            environment_options="\n      ".join(env_options),
            host_override=html.escape(CONFIG["host_override"]),
            auth_options="\n       ".join(auth_options),
            auth_secret_name=html.escape(_BASE_AUTH_VALUES.get("secret_name") or ""),
            auth_base_url=html.escape(_BASE_AUTH_VALUES.get("auth_base_url") or ""),
            auth_login_url=html.escape(_BASE_AUTH_VALUES.get("login_url") or ""),
            auth_cookie_name=html.escape(_BASE_AUTH_VALUES.get("cookie_name") or ""),
            auth_use_static_cookie_checked="checked" if _BASE_AUTH_VALUES.get("use_static_cookie") else "",
            auth_static_cookie=html.escape(_BASE_AUTH_VALUES.get("static_cookie") or ""),
            queries_json=_safe_json_for_script(CONFIG["queries"]),
            environments_json=_safe_json_for_script(environments),
            endpoints_json=_safe_json_for_script(CONFIG.get("endpoints", {})),
            headers_json=_safe_json_for_script(CONFIG.get("headers", {})),
            retrieval_k=CONFIG.get("retrieval_k", 5),
            min_results=CONFIG.get("min_results", 1),
            s3_prefix=html.escape(CONFIG["reporting"].get("prefix", "test-results")),
            generate_reports_checked="checked" if CONFIG["reporting"].get("generate_reports", True) else "",
            failure_threshold=CONFIG["reporting"].get("failure_threshold", 20),
            worker_pool_pool_multiplier=worker_pool.get("pool_multiplier", 30),
            slack_options="\n       ".join(slack_options),
            slack_send_on_start_checked="checked" if slack_config.get("send_on_start", False) else "",
            abort_on_low_success_checked="checked" if guardrail_config.get("abort_on_low_success", False) else "",
            abort_fail_threshold=guardrail_config.get("fail_threshold", 20),
            guardrails_max_total_users=guardrail_config.get("max_total_users", 600),
            guardrails_max_duration=guardrail_config.get("max_duration", 600),
            warn_checked="checked" if guardrail_config.get("warnings", {}).get("warn", True) else "",
            warn_user_threshold=guardrail_config.get("warnings", {}).get("user_threshold", 300),
            warn_duration_threshold=guardrail_config.get("warnings", {}).get("duration_threshold", 300),
            slack_channel_id=html.escape(slack_config.get("channel_id", "") or ""),
            rate_limit_phrases_json=_safe_json_for_script(CONFIG.get("rate_limit_phrases", [])),
            ip_spoof_checked="checked" if ip_spoofing.get("spoof") else "",
            ip_network_1=ip_address.get("network_1", 0),
            ip_network_2=ip_address.get("network_2", 0),
            ip_network_3_min=ip_address.get("network_3_min", 0),
            ip_network_3_max=ip_address.get("network_3_max", 0),
            ip_host_min=ip_address.get("host_min", 1),
            ip_host_max=ip_address.get("host_max", 254),
        )
        return Response(page, mimetype="text/html")

    def _persist_fields(form) -> dict:
        """Save every UI field into CONFIG. Shared by the Run Test submit
        (/api/configure) and the passive save-on-navigation beacon (/api/save-fields),
        so fields aren't lost just because the user clicked a nav link instead of Run Test.
        Stage tables are saved regardless of which mode is currently active, so switching
        modes doesn't silently discard edits made to the inactive mode's table.

        Returns a {"rps_stages" | "stress_stages" | "pool_multiplier" | "max_total_users":
        <error message>} dict for any of these fields that failed to parse or violated
        its constraints (previous value left in place). Only these fields are surfaced
        this way — configure() uses it to block starting a test with invalid stages or
        worker-pool sizing for the mode being run; every other field here is best-effort
        (warn and keep the old value) and was already lenient before this.
        """
        global _STAT_ENDPOINT
        field_errors = {}

        mode = form.get("mode")
        if mode in ("rps", "stress"):
            CONFIG["test_mode"] = mode
            CONFIG["one_shot"] = form.get("one_shot") == "on"

        env_name = form.get("environment") or ""
        host_override = (form.get("host_override") or "").strip()
        CONFIG["environment"] = env_name
        CONFIG["host_override"] = host_override

        raw_queries = form.get("queries", "")
        if raw_queries.strip():
            try:
                parsed_queries = json.loads(raw_queries)
                if not isinstance(parsed_queries, list):
                    logger.warning("Invalid JSON for queries (expected array) — not saved")
                else:
                    normalized = [{"query": q} if isinstance(q, str) else q for q in parsed_queries]
                    CONFIG["queries"] = normalized
            except json.JSONDecodeError:
                logger.warning("Invalid JSON for queries — not saved")

        raw_endpoints = form.get("endpoints", "")
        if raw_endpoints.strip():
            try:
                parsed_endpoints = json.loads(raw_endpoints)
                if not isinstance(parsed_endpoints, dict):
                    logger.warning("Invalid JSON for endpoints (expected object) — not saved")
                else:
                    CONFIG["endpoints"] = {str(k): str(v) for k, v in parsed_endpoints.items()}
                    _STAT_ENDPOINT = _compute_stat_endpoint()
            except json.JSONDecodeError:
                logger.warning("Invalid JSON for endpoints — not saved")

        raw_headers = form.get("headers", "")
        if raw_headers.strip():
            try:
                parsed_headers = json.loads(raw_headers)
                if not isinstance(parsed_headers, dict):
                    logger.warning("Invalid JSON for headers (expected object) — not saved")
                else:
                    CONFIG["headers"] = {str(k): str(v) for k, v in parsed_headers.items()}
                    _BASE_HEADERS.clear()
                    _BASE_HEADERS.update(CONFIG["headers"])
            except json.JSONDecodeError:
                logger.warning("Invalid JSON for headers — not saved")

        raw_retrieval_k = form.get("retrieval_k")
        if raw_retrieval_k not in (None, ""):
            try:
                retrieval_k = int(raw_retrieval_k)
                if retrieval_k < 1:
                    raise ValueError("must be >= 1")
                CONFIG["retrieval_k"] = retrieval_k
            except ValueError:
                logger.warning("Invalid retrieval_k %r — not saved", raw_retrieval_k)

        raw_min_results = form.get("min_results")
        if raw_min_results not in (None, ""):
            try:
                min_results = int(raw_min_results)
                if min_results < 0:
                    raise ValueError("must be >= 0")
                CONFIG["min_results"] = min_results
            except ValueError:
                logger.warning("Invalid min_results %r — not saved", raw_min_results)

        raw_environments = form.get("environments", "")
        if raw_environments.strip():
            try:
                parsed_environments = json.loads(raw_environments)
                if not isinstance(parsed_environments, list):
                    logger.warning("Invalid JSON for environments (expected array) — not saved")
                else:
                    CONFIG["environments"] = [
                        e for e in parsed_environments
                        if isinstance(e, dict) and e.get("name") and e.get("host")
                    ]
            except json.JSONDecodeError:
                logger.warning("Invalid JSON for environments — not saved")

        env_host = next((e["host"] for e in CONFIG.get("environments", []) if e.get("name") == env_name), "")
        host = host_override or env_host
        if host:
            CONFIG["agent"]["host"] = host
            QueryUser.host = host
            environment.host = host

        if form.get("ip_network_1") is not None:
            CONFIG["ip_spoofing"]["spoof"] = form.get("ip_spoof_enabled") == "on"
            for field in ("network_1", "network_2", "network_3_min", "network_3_max", "host_min", "host_max"):
                raw_val = form.get(f"ip_{field}")
                if raw_val not in (None, ""):
                    try:
                        CONFIG["ip_spoofing"]["address"][field] = int(raw_val)
                    except ValueError:
                        logger.warning("Invalid IP spoofing value for %s: %r — not saved", field, raw_val)

        if form.get("worker_pool_pool_multiplier") not in (None, ""):
            raw_val = form.get("worker_pool_pool_multiplier")
            try:
                value = int(raw_val)
                if value <= 0:
                    raise ValueError("must be greater than 0 (exclusive minimum)")
                CONFIG["worker_pool"]["pool_multiplier"] = value
            except ValueError as exc:
                logger.warning("Invalid worker_pool value for pool_multiplier: %r — not saved", raw_val)

        if form.get("abort_fail_threshold") is not None:
            CONFIG["guardrails"]["abort_on_low_success"] = form.get("abort_on_low_success_enabled") == "on"
            raw_val = form.get("abort_fail_threshold")
            try:
                value = int(raw_val)
                if value < 0 or value > 100:
                    raise ValueError("must be a valid percent")
                CONFIG["guardrails"]["fail_threshold"] = value
            except ValueError as exc:
                logger.warning("Invalid abort_fail_threshold value: %r — not saved", raw_val)

        for field in ("max_total_users", "max_duration"):
            raw_val = form.get(f"guardrails_{field}")
            if raw_val is not None:
                try:
                    value = int(raw_val)
                    if value <= 0:
                        raise ValueError("must be greater than 0 (exclusive minimum)")
                    CONFIG["guardrails"][field] = value
                except ValueError as exc:
                    logger.warning("Invalid guardrails value for %s: %r — not saved", field, raw_val)

        if form.get("warn_enabled") is not None:
            CONFIG["guardrails"]["warnings"]["warn"] = form.get("warn_enabled") == "on"
            for field in ("user_threshold", "duration_threshold"):
                raw_val = form.get(f"warn_{field}")
                if raw_val is not None:
                    try:
                        value = int(raw_val)
                        if value <= 0:
                            raise ValueError("must be greater than 0 (exclusive minimum)")
                        CONFIG["guardrails"]["warnings"][field] = value
                    except ValueError as exc:
                        logger.warning("Invalid guardrails.warnings value for %s: %r — not saved", field, raw_val)

        s3_prefix = (form.get("s3_prefix") or "").strip()
        if s3_prefix:
            CONFIG["reporting"]["prefix"] = s3_prefix

        slack_mode = form.get("slack-mode")
        if slack_mode in SLACK_MODES:
            CONFIG["reporting"].setdefault("slack", {})["mode"] = slack_mode
        elif slack_mode is not None:
            logger.warning("Invalid slack-mode %r — not saved", slack_mode)

        slack_channel_id = (form.get("slack_channel_id") or "").strip()
        if slack_channel_id:
            CONFIG["reporting"].setdefault("slack", {})["channel_id"] = slack_channel_id

        slack_send_on_start = form.get("slack_send_on_start")
        if slack_send_on_start is not None:
            CONFIG["reporting"]["slack"]["send_on_start"] = slack_send_on_start == "on"

        raw_failure_threshold = form.get("failure_threshold")
        if raw_failure_threshold is not None:
            CONFIG["reporting"]["generate_reports"] = form.get("generate_reports") == "on"
        if raw_failure_threshold not in (None, ""):
            try:
                threshold = float(raw_failure_threshold)
                if not (0 <= threshold <= 100):
                    raise ValueError("out of range")
                CONFIG["reporting"]["failure_threshold"] = threshold
            except ValueError:
                logger.warning("Invalid failure_threshold %r — not saved", raw_failure_threshold)

        raw_rate_limit_phrases = form.get("rate_limit_phrases", "")
        if raw_rate_limit_phrases.strip():
            try:
                parsed_phrases = json.loads(raw_rate_limit_phrases)
                if not isinstance(parsed_phrases, list):
                    logger.warning("Invalid JSON for rate_limit_phrases (expected array) — not saved")
                else:
                    CONFIG["rate_limit_phrases"] = [str(p) for p in parsed_phrases if str(p).strip()]
            except json.JSONDecodeError:
                logger.warning("Invalid JSON for rate_limit_phrases — not saved")

        raw_rps_stages = form.get("rps_stages", "")
        if raw_rps_stages.strip():
            try:
                parsed_rps_stages = json.loads(raw_rps_stages)
                if not (isinstance(parsed_rps_stages, list)
                        and all(isinstance(s, list) and len(s) == 3 for s in parsed_rps_stages)):
                    raise ValueError("expected a list of [target_rps, ramp_seconds, hold_seconds] triples")
                CONFIG["rps_stages"] = parsed_rps_stages
            except (json.JSONDecodeError, ValueError) as exc:
                field_errors["rps_stages"] = f"Invalid rps_stages: {exc}"
                logger.warning("Invalid rps_stages — not saved: %s", exc)

        raw_stress_stages = form.get("stress_stages", "")
        if raw_stress_stages.strip():
            try:
                parsed_stress_stages = json.loads(raw_stress_stages)
                if not (isinstance(parsed_stress_stages, list) and all(
                    isinstance(s, dict) and {"duration", "users", "spawn_rate"} <= s.keys()
                    for s in parsed_stress_stages
                )):
                    raise ValueError("expected a list of {duration, users, spawn_rate} objects")
                CONFIG["stress_stages"] = parsed_stress_stages
            except (json.JSONDecodeError, ValueError) as exc:
                field_errors["stress_stages"] = f"Invalid stress_stages: {exc}"
                logger.warning("Invalid stress_stages — not saved: %s", exc)

        auth_method = form.get("auth-method")
        if auth_method in AUTH_MODES:
            CONFIG["auth"]["method"] = auth_method
            QueryUser.auth_method = auth_method
        elif auth_method is not None:
            logger.warning("Invalid auth-method %r — not saved", auth_method)

        for auth_key, form_key in (
            ("secret_name", "auth_secret_name"),
            ("auth_base_url", "auth_base_url"),
            ("login_url", "auth_login_url"),
            ("cookie_name", "auth_cookie_name"),
        ):
            raw_val = (form.get(form_key) or "").strip()
            if raw_val:
                _BASE_AUTH_VALUES[auth_key] = raw_val
        _BASE_AUTH_VALUES["use_static_cookie"] = form.get("auth_use_static_cookie") == "on"
        _BASE_AUTH_VALUES["static_cookie"] = (form.get("auth_static_cookie") or "").strip()

        # Resolve after the environments table above is parsed, so an environment's auth
        # overrides edited in this same submit are honored. Broadcast to workers by
        # _build_worker_config.
        _apply_env_auth_overrides(CONFIG["environment"])

        return field_errors

    @environment.web_ui.app.route("/api/save-fields", methods=["POST"])
    @serialized_configuration
    def save_fields():
        _persist_fields(request.form)
        return Response(status=204)

    @environment.web_ui.app.route("/api/reset-defaults", methods=["POST"])
    @serialized_configuration
    def reset_defaults():
        global _STAT_ENDPOINT
        CONFIG["test_mode"] = _DEFAULT_STATE["mode"]
        CONFIG["rps_stages"] = copy.deepcopy(_DEFAULT_STATE["rps_stages"])
        CONFIG["stress_stages"] = copy.deepcopy(_DEFAULT_STATE["stress_stages"])
        CONFIG["queries"] = copy.deepcopy(_DEFAULT_STATE["queries"])
        CONFIG["environment"] = _DEFAULT_STATE["environment"]
        CONFIG["host_override"] = _DEFAULT_STATE["host_override"]
        CONFIG["one_shot"] = _DEFAULT_STATE["one_shot"]
        if _DEFAULT_STATE["host"]:
            CONFIG["agent"]["host"] = _DEFAULT_STATE["host"]
            QueryUser.host = _DEFAULT_STATE["host"]
            environment.host = _DEFAULT_STATE["host"]
        CONFIG["environments"] = copy.deepcopy(_DEFAULT_STATE["environments"])
        CONFIG["endpoints"] = copy.deepcopy(_DEFAULT_STATE["endpoints"])
        CONFIG["headers"] = copy.deepcopy(_DEFAULT_STATE["headers"])
        _BASE_HEADERS.clear()
        _BASE_HEADERS.update(CONFIG["headers"])
        CONFIG["retrieval_k"] = _DEFAULT_STATE["retrieval_k"]
        CONFIG["min_results"] = _DEFAULT_STATE["min_results"]
        CONFIG["ip_spoofing"] = copy.deepcopy(_DEFAULT_STATE["ip_spoofing"])
        CONFIG["rate_limit_phrases"] = copy.deepcopy(_DEFAULT_STATE["rate_limit_phrases"])
        CONFIG["reporting"]["prefix"] = _DEFAULT_STATE["prefix"]
        CONFIG["reporting"]["slack"] = copy.deepcopy(_DEFAULT_STATE["slack"])
        CONFIG["reporting"]["failure_threshold"] = _DEFAULT_STATE["failure_threshold"]
        CONFIG["reporting"]["generate_reports"] = _DEFAULT_STATE["generate_reports"]
        CONFIG["worker_pool"] = copy.deepcopy(_DEFAULT_STATE["worker_pool"])
        CONFIG["guardrails"] = copy.deepcopy(_DEFAULT_STATE["guardrails"])
        _STAT_ENDPOINT = _compute_stat_endpoint()
        default_auth = _DEFAULT_STATE["auth"]
        CONFIG["auth"]["method"] = default_auth.get("method", "none")
        QueryUser.auth_method = CONFIG["auth"]["method"]
        for auth_key in ("secret_name", "auth_base_url", "login_url", "cookie_name"):
            _BASE_AUTH_VALUES[auth_key] = default_auth.get(auth_key)
        _BASE_AUTH_VALUES["use_static_cookie"] = default_auth.get("use_static_cookie", False)
        _BASE_AUTH_VALUES["static_cookie"] = ""
        _apply_env_auth_overrides(CONFIG["environment"])
        logger.info("Configuration reset to config file defaults")
        return redirect("/tests")

    @environment.web_ui.app.route("/api/configure", methods=["POST"])
    @serialized_configuration
    def configure():
        global _last_ui_base_url

        # Only one test runs at a time — block starting a new one instead of silently
        # stopping whatever's active. Checked before _persist_fields so a blocked
        # submit can't mutate CONFIG out from under the test that's currently reading
        # it live (queries/endpoints/ip_spoofing/etc. — see _build_worker_config).
        runner = environment.runner
        if runner and runner.state in ("running", "spawning"):
            return Response(TEST_RUNNING_HTML, mimetype="text/html", status=409)

        # on_test_stop has no Flask request context to read the current host from — capture
        # it here, while we have one, so the Slack notification's History link can be absolute.
        _last_ui_base_url = request.host_url.rstrip("/")

        field_errors = _persist_fields(request.form)
        mode = CONFIG["test_mode"]
        error_keys = [f"{mode}_stages"]
        if mode == "rps":
            error_keys += ["pool_multiplier"]
        for error_key in error_keys:
            error = field_errors.get(error_key)
            if error:
                return Response(error, status=400)

        guardrails_config = CONFIG.get("guardrails", {})
        duration, peak_users = _estimate_test_extent(mode)
        duration_text = f" for ~{duration:.0f}s" if not CONFIG["one_shot"] else f""

        if (duration > guardrails_config.get("max_duration", 600) 
                or peak_users > guardrails_config.get("max_total_users", 600)):
            return (
                f"This test is estimated to run{duration_text} with up to "
                f"{peak_users} users — above one or both caps "
                f"({guardrails_config.get('max_duration', 600)}s and "
                f"{guardrails_config.get('max_total_users', 600)} users). "
                f"Lower the users/duration or raise the caps in the advanced "
                f"settings to run the test."
            ), 412

        warnings_config = guardrails_config.get("warnings", {})
        if warnings_config.get("warn", True) and request.form.get("confirmed") != "1":
            if (duration > warnings_config.get("duration_threshold", 300)
                    or peak_users > warnings_config.get("user_threshold", 300)):
                return jsonify(
                    needs_confirmation=True,
                    message=(
                        f"This test is estimated to run{duration_text} with up to "
                        f"{peak_users} users — above your warn thresholds "
                        f"({warnings_config.get('duration_threshold', 300)}s and "
                        f"{warnings_config.get('user_threshold', 300)} users). Intensive "
                        f"tests can cause problems for the targeted agent. Run anyway?"
                    ),
                ), 428

        run_id = _portal_controller.reserve_legacy()
        _portal_controller.launch_legacy(run_id)
        ready, expected = _portal_controller.workers()
        if ready < expected:
            logger.warning("Only %d/%d workers connected — waiting for reserved run %s", ready, expected, run_id)
            return Response(NO_WORKERS_HTML, mimetype="text/html")
        return redirect("/stats")

    @environment.web_ui.app.route("/api/workers", methods=["GET"])
    def get_workers():
        from locust.runners import MasterRunner
        runner = environment.runner
        is_master = isinstance(runner, MasterRunner)
        if is_master:
            ready = _get_ready_worker_count(runner)
            total = len(runner.clients)
        else:
            ready = 1
            total = 1
        return Response(json.dumps({
            "ready": ready,
            "total": total,
            "expected": CONFIG["worker_pool"]["expected_workers"],
            "standalone": not is_master,
        }), mimetype="application/json")

    @environment.web_ui.app.route("/api/start-when-ready", methods=["GET"])
    def start_when_ready():
        # Compatibility redirect only. The accepted reservation owns worker waiting;
        # an old browser page must never start a different (or portal-owned) run.
        return redirect("/stats")

    @environment.web_ui.app.route("/api/stop", methods=["POST"])
    def stop_test():
        # Existing external operators retain their global Stop capability.
        _portal_controller.stop_external()
        return Response(json.dumps({"stopped": True}), mimetype="application/json")

    @environment.web_ui.app.route("/api/stats", methods=["GET"])
    def stats_api():
        stages = collector.to_json()
        data = {
            "mode": CONFIG["test_mode"],
            "current_users": _shape_state["current_users"],
            "max_users": CONFIG["guardrails"]["max_total_users"],
            "host": environment.host,
            "auth_method": CONFIG["auth"]["method"],
            "endpoints": CONFIG.get("endpoints") or {},
            "stages": stages,
            "one_shot": CONFIG["one_shot"],
            "status_breakdown_by_endpoint": summarize_by_endpoint(stages),
            "running": environment.runner.state == "running" if environment.runner else False,
            "finished": collector.finished,
            "run_id": _current_run_id,
            "abort_warning": _shape_state["abort_warning"],
        }
        return Response(json.dumps(data, indent=2), mimetype="application/json")

    @environment.web_ui.app.route("/stats")
    def stats_page():
        page = STATS_HTML.replace("{{ENVIRONMENTS}}", json.dumps(CONFIG.get("environments", [])))
        return Response(page, mimetype="text/html")

    @environment.web_ui.app.route("/api/logs", methods=["GET"])
    def get_logs():
        # "app" is our own buffer — application-level logs (e.g. S3/SSO notes).
        # "master"/"workers" come from Locust's own log capture: get_logs() reads
        # the master process's "log_reader" handler, and worker logs are relayed
        # to the master via Locust's messaging (workers don't share this buffer).
        from locust.log import get_logs as get_master_logs

        run_id = request.args.get("run_id")
        if not run_id:
            return Response(json.dumps({
                "app": _log_buffer.get_lines(),
                "master": get_master_logs(),
                "workers": environment.worker_logs,
            }), mimetype="application/json")

        if run_id == _current_run_id and _current_run_start:
            data = _collect_run_logs(environment, _current_run_start)
        else:
            data = _run_logs_cache.get(run_id, {"app": [], "master": [], "workers": {}})
        return Response(json.dumps(data), mimetype="application/json")

    # Locust itself registers a built-in "/logs" route (endpoint "locust.logs")
    # on the blueprint before this listener runs, returning a raw JSON dump of
    # master/worker log lines. Swap out its view function — same trick as the
    # homepage override above — rather than adding a second, shadowed rule.
    def logs_page():
        return Response(LOGS_HTML, mimetype="text/html")

    environment.web_ui.app.view_functions["locust.logs"] = logs_page

    @environment.web_ui.app.route("/api/history", methods=["GET"])
    def get_history():
        runs = []
        # In-memory runs (current session)
        for r in reversed(_run_history):
            mode = r.get("mode", "rps")
            stages = r.get("results") or r.get("stages_config") or []
            runs.append({
                "run_id": r["run_id"],
                "timestamp": r["timestamp"],
                "host": r["host"],
                "mode": mode,
                "total_requests": r.get("total_requests", 0),
                "total_sent": r.get("total_sent", r.get("total_requests", 0)),
                "total_ok": r.get("total_ok", r.get("total_requests", 0) - r.get("total_failures", 0)),
                "total_failures": r.get("total_failures", 0),
                "stages_count": r.get("stages_count", len(stages)),
                "endpoints": r.get("endpoints", {}),
                "one_shot": r.get("one_shot", False),
                "auth_method": r.get("auth_method", "-"),
                "results": r.get("results", {}),
            })
        # Merge in S3 runs not already held in memory.
        bucket = CONFIG["reporting"]["bucket"]
        if bucket:
            try:
                import boto3
                s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-west-2"))
                known_ids = {r["run_id"] for r in runs}
                for cached_run in reversed(list(_s3_run_cache.values())):
                    if cached_run["run_id"] not in known_ids:
                        runs.append(cached_run)
                        known_ids.add(cached_run["run_id"])
                s3_prefix = CONFIG["reporting"].get("prefix", "test-results")
                resp = s3.list_objects_v2(Bucket=bucket, Prefix=f"{s3_prefix}/", Delimiter="/")
                s3_runs = []
                for prefix in resp.get("CommonPrefixes", []):
                    run_id = prefix["Prefix"].split("/")[1]
                    if run_id in known_ids:
                        continue
                    try:
                        obj = s3.get_object(Bucket=bucket, Key=f"{s3_prefix}/{run_id}/results.json")
                        run_data = json.loads(obj["Body"].read())
                        run = {
                            "run_id": run_id,
                            "timestamp": run_data.get("timestamp", run_id[:15]),
                            "host": run_data.get("host", "-"),
                            "mode": run_data.get("mode", "-"),
                            "total_requests": run_data.get("total_requests", 0),
                            "total_sent": run_data.get("total_sent", "-"),
                            "total_ok": run_data.get("total_ok", "-"),
                            "total_failures": run_data.get("total_failures", "-"),
                            "stages_count": run_data.get("stages_count",
                                len(run_data["results"]) if isinstance(run_data.get("results"), list) else "-"),
                            "endpoints": run_data.get("endpoints", {}),
                            "one_shot": run_data.get("one_shot", False),
                            "auth_method": run_data.get("auth_method", "-"),
                            "results": run_data.get("results") or run_data.get("stages_config") or [],
                        }
                    except Exception:
                        run = {"run_id": run_id, "timestamp": run_id[:15], "host": "-", "mode": "-",
                               "total_requests": "", "total_sent": "-", "total_ok": "-",
                               "total_failures": "-", "stages_count": "-", "endpoints": {}, "one_shot": False,
                               "auth_method": "-", "results": {}}
                    s3_runs.append(run)
                    _s3_run_cache[run_id] = run
                runs.extend(s3_runs)
            except Exception as exc:
                logger.warning("S3 history fetch failed: %s", exc)
        runs.sort(key=lambda r: r.get("timestamp") or "", reverse=True)
        return Response(json.dumps(runs), mimetype="application/json")

    @environment.web_ui.app.route("/api/history/<run_id>", methods=["GET"])
    def get_history_run(run_id):
        # Check in-memory first
        for r in _run_history:
            if r["run_id"] == run_id:
                return Response(json.dumps(r), mimetype="application/json")
        # Check cached runs from S3
        if run_id in _s3_run_cache:
            return Response(json.dumps(_s3_run_cache[run_id]), mimetype="application/json")
        # Try S3
        bucket = CONFIG["reporting"]["bucket"]
        if bucket:
            try:
                import boto3
                s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-west-2"))
                s3_prefix = CONFIG["reporting"].get("prefix", "test-results")
                obj = s3.get_object(Bucket=bucket, Key=f"{s3_prefix}/{run_id}/results.json")
                return Response(obj["Body"].read(), mimetype="application/json")
            except Exception:
                pass
        return Response(json.dumps({"error": "Run not found"}), status=404, mimetype="application/json")

    @environment.web_ui.app.route("/history/<run_id>/report")
    def get_history_report(run_id):
        bucket = CONFIG["reporting"]["bucket"]
        if bucket:
            try:
                import boto3
                s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-west-2"))
                s3_prefix = CONFIG["reporting"].get("prefix", "test-results")
                obj = s3.get_object(Bucket=bucket, Key=f"{s3_prefix}/{run_id}/report.html")
                return Response(obj["Body"].read(), mimetype="text/html")
            except Exception:
                pass
        return Response("Report not found for this run.", status=404, mimetype="text/plain")

    @environment.web_ui.app.route("/api/history/<run_id>/logs", methods=["GET"])
    def get_history_logs(run_id):
        if run_id == _current_run_id and _current_run_start:
            return Response(json.dumps(_collect_run_logs(environment, _current_run_start)), mimetype="application/json")
        if run_id in _run_logs_cache:
            return Response(json.dumps(_run_logs_cache[run_id]), mimetype="application/json")

        bucket = CONFIG["reporting"]["bucket"]
        if bucket:
            try:
                import boto3
                s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-west-2"))
                s3_prefix = CONFIG["reporting"].get("prefix", "test-results")
                obj = s3.get_object(Bucket=bucket, Key=f"{s3_prefix}/{run_id}/logs.json")
                return Response(obj["Body"].read(), mimetype="application/json")
            except Exception:
                pass
        return Response(json.dumps({"app": [], "master": [], "workers": {}}), mimetype="application/json")

    @environment.web_ui.app.route("/history/<run_id>/logs")
    def history_logs_page(run_id):
        return Response(LOGS_HTML, mimetype="text/html")

    @environment.web_ui.app.route("/api/last-run-id", methods=["GET"])
    def get_last_run_id():
        if _run_history:
            return Response(json.dumps({"id": _run_history[-1].get("run_id", "none")}), mimetype="application/json")
        return Response(json.dumps({"error": "No run history found"}), status=404, mimetype="application/json")

    @environment.web_ui.app.route("/api/history/<run_id>", methods=["DELETE"])
    def delete_history_run(run_id):
        global _run_history
        _run_history = [r for r in _run_history if r["run_id"] != run_id]
        _s3_run_cache.pop(run_id, None)

        bucket = CONFIG["reporting"]["bucket"]
        if bucket:
            try:
                import boto3
                s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-west-2"))
                s3_prefix = CONFIG["reporting"].get("prefix", "test-results")
                prefix = f"{s3_prefix}/{run_id}/"
                deleted = 0
                token = None
                while True:
                    kwargs = {"Bucket": bucket, "Prefix": prefix}
                    if token:
                        kwargs["ContinuationToken"] = token
                    resp = s3.list_objects_v2(**kwargs)
                    contents = resp.get("Contents", [])
                    if contents:
                        s3.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": o["Key"]} for o in contents]})
                        deleted += len(contents)
                    if not resp.get("IsTruncated"):
                        break
                    token = resp.get("NextContinuationToken")
                if deleted:
                     logger.info("Deleted run %s from S3 (%d object(s))", run_id, deleted)
            except Exception as exc:
                logger.warning("S3 delete failed for run %s: %s", run_id, exc)
                return Response(json.dumps({"error": f"Removed from history, but S3 delete failed: {exc}"}),
                                 status=500, mimetype="application/json")

        return Response(status=204)

    @environment.web_ui.app.route("/history")
    def history_page():
        return Response(HISTORY_HTML, mimetype="text/html")

    @environment.web_ui.app.route("/history/<run_id>")
    def history_detail_page(run_id):
        from markupsafe import escape
        run_id = str(escape(run_id))
        history_html = (HISTORY_DETAIL_HTML
                .replace("{{RUN_ID}}", run_id)
                .replace("{{ENVIRONMENTS}}", json.dumps(CONFIG.get("environments", []))))
        return Response(history_html, mimetype="text/html")


# ---------------------------------------------------------------------------
# Event hooks
# ---------------------------------------------------------------------------

@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    from datetime import datetime, timezone

    from locust.runners import MasterRunner, WorkerRunner

    if not isinstance(environment.runner, WorkerRunner):
        global _current_run_id, _current_run_start
        _current_run_id = _portal_controller.started() if _portal_controller else _control_run_id(environment)
        if _current_run_id is None:
            # Cancellation won the race against the scheduled shape's first tick.
            raise gevent.GreenletExit()
        _current_run_start = _log_timestamp_now()
        if _control_prepared_id != _current_run_id:
            _ensure_cookie_published_before_spawn()
        # Standalone/local runs never receive the worker_config broadcast (there is no
        # worker), so resolve the environment's headers here too. On a real master this
        # is redundant but harmless — _build_worker_config resolves from the same source.
        CONFIG["headers"] = resolve_headers(CONFIG)

    mode = CONFIG["test_mode"] or "unknown"
    print(f"\n[load-test] Starting in {mode.upper()} mode")
    print("[load-test] Targets:")
    for name, path in CONFIG.get("endpoints", {}).items():
        print(f"[load-test]   {name}: {environment.host}{path}")

    slack_notif_info = ""

    if mode == "rps":
        stages = CONFIG["rps_stages"]
        total_duration = sum(s[1] for s in stages)
        max_rps = max(s[0] for s in stages)
        stage_summary = " → ".join(f"{s[0]}rps({s[1]}s)" for s in stages)
        print(f"[load-test] Stages: {stage_summary}")
        print(f"[load-test] Total: ~{total_duration}s | Max RPS: {max_rps}")
        print(f"[load-test] Method: token bucket\n")
        collector.configure(stages, environment=environment, mode="rps")
        slack_notif_info = f"Stages: {stage_summary}\n" \
                           f"Duration: {total_duration}s\n" \
                           f"Max RPS: {max_rps}"
        # Shape tick() will send config to workers via custom message

    elif mode == "stress":
        stages = CONFIG["stress_stages"]
        total_duration = f"Total: ~{sum(s['duration'] for s in stages)}s" if not CONFIG["one_shot"] else "One Shot"
        stage_summary = " → ".join(f"{s['users']}users({str(s['duration']) + 's,' if not CONFIG["one_shot"] else ''}{s['spawn_rate']}spawn)" for s in stages)
        max_users = max(s["users"] for s in stages)
        print(f"[load-test] Stages: {stage_summary}\n")
        print(f"[load-test] {total_duration} | Max users: {max_users}\n")
        collector.configure(stages, environment=environment, mode="stress")
        slack_notif_info = f"Stages: {stage_summary}\n" \
                           f"{total_duration}\n" \
                           f"Max Users: {max_users}"

    if CONFIG["reporting"].get("slack", {}).get("send_on_start", False):
        from tdi_ai_testing.locust.slack import send_slack_notification_on_start

        send_slack_notification_on_start(
            CONFIG["agent"]["slug"], 
            mode,
            CONFIG["environment"] or CONFIG["host_override"] or "—",
            f"{_last_ui_base_url}/stats",
            CONFIG["reporting"]["slack"].get("channel_id", ""),
            slack_notif_info
        )


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    from locust.runners import WorkerRunner

    if isinstance(environment.runner, WorkerRunner):
        _save_test_results(environment)
        return
    global _current_run_id, _current_run_start
    run_id = _portal_controller.finalizing() if _portal_controller else _current_run_id
    stop_reason = _portal_controller.current["reason"] if _portal_controller and run_id else ""
    try:
        report_status, reason = _save_test_results(environment)
        state = "failed" if reason == "no_requests" else ("stopped" if stop_reason else "completed")
        if stop_reason == "start_failed":
            state = "failed"
        if _portal_controller:
            _portal_controller.finish(run_id, state, report_status, stop_reason or reason)
    except Exception:
        logger.exception("Run finalization failed")
        if _portal_controller:
            _portal_controller.finish(run_id, "failed", "unavailable", "report_upload_failed")
    finally:
        _current_run_id = None
        _current_run_start = None


def _save_test_results(environment):
    _token_bucket.stop()

    from locust.runners import WorkerRunner
    is_worker = isinstance(environment.runner, WorkerRunner)

    stats = environment.stats.total
    auth_check_requests, auth_check_failures = _auth_check_deltas(environment.stats)
    non_response_requests, non_response_failures = _non_response_deltas(environment.stats)
    total_requests = stats.num_requests - auth_check_requests - non_response_requests
    total_failures = stats.num_failures - auth_check_failures - non_response_failures
    print(
        f"\n[load-test] Test complete | "
        f"requests={total_requests} "
        f"failures={total_failures} "
        f"median={stats.median_response_time}ms "
        f"p95={stats.get_response_time_percentile(0.95)}ms"
    )

    # Only master writes files and uploads (workers have read-only filesystem)
    if is_worker:
        return

    global _current_run_id, _current_run_start

    # Skip saving reports with no stats
    if not total_requests:
        logger.info("[load-test] No requests found — skipping report save")
        collector.finalize()
        return "not_generated", "no_requests"

    from datetime import datetime, timezone

    host_label = (environment.host or "unknown").replace("https://", "").replace("http://", "").split(".")[0]
    run_id = _current_run_id or f"{host_label}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    run_start = _current_run_start or _log_timestamp_now()
    run_logs = _collect_run_logs(environment, run_start, _log_timestamp_now())

    collector.finalize()
    collector.print_report()

    stage_results = collector.to_json()
    total_sent = sum(r.get("requests", 0) + r.get("in_progress", 0) for r in stage_results)
    total_ok = sum(r.get("requests", 0) - r.get("failures", 0) for r in stage_results)
    total_run_failures = sum(r.get("failures", 0) for r in stage_results)

    run_record = {
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "host": environment.host,
        "endpoints": CONFIG.get("endpoints", {}),
        "one_shot": CONFIG.get("one_shot", False),
        "auth_method": CONFIG["auth"]["method"],
        "mode": CONFIG["test_mode"],
        "stages_config": CONFIG[f"{CONFIG["test_mode"]}_stages"],
        "results": stage_results,
        "total_sent": total_sent,
        "total_ok": total_ok,
        "total_failures": total_run_failures,
    }

    _run_history.append(run_record)
    _run_logs_cache[run_id] = run_logs
    if len(_run_history) > 50:
        evicted = _run_history.pop(0)
        _run_logs_cache.pop(evicted["run_id"], None)

    if CONFIG["test_mode"] == "rps":
      try:
          results_path = "/tmp/rps_throughput_results.json"
          with open(results_path, "w") as f:
              json.dump(run_record, f, indent=2)
          print(f"[load-test] Run {run_id} saved (mode={CONFIG["test_mode"]})")
      except OSError as exc:
          logger.warning("Could not write results: %s", exc)
    else:
      print(f"[load-test] Run {run_id} saved (mode={CONFIG["test_mode"]})")

    # Needed by both the HTML report and Slack notifications below, regardless of
    # whether either is actually enabled.
    run_record["agent"] = CONFIG["agent"]["slug"]
    run_record["environment"] = CONFIG["environment"] or CONFIG["host_override"] or "—"
    run_record["status_breakdown_by_endpoint"] = summarize_by_endpoint(run_record["results"])
    history_path = f"/history/{run_record['run_id']}"
    run_record["history_url"] = f"{_last_ui_base_url}{history_path}" if _last_ui_base_url else history_path
    logs_path = f"/history/{run_record['run_id']}/logs"
    run_record["logs_url"] = f"{_last_ui_base_url}{logs_path}" if _last_ui_base_url else logs_path

    results_uploaded = _upload_to_s3()
    _upload_run_logs_to_s3(run_id, run_logs)

    failure_threshold = CONFIG["reporting"].get("failure_threshold", 20)
    reports_enabled = CONFIG["reporting"].get("generate_reports", True)
    report_uploaded = False
    if reports_enabled:
        report_uploaded = _generate_and_upload_report(run_record, failure_threshold)

    slack_config = CONFIG.get("reporting", {}).get("slack", {})
    if slack_config.get("mode", "disabled") != "disabled":
        from tdi_ai_testing.locust.slack import send_slack_notification_on_end

        send_slack_notification_on_end(
            run_record,
            failure_threshold,
            slack_config.get("mode", "disabled"),
            slack_config.get("channel_id", ""),
        )

    if not results_uploaded or (reports_enabled and not report_uploaded):
        return "unavailable", "report_upload_failed"
    if not reports_enabled:
        return "not_generated", "report_disabled"
    return "ready", "completed"


def _upload_run_logs_to_s3(run_id: str, run_logs: dict) -> None:
    """Upload this run's filtered log lines to S3 next to results.json, so
    /history/<run_id>/logs can still resolve them after a process restart."""
    bucket = CONFIG["reporting"]["bucket"]
    if not bucket:
        return
    try:
        import boto3

        s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-west-2"))
        s3_prefix = CONFIG["reporting"].get("prefix", "test-results")
        logs_key = f"{s3_prefix}/{run_id}/logs.json"
        s3.put_object(
            Bucket=bucket, Key=logs_key,
            Body=json.dumps(run_logs, indent=2),
            ContentType="application/json",
        )
        logger.info("Uploaded logs → s3://%s/%s", bucket, logs_key)
    except Exception as exc:
        logger.warning("Log upload failed for run %s: %s", run_id, exc)


def _generate_and_upload_report(run_record: dict, failure_threshold: float) -> bool:
    """Build the human-readable HTML report and upload it to S3 next to
    results.json. Best-effort — a report/chart bug must never break the run's
    shutdown or its Slack notification."""
    try:
        from tdi_ai_testing.locust.report_html import generate_html_report

        report_html = generate_html_report(run_record, CONFIG.get("environments", []), failure_threshold)

        bucket = CONFIG["reporting"]["bucket"]
        if not bucket:
            return False
        import boto3

        s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-west-2"))
        s3_prefix = CONFIG["reporting"].get("prefix", "test-results")
        report_key = f"{s3_prefix}/{run_record['run_id']}/report.html"
        s3.put_object(
            Bucket=bucket, Key=report_key,
            Body=report_html.encode("utf-8"),
            ContentType="text/html",
        )
        report_path = f"/history/{run_record['run_id']}/report"
        run_record["report_url"] = f"{_last_ui_base_url}{report_path}" if _last_ui_base_url else report_path
        logger.info("Uploaded report → s3://%s/%s", bucket, report_key)
        return True
    except Exception as exc:
        logger.warning("Report generation/upload failed: %s", exc)
        return False


def _upload_to_s3() -> bool:
    bucket = CONFIG["reporting"]["bucket"]
    if not bucket or not _run_history:
        return False

    try:
        import boto3

        s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-west-2"))
        run = _run_history[-1]
        run_id = run["run_id"]
        mode = run.get("mode", "rps")
        s3_prefix = CONFIG["reporting"].get("prefix", "test-results")

        # Always upload run record — read by /api/history/<run_id>
        results_key = f"{s3_prefix}/{run_id}/results.json"
        s3.put_object(
            Bucket=bucket, Key=results_key,
            Body=json.dumps(run, indent=2),
            ContentType="application/json",
        )
        logger.info("Uploaded run → s3://%s/%s (mode=%s)", bucket, results_key, mode)
        print(f"[load-test] Run saved to S3: {run_id} (mode={mode})")
        return True
    except Exception as exc:
        logger.warning("S3 upload failed: %s", exc)
        return False
