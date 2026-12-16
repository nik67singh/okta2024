"""Offline locustfile integration: fake every import-time AWS/load dependency.

No real Locust runner, target requests, credentials, background auth or root
integration conftest is used. Flask exercises the actual installed route wrappers.
"""

import copy
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask, jsonify

from tdi_ai_testing.locust.portal_api import ControlError, SecretToken, config_revision
from tdi_ai_testing.locust import portal_api, s3 as config_store


class FakeMaster:
    def __init__(self):
        self.state = "ready"
        self.clients = {"worker-a": object(), "worker-b": object()}
        self.shape_greenlet = None
        self.start_shape = Mock(side_effect=self._start)
        self.stop = Mock()
        self.send_message = Mock()

    def _start(self):
        self.state = "spawning"


class FakeWorker:
    pass


class FakeEvent:
    def add_listener(self, function):
        return function


class FakeStats:
    def __init__(self):
        self.total = SimpleNamespace(num_requests=0, num_failures=0, median_response_time=0,
                                     get_response_time_percentile=lambda percentile: 0)
        self.entries = {}
        self.reset_all = Mock()

    def get(self, *args):
        return SimpleNamespace(num_requests=0, num_failures=0)


def _module(monkeypatch, name, **attributes):
    module = ModuleType(name)
    for key, value in attributes.items():
        setattr(module, key, value)
    monkeypatch.setitem(sys.modules, name, module)
    return module


@pytest.fixture
def integrated(monkeypatch, request):
    local_only = getattr(request, "param", False)
    monkeypatch.delenv("TDI_LOCUST_LOCAL_CONFIG_ONLY", raising=False)
    if local_only:
        monkeypatch.setenv("TDI_LOCUST_LOCAL_CONFIG_ONLY", "1")
    config_client = Mock(side_effect=AssertionError("Shared S3 access is forbidden in offline tests"))
    monkeypatch.setattr(config_store, "_client", config_client)
    runtime = {
        "agent": {"slug": "fixture-agent", "host": "https://load.invalid", "default_endpoint": "/chat"},
        "endpoints": {"chat": "/chat"},
        "environments": [{"name": "dev", "host": "https://load.invalid"},
                         {"name": "qa", "host": "https://qa.invalid", "secret": "private-qa-secret"}],
        "auth": {"method": "none", "secret_name": "private-secret"},
        "test_mode": "rps", "one_shot": False, "requests_per_query": 1,
        "rps_stages": [{"target_rps": 1, "ramp_seconds": 1, "hold_seconds": 10}],
        "stress_stages": [{"users": 10, "duration": 10, "spawn_rate": 2}],
        "queries_source": "unused-fixture.json", "ip_spoofing": {"spoof": False, "address": {}},
        "worker_pool": {"expected_workers": 2, "pool_multiplier": 30},
        "guardrails": {"max_total_users": 600, "max_duration": 600,
                       "warnings": {"warn": True, "user_threshold": 300, "duration_threshold": 300}},
        "reporting": {"bucket": "fixture-bucket" if local_only else "", "prefix": "test-results", "generate_reports": True,
                      "slack": {"mode": "disabled"}},
    }
    import tdi_ai_testing.locust as package
    auth = _module(monkeypatch, "tdi_ai_testing.locust.auth", auth_config={},
                   _invalidate_cache=Mock(), ensure_cookie_published=Mock(return_value=True))
    monkeypatch.setattr(package, "auth", auth, raising=False)
    _module(monkeypatch, "tdi_ai_testing.locust.locust_user",
            AUTH_CHECK_NAME_SUFFIX=" [auth-check]", AuthenticatedUser=type("FakeUser", (), {}))
    _module(monkeypatch, "tdi_ai_testing.locust.config_loader",
            load_profile=lambda path: copy.deepcopy(runtime), validate_profile=lambda value: value,
            get_queries=lambda *args: [{"query": "private-query"}], load_query_module=lambda *args: None,
            get_slack_modes=lambda: ["disabled"], get_auth_modes=lambda: ["none", "cookie"])
    if local_only:
        monkeypatch.setitem(sys.modules, "tdi_ai_testing.locust.s3", config_store)
    else:
        _module(monkeypatch, "tdi_ai_testing.locust.s3", local_config_only=config_store.local_config_only,
                fetch_queries=Mock(), save_queries=Mock(), load_queries=lambda bucket, queries: queries,
                fetch_config=Mock(), save_config=Mock(), load_config=lambda bucket, config: config)
    _module(monkeypatch, "tdi_ai_testing.locust.query_strategies", get=Mock())
    _module(monkeypatch, "locust", LoadTestShape=type("FakeShape", (), {}),
            constant_throughput=lambda rate: lambda: 1, task=lambda function: function,
            events=SimpleNamespace(init=FakeEvent(), test_start=FakeEvent(), test_stop=FakeEvent()))
    _module(monkeypatch, "locust.stats", StatsEntry=type("FakeStatsEntry", (), {}))
    _module(monkeypatch, "locust.runners", MasterRunner=FakeMaster, WorkerRunner=FakeWorker)
    # Block any accidental AWS call, even if future import code grows a new path.
    aws = _module(monkeypatch, "boto3", client=Mock(side_effect=AssertionError("AWS is forbidden in offline tests")))

    path = Path(portal_api.__file__).with_name("locustfile.py")
    spec = importlib.util.spec_from_file_location("_offline_locustfile", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    runner = FakeMaster()
    app = Flask("offline-locust")
    raw_swarm = Mock(return_value=None)
    raw_stop = Mock(return_value=None)

    @app.post("/swarm", endpoint="locust.swarm")
    def swarm():
        raw_swarm()
        return jsonify(success=True)

    @app.get("/stop", endpoint="locust.stop")
    def stop():
        raw_stop()
        return jsonify(success=True)

    environment = SimpleNamespace(
        runner=runner, host=runtime["agent"]["host"], stats=FakeStats(), worker_logs={},
        web_ui=SimpleNamespace(app=app, auth_required_if_enabled=lambda function: function),
    )
    module.on_locust_init(environment)
    tasks = []
    module._portal_controller.spawn = lambda function, *args: tasks.append((function, args))
    module.collector = Mock()
    module.collector.to_json.return_value = [{"requests": 20, "failures": 0, "in_progress": 0}]
    module._collect_run_logs = Mock(return_value={"app": [], "master": [], "workers": {}})
    monkeypatch.setattr(SecretToken, "get", lambda self: "fixture-service-token")
    fixture = SimpleNamespace(module=module, environment=environment, runner=runner, client=app.test_client(),
                              tasks=tasks, auth=auth, aws=aws, config_client=config_client,
                              raw_swarm=raw_swarm, raw_stop=raw_stop,
                              headers={"Authorization": "Bearer fixture-service-token"})
    yield fixture
    # locustfile attaches a local in-memory log handler; do not retain it in other tests.
    import logging
    logging.getLogger().removeHandler(module._log_buffer)
    logging.getLogger("locust").removeHandler(module._log_buffer)
    aws.client.assert_not_called()


def _payload(fixture, **updates):
    result = {"submission_id": "integration-submission", "actor": "starter@example.invalid", "admin": False,
              "revision": config_revision(fixture.module.CONFIG), "environment": "dev", "mode": "rps",
              "one_shot": False, "stages": [[1, 1, 10]], "confirmed": False}
    result.update(updates)
    return result


def _accept(fixture, **updates):
    result = fixture.client.post("/portal-api/runs", json=_payload(fixture, **updates), headers=fixture.headers)
    assert result.status_code == 202, result.json
    return result.json["run"]["run_id"]


def _task(fixture, name):
    index = next(i for i, (function, _) in enumerate(fixture.tasks) if function.__name__ == name)
    function, args = fixture.tasks.pop(index)
    function(*args)


@pytest.mark.parametrize("state", ["accepted", "preparing", "waiting", "spawning", "running", "stopping", "finalizing"])
@pytest.mark.parametrize("path", ["/api/configure", "/api/save-fields", "/api/reset-defaults", "/swarm"])
def test_all_legacy_mutations_and_vanilla_swarm_share_reservation(integrated, state, path):
    fixture = integrated
    _accept(fixture)
    fixture.module._portal_controller.current["state"] = state
    before = copy.deepcopy(fixture.module.CONFIG)
    response = fixture.client.post(path, data={"mode": "stress", "queries": '["must-not-save"]'})
    assert response.status_code == 409
    assert fixture.module.CONFIG == before
    fixture.raw_swarm.assert_not_called()
    fixture.runner.start_shape.assert_not_called()


def test_stale_start_when_ready_never_starts_portal_or_finished_run(integrated):
    fixture = integrated
    run_id = _accept(fixture)
    assert fixture.client.get("/api/start-when-ready").status_code == 302
    fixture.runner.start_shape.assert_not_called()
    fixture.module._portal_controller.finish(run_id, "completed", "ready", "completed")
    assert fixture.client.get("/api/start-when-ready").status_code == 302
    fixture.runner.start_shape.assert_not_called()


def test_native_preparation_reuses_shape_and_resolved_worker_config(integrated):
    fixture = integrated
    run_id = _accept(fixture, environment="qa", mode="stress", one_shot=True,
                     stages=[{"users": 1, "duration": 1, "spawn_rate": 1}], confirmed=True)
    _task(fixture, "_drive")
    assert fixture.environment.host == "https://qa.invalid"
    assert fixture.module.QueryUser.host == "https://qa.invalid"
    assert fixture.auth.auth_config["secret_name"] == "private-qa-secret"
    assert isinstance(fixture.environment.shape_class, fixture.module.StressTestShape)
    fixture.environment.stats.reset_all.assert_called_once()
    fixture.runner.start_shape.assert_called_once()
    sent = fixture.runner.send_message.call_args.args
    assert sent[0] == "worker_config" and sent[1]["host"] == "https://qa.invalid"
    fixture.module.on_test_start(fixture.environment)
    assert fixture.module._current_run_id == run_id
    assert fixture.module._portal_controller.current["run_id"] == run_id
    fixture.auth.ensure_cookie_published.assert_called_once()  # No second pre-spawn login.


def test_cancellation_during_broadcast_cannot_start_a_late_shape(integrated, monkeypatch):
    fixture = integrated
    _accept(fixture)

    def broadcast(runner):
        fixture.module._portal_controller.stop_external()
        _task(fixture, "_stop_active")

    monkeypatch.setattr(fixture.module, "_broadcast_worker_config", broadcast)
    _task(fixture, "_drive")
    fixture.runner.start_shape.assert_not_called()
    assert fixture.module._portal_controller.current["state"] == "stopped"


def test_slow_preparation_and_broadcast_do_not_hold_control_lock(integrated, monkeypatch):
    import gevent

    fixture = integrated
    original_prepare = fixture.module._prepare_control_run

    def check_status_is_readable():
        task = gevent.spawn(fixture.module._portal_controller.status)
        task.join(timeout=0.1)
        assert task.ready(), "Control lock held across yielding engine work"
        assert task.value["run"] is not None

    def prepare(*args):
        check_status_is_readable()
        original_prepare(*args)

    monkeypatch.setattr(fixture.module, "_prepare_control_run", prepare)
    monkeypatch.setattr(fixture.module, "_broadcast_worker_config", lambda runner: check_status_is_readable())
    _accept(fixture)
    _task(fixture, "_drive")
    fixture.runner.start_shape.assert_called_once()


def test_native_auth_preparation_failure_never_spawns(integrated):
    fixture = integrated
    fixture.auth.ensure_cookie_published.return_value = False
    _accept(fixture)
    _task(fixture, "_drive")
    fixture.runner.start_shape.assert_not_called()
    assert fixture.module._portal_controller.current["state"] == "failed"
    assert fixture.module._portal_controller.current["reason"] == "preparation_failed"


def test_preparation_timeout_is_translated_into_a_terminal_failure(integrated, monkeypatch):
    import gevent

    fixture = integrated
    monkeypatch.setattr(fixture.module, "_sync_to_s3", Mock(side_effect=gevent.Timeout()))
    _accept(fixture)
    _task(fixture, "_drive")
    fixture.runner.start_shape.assert_not_called()
    assert fixture.module._portal_controller.current["state"] == "failed"
    assert fixture.module._portal_controller.current["reason"] == "preparation_failed"


def test_external_configure_reserves_before_browser_wait_and_cannot_overlap(integrated):
    fixture = integrated
    fixture.runner.clients = {}
    response = fixture.client.post("/api/configure", data={"mode": "rps", "environment": "dev"})
    assert response.status_code == 200
    assert fixture.module._portal_controller.current["source"] == "legacy"
    assert len(fixture.tasks) == 1
    assert fixture.client.post("/swarm").status_code == 409
    assert fixture.client.post("/api/configure", data={"mode": "stress"}).status_code == 409
    fixture.runner.start_shape.assert_not_called()


def test_vanilla_swarm_itself_reserves_and_legacy_ownership_is_unowned(integrated):
    fixture = integrated
    assert fixture.client.post("/swarm").status_code == 200
    assert fixture.raw_swarm.call_count == 1
    run = fixture.module._portal_controller.current
    assert run["source"] == "legacy" and run["starter"] == ""
    assert fixture.client.post("/api/save-fields", data={"mode": "stress"}).status_code == 409
    response = fixture.client.post(f"/portal-api/runs/{run['run_id']}/stop", headers=fixture.headers,
                                   json={"actor": "starter@example.invalid", "admin": False})
    assert response.status_code == 403


@pytest.mark.parametrize("path,method", [("/api/stop", "POST"), ("/stop", "GET")])
def test_existing_external_stops_remain_available_and_visible(integrated, path, method):
    fixture = integrated
    _accept(fixture)
    _task(fixture, "_drive")
    fixture.module.on_test_start(fixture.environment)
    result = fixture.client.open(path, method=method)
    assert result.status_code == 200
    assert fixture.module._portal_controller.current["state"] == "stopping"
    assert fixture.module._portal_controller.current["reason"] == "external_stop"
    _task(fixture, "_stop_active")
    fixture.runner.stop.assert_called_once()


def test_zero_request_run_completes_record_without_claiming_report(integrated):
    fixture = integrated
    run_id = _accept(fixture)
    _task(fixture, "_drive")
    fixture.module.on_test_start(fixture.environment)
    fixture.module.on_test_stop(fixture.environment)
    run = fixture.module._portal_controller.current
    assert run["run_id"] == run_id and run["state"] == "failed"
    assert run["report_status"] == "not_generated" and run["reason"] == "no_requests"
    assert run["finished_at"]
    assert not fixture.module._run_history
    fixture.module.collector.finalize.assert_called_once()
    assert fixture.module._current_run_id is None


@pytest.mark.parametrize("results_uploaded,report_uploaded,reports_enabled,expected", [
    (True, True, True, "ready"), (False, True, True, "unavailable"),
    (True, False, True, "unavailable"), (True, False, False, "not_generated"),
])
def test_report_readiness_requires_successful_artifact_publication(
        integrated, results_uploaded, report_uploaded, reports_enabled, expected, monkeypatch):
    fixture = integrated
    run_id = _accept(fixture)
    _task(fixture, "_drive")
    fixture.module.on_test_start(fixture.environment)
    fixture.environment.stats.total.num_requests = 20
    fixture.module.CONFIG["reporting"]["generate_reports"] = reports_enabled

    def upload_results():
        run = fixture.module._portal_controller.current
        assert run["state"] == "finalizing" and run["report_status"] == "pending"
        assert fixture.module._current_run_id == run_id
        assert fixture.module._run_history[-1]["run_id"] == run_id
        assert fixture.client.post("/swarm").status_code == 409
        return results_uploaded

    monkeypatch.setattr(fixture.module, "_upload_to_s3", upload_results)
    monkeypatch.setattr(fixture.module, "_upload_run_logs_to_s3", Mock())
    html = Mock(return_value=report_uploaded)
    monkeypatch.setattr(fixture.module, "_generate_and_upload_report", html)
    fixture.module.on_test_stop(fixture.environment)
    run = fixture.module._portal_controller.current
    assert run["run_id"] == run_id and run["state"] == "completed"
    assert run["report_status"] == expected
    assert fixture.module._current_run_id is None
    if not reports_enabled:
        html.assert_not_called()


def test_finalization_exception_releases_reservation_truthfully(integrated, monkeypatch):
    fixture = integrated
    _accept(fixture)
    _task(fixture, "_drive")
    fixture.module.on_test_start(fixture.environment)
    monkeypatch.setattr(fixture.module, "_save_test_results", Mock(side_effect=RuntimeError("private details")))
    fixture.module.on_test_stop(fixture.environment)
    run = fixture.module._portal_controller.current
    assert run["state"] == "failed" and run["report_status"] == "unavailable"
    assert "private details" not in str(run)


def test_upload_helpers_return_failure_when_no_destination(integrated):
    fixture = integrated
    assert fixture.module._upload_to_s3() is False
    html_module = ModuleType("tdi_ai_testing.locust.report_html")
    html_module.generate_html_report = Mock(return_value="<p>fixture report</p>")
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setitem(sys.modules, html_module.__name__, html_module)
        assert fixture.module._generate_and_upload_report({"run_id": "fixture-id"}, 20) is False


def test_real_upload_helpers_report_s3_failures_not_success(integrated, monkeypatch):
    fixture = integrated
    fixture.module.CONFIG["reporting"]["bucket"] = "fixture-bucket"
    fixture.module._run_history.append({"run_id": "fixture-id", "mode": "rps"})
    fake_s3 = Mock()
    fake_s3.put_object.side_effect = RuntimeError("fixture upload failure")
    # Replace the fail-fast AWS client for this test with an entirely local fake.
    fixture.aws.client = Mock(return_value=fake_s3)
    assert fixture.module._upload_to_s3() is False
    html_module = ModuleType("tdi_ai_testing.locust.report_html")
    html_module.generate_html_report = Mock(return_value="<p>fixture report</p>")
    monkeypatch.setitem(sys.modules, html_module.__name__, html_module)
    assert fixture.module._generate_and_upload_report({"run_id": "fixture-id"}, 20) is False
    assert fake_s3.put_object.call_count == 2
    fixture.aws.client.reset_mock()


@pytest.mark.parametrize("integrated", [True], indirect=True)
def test_local_only_startup_and_native_run_sync_never_access_shared_s3(integrated):
    fixture = integrated
    assert fixture.module.CONFIG["reporting"]["bucket"] == "fixture-bucket"
    assert fixture.module.CONFIG["queries"] == [{"query": "private-query"}]
    assert fixture.module.IMPORT_STATUS_OK
    assert "Local-only mode" in fixture.module.IMPORT_STATUS_MESSAGE
    assert "seeded" not in fixture.module.IMPORT_STATUS_MESSAGE
    fixture.config_client.assert_not_called()
    _accept(fixture)
    _task(fixture, "_drive")
    fixture.runner.start_shape.assert_called_once()
    fixture.config_client.assert_not_called()


@pytest.mark.parametrize("integrated", [True], indirect=True)
def test_local_only_legacy_save_reset_and_run_keep_shared_s3_untouched(integrated):
    fixture = integrated
    assert fixture.client.post("/api/save-fields", data={"mode": "stress"}).status_code == 204
    assert fixture.client.post("/api/reset-defaults").status_code == 302
    assert fixture.client.post("/api/configure", data={"mode": "rps", "environment": "dev"}).status_code == 302
    _task(fixture, "_drive")
    fixture.runner.start_shape.assert_called_once()
    fixture.config_client.assert_not_called()


@pytest.mark.parametrize("integrated", [True], indirect=True)
def test_local_only_keeps_real_per_run_result_log_and_html_upload_helpers_enabled(integrated, monkeypatch):
    fixture = integrated
    record = {"run_id": "fixture-local-run", "mode": "rps"}
    fixture.module._run_history.append(record)
    fake_s3 = Mock()
    fixture.aws.client = Mock(return_value=fake_s3)
    html_module = ModuleType("tdi_ai_testing.locust.report_html")
    html_module.generate_html_report = Mock(return_value="<p>fixture report</p>")
    monkeypatch.setitem(sys.modules, html_module.__name__, html_module)
    assert fixture.module._upload_to_s3() is True
    fixture.module._upload_run_logs_to_s3(record["run_id"], {"app": []})
    assert fixture.module._generate_and_upload_report(record, 20) is True
    saved = [call.kwargs for call in fake_s3.put_object.call_args_list]
    assert {item["Key"] for item in saved} == {
        "test-results/fixture-local-run/results.json",
        "test-results/fixture-local-run/logs.json",
        "test-results/fixture-local-run/report.html",
    }
    assert all(item["Bucket"] == "fixture-bucket" for item in saved)
    fixture.config_client.assert_not_called()
    fixture.aws.client.reset_mock()


def _set_base_headers(fixture, headers):
    fixture.module._BASE_HEADERS.clear()
    fixture.module._BASE_HEADERS.update(headers)
    fixture.module.CONFIG["headers"] = dict(headers)


def _finish_run(fixture):
    """End the current run so the next one can be accepted."""
    fixture.module._portal_controller.finish(
        fixture.module._portal_controller.current["run_id"], "completed", "ready", "completed")
    fixture.runner.state = "ready"  # a finished engine is idle again
    fixture.tasks.clear()


def test_environment_headers_do_not_leak_into_the_next_environments_run(integrated):
    fixture = integrated
    _set_base_headers(fixture, {"x-agent": "base", "x-shared": "keep"})
    fixture.module.CONFIG["environments"][1]["headers"] = {"x-agent": "qa", "x-qa-only": "yes"}
    _accept(fixture, environment="qa")
    _task(fixture, "_drive")
    fixture.module.on_test_start(fixture.environment)
    assert fixture.module.CONFIG["headers"] == {"x-agent": "qa", "x-qa-only": "yes", "x-shared": "keep"}
    _finish_run(fixture)
    # The next run targets an environment with no overrides: it must see the base only,
    # not the qa values left behind by the previous run's on_test_start.
    other = next(row["name"] for row in fixture.module.CONFIG["environments"] if row["name"] != "qa")
    fixture.module.CONFIG["environments"] = [
        row if row["name"] == "qa" else {**row, "headers": {}} for row in fixture.module.CONFIG["environments"]]
    _accept(fixture, submission_id="second", environment=other)
    _task(fixture, "_drive")
    assert fixture.module.CONFIG["headers"] == {"x-agent": "base", "x-shared": "keep"}
    assert fixture.module.resolve_headers(fixture.module.CONFIG) == {"x-agent": "base", "x-shared": "keep"}


def test_merged_native_test_start_preserves_latest_environment_headers(integrated):
    fixture = integrated
    _set_base_headers(fixture, {"x-agent": "base", "x-shared": "keep"})
    fixture.module.CONFIG["environments"][1]["headers"] = {"x-agent": "qa"}
    run_id = _accept(fixture, environment="qa")
    _task(fixture, "_drive")
    fixture.module.on_test_start(fixture.environment)
    assert fixture.module.CONFIG["headers"] == {"x-agent": "qa", "x-shared": "keep"}
    assert fixture.module._current_run_id == run_id
    fixture.auth.ensure_cookie_published.assert_called_once()


def test_guardrail_abort_finishes_the_native_run_as_stopped_with_its_reason(integrated):
    fixture = integrated
    _accept(fixture)
    _task(fixture, "_drive")
    fixture.module.on_test_start(fixture.environment)
    fixture.module._portal_controller.abort_current("low_success_abort")
    fixture.module.on_test_stop(fixture.environment)
    current = fixture.module._portal_controller.current
    assert current["reason"] == "low_success_abort"
    assert current["state"] in ("stopped", "failed")  # never "completed"


def test_public_url_comes_from_deployment_not_the_private_request_origin(monkeypatch, integrated):
    # Slack and report links use the base set at import from LOCUST_PUBLIC_URL, so a run
    # started from the portal (nobody has opened the console) doesn't link to "None/stats"
    # or to the private Cloud Map address the portal called.
    import importlib.util
    path = integrated.module.__file__
    for value, expected in (("https://okta-one.tdi-locust.atko.ai/", "https://okta-one.tdi-locust.atko.ai"),
                            ("", None)):
        monkeypatch.setenv("LOCUST_PUBLIC_URL", value)
        spec = importlib.util.spec_from_file_location("_offline_locustfile_url", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        assert module._last_ui_base_url == expected
    monkeypatch.delenv("LOCUST_PUBLIC_URL")
    spec = importlib.util.spec_from_file_location("_offline_locustfile_url", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module._last_ui_base_url is None


def test_terraform_sets_the_public_url_only_when_the_alb_has_https():
    from pathlib import Path
    ecs = (Path(portal_api.__file__).parent / "terraform" / "ecs.tf").read_text()
    assert 'var.has_cert ? [' in ecs
    assert '{ name = "LOCUST_PUBLIC_URL", value = "https://${local.locust_ui_host}" }' in ecs
