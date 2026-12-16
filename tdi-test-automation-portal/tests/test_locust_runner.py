"""Offline contract/security tests: HTTP and Secrets Manager are always fake."""

import copy
import json
from types import SimpleNamespace

import httpx
import pytest

from tdi_portal import locust_runner as runner

ORIGIN = "http://master.locust-external-cs.internal:8089"
OTHER_ORIGIN = "http://master.locust-okta-one.internal:8089"
ARN = "arn:aws:secretsmanager:us-west-2:123456789012:secret:external-cs-runner-123"
OTHER_ARN = "arn:aws:secretsmanager:us-west-2:123456789012:secret:okta-one-runner-456"
TOKEN = "private-runner-token-abc123"
MAPPING = {
    "external_cs": {"url": ORIGIN, "secret_arn": ARN},
    "okta_one": {"url": OTHER_ORIGIN, "secret_arn": OTHER_ARN},
}
CONFIG = {
    "revision": "revision-1", "environment": "uat", "environments": ["uat", "dev"],
    "mode": "rps", "one_shot": False,
    "rps_stages": [[5, 1, 10], [10, 2.5, 20]],
    "stress_stages": [{"users": 5, "duration": 10, "spawn_rate": 2}],
    "limits": {"max_total_users": 100, "max_duration": 600},
    "warnings": {"warn": True, "user_threshold": 50, "duration_threshold": 300},
}
RECORD = {
    "run_id": "run-1", "submission_id": "submission-1", "starter": "tester@example.com",
    "source": "portal", "state": "running", "environment": "uat", "mode": "rps",
    "one_shot": False, "report_status": "pending", "reason": "", "stage": "Stage 1",
    "created_at": "2026-10-27T10:00:00Z", "started_at": "2026-10-27T10:00:01Z",
    "finished_at": None, "busy": True,
}
STATUS = {
    "instance_id": "master-1", "run": RECORD,
    "workers": {"ready": 2, "expected": 2}, "found": True,
}
PAYLOAD = {
    "submission_id": "submission-1", "actor": "tester@example.com", "admin": False,
    "revision": "revision-1", "environment": "uat", "mode": "rps", "one_shot": False,
    "stages": [[5, 1, 10]], "confirmed": False,
}


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setenv("TDI_LOCUST_RUNNERS", json.dumps(MAPPING))
    monkeypatch.setenv("AWS_REGION", "us-west-2")
    monkeypatch.setattr(runner, "_secrets", {})

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected real HTTP/AWS call")

    monkeypatch.setattr(runner.boto3, "client", forbidden)
    monkeypatch.setattr(runner.httpx, "Client", forbidden)


# Save before the autouse fixture replaces it. All clients below have a fake
# transport: no socket or deployed Locust runner can ever be reached.
_HTTP_CLIENT = httpx.Client


@pytest.fixture
def wire(monkeypatch):
    fake = SimpleNamespace(requests=[], clients=[], aws=[], secret={"SecretString": TOKEN},
                           reply=httpx.Response(200, json=STATUS), failure=None)

    def aws_client(service, **kwargs):
        assert service == "secretsmanager"
        fake.aws.append(kwargs)

        class Secrets:
            def get_secret_value(self, **kwargs):
                fake.aws[-1]["request"] = kwargs
                if isinstance(fake.secret, Exception):
                    raise fake.secret
                return fake.secret

        return Secrets()

    def handle(request):
        fake.requests.append(request)
        if fake.failure is not None:
            raise fake.failure
        if callable(fake.reply):
            return fake.reply(request)
        return fake.reply

    def client(**kwargs):
        fake.clients.append(kwargs)
        return _HTTP_CLIENT(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setattr(runner.boto3, "client", aws_client)
    monkeypatch.setattr(runner.httpx, "Client", client)
    return fake


def test_configured_only_validates_server_config_without_aws_or_http():
    assert runner.configured("external_cs")
    assert runner.configured("okta_one")
    assert not runner.configured("okta_one_studio")
    assert not runner.configured("http://attacker.invalid")


@pytest.mark.parametrize("mapping", [
    "", "{bad-json", "null", "[]", "42", '"text"', "{}",
    json.dumps({"external_cs": None}),
    json.dumps({"external_cs": {"url": ORIGIN}}),
    json.dumps({"external_cs": {"url": ORIGIN, "secret_arn": " "}}),
    json.dumps({"external_cs": {"url": ORIGIN, "secret_arn": 42}}),
    json.dumps({"other_project": MAPPING["external_cs"]}),
])
def test_missing_or_invalid_mapping_disables_clearly(monkeypatch, mapping):
    monkeypatch.setenv("TDI_LOCUST_RUNNERS", mapping)
    assert not runner.configured("external_cs")
    with pytest.raises(runner.RunnerError) as error:
        runner.get_config("external_cs")
    assert error.value.code == "not_configured"
    assert error.value.status == 0 and not error.value.uncertain
    assert "TDI_LOCUST_RUNNERS" in str(error.value)
    assert ARN not in str(error.value)


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://runner", "//runner", "http://", "http://runner:bad",
    "http://runner:0", "http://runner:99999", "http://user@runner", "http://user:secret@runner",
    "http://runner/", "http://runner/path", "http://runner/../portal-api", "http://runner?",
    "http://runner?host=attacker", "http://runner#", "http://runner#fragment",
    " http://runner", "http://runner ", "http://run\nner", "http://runner\\@attacker",
    "http://runner%2fattack", None, 12,
])
def test_only_http_origins_without_auth_paths_or_parameters_are_accepted(monkeypatch, url):
    monkeypatch.setenv("TDI_LOCUST_RUNNERS", json.dumps({"external_cs": {"url": url, "secret_arn": ARN}}))
    assert not runner.configured("external_cs")


def test_config_is_whitelisted_at_every_level(wire):
    data = copy.deepcopy(CONFIG)
    data.update({"CONFIG": {"Authorization": TOKEN}, "auth": TOKEN, "host": "https://target.invalid"})
    data["limits"]["secret"] = TOKEN
    data["warnings"]["cookie"] = TOKEN
    data["stress_stages"][0]["target"] = "https://target.invalid"
    wire.reply = httpx.Response(200, json=data)
    assert runner.get_config("external_cs") == CONFIG
    request = wire.requests[0]
    assert request.method == "GET" and str(request.url) == ORIGIN + "/portal-api/config"
    assert request.headers["authorization"] == "Bearer " + TOKEN
    assert "cookie" not in request.headers
    assert wire.clients[0]["follow_redirects"] is False
    assert wire.clients[0]["trust_env"] is False
    timeout = wire.clients[0]["timeout"]
    assert 0 < timeout.connect <= 5 and 0 < timeout.read <= 15
    assert wire.aws[0]["region_name"] == "us-west-2"
    assert wire.aws[0]["request"] == {"SecretId": ARN}
    aws_config = wire.aws[0]["config"]
    assert aws_config.connect_timeout == 3 and aws_config.read_timeout == 5


def test_status_is_whitelisted_and_preserves_safe_lifecycle(wire):
    data = copy.deepcopy(STATUS)
    data["CONFIG"] = {"auth": TOKEN}
    data["workers"]["auth"] = TOKEN
    data["run"]["exception"] = TOKEN
    data["run"]["payload"] = {"actor": TOKEN}
    wire.reply = httpx.Response(200, json=data)
    assert runner.get_status("external_cs", "submission-1") == STATUS
    request = wire.requests[0]
    assert request.method == "GET" and dict(request.url.params) == {"submission_id": "submission-1"}
    assert request.url.path == "/portal-api/status"


@pytest.mark.parametrize("state", sorted(runner._STATES))
def test_all_agreed_lifecycle_states_are_accepted(wire, state):
    data = copy.deepcopy(STATUS)
    data["run"]["state"] = state
    wire.reply = httpx.Response(200, json=data)
    assert runner.get_status("external_cs")["run"]["state"] == state


@pytest.mark.parametrize("reason", sorted(runner._REASONS))
def test_only_safe_reason_enum_is_returned(wire, reason):
    data = copy.deepcopy(STATUS)
    data["run"]["reason"] = reason
    wire.reply = httpx.Response(200, json=data)
    assert runner.get_status("external_cs")["run"]["reason"] == reason


def test_no_run_or_unknown_submission_are_not_treated_as_completed(wire):
    data = {"instance_id": "master-1", "run": None, "workers": {"ready": 0, "expected": 2}, "found": False}
    wire.reply = httpx.Response(200, json=data)
    assert runner.get_status("external_cs", "lost-submission") == data


def test_legacy_records_may_have_empty_identity_and_no_timestamps(wire):
    data = copy.deepcopy(STATUS)
    data["run"].update(source="legacy", starter="", submission_id="", environment="")
    for field in ("created_at", "started_at", "finished_at", "busy"):
        data["run"].pop(field)
    wire.reply = httpx.Response(200, json=data)
    assert runner.get_status("external_cs") == data


@pytest.mark.parametrize("http_status", [200, 202])
def test_start_posts_exact_payload_once_and_binds_ack_to_submission(wire, http_status):
    wire.reply = httpx.Response(http_status, json=STATUS)
    assert runner.start_run("external_cs", copy.deepcopy(PAYLOAD)) == STATUS
    assert len(wire.requests) == 1
    request = wire.requests[0]
    assert request.method == "POST" and request.url.path == "/portal-api/runs"
    assert json.loads(request.content) == PAYLOAD


def test_stress_one_shot_uses_only_selected_mode_stages(wire):
    payload = {**PAYLOAD, "mode": "stress", "one_shot": True, "stages": CONFIG["stress_stages"], "confirmed": True}
    runner.start_run("external_cs", payload)
    assert json.loads(wire.requests[0].content) == payload


@pytest.mark.parametrize("is_admin", [False, True])
def test_stop_sends_expected_run_id_and_verified_actor_context(wire, is_admin):
    assert runner.stop_run("external_cs", "run-1", "tester@example.com", is_admin) == STATUS
    request = wire.requests[0]
    assert request.method == "POST" and request.url.path == "/portal-api/runs/run-1/stop"
    assert json.loads(request.content) == {"actor": "tester@example.com", "admin": is_admin}


@pytest.mark.parametrize("payload", [
    None, {}, {**PAYLOAD, "url": "http://attacker.invalid"},
    {**PAYLOAD, "secret_arn": OTHER_ARN}, {**PAYLOAD, "Authorization": TOKEN},
    {**PAYLOAD, "admin": "false"}, {**PAYLOAD, "one_shot": 0}, {**PAYLOAD, "confirmed": 1},
    {**PAYLOAD, "mode": "other"}, {**PAYLOAD, "actor": ""}, {**PAYLOAD, "actor": "bad\nactor"},
    {**PAYLOAD, "submission_id": "../escape"}, {**PAYLOAD, "stages": []},
    {**PAYLOAD, "stages": [[1, 0, float("nan")]]},
    {**PAYLOAD, "stages": [[float("inf"), 0, 1]]},
    {**PAYLOAD, "stages": [[True, 0, 1]]}, {**PAYLOAD, "stages": [[1, -1, 1]]},
    {**PAYLOAD, "stages": [[1, 0, 1]] * (runner.MAX_STAGES + 1)},
    {**PAYLOAD, "mode": "stress", "stages": [{"users": 1.2, "duration": 1, "spawn_rate": 1}]},
    {**PAYLOAD, "mode": "stress", "stages": [{"users": 1, "duration": 0, "spawn_rate": 1}]},
])
def test_invalid_or_endpoint_controlling_start_data_is_rejected_before_network(payload):
    with pytest.raises(runner.RunnerError) as error:
        runner.start_run("external_cs", payload)
    assert error.value.code == "validation" and not error.value.uncertain


@pytest.mark.parametrize("run_id,actor,admin", [
    ("../status", "actor", False), ("http://attacker.invalid", "actor", False),
    ("run-1?x=y", "actor", False), ("run-1", "", False), ("run-1", "actor", "true"),
])
def test_invalid_stop_data_cannot_change_endpoint_or_admin(run_id, actor, admin):
    with pytest.raises(runner.RunnerError) as error:
        runner.stop_run("external_cs", run_id, actor, admin)
    assert error.value.code == "validation" and not error.value.uncertain


def test_invalid_submission_query_is_not_sent():
    with pytest.raises(runner.RunnerError) as error:
        runner.get_status("external_cs", "x&other=value")
    assert error.value.code == "validation"


@pytest.mark.parametrize("secret", [
    {}, {"SecretBinary": b"binary"}, {"SecretString": ""}, {"SecretString": None},
    {"SecretString": " "}, {"SecretString": "tok\nheader"}, {"SecretString": " token "},
    {"SecretString": '{"token":"not-a-raw-bearer"}'}, {"SecretString": "x" * 8193},
    RuntimeError("sensitive AWS response " + TOKEN + " " + ARN),
])
def test_secret_failures_fail_closed_without_http_or_sensitive_errors(wire, secret):
    wire.secret = secret
    with pytest.raises(runner.RunnerError) as error:
        runner.start_run("external_cs", PAYLOAD)
    assert not wire.requests
    assert error.value.code == "credentials_unavailable" and not error.value.uncertain
    assert TOKEN not in str(error.value) and ARN not in str(error.value)
    assert not runner._secrets


def test_secret_cache_is_project_scoped_bounded_and_expires(wire, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(runner.time, "monotonic", lambda: now[0])
    runner.get_status("external_cs")
    runner.get_status("external_cs")
    assert len(wire.aws) == 1
    runner.get_status("okta_one")
    assert len(wire.aws) == 2
    assert wire.aws[-1]["request"] == {"SecretId": OTHER_ARN}
    assert str(wire.requests[-1].url).startswith(OTHER_ORIGIN)
    assert set(runner._secrets) == runner.PROJECTS
    now[0] += runner.SECRET_TTL + 1
    runner.get_status("external_cs")
    assert len(wire.aws) == 3


def test_changing_secret_reference_or_region_cannot_reuse_stale_credentials(wire, monkeypatch):
    runner.get_status("external_cs")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    runner.get_status("external_cs")
    assert wire.aws[-1]["region_name"] == "us-east-1"
    mapping = copy.deepcopy(MAPPING)
    mapping["external_cs"]["secret_arn"] = OTHER_ARN
    monkeypatch.setenv("TDI_LOCUST_RUNNERS", json.dumps(mapping))
    runner.get_status("external_cs")
    assert len(wire.aws) == 3
    assert wire.aws[-1]["request"] == {"SecretId": OTHER_ARN}
    assert len(runner._secrets) == 1


@pytest.mark.parametrize("status,code", sorted(runner._ERRORS))
def test_documented_errors_keep_safe_code_and_status_but_never_raw_text(wire, status, code):
    wire.reply = httpx.Response(status, json={"error": TOKEN + " " + ARN, "code": code, "CONFIG": TOKEN})
    with pytest.raises(runner.RunnerError) as error:
        runner.start_run("external_cs", PAYLOAD)
    assert error.value.status == status and error.value.code == code
    assert error.value.uncertain is (status >= 500)
    assert TOKEN not in str(error.value) and ARN not in str(error.value)
    assert len(wire.requests) == 1


def test_auth_failure_invalidates_cache_without_retrying_mutation(wire):
    wire.reply = httpx.Response(401, json={"error": "raw secret " + TOKEN, "code": "invalid_auth"})
    with pytest.raises(runner.RunnerError):
        runner.start_run("external_cs", PAYLOAD)
    assert len(wire.requests) == 1 and not runner._secrets
    wire.reply = httpx.Response(200, json=STATUS)
    runner.get_status("external_cs")
    assert len(wire.aws) == 2


@pytest.mark.parametrize("failure", [
    httpx.ConnectTimeout("sensitive " + TOKEN), httpx.ReadTimeout("sensitive " + TOKEN),
    httpx.ConnectError("sensitive " + TOKEN), httpx.RemoteProtocolError("sensitive " + TOKEN),
    OSError("sensitive " + TOKEN),
])
@pytest.mark.parametrize("action", ["get", "start", "stop"])
def test_network_failure_never_retries_or_infers_mutation_outcome(wire, failure, action):
    wire.failure = failure
    with pytest.raises(runner.RunnerError) as error:
        if action == "get":
            runner.get_status("external_cs")
        elif action == "start":
            runner.start_run("external_cs", PAYLOAD)
        else:
            runner.stop_run("external_cs", "run-1", "tester@example.com", False)
    assert error.value.code == "network" and error.value.status == 0
    assert error.value.uncertain is (action != "get")
    assert len(wire.requests) == 1 and TOKEN not in str(error.value)


@pytest.mark.parametrize("status", [301, 302, 307, 308, 404, 429, 500, 502])
@pytest.mark.parametrize("mutation", [False, True])
def test_unexpected_responses_and_redirects_are_not_followed_or_trusted(wire, status, mutation):
    wire.reply = httpx.Response(status, headers={"Location": "https://attacker.invalid/"},
                                json={"error": TOKEN, "code": "not-safe-" + TOKEN})
    with pytest.raises(runner.RunnerError) as error:
        if mutation:
            runner.start_run("external_cs", PAYLOAD)
        else:
            runner.get_status("external_cs")
    assert len(wire.requests) == 1
    assert error.value.status == status and error.value.code == "unexpected_response"
    assert error.value.uncertain is mutation
    assert TOKEN not in str(error.value) and "attacker" not in str(error.value)


@pytest.mark.parametrize("content", [b"", b"<html>legacy page</html>", b"null", b"[]", b"{}",
                                      b"x" * (runner.MAX_RESPONSE_BYTES + 1)])
@pytest.mark.parametrize("mutation", [False, True])
def test_invalid_success_response_is_safe_and_only_mutations_are_uncertain(wire, content, mutation):
    wire.reply = httpx.Response(200, content=content)
    with pytest.raises(runner.RunnerError) as error:
        if mutation:
            runner.start_run("external_cs", PAYLOAD)
        else:
            runner.get_status("external_cs")
    assert error.value.code == "invalid_response" and error.value.status == 200
    assert error.value.uncertain is mutation and len(wire.requests) == 1


@pytest.mark.parametrize("field,value", [
    ("state", "unknown-state"), ("reason", "exception with credentials " + TOKEN),
    ("report_status", "success"), ("source", "other"), ("starter", {"auth": TOKEN}),
    ("stage", "line1\nline2"), ("stage", TOKEN), ("stage", ARN), ("one_shot", "false"),
])
def test_unsafe_status_fields_are_rejected_instead_of_leaked(wire, field, value):
    data = copy.deepcopy(STATUS)
    data["run"][field] = value
    wire.reply = httpx.Response(200, json=data)
    with pytest.raises(runner.RunnerError) as error:
        runner.get_status("external_cs")
    assert error.value.code == "invalid_response" and not error.value.uncertain
    assert TOKEN not in str(error.value) and ARN not in str(error.value)


@pytest.mark.parametrize("field,value", [
    ("mode", "other"), ("revision", {"auth": TOKEN}), ("one_shot", "false"),
    ("environments", ["dev"]), ("rps_stages", [[1, 0, float("inf")]]),
    ("rps_stages", []), ("stress_stages", [{"users": True, "duration": 1, "spawn_rate": 1}]),
    ("limits", {"max_total_users": 0, "max_duration": 1}),
    ("warnings", {"warn": "yes", "user_threshold": 1, "duration_threshold": 1}),
])
def test_invalid_config_defaults_are_rejected_not_silently_corrected(wire, field, value):
    data = copy.deepcopy(CONFIG)
    data[field] = value
    # JSON itself does not allow infinity: use a literal to test an invalid
    # runner response without letting httpx's fixture encoder reject it first.
    wire.reply = httpx.Response(200, content=json.dumps(data).encode())
    with pytest.raises(runner.RunnerError) as error:
        runner.get_config("external_cs")
    assert error.value.code == "invalid_response" and not error.value.uncertain


@pytest.mark.parametrize("action", ["start", "stop", "lookup"])
def test_success_ack_must_match_requested_identity(wire, action):
    data = copy.deepcopy(STATUS)
    data["run"]["submission_id"] = "another-submission"
    data["run"]["run_id"] = "another-run"
    wire.reply = httpx.Response(200, json=data)
    with pytest.raises(runner.RunnerError) as error:
        if action == "start":
            runner.start_run("external_cs", PAYLOAD)
        elif action == "stop":
            runner.stop_run("external_cs", "run-1", "tester@example.com", False)
        else:
            runner.get_status("external_cs", "submission-1")
    assert error.value.code == "invalid_response"
    assert error.value.uncertain is (action != "lookup")


def test_mutation_ack_requires_actual_run_and_found_true(wire):
    wire.reply = httpx.Response(202, json={**STATUS, "run": None, "found": False})
    with pytest.raises(runner.RunnerError) as error:
        runner.start_run("external_cs", PAYLOAD)
    assert error.value.code == "invalid_response" and error.value.uncertain


METRICS = {"users": 1, "sent": 4, "failed": 0, "success_rate": 100.0, "rps": 0.1, "p95_ms": 900.0,
           "abort_warning": ""}
LOGS = {"lines": [{"time": "2026-10-28 10:00:00", "level": "INFO", "source": "master",
                   "text": "[2026-10-28 10:00:00,000] h/INFO/q: RESPONSE [200]"}]}


def test_metrics_and_logs_are_read_only_authenticated_gets(wire):
    wire.reply = httpx.Response(200, json=METRICS)
    assert runner.get_metrics("external_cs") == METRICS
    wire.reply = httpx.Response(200, json=LOGS)
    assert runner.get_logs("external_cs") == LOGS["lines"]
    assert [(r.method, r.url.path) for r in wire.requests] == [("GET", "/portal-api/metrics"),
                                                                ("GET", "/portal-api/logs")]
    assert all(r.headers["Authorization"] == f"Bearer {TOKEN}" for r in wire.requests)


@pytest.mark.parametrize("change", [
    {"users": -1}, {"sent": 1.5}, {"success_rate": -0.5}, {"abort_warning": "x" * 501},
    {"abort_warning": "bell\x07"}, {"rps": "fast"},
])
def test_invalid_metrics_fail_closed(wire, change):
    wire.reply = httpx.Response(200, json={**METRICS, **change})
    with pytest.raises(runner.RunnerError) as error:
        runner.get_metrics("external_cs")
    assert error.value.code == "invalid_response"


@pytest.mark.parametrize("line", [
    {"level": "TRACE"}, {"source": "browser"}, {"text": ""}, {"text": "esc\x1b[31m"}, {"text": "x" * 501},
])
def test_invalid_log_lines_fail_closed(wire, line):
    wire.reply = httpx.Response(200, json={"lines": [{**LOGS["lines"][0], **line}]})
    with pytest.raises(runner.RunnerError):
        runner.get_logs("external_cs")


def test_non_finite_metrics_fail_closed(wire):
    body = json.dumps(METRICS).replace('"success_rate": 100.0', '"success_rate": Infinity')
    wire.reply = httpx.Response(200, content=body.encode(), headers={"content-type": "application/json"})
    with pytest.raises(runner.RunnerError):
        runner.get_metrics("external_cs")


def test_too_many_log_lines_fail_closed(wire):
    wire.reply = httpx.Response(200, json={"lines": LOGS["lines"] * 201})
    with pytest.raises(runner.RunnerError):
        runner.get_logs("external_cs")


def test_echoed_credential_in_logs_is_rejected(wire):
    wire.reply = httpx.Response(200, json={"lines": [{**LOGS["lines"][0], "text": "token " + TOKEN}]})
    with pytest.raises(runner.RunnerError):
        runner.get_logs("external_cs")


def test_config_safety_is_validated_and_optional_for_older_runners(wire):
    wire.reply = httpx.Response(200, json={**CONFIG, "safety": {"abort_on_low_success": True, "fail_threshold": 20}})
    assert runner.get_config("external_cs")["safety"] == {"abort_on_low_success": True, "fail_threshold": 20}
    wire.reply = httpx.Response(200, json=CONFIG)
    assert "safety" not in runner.get_config("external_cs")
    wire.reply = httpx.Response(200, json={**CONFIG, "safety": {"abort_on_low_success": "yes", "fail_threshold": 20}})
    with pytest.raises(runner.RunnerError):
        runner.get_config("external_cs")



@pytest.mark.parametrize("payload", [
    {**PAYLOAD, "stages": [[5, 0, 10]]},                                                     # 0-second ramp
    {**PAYLOAD, "mode": "stress", "stages": [{"users": 1, "duration": 5, "spawn_rate": 1.5}]},  # decimal spawn rate
])
def test_start_refuses_stage_values_the_saved_profile_would_reject(wire, payload):
    with pytest.raises(runner.RunnerError) as error:
        runner.start_run("external_cs", payload)
    assert error.value.code == "validation" and not wire.requests


def test_runner_may_report_decimal_defaults_the_form_must_keep_exactly(wire):
    # A runner config can hold fractions; reading it must not round or reject them.
    wire.reply = httpx.Response(200, json={**CONFIG, "rps_stages": [[0.123456789, 1.5, 1000001]]})
    assert runner.get_config("external_cs")["rps_stages"] == [[0.123456789, 1.5, 1000001]]
