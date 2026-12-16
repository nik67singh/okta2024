"""Small runner-control facade. No Locust, Flask or AWS work occurs at import time.

The controller owns the single master's reservation, including preparation and report
publication. Engine callbacks deliberately reuse locustfile's existing shapes/hooks.
"""

import copy
import hashlib
import hmac
import json
import math
import os
import re
import time
import uuid
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime, timezone
from threading import RLock

MAX_BODY_BYTES = 64 * 1024
MAX_STAGES = 50
MAX_NUMBER = 1_000_000_000
TERMINAL_STATES = {"completed", "stopped", "failed", "cancelled"}
# A run planned right up to max_duration ends on its own a moment after the cap;
# without this allowance the watchdog wins that race and reports a normal finish
# as "duration_limit". Only runs that genuinely overrun are stopped.
WATCHDOG_GRACE_SECONDS = 30


class ControlError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


def _number(value, label, *, zero=False, integer=False):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or value < 0 or value > MAX_NUMBER or not math.isfinite(value)
            or (not zero and value == 0)
            or (integer and not isinstance(value, int))):
        raise ControlError(400, "validation", f"Invalid {label}.")
    return value


def _identifier(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value):
        raise ControlError(400, "validation", f"Invalid {label}.")
    return value


def _actor(value):
    if (not isinstance(value, str) or len(value) > 254
            or not re.fullmatch(r"[^\s<>@]+@[^\s<>@]+", value)):
        raise ControlError(400, "validation", "Invalid actor.")
    return value


def _stages(mode, rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_STAGES:
        raise ControlError(400, "validation", "Provide between 1 and 50 stages.")
    result = []
    for row in rows:
        if mode == "rps":
            if not isinstance(row, list) or len(row) != 3:
                raise ControlError(400, "validation", "Invalid RPS stages.")
            # The saved profile schema needs a positive ramp: a 0 would be accepted here, then
            # rejected at the next startup, which discards the shared settings.
            result.append([_number(row[0], "target RPS"),
                           _number(row[1], "ramp duration"),
                           _number(row[2], "hold duration")])
        else:
            if not isinstance(row, dict) or set(row) != {"users", "duration", "spawn_rate"}:
                raise ControlError(400, "validation", "Invalid stress stages.")
            result.append({"users": _number(row["users"], "users", integer=True),
                           "duration": _number(row["duration"], "duration"),
                           # Whole numbers, like the saved profile schema.
                           "spawn_rate": _number(row["spawn_rate"], "spawn rate", integer=True)})
    return result


def _policy(config):
    guardrails = config["guardrails"]
    limits = {key: _number(guardrails[key], key, integer=(key == "max_total_users"))
              for key in ("max_total_users", "max_duration")}
    warnings = guardrails["warnings"]
    if type(warnings["warn"]) is not bool:
        raise ControlError(400, "validation", "Invalid warning configuration.")
    return limits, {"warn": warnings["warn"],
                    "user_threshold": _number(warnings["user_threshold"], "warning users"),
                    "duration_threshold": _number(warnings["duration_threshold"], "warning duration")}


def _environment_names(config):
    rows = config["environments"]
    if not isinstance(rows, list) or not rows:
        raise ControlError(400, "validation", "No configured environments.")
    names = []
    for row in rows:
        name = row.get("name") if isinstance(row, dict) else None
        if (not isinstance(name, str) or not 1 <= len(name) <= 100
                or any(ord(char) < 32 for char in name)
                or not isinstance(row.get("host"), str) or not row["host"]
                or name in names):
            raise ControlError(400, "validation", "Invalid configured environments.")
        names.append(name)
    return names


def config_revision(config):
    """Opaque digest includes private configuration without returning those values."""
    return hashlib.sha256(json.dumps(config, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def sanitized_config(config):
    try:
        names = _environment_names(config)
        mode = config["test_mode"]
        if mode not in ("rps", "stress") or type(config["one_shot"]) is not bool:
            raise ControlError(400, "validation", "Invalid configured mode.")
        selected = config.get("environment")
        if not selected:
            selected = next((row["name"] for row in config["environments"]
                             if row["host"] == config["agent"]["host"]), "")
        if selected not in names:
            raise ControlError(400, "validation", "Select a configured environment on the runner.")
        limits, warnings = _policy(config)
        _number(config["worker_pool"]["pool_multiplier"], "pool multiplier")
        _number(config["worker_pool"]["expected_workers"], "expected workers", zero=True, integer=True)
        guardrails = config["guardrails"]
        abort = guardrails.get("abort_on_low_success", True)
        if type(abort) is not bool:
            raise ControlError(400, "validation", "Invalid abort configuration.")
        return {"revision": config_revision(config), "environment": selected,
                "environments": names, "mode": mode, "one_shot": config["one_shot"],
                "rps_stages": _stages("rps", config["rps_stages"]),
                "stress_stages": _stages("stress", config["stress_stages"]),
                "limits": limits, "warnings": warnings,
                # Read-only safety settings; the portal cannot change them.
                "safety": {"abort_on_low_success": abort,
                           "fail_threshold": _number(guardrails.get("fail_threshold", 20), "fail threshold",
                                                     zero=True)}}
    except (ControlError, KeyError, TypeError, ValueError, OverflowError):
        # Never leak a private config value or silently trim/change saved defaults.
        raise ControlError(503, "unavailable", "Runner defaults are invalid; review the runner configuration.") from None


def validate_run(payload, config):
    if not isinstance(payload, dict) or set(payload) != {
        "submission_id", "actor", "admin", "revision", "environment", "mode",
        "one_shot", "stages", "confirmed",
    }:
        raise ControlError(400, "validation", "Invalid run request fields.")
    _identifier(payload["submission_id"], "submission ID")
    _actor(payload["actor"])
    if any(type(payload[key]) is not bool for key in ("admin", "one_shot", "confirmed")):
        raise ControlError(400, "validation", "Invalid run flags.")
    if payload["mode"] not in ("rps", "stress"):
        raise ControlError(400, "validation", "Invalid mode.")
    try:
        names = _environment_names(config)
        limits, warnings = _policy(config)
        multiplier = _number(config["worker_pool"]["pool_multiplier"], "pool multiplier")
        revision = config_revision(config)
    except (ControlError, KeyError, TypeError, ValueError, OverflowError):
        raise ControlError(503, "unavailable", "Runner configuration is invalid.") from None
    if not isinstance(payload["revision"], str) or payload["revision"] != revision:
        raise ControlError(409, "revision_conflict", "Runner configuration changed; reload before starting.")
    if payload["environment"] not in names:
        raise ControlError(400, "validation", "Select a configured environment.")
    rows = _stages(payload["mode"], payload["stages"])
    if payload["mode"] == "rps":
        duration = sum(row[1] + row[2] for row in rows)
        # Match the existing engine's capped RPS worker pool, not an uncapped estimate.
        users = min(max(int(max(row[0] for row in rows) * multiplier), 10), limits["max_total_users"])
    else:
        duration = sum(row["duration"] for row in rows)
        users = (sum(row["users"] for row in rows) if payload["one_shot"]
                 else max(row["users"] for row in rows))
        if payload["one_shot"]:
            # Stage durations do not bound burst completion; the watchdog does.
            duration = limits["max_duration"]
    if duration > limits["max_duration"] or users > limits["max_total_users"]:
        raise ControlError(412, "limit", "Requested load exceeds the runner's users or duration cap.")
    if warnings["warn"] and not payload["confirmed"] and (
        duration > warnings["duration_threshold"] or users > warnings["user_threshold"]
    ):
        raise ControlError(428, "confirmation_required", "Confirm this high-load run before starting.")
    return dict(payload, stages=rows)


def _now():
    return datetime.now(timezone.utc).isoformat()


class RunController:
    """Single-master in-memory reservation with bounded submission reconciliation."""

    def __init__(self, config, *, workers, new_run_id, prepare, start, stop,
                 spawn, sleep, clock=time.monotonic, lock=None, wait_timeout=120,
                 recent_limit=100, engine_busy=lambda: False):
        self.config = config
        self.workers = workers
        self.new_run_id = new_run_id
        self.prepare = prepare
        self.start = start
        self.stop = stop
        self.spawn = spawn
        self.sleep = sleep
        self.clock = clock
        self.lock = lock if lock is not None else RLock()
        self.wait_timeout = wait_timeout
        self.recent_limit = recent_limit
        self.engine_busy = engine_busy
        self.instance_id = uuid.uuid4().hex
        self.current = None
        self._records = OrderedDict()
        self._submissions = {}
        self._fingerprints = {}
        self._driving = set()
        self._stopping_engine = set()

    def _busy(self):
        return bool(self.current and self.current["state"] not in TERMINAL_STATES)

    def require_idle(self):
        if self._busy() or self._driving or self._stopping_engine or self.engine_busy():
            raise ControlError(409, "busy", "The shared runner is busy.")

    @contextmanager
    def mutation(self):
        with self.lock:
            self.require_idle()
            yield

    def get_config(self):
        with self.lock:
            return sanitized_config(self.config)

    def status(self, submission_id=None):
        with self.lock:
            run = self.current
            if submission_id is not None:
                _identifier(submission_id, "submission ID")
                run = self._records.get(self._submissions.get(submission_id))
            ready, expected = self.workers()
            return {"instance_id": self.instance_id, "run": copy.deepcopy(run),
                    "workers": {"ready": ready, "expected": expected},
                    "found": run is not None}

    def _reserve(self, source, payload, *, observed=False):
        if not observed:
            self.require_idle()
        run_id = self.new_run_id(payload.get("environment"))
        run = {"run_id": run_id, "submission_id": payload.get("submission_id", ""),
               "starter": payload.get("actor", ""), "source": source, "state": "accepted",
               "environment": payload.get("environment") or "", "mode": payload["mode"],
               "one_shot": payload["one_shot"], "report_status": "pending", "reason": "",
               "stage": "", "created_at": _now(), "started_at": None, "finished_at": None}
        self.current = run
        self._records[run_id] = run
        if run["submission_id"]:
            self._submissions[run["submission_id"]] = run_id
        while len(self._records) > self.recent_limit:
            _, old = self._records.popitem(last=False)
            self._submissions.pop(old["submission_id"], None)
            self._fingerprints.pop(old["submission_id"], None)
        return run_id

    def accept(self, payload):
        with self.lock:
            if not isinstance(payload, dict):
                raise ControlError(400, "validation", "Invalid run request.")
            submission_id = _identifier(payload.get("submission_id"), "submission ID")
            try:
                fingerprint = json.dumps({k: v for k, v in payload.items() if k != "confirmed"},
                                         sort_keys=True, allow_nan=False)
            except (TypeError, ValueError, RecursionError):
                raise ControlError(400, "validation", "Invalid run request.") from None
            if submission_id in self._submissions:
                if fingerprint != self._fingerprints[submission_id]:
                    raise ControlError(409, "id_conflict", "Submission ID was already used for a different request.")
                return self.status(submission_id), 200
            self.require_idle()
            validated = validate_run(payload, self.config)
            run_id = self._reserve("portal", validated)
            self._fingerprints[submission_id] = fingerprint
            self._schedule(run_id, validated)
            return self.status(submission_id), 202

    def reserve_legacy(self):
        """Caller holds mutation() while configuring, then reserves before yielding."""
        with self.lock:
            return self._reserve("legacy", {"mode": self.config["test_mode"],
                                 "one_shot": self.config["one_shot"],
                                 "environment": self.config.get("environment")})

    def launch_legacy(self, run_id):
        with self.lock:
            self._schedule(run_id, None)

    def _schedule(self, run_id, payload):
        self._driving.add(run_id)
        try:
            self.spawn(self._drive, run_id, payload)
        except Exception:
            self._driving.discard(run_id)
            self.finish(run_id, "failed", "not_generated", "start_failed")

    def _active(self, run_id):
        return self._busy() and self.current["run_id"] == run_id

    def _drive(self, run_id, payload):
        launched = False
        try:
            with self.lock:
                if not self._active(run_id):
                    return
                if self.current["state"] == "stopping":
                    return
                self.current["state"] = "preparing"
            self.prepare(run_id, payload)
            deadline = self.clock() + self.wait_timeout
            while True:
                with self.lock:
                    if not self._active(run_id) or self.current["state"] == "stopping":
                        return
                    ready, expected = self.workers()
                    if ready >= expected:
                        self.current["state"] = "spawning"
                        # Bound the watchdog to this ID, not whichever test runs later.
                        if self.current["source"] == "portal":
                            self.spawn(self._watchdog, run_id,
                                       self.config["guardrails"]["max_duration"] + WATCHDOG_GRACE_SECONDS)
                        launched = True
                        break
                    self.current["state"] = "waiting"
                    if self.clock() >= deadline:
                        self.finish(run_id, "failed", "not_generated", "worker_timeout")
                        return
                self.sleep(0.5)
            # Broadcasting configuration may yield. The integration rechecks this
            # run's reservation immediately before the non-yielding start_shape.
            self.start(run_id)
        except Exception:
            with self.lock:
                if launched:
                    self._request_stop(run_id, "start_failed")
                else:
                    self.finish(run_id, "failed", "not_generated", "preparation_failed")
        finally:
            with self.lock:
                self._driving.discard(run_id)
                if not launched and self._active(run_id) and self.current["state"] == "stopping":
                    self.finish(run_id, "cancelled", "not_generated", self.current["reason"])

    def _watchdog(self, run_id, duration):
        deadline = self.clock() + duration
        while True:
            with self.lock:
                if (not self._active(run_id)
                        or self.current["state"] not in ("spawning", "running")):
                    return
                remaining = deadline - self.clock()
                if remaining <= 0:
                    self._request_stop(run_id, "duration_limit")
                    return
            # Finished runs release their watchdog promptly instead of retaining a
            # sleeping task for the entire (possibly long) configured duration cap.
            self.sleep(min(1, remaining))

    def started(self):
        with self.lock:
            if not self._busy():
                # test_start observes an engine already entering a run (headless).
                self._reserve("legacy", {"mode": self.config["test_mode"],
                              "one_shot": self.config["one_shot"],
                              "environment": self.config.get("environment")}, observed=True)
            if self.current["state"] in ("stopping", "finalizing"):
                return None
            self.current["state"] = "running"
            self.current["started_at"] = _now()
            return self.current["run_id"]

    def set_stage(self, stage):
        with self.lock:
            if self._busy():
                self.current["stage"] = str(stage)

    def finalizing(self):
        with self.lock:
            if self._busy():
                self.current["state"] = "finalizing"
                return self.current["run_id"]
            return None

    def finish(self, run_id, state, report_status, reason):
        with self.lock:
            if self._active(run_id):
                self.current.update(state=state, report_status=report_status, reason=reason,
                                    finished_at=_now())

    def stop_portal(self, run_id, payload):
        with self.lock:
            if (not isinstance(payload, dict) or set(payload) != {"actor", "admin"}
                    or type(payload.get("admin")) is not bool):
                raise ControlError(400, "validation", "Invalid stop request.")
            actor = _actor(payload["actor"])
            if not self.current or self.current["run_id"] != run_id:
                raise ControlError(409, "id_conflict", "The requested run is no longer current.")
            if not payload["admin"] and (self.current["source"] != "portal"
                                          or actor != self.current["starter"]):
                raise ControlError(403, "forbidden", "Only the starter or an admin can stop this run.")
            self._request_stop(run_id, "stop_requested")
            return self.status()

    def stop_external(self):
        with self.lock:
            if self._busy():
                self._request_stop(self.current["run_id"], "external_stop")

    def abort_current(self, reason):
        """The engine stopped itself (e.g. the low-success guardrail). Record why, so the
        run finishes as stopped with that reason rather than as a normal completion.
        No second engine stop is scheduled: the caller has already stopped it."""
        with self.lock:
            if self._busy() and self.current["state"] not in ("stopping", "finalizing"):
                self.current.update(state="stopping", reason=reason)

    def _request_stop(self, run_id, reason):
        if not self._active(run_id) or self.current["state"] in ("stopping", "finalizing"):
            return
        previous = self.current["state"]
        self.current.update(state="stopping", reason=reason)
        if previous not in ("accepted", "preparing", "waiting"):
            self.spawn(self._stop_active, run_id)

    def _stop_active(self, run_id):
        with self.lock:
            if not self._active(run_id) or self.current["state"] != "stopping":
                return
            # Hooks can publish terminal state before engine.stop() itself returns.
            # Keep starts/configuration blocked until that call has fully unwound.
            self._stopping_engine.add(run_id)
        try:
            self.stop(run_id)
            with self.lock:
                if self._active(run_id) and self.current["state"] == "stopping":
                    self.finish(run_id, "stopped", "not_generated", self.current["reason"])
        except Exception:
            # Keep the reservation: an engine stop failure must not permit a second run.
            return
        finally:
            with self.lock:
                self._stopping_engine.discard(run_id)


class SecretToken:
    """Read-only Secrets Manager token cache. Errors never include secret material."""

    def __init__(self, client_factory=None, clock=time.monotonic):
        self.client_factory = client_factory
        self.clock = clock
        self._cached = None
        self._arn = None
        self._expires = 0

    def get(self):
        arn = os.getenv("TDI_LOCUST_PORTAL_SECRET_ARN", "")
        if not arn:
            raise ControlError(503, "unavailable", "Portal runner authentication is not configured.")
        if self._cached and self._arn == arn and self.clock() < self._expires:
            return self._cached
        try:
            if self.client_factory:
                client = self.client_factory()
            else:
                import boto3
                from botocore.config import Config
                client = boto3.client("secretsmanager", region_name=os.getenv("AWS_REGION"),
                                      config=Config(connect_timeout=3, read_timeout=5,
                                                    retries={"max_attempts": 0}))
            token = client.get_secret_value(SecretId=arn).get("SecretString")
            if not isinstance(token, str) or not token or len(token) > 4096 or any(c.isspace() for c in token):
                raise ValueError("invalid service token")
        except Exception:
            self._cached = None
            raise ControlError(503, "unavailable", "Portal runner authentication is unavailable.") from None
        self._cached, self._arn, self._expires = token, arn, self.clock() + 60
        return token

    def authenticate(self, authorization):
        token = self.get()
        if (not isinstance(authorization, str) or not authorization.startswith("Bearer ")
                or len(authorization) > 4103
                or not hmac.compare_digest(authorization[7:].encode(), token.encode())):
            raise ControlError(401, "invalid_auth", "Invalid service authentication.")


MAX_LOG_LINES = 200
MAX_LOG_LINE = 500
_LOG_LEVEL = re.compile(r"\b(DEBUG|INFO|WARNING|ERROR|CRITICAL)\b")
_LOG_TIME = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")


def log_entries(data):
    """Bounded, parsed lines from the engine's {app, master, workers} log shape.

    Only already-logged text is returned, never configuration or secret values; the
    portal still checks project access and the bearer token protects this route.
    """
    entries = []
    sources = [("master", data.get("master") or [])]
    sources += [("worker", lines) for _, lines in sorted((data.get("workers") or {}).items())]
    for source, lines in sources:
        for line in lines:
            if not isinstance(line, str):
                continue
            text = "".join(c for c in line if c.isprintable())[:MAX_LOG_LINE]
            level = _LOG_LEVEL.search(text)
            when = _LOG_TIME.search(text)
            entries.append({"time": when.group(1) if when else "", "level": level.group(1) if level else "INFO",
                            "source": source, "text": text})
    entries.sort(key=lambda entry: entry["time"])
    return entries[-MAX_LOG_LINES:]


def num_requests(row):
    return row.get("requests", 0) + row.get("failures", 0) + row.get("in_progress", 0)


def live_metrics(stages, current_users, abort_warning):
    """Totals across the current run's stages from the engine's own collector."""
    sent = sum(row.get("requests", 0) + row.get("in_progress", 0) for row in stages)
    done = sum(row.get("requests", 0) for row in stages)
    failed = sum(row.get("failures", 0) for row in stages)
    # The running stage; after an early stop the later stages stay pending, so fall back to
    # the last one that recorded traffic, not the last one configured.
    ran = [row for row in stages if num_requests(row)]
    active = next((row for row in stages if row.get("active")), ran[-1] if ran else {})
    return {"users": int(current_users or 0), "sent": int(sent), "failed": int(failed),
            "success_rate": round((done - failed) / done * 100, 1) if done else None,
            "rps": float(active.get("actual_rps") or 0),
            "p95_ms": float(active.get("p95_ms") or 0),
            "abort_warning": str(abort_warning or "")[:MAX_LOG_LINE]}


def register_portal_api(app, controller, token=None, *, metrics=None, logs=None):
    """Register only dedicated service routes; legacy listener trust is unchanged.

    `metrics` and `logs` are optional read-only callables returning live_metrics()
    and log_entries() shapes; without them those routes report "unavailable"."""
    from flask import jsonify, request

    token = token or SecretToken()

    @app.before_request
    def authenticate_portal_request():
        if request.path.startswith("/portal-api/"):
            try:
                token.authenticate(request.headers.get("Authorization", ""))
            except ControlError as exc:
                return jsonify(error=str(exc), code=exc.code), exc.status

    def body():
        if request.content_length is not None and request.content_length > MAX_BODY_BYTES:
            raise ControlError(400, "validation", "Request body is too large.")
        if not request.is_json:
            raise ControlError(400, "validation", "Expected JSON request.")
        data = request.stream.read(MAX_BODY_BYTES + 1)
        if len(data) > MAX_BODY_BYTES:
            raise ControlError(400, "validation", "Request body is too large.")
        def reject_nonfinite(value):
            raise ValueError("Non-finite JSON number")

        try:
            return json.loads(data, parse_constant=reject_nonfinite)
        except (ValueError, UnicodeError, RecursionError):
            raise ControlError(400, "validation", "Invalid JSON request.") from None

    def respond(action):
        try:
            return action()
        except ControlError as exc:
            return jsonify(error=str(exc), code=exc.code), exc.status
        except Exception:
            return jsonify(error="Runner control is unavailable.", code="unavailable"), 503

    @app.get("/portal-api/config")
    def portal_config():
        return respond(lambda: jsonify(controller.get_config()))

    @app.get("/portal-api/status")
    def portal_status():
        return respond(lambda: jsonify(controller.status(request.args.get("submission_id"))))

    def read_only(source, label):
        if source is None:
            raise ControlError(503, "unavailable", f"Runner {label} are unavailable.")
        return source()

    @app.get("/portal-api/metrics")
    def portal_metrics():
        return respond(lambda: jsonify(read_only(metrics, "metrics")))

    @app.get("/portal-api/logs")
    def portal_logs():
        return respond(lambda: jsonify({"lines": read_only(logs, "logs")}))

    @app.post("/portal-api/runs")
    def portal_start():
        def accept():
            result, status = controller.accept(body())
            return jsonify(result), status
        return respond(accept)

    @app.post("/portal-api/runs/<run_id>/stop")
    def portal_stop(run_id):
        return respond(lambda: jsonify(controller.stop_portal(run_id, body())))
