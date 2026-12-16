"""Offline service contract, validation and single-master reservation tests."""

import copy
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest
from flask import Flask

from tdi_ai_testing.locust.portal_api import (
    ControlError, MAX_BODY_BYTES, RunController, SecretToken,
    config_revision, register_portal_api, sanitized_config, validate_run,
)


@pytest.fixture
def config():
    return {
        "agent": {"host": "https://load.invalid", "slug": "fixture-agent"},
        "environments": [{"name": "dev", "host": "https://load.invalid", "secret": "private-target-secret"}],
        "environment": None, "test_mode": "rps", "one_shot": False,
        "rps_stages": [[1, 1, 10]],
        "stress_stages": [{"users": 10, "duration": 10, "spawn_rate": 2}],
        "guardrails": {"max_total_users": 600, "max_duration": 600,
                       "warnings": {"warn": True, "user_threshold": 300, "duration_threshold": 300}},
        "worker_pool": {"pool_multiplier": 30, "expected_workers": 2},
        "auth": {"secret_name": "private-auth-secret"},
        "queries": [{"query": "private-query"}],
        "reporting": {"bucket": "private-bucket"},
    }


def request_for(config, **updates):
    result = {"submission_id": "submission-1", "actor": "starter@example.invalid", "admin": False,
              "revision": config_revision(config), "environment": "dev", "mode": "rps",
              "one_shot": False, "stages": [[1, 1, 10]], "confirmed": False}
    result.update(updates)
    return result


class Harness:
    def __init__(self, config, **kwargs):
        self.tasks = []
        self.now = 0
        self.ready = 2
        self.expected = 2
        self.prepared = []
        self.started = []
        self.stopped = []
        self.counter = 0
        self.on_sleep = lambda: None
        self.controller = RunController(
            config, workers=lambda: (self.ready, self.expected), new_run_id=self.new_id,
            prepare=lambda run_id, payload: self.prepared.append(run_id), start=self.start,
            stop=self.stop, spawn=self.spawn, sleep=self.sleep, clock=lambda: self.now,
            wait_timeout=2, **kwargs,
        )

    def new_id(self, environment):
        self.counter += 1
        return f"fixture-20261027-120000-{self.counter:06d}"

    def spawn(self, function, *args):
        self.tasks.append((function, args))

    def sleep(self, seconds):
        self.now += seconds
        self.on_sleep()

    def start(self, run_id):
        self.started.append(run_id)
        assert self.controller.started() == run_id

    def stop(self, run_id):
        self.stopped.append(run_id)
        self.controller.finalizing()
        self.controller.finish(run_id, "stopped", "not_generated", self.controller.current["reason"])

    def task(self, name):
        index = next(i for i, (function, _) in enumerate(self.tasks) if function.__name__ == name)
        function, args = self.tasks.pop(index)
        function(*args)


@pytest.fixture
def harness(config):
    return Harness(config)


def test_config_only_exposes_safe_fields_and_does_not_change_defaults(config):
    before = copy.deepcopy(config)
    result = sanitized_config(config)
    assert set(result) == {"revision", "environment", "environments", "mode", "one_shot",
                           "rps_stages", "stress_stages", "limits", "warnings", "safety"}
    assert result["environment"] == "dev"
    assert result["environments"] == ["dev"]
    assert "private-" not in str(result)
    assert config == before


@pytest.mark.parametrize("field,value", [
    ("rps_stages", [[1, -1, 10]]), ("rps_stages", []),
    ("stress_stages", [{"users": 1.5, "duration": 1, "spawn_rate": 1}]),
    ("one_shot", 1), ("environment", "unknown"), ("environments", []),
])
def test_invalid_saved_defaults_fail_closed_without_repair(config, field, value):
    config[field] = value
    before = copy.deepcopy(config)
    with pytest.raises(ControlError) as error:
        sanitized_config(config)
    assert error.value.status == 503
    assert config == before


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1, 0, True, "10", None, 10**500, -(10**500)])
def test_bad_numbers_rejected(config, value):
    with pytest.raises(ControlError) as error:
        validate_run(request_for(config, stages=[[value, 0, 10]]), config)
    assert error.value.status == 400


@pytest.mark.parametrize("updates", [
    {"mode": "unknown"}, {"environment": "unknown"}, {"stages": []},
    {"stages": [[1, 1, 1]] * 51}, {"one_shot": "false"}, {"admin": 1},
    {"confirmed": "true"}, {"actor": "not-an-email"}, {"submission_id": "../bad/id"},
    {"stages": [[1, 1, 0]]},
    {"mode": "stress", "stages": [{"users": 1.5, "duration": 1, "spawn_rate": 1}]},
    {"mode": "stress", "stages": [{"users": 1, "duration": 1, "spawn_rate": 0}]},
])
def test_validation_rejects_bad_requests(config, updates):
    with pytest.raises(ControlError) as error:
        validate_run(request_for(config, **updates), config)
    assert error.value.status == 400


@pytest.mark.parametrize("mode,one_shot,stages", [
    ("rps", False, [[0.5, 1, 10]]), ("rps", True, [[1, 1, 10]]),
    ("stress", False, [{"users": 1, "duration": 10, "spawn_rate": 2}]),
    ("stress", True, [{"users": 1, "duration": 10000, "spawn_rate": 1}]),
])
def test_selected_modes_and_one_shot_validate(config, mode, one_shot, stages):
    payload = request_for(config, mode=mode, one_shot=one_shot, stages=stages, confirmed=True)
    assert validate_run(payload, config)["stages"] == stages


def test_only_selected_mode_rows_affect_start(config):
    config["stress_stages"] = "invalid inactive table"
    assert validate_run(request_for(config), config)["mode"] == "rps"


def test_invalid_or_extra_fields_are_not_ignored(config):
    with pytest.raises(ControlError):
        validate_run(request_for(config, host="https://other.invalid"), config)


def test_duration_and_cumulative_burst_caps(config):
    for payload in (
        request_for(config, stages=[[1, 1, 601]]),
        request_for(config, mode="stress", stages=[{"users": 601, "duration": 1, "spawn_rate": 1}]),
        request_for(config, mode="stress", one_shot=True,
                    stages=[{"users": 301, "duration": 1, "spawn_rate": 1}] * 2),
    ):
        with pytest.raises(ControlError) as error:
            validate_run(payload, config)
        assert (error.value.status, error.value.code) == (412, "limit")


def test_high_load_requires_explicit_confirmation(config):
    payload = request_for(config, stages=[[1, 1, 301]])
    with pytest.raises(ControlError) as error:
        validate_run(payload, config)
    assert (error.value.status, error.value.code) == (428, "confirmation_required")
    payload["confirmed"] = True
    validate_run(payload, config)


def test_rps_pool_estimate_matches_existing_capped_engine(config):
    payload = request_for(config, stages=[[100, 1, 1]], confirmed=True)
    validate_run(payload, config)


def test_revision_conflict_does_not_accept(harness, config):
    payload = request_for(config)
    config["queries"].append({"query": "changed private value"})
    with pytest.raises(ControlError) as error:
        harness.controller.accept(payload)
    assert error.value.code == "revision_conflict"
    assert harness.controller.current is None


def test_acceptance_idempotent_even_after_configuration_changes(harness, config):
    payload = request_for(config)
    first, status = harness.controller.accept(payload)
    assert status == 202
    assert first["run"]["state"] == "accepted"
    config["test_mode"] = "stress"
    again, status = harness.controller.accept(payload)
    assert status == 200 and again["run"]["run_id"] == first["run"]["run_id"]
    assert len(harness.tasks) == 1
    with pytest.raises(ControlError) as error:
        harness.controller.accept(dict(payload, stages=[[2, 1, 10]]))
    assert error.value.code == "id_conflict"


def test_concurrent_acceptance_has_exactly_one_winner(harness, config):
    def submit(number):
        try:
            return harness.controller.accept(request_for(config, submission_id=f"s-{number}"))[1]
        except ControlError as error:
            return error.status
    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(submit, range(16)))
    assert statuses.count(202) == 1
    assert statuses.count(409) == 15
    assert len(harness.tasks) == 1


@pytest.mark.parametrize("state", ["accepted", "preparing", "waiting", "spawning", "running", "stopping", "finalizing"])
def test_all_nonterminal_states_reserve_configuration_and_other_starts(harness, config, state):
    harness.controller.accept(request_for(config))
    harness.controller.current["state"] = state
    with pytest.raises(ControlError) as error:
        with harness.controller.mutation():
            config["test_mode"] = "stress"
    assert error.value.code == "busy"
    with pytest.raises(ControlError):
        harness.controller.reserve_legacy()
    with pytest.raises(ControlError):
        harness.controller.accept(request_for(config, submission_id="second"))


def test_preparation_is_already_reserved(harness, config):
    def prepare(run_id, payload):
        assert harness.controller.current["state"] == "preparing"
        with pytest.raises(ControlError):
            harness.controller.accept(request_for(config, submission_id="during-prepare"))
    harness.controller.prepare = prepare
    result, _ = harness.controller.accept(request_for(config))
    harness.task("_drive")
    assert harness.started == [result["run"]["run_id"]]
    assert harness.controller.current["state"] == "running"


def test_worker_wait_owned_server_side_and_bounded(harness, config):
    harness.ready = 0
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    assert not harness.started
    assert harness.controller.current["state"] == "failed"
    assert harness.controller.current["reason"] == "worker_timeout"
    assert harness.controller.current["report_status"] == "not_generated"


def test_worker_wait_can_advance_without_browser(harness, config):
    harness.ready = 0
    harness.on_sleep = lambda: setattr(harness, "ready", 2)
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    assert harness.started
    assert harness.controller.current["state"] == "running"


def test_cancelling_wait_never_starts_and_keeps_ownership_until_driver_exits(harness, config):
    harness.ready = 0
    def stop_wait():
        harness.controller.stop_portal(harness.controller.current["run_id"],
                                       {"actor": "starter@example.invalid", "admin": False})
        assert harness.controller.current["state"] == "stopping"
        with pytest.raises(ControlError):
            harness.controller.reserve_legacy()
    harness.on_sleep = stop_wait
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    assert harness.controller.current["state"] == "cancelled"
    assert not harness.started and not harness.stopped


def test_cancel_during_preparation_does_not_release_until_it_returns(harness, config):
    def prepare(run_id, payload):
        harness.controller.stop_external()
        assert harness.controller.current["state"] == "stopping"
        with pytest.raises(ControlError):
            harness.controller.reserve_legacy()
    harness.controller.prepare = prepare
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    assert harness.controller.current["state"] == "cancelled"
    assert not harness.started


def test_preparation_failure_safe_and_terminal(harness, config):
    harness.controller.prepare = Mock(side_effect=RuntimeError("private token and host"))
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    assert harness.controller.current["state"] == "failed"
    assert harness.controller.current["reason"] == "preparation_failed"
    assert "private token" not in str(harness.controller.status())


@pytest.mark.parametrize("actor,admin,allowed", [
    ("starter@example.invalid", False, True), ("other@example.invalid", False, False),
    ("admin@example.invalid", True, True),
])
def test_owner_or_admin_stop_only(harness, config, actor, admin, allowed):
    accepted, _ = harness.controller.accept(request_for(config))
    harness.task("_drive")
    run_id = accepted["run"]["run_id"]
    if allowed:
        result = harness.controller.stop_portal(run_id, {"actor": actor, "admin": admin})
        assert result["run"]["state"] == "stopping"
        harness.task("_stop_active")
        assert harness.stopped == [run_id]
    else:
        with pytest.raises(ControlError) as error:
            harness.controller.stop_portal(run_id, {"actor": actor, "admin": admin})
        assert error.value.status == 403
        assert not harness.stopped


def test_ordinary_user_cannot_stop_unowned_legacy_run(harness):
    run_id = harness.controller.reserve_legacy()
    assert harness.controller.current["starter"] == ""
    with pytest.raises(ControlError) as error:
        harness.controller.stop_portal(run_id, {"actor": "starter@example.invalid", "admin": False})
    assert error.value.status == 403
    assert harness.controller.stop_portal(run_id, {"actor": "admin@example.invalid", "admin": True})["run"]["state"] == "stopping"


def test_stale_stop_does_not_affect_current_run(harness, config):
    harness.controller.accept(request_for(config))
    with pytest.raises(ControlError) as error:
        harness.controller.stop_portal("old-run", {"actor": "starter@example.invalid", "admin": False})
    assert error.value.code == "id_conflict"
    assert harness.controller.current["state"] == "accepted"


def test_engine_stop_unwind_still_blocks_new_acceptance(harness, config):
    harness.controller.accept(request_for(config))
    harness.task("_drive")

    def engine_stop(run_id):
        harness.controller.finalizing()
        harness.controller.finish(run_id, "stopped", "not_generated", "stop_requested")
        # test_stop fired, but the engine call itself is still unwinding.
        with pytest.raises(ControlError) as error:
            harness.controller.accept(request_for(config, submission_id="too-early"))
        assert error.value.code == "busy"
        assert harness.controller.status()["run"]["state"] == "stopped"

    harness.controller.stop = engine_stop
    harness.controller.stop_portal(harness.controller.current["run_id"],
                                   {"actor": "starter@example.invalid", "admin": False})
    harness.task("_stop_active")
    assert harness.controller.accept(request_for(config, submission_id="after-unwind"))[1] == 202


def test_failed_engine_stop_keeps_runner_reserved(harness, config):
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    harness.controller.stop = Mock(side_effect=RuntimeError("stop failed"))
    harness.controller.stop_external()
    harness.task("_stop_active")
    assert harness.controller.current["state"] == "stopping"
    with pytest.raises(ControlError):
        harness.controller.reserve_legacy()


def test_external_stop_reflected_without_changing_legacy_capability(harness, config):
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    harness.controller.stop_external()
    harness.task("_stop_active")
    assert harness.controller.current["state"] == "stopped"
    assert harness.controller.current["reason"] == "external_stop"


def test_watchdog_binds_to_old_run_id(harness, config):
    first, _ = harness.controller.accept(request_for(config))
    harness.task("_drive")
    harness.controller.finish(first["run"]["run_id"], "completed", "ready", "completed")
    harness.controller.accept(request_for(config, submission_id="second"))
    harness.task("_drive")
    harness.task("_watchdog")  # Old run's delayed task.
    assert harness.controller.current["state"] == "running"
    assert not harness.stopped
    harness.task("_watchdog")
    assert harness.controller.current["reason"] == "duration_limit"
    harness.task("_stop_active")
    assert len(harness.stopped) == 1


def test_watchdog_lets_a_run_planned_to_the_cap_finish_normally(harness, config):
    # A run planned for exactly max_duration ends by itself just after the cap; the
    # watchdog must not win that race and report a normal finish as a forced stop.
    from tdi_ai_testing.locust.portal_api import WATCHDOG_GRACE_SECONDS
    accepted, _ = harness.controller.accept(request_for(config))
    harness.task("_drive")
    function, (run_id, deadline) = next(t for t in harness.tasks if t[0].__name__ == "_watchdog")
    assert deadline == config["guardrails"]["max_duration"] + WATCHDOG_GRACE_SECONDS
    harness.on_sleep = lambda: (
        harness.now >= config["guardrails"]["max_duration"] + 1
        and harness.controller.current["state"] == "running"
        and harness.controller.finish(run_id, "completed", "ready", "completed"))
    harness.task("_watchdog")
    assert harness.controller.current["state"] == "completed"
    assert harness.controller.current["reason"] == "completed"
    assert not harness.stopped


def test_watchdog_still_stops_a_run_that_overruns(harness, config):
    from tdi_ai_testing.locust.portal_api import WATCHDOG_GRACE_SECONDS
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    harness.task("_watchdog")
    assert harness.now >= config["guardrails"]["max_duration"] + WATCHDOG_GRACE_SECONDS
    assert harness.controller.current["reason"] == "duration_limit"
    harness.task("_stop_active")
    assert harness.controller.current["state"] == "stopped"


def test_finalization_keeps_stable_identity_and_report_pending(harness, config):
    accepted, _ = harness.controller.accept(request_for(config))
    harness.task("_drive")
    run_id = harness.controller.finalizing()
    assert run_id == accepted["run"]["run_id"]
    assert harness.controller.status()["run"]["report_status"] == "pending"
    with pytest.raises(ControlError):
        harness.controller.reserve_legacy()
    harness.controller.finish(run_id, "completed", "unavailable", "report_upload_failed")
    assert harness.controller.status()["run"]["report_status"] == "unavailable"


def test_unknown_submission_restart_and_bounded_recent_records(config):
    harness = Harness(config, recent_limit=2)
    for number in range(3):
        result, _ = harness.controller.accept(request_for(config, submission_id=f"s-{number}"))
        harness.task("_drive")
        harness.controller.finish(result["run"]["run_id"], "completed", "ready", "completed")
    assert len(harness.controller._records) == 2
    assert harness.controller.status("s-0")["run"] is None
    assert not harness.controller.status("s-0")["found"]
    assert harness.controller.status("s-2")["found"]
    restarted = Harness(config).controller
    assert restarted.instance_id != harness.controller.instance_id
    assert restarted.status("s-2")["run"] is None


def test_secret_missing_fails_closed_without_aws(monkeypatch):
    monkeypatch.delenv("TDI_LOCUST_PORTAL_SECRET_ARN", raising=False)
    factory = Mock(side_effect=AssertionError("AWS must not be reached"))
    with pytest.raises(ControlError) as error:
        SecretToken(factory).authenticate("Bearer anything")
    assert error.value.status == 503
    factory.assert_not_called()


@pytest.mark.parametrize("secret", [None, "", "has whitespace", {"token": "value"}])
def test_invalid_secret_fails_closed(monkeypatch, secret):
    monkeypatch.setenv("TDI_LOCUST_PORTAL_SECRET_ARN", "arn:fixture")
    client = Mock()
    client.get_secret_value.return_value = {"SecretString": secret}
    with pytest.raises(ControlError) as error:
        SecretToken(lambda: client).authenticate("Bearer value")
    assert error.value.status == 503


def test_secret_failure_does_not_leak_raw_exception(monkeypatch):
    monkeypatch.setenv("TDI_LOCUST_PORTAL_SECRET_ARN", "arn:fixture")
    client = Mock()
    client.get_secret_value.side_effect = RuntimeError("private credentials")
    with pytest.raises(ControlError) as error:
        SecretToken(lambda: client).get()
    assert "private credentials" not in str(error.value)


def test_secret_cache_refresh_and_rotation_are_read_only(monkeypatch):
    monkeypatch.setenv("TDI_LOCUST_PORTAL_SECRET_ARN", "arn:fixture")
    now = [0]
    client = Mock()
    client.get_secret_value.side_effect = [{"SecretString": "first-token"}, {"SecretString": "second-token"}]
    token = SecretToken(lambda: client, clock=lambda: now[0])
    token.authenticate("Bearer first-token")
    token.authenticate("Bearer first-token")
    assert client.get_secret_value.call_count == 1
    now[0] = 61
    token.authenticate("Bearer second-token")
    with pytest.raises(ControlError) as error:
        token.authenticate("Bearer first-token")
    assert error.value.status == 401
    assert client.method_calls == [
        ("get_secret_value", (), {"SecretId": "arn:fixture"}),
        ("get_secret_value", (), {"SecretId": "arn:fixture"}),
    ]


@pytest.fixture
def api(harness, monkeypatch):
    monkeypatch.setenv("TDI_LOCUST_PORTAL_SECRET_ARN", "arn:fixture")
    secrets = Mock()
    secrets.get_secret_value.return_value = {"SecretString": "fixture-service-token"}
    app = Flask(__name__)
    register_portal_api(app, harness.controller, SecretToken(lambda: secrets))
    return app.test_client(), {"Authorization": "Bearer fixture-service-token"}


@pytest.mark.parametrize("method,path", [
    ("GET", "/portal-api/config"), ("GET", "/portal-api/status"),
    ("GET", "/portal-api/metrics"), ("GET", "/portal-api/logs"),
    ("POST", "/portal-api/runs"), ("POST", "/portal-api/runs/fake/stop"),
])
def test_every_native_endpoint_authenticates_before_control(api, harness, method, path):
    client, _ = api
    harness.controller.get_config = Mock(side_effect=AssertionError("configuration must not be read"))
    response = client.open(path, method=method, json={})
    assert response.status_code == 401
    assert response.json["code"] == "invalid_auth"
    assert not harness.tasks
    harness.controller.get_config.assert_not_called()


def test_contract_start_status_reconciliation_and_stop(api, harness, config):
    client, headers = api
    result = client.get("/portal-api/config", headers=headers)
    assert result.status_code == 200 and "private-" not in result.get_data(as_text=True)
    payload = request_for(config)
    first = client.post("/portal-api/runs", json=payload, headers=headers)
    assert first.status_code == 202 and first.json["found"]
    assert client.post("/portal-api/runs", json=payload, headers=headers).status_code == 200
    run_id = first.json["run"]["run_id"]
    assert client.get("/portal-api/status?submission_id=submission-1", headers=headers).json["run"]["run_id"] == run_id
    assert client.get("/portal-api/status?submission_id=unknown", headers=headers).json["run"] is None
    response = client.post(f"/portal-api/runs/{run_id}/stop", headers=headers,
                           json={"actor": "starter@example.invalid", "admin": False})
    assert response.status_code == 200 and response.json["run"]["state"] == "stopping"


def test_config_exposes_read_only_safety_settings(config):
    config["guardrails"].update(abort_on_low_success=False, fail_threshold=35)
    assert sanitized_config(config)["safety"] == {"abort_on_low_success": False, "fail_threshold": 35}
    del config["guardrails"]["abort_on_low_success"], config["guardrails"]["fail_threshold"]
    assert sanitized_config(config)["safety"] == {"abort_on_low_success": True, "fail_threshold": 20}


def test_metrics_and_logs_report_unavailable_without_sources(api):
    client, headers = api
    for path in ("/portal-api/metrics", "/portal-api/logs"):
        response = client.get(path, headers=headers)
        assert response.status_code == 503 and response.json["code"] == "unavailable"


def test_metrics_and_logs_routes_return_read_only_sources(harness, monkeypatch):
    from tdi_ai_testing.locust.portal_api import live_metrics, log_entries
    monkeypatch.setenv("TDI_LOCUST_PORTAL_SECRET_ARN", "arn:fixture")
    secrets = Mock()
    secrets.get_secret_value.return_value = {"SecretString": "fixture-service-token"}
    app = Flask(__name__)
    stages = [{"requests": 8, "in_progress": 1, "failures": 2, "active": True, "actual_rps": 0.5, "p95_ms": 900}]
    lines = {"master": ["[2026-10-28 10:00:01,000] host/WARNING/q: CREATE FAIL [401]"],
             "workers": {"w1": ["[2026-10-28 10:00:00,000] host/INFO/q: OK"]}}
    register_portal_api(app, harness.controller, SecretToken(lambda: secrets),
                        metrics=lambda: live_metrics(stages, 3, "below threshold"),
                        logs=lambda: log_entries(lines))
    client, headers = app.test_client(), {"Authorization": "Bearer fixture-service-token"}
    metrics = client.get("/portal-api/metrics", headers=headers).json
    assert metrics == {"users": 3, "sent": 9, "failed": 2, "success_rate": 75.0, "rps": 0.5,
                       "p95_ms": 900.0, "abort_warning": "below threshold"}
    logged = client.get("/portal-api/logs", headers=headers).json["lines"]
    assert [(row["source"], row["level"]) for row in logged] == [("worker", "INFO"), ("master", "WARNING")]
    assert not harness.tasks  # reading never mutates or schedules runner work


def test_log_entries_are_bounded_and_strip_control_characters():
    from tdi_ai_testing.locust.portal_api import MAX_LOG_LINE, MAX_LOG_LINES, log_entries
    many = [f"[2026-10-28 10:00:{i % 60:02d},000] h/INFO/q: line {i}" for i in range(MAX_LOG_LINES + 50)]
    rows = log_entries({"master": many + ["\x1b[31mERROR " + "x" * 2000, 42]})
    assert len(rows) == MAX_LOG_LINES
    assert all(len(row["text"]) <= MAX_LOG_LINE and "\x1b" not in row["text"] for row in rows)


def test_live_metrics_without_requests_has_no_success_rate():
    from tdi_ai_testing.locust.portal_api import live_metrics
    assert live_metrics([], None, None) == {"users": 0, "sent": 0, "failed": 0, "success_rate": None,
                                            "rps": 0.0, "p95_ms": 0.0, "abort_warning": ""}


@pytest.mark.parametrize("data", ["{}" * MAX_BODY_BYTES, '{"number": NaN}', '{bad json', "[]",
                                 "[" * 2000 + "]" * 2000])
def test_bad_or_oversized_json_rejected(api, data):
    client, headers = api
    response = client.post("/portal-api/runs", data=data, content_type="application/json", headers=headers)
    assert response.status_code == 400
    assert response.json["code"] == "validation"


# ---- Copilot review: accepted runs must round-trip through the persisted profile schema ----

@pytest.mark.parametrize("mode,stages", [
    ("rps", [[1, 0, 10]]),                                              # 0-second ramp
    ("stress", [{"users": 1, "duration": 10, "spawn_rate": 1.5}]),      # decimal spawn rate
])
def test_stage_values_the_saved_profile_would_reject_are_refused_up_front(config, mode, stages):
    with pytest.raises(ControlError) as error:
        validate_run(request_for(config, mode=mode, stages=stages), config)
    assert error.value.status == 400 and error.value.code == "validation"


def test_every_accepted_stage_satisfies_the_profile_schema(config):
    import yaml
    from tdi_ai_testing.locust import config_loader
    schema = yaml.safe_load(config_loader._SCHEMA_PATH.read_text())["properties"]
    rps = validate_run(request_for(config, stages=[[0.5, 1, 10]]), config)["stages"]
    stress = validate_run(request_for(config, mode="stress", stages=[{"users": 2, "duration": 10.5, "spawn_rate": 2}]),
                          config)["stages"]
    from jsonschema import validate
    validate([dict(zip(("target_rps", "ramp_seconds", "hold_seconds"), row)) for row in rps], schema["rps_stages"])
    validate(stress, schema["stress_stages"])


# ---- Copilot review: a guardrail abort is a stop, not a normal completion ----

def test_guardrail_abort_records_its_reason_and_finishes_as_stopped(harness, config):
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    harness.controller.abort_current("low_success_abort")
    assert harness.controller.current["state"] == "stopping"
    assert harness.controller.current["reason"] == "low_success_abort"
    assert not any(function.__name__ == "_stop_active" for function, _ in harness.tasks)  # engine already stopped
    harness.controller.finalizing()
    harness.controller.finish(harness.controller.current["run_id"], "stopped", "ready",
                              harness.controller.current["reason"])
    assert harness.controller.current["reason"] == "low_success_abort"


def test_abort_current_does_nothing_when_idle_or_already_stopping(harness, config):
    harness.controller.abort_current("low_success_abort")
    assert harness.controller.current is None
    harness.controller.accept(request_for(config))
    harness.task("_drive")
    harness.controller.stop_external()
    harness.controller.abort_current("low_success_abort")
    assert harness.controller.current["reason"] == "external_stop"


# ---- Copilot review: last-run metrics after an early stop ----

def test_metrics_after_an_early_stop_use_the_last_stage_that_ran():
    from tdi_ai_testing.locust.portal_api import live_metrics
    stages = [
        {"requests": 8, "failures": 0, "in_progress": 0, "active": False, "actual_rps": 0.4, "p95_ms": 900},
        {"requests": 0, "failures": 0, "in_progress": 0, "active": False, "actual_rps": 0, "p95_ms": 0},  # never ran
        {"requests": 0, "failures": 0, "in_progress": 0, "active": False, "actual_rps": 0, "p95_ms": 0},
    ]
    result = live_metrics(stages, 0, "")
    assert result["rps"] == 0.4 and result["p95_ms"] == 900.0 and result["sent"] == 8


def test_metrics_prefer_the_active_stage_and_handle_no_traffic():
    from tdi_ai_testing.locust.portal_api import live_metrics
    stages = [{"requests": 5, "failures": 0, "in_progress": 0, "active": False, "actual_rps": 1, "p95_ms": 100},
              {"requests": 2, "failures": 0, "in_progress": 1, "active": True, "actual_rps": 3, "p95_ms": 200}]
    assert live_metrics(stages, 1, "")["rps"] == 3.0
    assert live_metrics([{"requests": 0, "failures": 0, "in_progress": 0, "active": False}], 0, "")["rps"] == 0.0
