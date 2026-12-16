"""Server-only client for the two existing Locust masters.

Endpoints and secret references come only from TDI_LOCUST_RUNNERS. Callers must
check current portal permissions and supply the verified actor/admin identity;
this module never accepts a browser-supplied endpoint or returns credentials.
Mutations are sent once. An uncertain error must be reconciled with get_status,
not automatically resubmitted.
"""

import json
import math
import os
import re
import threading
import time
from urllib.parse import quote, urlsplit

import boto3
import httpx
from botocore.config import Config

PROJECTS = frozenset({"external_cs", "okta_one"})
TIMEOUT = httpx.Timeout(10.0, connect=3.0, write=5.0, pool=3.0)
SECRET_TTL = 300.0
MAX_STAGES = 50
MAX_RESPONSE_BYTES = 128 * 1024

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
_BEARER = re.compile(r"[A-Za-z0-9._~+/\-]+=*\Z")
_STATES = frozenset({
    "accepted", "preparing", "waiting", "spawning", "running", "stopping",
    "finalizing", "completed", "stopped", "failed", "cancelled",
})
_REASONS = frozenset({
    "", "completed", "stop_requested", "external_stop", "worker_timeout",
    "preparation_failed", "start_failed", "duration_limit", "no_requests",
    "report_upload_failed", "report_disabled", "low_success_abort",
})
_REPORTS = frozenset({"pending", "ready", "unavailable", "not_generated"})
_START_FIELDS = frozenset({
    "submission_id", "actor", "admin", "revision", "environment", "mode",
    "one_shot", "stages", "confirmed",
})
# Only documented codes are exposed. Never relay the runner's error text.
_ERRORS = {
    (400, "validation"): "The runner rejected the run settings. Check the selected environment and stages.",
    (401, "invalid_auth"): "The runner rejected the portal's service credentials.",
    (401, "token"): "The runner rejected the portal's service credentials.",
    (403, "forbidden"): "Only the run starter or a portal administrator can stop this run.",
    (409, "busy"): "The shared runner is busy. Refresh its status before starting another run.",
    (409, "revision_conflict"): "Runner configuration changed. Select Refresh before starting.",
    (409, "id_conflict"): "The run or submission no longer matches. Refresh the runner status.",
    (412, "limit"): "The requested load exceeds the runner's read-only safety limits.",
    (412, "limits"): "The requested load exceeds the runner's read-only safety limits.",
    (428, "confirmation_required"): "Explicit confirmation is required for this load.",
    (503, "unavailable"): "The runner is currently unavailable.",
}

_secret_lock = threading.Lock()
# One entry per allowlisted project: region, ARN, token, expiry (monotonic).
_secrets: dict[str, tuple[str, str, str, float]] = {}


class RunnerError(Exception):
    """Safe display text plus a stable code, HTTP status (0 if none), and certainty."""

    def __init__(self, message: str, *, code: str = "unavailable", status: int = 0,
                 uncertain: bool = False):
        super().__init__(message)
        self.code = code
        self.status = status
        self.uncertain = uncertain


def _endpoint(project: str) -> tuple[str, str]:
    try:
        if project not in PROJECTS:
            raise ValueError
        mapping = json.loads(os.environ.get("TDI_LOCUST_RUNNERS", ""))
        entry = mapping[project]
        url, arn = entry["url"], entry["secret_arn"]
        if not isinstance(url, str) or not isinstance(arn, str) or not arn.strip():
            raise ValueError
        if url != url.strip() or any(c.isspace() or ord(c) < 32 for c in url) or "\\" in url:
            raise ValueError
        parsed = urlsplit(url)
        httpx.URL(url)  # Validate transport parsing too, without opening a connection.
        # An origin only: even a trailing slash, empty query or empty fragment is
        # rejected so server configuration cannot smuggle an API path/parameter.
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.path or "?" in url or "#" in url
                or "%" in parsed.netloc or parsed.port == 0):
            raise ValueError
        return url, arn
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, httpx.InvalidURL):
        raise RunnerError(
            "Native performance execution is not configured for this project. "
            "Ask an administrator to check TDI_LOCUST_RUNNERS.",
            code="not_configured",
        ) from None


def configured(project: str) -> bool:
    """Whether this project has valid server configuration; never contacts AWS."""
    try:
        _endpoint(project)
        return True
    except RunnerError:
        return False


def _token(project: str, arn: str) -> str:
    region = os.environ.get("AWS_REGION", "us-west-2")
    with _secret_lock:
        cached = _secrets.get(project)
        if cached and cached[:2] == (region, arn) and cached[3] > time.monotonic():
            return cached[2]
        _secrets.pop(project, None)
        try:
            # Default credential provider chain uses the ECS task role; no
            # credentials are read from browser state or alternate token env vars.
            client = boto3.client(
                "secretsmanager", region_name=region,
                config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 0}),
            )
            token = client.get_secret_value(SecretId=arn)["SecretString"]
            if not isinstance(token, str) or len(token) > 8192 or not _BEARER.fullmatch(token):
                raise ValueError
        except Exception:  # AWS errors can contain secret references; never relay them.
            raise RunnerError("The portal could not read the runner's service credentials.",
                              code="credentials_unavailable") from None
        _secrets[project] = (region, arn, token, time.monotonic() + SECRET_TTL)
        return token


def _text(value, *, empty: bool = False, limit: int = 320) -> str:
    if (not isinstance(value, str) or (not value and not empty) or len(value) > limit
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError
    return value


def _identifier(value) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError
    return value


def _number(value, *, zero: bool = False, integer: bool = False):
    if (type(value) not in (int, float) or (integer and type(value) is not int)
            or not math.isfinite(value) or value < 0 or (not zero and value == 0)):
        raise ValueError
    return value


def _boolean(value) -> bool:
    if type(value) is not bool:
        raise ValueError
    return value


def _choice(value, choices):
    if not isinstance(value, str) or value not in choices:
        raise ValueError
    return value


def _stages(value, mode: str) -> list:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_STAGES:
        raise ValueError
    result = []
    for stage in value:
        if mode == "rps":
            if not isinstance(stage, list) or len(stage) != 3:
                raise ValueError
            result.append([_number(stage[0]), _number(stage[1]), _number(stage[2])])
        else:
            result.append({
                "users": _number(stage["users"], integer=True),
                "duration": _number(stage["duration"]),
                "spawn_rate": _number(stage["spawn_rate"], integer=True),
            })
    return result


def _config(data: dict) -> dict:
    environments = data["environments"]
    if not isinstance(environments, list) or not 1 <= len(environments) <= 100:
        raise ValueError
    environments = [_text(env, limit=128) for env in environments]
    environment = _text(data["environment"], limit=128)
    if environment not in environments:
        raise ValueError
    limits, warnings = data["limits"], data["warnings"]
    return {
        "revision": _text(data["revision"], limit=128),
        "environment": environment,
        "environments": environments,
        "mode": _choice(data["mode"], {"rps", "stress"}),
        "one_shot": _boolean(data["one_shot"]),
        "rps_stages": _stages(data["rps_stages"], "rps"),
        "stress_stages": _stages(data["stress_stages"], "stress"),
        "limits": {
            "max_total_users": _number(limits["max_total_users"]),
            "max_duration": _number(limits["max_duration"]),
        },
        "warnings": {
            "warn": _boolean(warnings["warn"]),
            "user_threshold": _number(warnings["user_threshold"]),
            "duration_threshold": _number(warnings["duration_threshold"]),
        },
        # Older runners did not send safety settings; show them as unknown, not as defaults.
        **({"safety": {
            "abort_on_low_success": _boolean(data["safety"]["abort_on_low_success"]),
            "fail_threshold": _number(data["safety"]["fail_threshold"], zero=True),
        }} if "safety" in data else {}),
    }


_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


def _metrics(data: dict) -> dict:
    rate = data["success_rate"]
    return {
        "users": _number(data["users"], zero=True, integer=True),
        "sent": _number(data["sent"], zero=True, integer=True),
        "failed": _number(data["failed"], zero=True, integer=True),
        "success_rate": None if rate is None else _number(rate, zero=True),
        "rps": _number(data["rps"], zero=True),
        "p95_ms": _number(data["p95_ms"], zero=True),
        "abort_warning": _text(data["abort_warning"], empty=True, limit=500),
    }


def _logs(data: dict) -> dict:
    lines = data["lines"]
    if not isinstance(lines, list) or len(lines) > 200:
        raise ValueError
    return {"lines": [{
        "time": _text(line["time"], empty=True, limit=32),
        "level": _choice(line["level"], _LOG_LEVELS),
        "source": _choice(line["source"], {"master", "worker"}),
        "text": _text(line["text"], limit=500),
    } for line in lines]}


def _status(data: dict) -> dict:
    workers = data["workers"]
    record = data["run"]
    if record is not None:
        record = {
            "run_id": _identifier(record["run_id"]),
            "submission_id": _text(record["submission_id"], empty=True, limit=128),
            "starter": _text(record["starter"], empty=True),
            "source": _choice(record["source"], {"portal", "legacy"}),
            "state": _choice(record["state"], _STATES),
            "environment": _text(record["environment"], empty=True, limit=128),
            "mode": _choice(record["mode"], {"rps", "stress"}),
            "one_shot": _boolean(record["one_shot"]),
            "report_status": _choice(record["report_status"], _REPORTS),
            "reason": _choice(record["reason"], _REASONS),
            "stage": _text(record["stage"], empty=True),
        }
        for field in ("created_at", "started_at", "finished_at"):
            if field in data["run"]:
                value = data["run"][field]
                record[field] = None if value is None else _text(value, limit=64)
        if "busy" in data["run"]:
            record["busy"] = _boolean(data["run"]["busy"])
    return {
        "instance_id": _identifier(data["instance_id"]),
        "run": record,
        "workers": {
            "ready": _number(workers["ready"], zero=True, integer=True),
            "expected": _number(workers["expected"], zero=True, integer=True),
        },
        "found": _boolean(data["found"]),
    }


def _request(project: str, method: str, path: str, *, body: dict | None = None,
             params: dict | None = None, submission_id: str = "", run_id: str = "") -> dict:
    origin, arn = _endpoint(project)
    token = _token(project, arn)
    mutation = method == "POST"
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False, trust_env=False,
                          headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}) as client:
            # httpx's default transport has no retries; in particular, POST is
            # never retried on auth failure, redirect, timeout or bad response.
            response = client.request(method, origin + path, json=body, params=params)
    except (httpx.HTTPError, OSError):
        raise RunnerError(
            "The runner could not be reached. "
            + ("The request may have been accepted; check status before trying again."
               if mutation else "The last known status has not been changed."),
            code="network", uncertain=mutation,
        ) from None

    status = response.status_code
    if status not in ({200, 202} if mutation else {200}):
        code = ""
        if len(response.content) <= MAX_RESPONSE_BYTES:
            try:
                error = response.json()
                if isinstance(error, dict) and isinstance(error.get("code"), str):
                    code = error["code"]
            except ValueError:
                pass
        message = _ERRORS.get((status, code))
        if status == 401:
            with _secret_lock:
                _secrets.pop(project, None)
        raise RunnerError(
            message or "The runner returned an unexpected response. Refresh its status before trying again.",
            code=code if message else "unexpected_response", status=status,
            uncertain=mutation and (status >= 500 or message is None),
        )
    try:
        if len(response.content) > MAX_RESPONSE_BYTES:
            raise ValueError
        data = response.json()
        parse = {"/portal-api/config": _config, "/portal-api/metrics": _metrics,
                 "/portal-api/logs": _logs}.get(path, _status)
        result = parse(data)
        if mutation and (not result["found"] or result["run"] is None):
            raise ValueError
        if submission_id and result["found"] and (
                result["run"] is None or result["run"]["submission_id"] != submission_id):
            raise ValueError
        if run_id and result["run"]["run_id"] != run_id:
            raise ValueError
        # Fail closed even if a broken runner echoes a credential into one of
        # the otherwise permitted string fields.
        serialized = json.dumps(result)
        if token in serialized or arn in serialized:
            raise ValueError
        return result
    except (ValueError, TypeError, KeyError, OverflowError):
        raise RunnerError(
            "The runner returned an invalid acknowledgement. Check status before trying again."
            if mutation else "The runner returned invalid configuration or status data.",
            code="invalid_response", status=status, uncertain=mutation,
        ) from None


def get_config(project: str) -> dict:
    return _request(project, "GET", "/portal-api/config")


def get_status(project: str, submission_id: str = "") -> dict:
    try:
        if submission_id:
            _identifier(submission_id)
    except ValueError:
        raise RunnerError("The submission identifier is invalid.", code="validation", status=400) from None
    return _request(project, "GET", "/portal-api/status",
                    params={"submission_id": submission_id} if submission_id else None,
                    submission_id=submission_id)


def start_run(project: str, payload: dict) -> dict:
    try:
        if not isinstance(payload, dict) or set(payload) != _START_FIELDS:
            raise ValueError
        mode = _choice(payload["mode"], {"rps", "stress"})
        body = {
            "submission_id": _identifier(payload["submission_id"]),
            "actor": _text(payload["actor"]),
            "admin": _boolean(payload["admin"]),
            "revision": _text(payload["revision"], limit=128),
            "environment": _text(payload["environment"], limit=128),
            "mode": mode,
            "one_shot": _boolean(payload["one_shot"]),
            "stages": _stages(payload["stages"], mode),
            "confirmed": _boolean(payload["confirmed"]),
        }
    except (ValueError, TypeError, KeyError, OverflowError):
        raise RunnerError("The run settings are invalid.", code="validation", status=400) from None
    return _request(project, "POST", "/portal-api/runs", body=body,
                    submission_id=body["submission_id"])


def stop_run(project: str, run_id: str, actor: str, is_admin: bool) -> dict:
    try:
        _identifier(run_id)
        body = {"actor": _text(actor), "admin": _boolean(is_admin)}
    except ValueError:
        raise RunnerError("The stop request is invalid.", code="validation", status=400) from None
    return _request(project, "POST", f"/portal-api/runs/{quote(run_id, safe='')}/stop",
                    body=body, run_id=run_id)


def get_metrics(project: str) -> dict:
    """Read-only live totals for the current (or last) run."""
    return _request(project, "GET", "/portal-api/metrics")


def get_logs(project: str) -> list[dict]:
    """Read-only, bounded log lines for the current (or last) run."""
    return _request(project, "GET", "/portal-api/logs")["lines"]
