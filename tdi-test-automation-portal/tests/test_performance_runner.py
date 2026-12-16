"""Native Performance controls with fake users, runner API and S3 history.

Like test_performance.py, handlers are invoked through their event registry and
background state contexts are replaced with a local async context. No HTTP,
Secrets Manager, S3 or real load generator is used.
"""

import asyncio
import copy
import inspect
import threading
from types import SimpleNamespace

import pytest

from tdi_portal import locust_runner
from tdi_portal.pages import performance
from tdi_portal.pages.performance import PerformanceState

CONFIG = {
    "revision": "revision-1", "environment": "uat", "environments": ["uat", "dev"],
    "mode": "rps", "one_shot": False,
    "rps_stages": [[5, 1, 10]],
    "stress_stages": [{"users": 5, "duration": 10, "spawn_rate": 2}],
    "limits": {"max_total_users": 100, "max_duration": 600},
    "warnings": {"warn": True, "user_threshold": 50, "duration_threshold": 300},
}


def status(state="", *, run_id="run-1", submission_id="submission-1", starter="tester@example.com",
           source="portal", report="pending", instance="instance-1"):
    record = {
        "run_id": run_id, "submission_id": submission_id, "starter": starter,
        "source": source, "state": state, "environment": "uat", "mode": "rps",
        "one_shot": False, "report_status": report, "reason": "", "stage": "Stage 1",
    } if state else None
    return {"instance_id": instance, "run": record, "workers": {"ready": 2, "expected": 2},
            "found": record is not None}


class FakeUser:
    def __init__(self, email="tester@example.com", teams=("external_cs", "okta_one"), *, trigger=True, admin=False):
        self.email, self.teams, self.trigger, self.is_admin = email, set(teams), trigger, admin
        self.refreshed = 0
        self.refresh_error = False

    def refresh_grants(self):
        self.refreshed += 1
        if self.refresh_error:
            raise RuntimeError("private database details")

    def can_see_team(self, team):
        return bool(self.email) and (self.is_admin or team.key in self.teams)

    def can_trigger_team(self, team):
        return self.can_see_team(team) and (self.is_admin or self.trigger)


class FakeRunner:
    def __init__(self):
        self.calls = []
        self.projects = {"external_cs", "okta_one"}
        self.config = copy.deepcopy(CONFIG)
        self.status = status()
        self.config_error = self.status_error = self.start_error = self.stop_error = None
        self.metrics = {"users": 1, "sent": 12, "failed": 1, "success_rate": 91.7, "rps": 0.4, "p95_ms": 1500.0,
                        "abort_warning": ""}
        # Oldest first, as the runner sends them; the panel shows newest first.
        self.logs = [{"time": "2026-10-28 10:00:00", "level": "INFO", "source": "master", "text": "RESPONSE [200]"},
                     {"time": "2026-10-28 10:00:01", "level": "WARNING", "source": "worker", "text": "CREATE FAIL [401]"}]
        self.live_error = None

    def configured(self, project):
        self.calls.append(("configured", project))
        return project in self.projects

    def get_config(self, project):
        self.calls.append(("config", project))
        if self.config_error:
            raise self.config_error
        return copy.deepcopy(self.config)

    def get_status(self, project, submission_id=""):
        self.calls.append(("status", project, submission_id))
        if self.status_error:
            raise self.status_error
        return copy.deepcopy(self.status)

    def get_metrics(self, project):
        self.calls.append(("metrics", project))
        if self.live_error:
            raise self.live_error
        return copy.deepcopy(self.metrics)

    def get_logs(self, project):
        self.calls.append(("logs", project))
        if self.live_error:
            raise self.live_error
        return copy.deepcopy(self.logs)

    def start_run(self, project, payload):
        self.calls.append(("start", project, copy.deepcopy(payload)))
        if self.start_error:
            raise self.start_error
        self.status = status("accepted", submission_id=payload["submission_id"], starter=payload["actor"])
        return copy.deepcopy(self.status)

    def stop_run(self, project, run_id, actor, admin):
        self.calls.append(("stop", project, run_id, actor, admin))
        if self.stop_error:
            raise self.stop_error
        self.status["run"]["state"] = "stopping"
        return copy.deepcopy(self.status)

    def of(self, name):
        return [call for call in self.calls if call[0] == name]


def _name(item):
    return getattr(getattr(item, "handler", item), "fn", item).__name__


def event(handler, state, *args):
    value = PerformanceState.event_handlers[handler].fn(state, *args)
    result = asyncio.run(value) if inspect.isawaitable(value) else value
    if isinstance(result, list):
        # poll/load chain the read-only live refresh; run it as Reflex would and hand back
        # only what remains (the history refresh), or None when there is nothing else.
        rest = [item for item in result if _name(item) != "refresh_live"]
        if len(rest) != len(result):
            asyncio.run(PerformanceState.event_handlers["refresh_live"].fn(state))
        return (rest[0] if len(rest) == 1 else rest) if rest else None
    return result


@pytest.fixture
def scenario(monkeypatch):
    state = PerformanceState(_reflex_internal_init=True)
    user, api, history = FakeUser(), FakeRunner(), []

    async def enter(self):
        return self

    async def leave(self, *args):
        return False

    async def get_state(self, cls):
        return user

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected real AWS or report-client call")

    monkeypatch.setattr(PerformanceState, "__aenter__", enter)
    monkeypatch.setattr(PerformanceState, "__aexit__", leave)
    monkeypatch.setattr(PerformanceState, "get_state", get_state)
    monkeypatch.setattr(performance, "team_for_project", lambda p: SimpleNamespace(key=p))
    monkeypatch.setattr(performance, "known_projects", lambda: {"external_cs", "okta_one"})
    for name in ("configured", "get_config", "get_status", "get_metrics", "get_logs", "start_run", "stop_run"):
        monkeypatch.setattr(locust_runner, name, getattr(api, name))
    monkeypatch.setattr(locust_runner.boto3, "client", forbidden)
    monkeypatch.setattr(performance.locust_reports, "_client", forbidden)
    monkeypatch.setattr(performance.locust_reports, "buckets", lambda: {"external_cs": "fake-cs", "okta_one": "fake-one"})
    monkeypatch.setattr(performance.locust_reports, "get_runs",
                        lambda since, force=False: history.append((since, force)) or ([], {}))
    return SimpleNamespace(state=state, user=user, api=api, history=history)


def ready(scenario, project="external_cs"):
    followup = event("open_runner", scenario.state, project)
    assert followup is PerformanceState.event_handlers["load_runner"]
    event("load_runner", scenario.state)
    return scenario.state


def active(scenario, **kwargs):
    state = ready(scenario)
    scenario.api.status = status("running", **kwargs)
    event("poll_runner", state)
    return state


def test_open_loads_sanitized_configuration_and_status_without_touching_history(scenario):
    state = ready(scenario)
    assert state.run_open and state.run_connected and state.run_can_start and state.run_editable
    assert state.run_environment == "uat" and state.run_environments == ["uat", "dev"]
    assert state.run_rps_stages == [{"target_rps": "5", "ramp_seconds": "1", "hold_seconds": "10"}]
    assert state.run_stress_stages == [{"users": "5", "duration": "10", "spawn_rate": "2"}]
    assert "100 users" in state.run_limits and "600 seconds" in state.run_limits
    assert state._run_revision == "revision-1" and state.run_workers == "Workers ready: 2 of 2"
    assert not state.current_run and not state.run_loading and not state.run_error
    assert scenario.user.refreshed >= 3 and not scenario.history


@pytest.mark.parametrize("project", ["external_cs", "okta_one"])
def test_both_supported_projects_use_their_exact_project_configuration(scenario, project):
    ready(scenario, project)
    assert scenario.api.of("config") == [("config", project)]
    assert scenario.api.of("status") == [("status", project, "")]


def chained(spec, state):
    """Run the event a handler returned, as Reflex would next."""
    assert spec.handler.fn.__name__ == "open_runner"
    project = spec.args[0][1]._var_value
    return event("open_runner", state, project)


def test_page_open_selects_the_first_runnable_project_in_the_run_card(scenario):
    followup = event("open_default_runner", scenario.state)
    assert scenario.state.run_project == "" and not scenario.api.calls  # nothing loads until the follow-up runs
    assert chained(followup, scenario.state) is PerformanceState.event_handlers["load_runner"]
    assert scenario.state.run_open and scenario.state.run_project == "external_cs"


def test_page_open_keeps_a_project_already_shown(scenario):
    ready(scenario, "okta_one")
    assert event("open_default_runner", scenario.state) is None
    assert scenario.state.run_project == "okta_one"


def test_page_open_shows_no_runner_without_a_runnable_team(scenario):
    scenario.user.teams = set()
    assert event("open_default_runner", scenario.state) is None
    assert not scenario.state.run_open and not scenario.api.calls


def test_switching_project_in_the_card_loads_that_project_and_never_stops(scenario):
    state = active(scenario)
    followup = event("select_run_project", state, "okta_one")
    assert chained(followup, state) is PerformanceState.event_handlers["load_runner"]
    assert state.run_project == "okta_one" and not state.current_run
    assert not scenario.api.of("stop")


@pytest.mark.parametrize("project", ["other", "okta_one_studio", "", "http://attacker.invalid"])
def test_card_picker_ignores_projects_it_does_not_offer(scenario, project):
    state = ready(scenario)
    calls = list(scenario.api.calls)
    assert event("select_run_project", state, project) is None
    assert state.run_project == "external_cs" and scenario.api.calls == calls


@pytest.mark.parametrize("project", ["other", "okta_one_studio", "http://attacker.invalid"])
def test_unknown_projects_never_reach_runner_client(scenario, project):
    event("open_runner", scenario.state, project)
    assert not scenario.state.run_open and not scenario.state.run_project and not scenario.api.calls


@pytest.mark.parametrize("signed_in,teams", [(False, ("external_cs",)), (True, ()), (True, ("okta_one",))])
def test_signed_out_teamless_and_wrong_team_users_cannot_open_project(scenario, signed_in, teams):
    scenario.user.email = "tester@example.com" if signed_in else ""
    scenario.user.teams = set(teams)
    event("open_runner", scenario.state, "external_cs")
    assert not scenario.state.run_open and not scenario.api.calls
    assert "access" in scenario.state.run_error


def test_missing_integration_explains_disabled_execution_and_preserves_history(scenario):
    scenario.api.projects.clear()
    scenario.state._all_runs = [{"run_id": "historical", "project": "external_cs"}]
    assert event("open_runner", scenario.state, "external_cs") is None
    assert scenario.state.run_open and not scenario.state.run_connected and not scenario.state.run_can_start
    assert "not configured" in scenario.state.run_error and "Historical reports" in scenario.state.run_error
    assert not scenario.api.of("config") and scenario.state._all_runs[0]["run_id"] == "historical"


def test_view_only_user_can_read_but_cannot_start(scenario):
    scenario.user.trigger = False
    state = ready(scenario)
    assert state.run_connected and not state.run_may_trigger and not state.run_can_start
    event("start_run", state)
    assert not scenario.api.of("start") and "Trigger jobs" in state.run_error


def test_start_derives_actor_admin_and_submission_identity_from_verified_server_state(scenario):
    state = ready(scenario)
    state._run_actor, state._run_admin = "spoofed@example.com", True
    event("start_run", state)
    call = scenario.api.of("start")[0]
    payload = call[2]
    assert call[1] == "external_cs" and payload["actor"] == scenario.user.email and payload["admin"] is False
    assert len(payload["submission_id"]) == 32
    assert payload["revision"] == "revision-1" and payload["environment"] == "uat"
    assert payload["mode"] == "rps" and payload["stages"] == [[5.0, 1.0, 10.0]]
    assert set(payload) == {"submission_id", "actor", "admin", "revision", "environment", "mode", "one_shot", "stages", "confirmed"}
    assert state.current_run["state"] == "accepted" and state.run_active and state.run_may_stop
    assert not state.run_busy and not state.run_can_start and not state.run_confirmed
    assert state._run_pending["external_cs"]["submission_id"] == payload["submission_id"]
    event("start_run", state)
    assert len(scenario.api.of("start")) == 1


def test_revoked_trigger_access_is_checked_again_before_start(scenario):
    state = ready(scenario)
    scenario.user.trigger = False
    event("start_run", state)
    assert not scenario.api.of("start") and not state.run_may_trigger


@pytest.mark.parametrize("code,status_code", [("busy", 409), ("revision_conflict", 409), ("limit", 412), ("validation", 400)])
def test_definite_start_rejections_clear_submission_and_leave_manual_retry_possible(scenario, code, status_code):
    state = ready(scenario)
    scenario.api.start_error = locust_runner.RunnerError("Safe runner rejection", code=code, status=status_code)
    event("start_run", state)
    assert state.run_error == "Safe runner rejection" and not state.run_busy and not state.run_unknown
    assert "external_cs" not in state._run_pending and len(scenario.api.of("start")) == 1


def test_high_load_requires_explicit_warning_confirmation_not_automatic_resubmission(scenario):
    state = ready(scenario)
    scenario.api.start_error = locust_runner.RunnerError("Confirm high load", code="confirmation_required", status=428)
    event("start_run", state)
    assert state.run_warning == "Confirm high load" and not state.run_confirmed
    assert "external_cs" not in state._run_pending
    event("start_run", state)
    assert len(scenario.api.of("start")) == 1 and "Confirm" in state.run_error
    event("set_run_confirmed", state, True)
    scenario.api.start_error = None
    event("start_run", state)
    assert len(scenario.api.of("start")) == 2 and scenario.api.of("start")[-1][2]["confirmed"] is True
    assert scenario.api.of("start")[0][2]["submission_id"] != scenario.api.of("start")[1][2]["submission_id"]


@pytest.mark.parametrize("unexpected", [False, True])
def test_uncertain_start_keeps_identity_and_never_retries_post(scenario, unexpected):
    state = ready(scenario)
    scenario.api.start_error = (RuntimeError("private raw exception") if unexpected else
                               locust_runner.RunnerError("Outcome uncertain", code="network", uncertain=True))
    event("start_run", state)
    pending = copy.deepcopy(state._run_pending["external_cs"])
    assert state.run_unknown and state.run_stale and not state.run_can_start and not state.run_busy
    assert "private raw exception" not in state.run_error
    event("start_run", state)
    event("poll_runner", state)
    assert len(scenario.api.of("start")) == 1
    assert scenario.api.of("status")[-1] == ("status", "external_cs", pending["submission_id"])
    assert state.run_unknown and state._run_pending["external_cs"] == pending


def test_uncertain_submission_reconciles_to_accepted_run_without_a_second_post(scenario):
    state = ready(scenario)
    scenario.api.start_error = locust_runner.RunnerError("Timeout", code="network", uncertain=True)
    event("start_run", state)
    submission = state._run_pending["external_cs"]["submission_id"]
    scenario.api.status = status("waiting", submission_id=submission)
    event("poll_runner", state)
    assert not state.run_unknown and not state.run_stale and state.current_run["state"] == "waiting"
    assert not state.run_can_start and len(scenario.api.of("start")) == 1


def test_master_restart_does_not_resubmit_or_claim_previous_run_completed(scenario):
    state = ready(scenario)
    event("start_run", state)
    previous = copy.deepcopy(state._run_pending["external_cs"])
    scenario.api.status = status(instance="replacement-master")
    event("poll_runner", state)
    assert state.run_unknown and state.current_run["state"] == "unknown" and not state.run_can_start
    assert "outcome is unknown" in state.run_error and state._run_pending["external_cs"] == previous
    assert len(scenario.api.of("start")) == 1 and not scenario.history


@pytest.mark.parametrize("client_error", [False, True])
def test_poll_failure_preserves_last_known_status_and_marks_it_stale(scenario, client_error):
    state = active(scenario)
    previous = dict(state.current_run)
    scenario.api.status_error = (locust_runner.RunnerError("Safe unavailable", code="network") if client_error
                                 else RuntimeError("sensitive transport data"))
    assert event("poll_runner", state) is None
    assert state.current_run == previous and state.run_stale and not state.run_polling
    assert state.run_active and not state.run_can_start and "sensitive" not in state.run_poll_error
    assert not scenario.history


@pytest.mark.parametrize("failure", [locust_runner.RunnerError("Safe unavailable"), RuntimeError("sensitive secret")])
def test_config_failure_clears_loading_and_exposes_only_safe_errors(scenario, failure):
    scenario.api.config_error = failure
    event("open_runner", scenario.state, "external_cs")
    event("load_runner", scenario.state)
    assert not scenario.state.run_loading and scenario.state.run_stale and not scenario.state.run_can_start
    assert "sensitive secret" not in scenario.state.run_error


@pytest.mark.parametrize("handler", ["load_runner", "poll_runner", "start_run", "stop_run"])
def test_closed_dialog_does_no_network_work(scenario, handler):
    event(handler, scenario.state)
    assert not scenario.api.calls


@pytest.mark.parametrize("handler", ["poll_runner", "start_run", "stop_run"])
def test_permission_revocation_clears_cached_runner_form_status_and_controls(scenario, handler):
    state = active(scenario)
    event("set_run_stop_confirmed", state, True)
    before = len(scenario.api.calls)
    scenario.user.teams.clear()
    event(handler, state)
    assert len(scenario.api.calls) == before
    assert not state.run_open and not state.current_run and not state.run_rps_stages
    assert not state.run_environments and not state._run_revision and not state.run_may_stop


def test_failed_permission_refresh_fails_closed_without_private_details(scenario):
    state = ready(scenario)
    scenario.user.refresh_error = True
    event("start_run", state)
    assert not state.run_open and not state.run_connected and not scenario.api.of("start")
    assert "private database details" not in state.run_error


@pytest.mark.parametrize("starter,source,admin,allowed", [
    ("tester@example.com", "portal", False, True),
    ("another@example.com", "portal", False, False),
    ("tester@example.com", "legacy", False, False),
    ("", "legacy", False, False),
    ("another@example.com", "portal", True, True),
    ("", "legacy", True, True),
])
def test_stop_requires_starter_or_admin_and_explicit_confirmation(scenario, starter, source, admin, allowed):
    scenario.user.is_admin = admin
    state = active(scenario, starter=starter, source=source)
    assert state.run_may_stop is allowed
    event("stop_run", state)
    assert not scenario.api.of("stop")
    event("set_run_stop_confirmed", state, True)
    event("stop_run", state)
    if allowed:
        assert scenario.api.of("stop") == [("stop", "external_cs", "run-1", scenario.user.email, admin)]
        assert state.current_run["state"] == "stopping" and not state.run_stop_confirmed
    else:
        assert not scenario.api.of("stop")


def test_confirmation_is_bound_to_exact_run_id_and_cleared_when_status_changes(scenario):
    state = active(scenario)
    event("set_run_stop_confirmed", state, True)
    assert state._run_stop_id == "run-1"
    state.current_run = {**state.current_run, "run_id": "replacement-run"}
    event("stop_run", state)
    assert not scenario.api.of("stop") and "exact run" in state.run_error
    scenario.api.status = status("running", run_id="another-run")
    event("poll_runner", state)
    assert not state.run_stop_confirmed and not state._run_stop_id


def test_starter_losing_trigger_access_cannot_stop_own_run(scenario):
    state = active(scenario)
    event("set_run_stop_confirmed", state, True)
    scenario.user.trigger = False
    event("stop_run", state)
    assert not state.run_may_stop and not scenario.api.of("stop")


def test_uncertain_stop_is_not_repeated_and_status_reconciles_it(scenario):
    state = active(scenario)
    event("set_run_stop_confirmed", state, True)
    scenario.api.stop_error = locust_runner.RunnerError("Stop uncertain", code="network", uncertain=True)
    event("stop_run", state)
    assert state.run_stale and state.current_run["state"] == "running" and not state.run_busy
    event("stop_run", state)
    assert len(scenario.api.of("stop")) == 1
    scenario.api.status = status("stopping")
    event("poll_runner", state)
    assert not state.run_stale and state.current_run["state"] == "stopping"


@pytest.mark.parametrize("handler,args", [
    ("set_run_environment", ("dev",)), ("set_run_mode", ("stress",)),
    ("set_run_one_shot", (True,)), ("set_run_stage", ("rps", 0, "target_rps", "9")),
    ("add_run_stage", ()),
])
def test_any_load_edit_invalidates_previous_warning_confirmation(scenario, handler, args):
    state = ready(scenario)
    state.run_warning, state.run_error, state.run_confirmed = "Previous warning", "Old error", True
    event(handler, state, *args)
    assert not state.run_warning and not state.run_error and not state.run_confirmed


def test_stage_modes_keep_their_own_rows_and_only_selected_mode_is_submitted(scenario):
    state = ready(scenario)
    event("set_run_stage", state, "rps", 0, "target_rps", "nan")
    event("set_run_mode", state, "stress")
    event("set_run_one_shot", state, True)
    event("set_run_environment", state, "dev")
    event("start_run", state)
    payload = scenario.api.of("start")[0][2]
    assert payload["mode"] == "stress" and payload["one_shot"] is True and payload["environment"] == "dev"
    assert payload["stages"] == [{"users": 5, "duration": 10.0, "spawn_rate": 2.0}]


@pytest.mark.parametrize("mode,field,value", [
    ("rps", "target_rps", "nan"), ("rps", "target_rps", "inf"), ("rps", "target_rps", "-1"),
    ("rps", "target_rps", "0"), ("rps", "hold_seconds", "1e999"), ("rps", "hold_seconds", ""),
    ("rps", "ramp_seconds", "-0.1"), ("stress", "users", "1.5"),
    ("stress", "users", "nan"), ("stress", "spawn_rate", "0"), ("stress", "duration", "word"),
])
def test_invalid_nonfinite_negative_or_fractional_user_input_never_reaches_runner(scenario, mode, field, value):
    state = ready(scenario)
    event("set_run_mode", state, mode)
    event("set_run_stage", state, mode, 0, field, value)
    event("start_run", state)
    assert not scenario.api.of("start") and state.run_error and not state.run_busy


def test_stage_count_and_input_length_are_bounded_and_last_row_cannot_be_removed(scenario):
    state = ready(scenario)
    event("remove_run_stage", state, 0)
    assert len(state.run_rps_stages) == 1
    for _ in range(performance.MAX_STAGES + 2):
        event("add_run_stage", state)
    assert len(state.run_rps_stages) == performance.MAX_STAGES
    assert state.run_rps_stages[-1] == {"target_rps": "", "ramp_seconds": "", "hold_seconds": ""}
    event("set_run_stage", state, "rps", 0, "target_rps", "1" * 100)
    assert len(state.run_rps_stages[0]["target_rps"]) == 32
    event("remove_run_stage", state, 1)
    assert len(state.run_rps_stages) == performance.MAX_STAGES - 1


def test_invalid_environment_mode_indices_and_fields_cannot_modify_form(scenario):
    state = ready(scenario)
    before = (state.run_environment, state.run_mode, copy.deepcopy(state.run_rps_stages))
    event("set_run_environment", state, "https://arbitrary-target.invalid")
    event("set_run_mode", state, "other")
    event("set_run_stage", state, "rps", -1, "target_rps", "10")
    event("set_run_stage", state, "rps", 500, "target_rps", "10")
    event("set_run_stage", state, "rps", 0, "host", "https://attacker.invalid")
    event("set_run_stage", state, "other", 0, "users", "10")
    assert (state.run_environment, state.run_mode, state.run_rps_stages) == before


def test_active_run_disables_form_edits(scenario):
    state = active(scenario)
    before = (state.run_environment, state.run_mode, state.run_one_shot, copy.deepcopy(state.run_rps_stages))
    event("set_run_environment", state, "dev")
    event("set_run_mode", state, "stress")
    event("set_run_one_shot", state, True)
    event("set_run_stage", state, "rps", 0, "target_rps", "99")
    event("add_run_stage", state)
    event("remove_run_stage", state, 0)
    assert (state.run_environment, state.run_mode, state.run_one_shot, state.run_rps_stages) == before


@pytest.mark.parametrize("action", ["close", "switch", "revoke"])
@pytest.mark.parametrize("handler", ["load_runner", "poll_runner", "start_run", "stop_run"])
def test_late_async_responses_cannot_publish_to_closed_switched_or_revoked_dialog(
        scenario, monkeypatch, action, handler):
    state = ready(scenario)
    if handler in {"poll_runner", "stop_run"}:
        scenario.api.status = status("running")
        event("poll_runner", state)
        event("set_run_stop_confirmed", state, True)
    entered, release = threading.Event(), threading.Event()
    method = {"load_runner": "get_config", "poll_runner": "get_status", "start_run": "start_run", "stop_run": "stop_run"}[handler]
    original = getattr(scenario.api, method)

    def blocked(*args):
        entered.set()
        assert release.wait(5), "test failed to release fake runner call"
        return original(*args)

    monkeypatch.setattr(locust_runner, method, blocked)

    async def exercise():
        pending = asyncio.create_task(PerformanceState.event_handlers[handler].fn(state))
        try:
            assert await asyncio.to_thread(entered.wait, 3), "runner operation did not start"
            if action == "close":
                PerformanceState.event_handlers["set_run_open"].fn(state, False)
            elif action == "switch":
                await PerformanceState.event_handlers["open_runner"].fn(state, "okta_one")
            else:
                scenario.user.teams.clear()
        finally:
            release.set()
        await pending

    asyncio.run(exercise())
    assert not state.current_run and not state.run_rps_stages and not state.run_stress_stages
    assert not state.run_loading and not state.run_polling and not state.run_busy
    if action == "switch":
        assert state.run_open and state.run_project == "okta_one" and not state._run_revision
    else:
        assert not state.run_open and not state.run_project
    if handler == "start_run":
        assert "external_cs" in state._run_pending


def test_duplicate_poll_does_not_duplicate_http_or_clear_first_poll_flag(scenario, monkeypatch):
    state = active(scenario)
    entered, release = threading.Event(), threading.Event()
    original = scenario.api.get_status
    before = len(scenario.api.of("status"))

    def blocked(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)

    monkeypatch.setattr(locust_runner, "get_status", blocked)

    async def exercise():
        first = asyncio.create_task(PerformanceState.event_handlers["poll_runner"].fn(state))
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            assert state.run_polling
            assert await PerformanceState.event_handlers["poll_runner"].fn(state) is None
            assert state.run_polling
        finally:
            release.set()
        await first

    asyncio.run(exercise())
    assert len(scenario.api.of("status")) == before + 1 and not state.run_polling


def test_closing_and_reopening_discovers_accepted_run_without_stopping_it(scenario):
    state = ready(scenario)
    event("start_run", state)
    submission = state._run_pending["external_cs"]["submission_id"]
    event("set_run_open", state, False)
    assert not scenario.api.of("stop") and not state.run_open
    ready(scenario)
    assert state.current_run["state"] == "accepted"
    assert scenario.api.of("status")[-1] == ("status", "external_cs", submission)
    assert len(scenario.api.of("start")) == 1 and not scenario.api.of("stop")


def test_terminal_transition_force_refreshes_existing_history_once(scenario):
    state = ready(scenario)
    event("start_run", state)
    scenario.api.status["run"].update(state="completed", report_status="ready")
    followup = event("poll_runner", state)
    assert followup.handler is PerformanceState.event_handlers["load"]
    event("load", state, True)
    assert scenario.history == [("", True)]
    assert state.current_run["state"] == "completed" and "Report published" in state.run_report_label
    assert "external_cs" not in state._run_pending and not state.run_busy
    assert event("poll_runner", state) is None
    assert scenario.history == [("", True)]


def test_report_publication_refreshes_are_bounded_then_ready_transition_refreshes_once(scenario, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(performance.time, "monotonic", lambda: now[0])
    state = ready(scenario)
    event("start_run", state)
    scenario.api.status["run"].update(state="completed", report_status="pending")
    followups = 0
    for _ in range(8):
        if event("poll_runner", state) is not None:
            followups += 1
        now[0] += 16
    assert followups == 4 and "still being published" in state.run_report_label
    scenario.api.status["run"]["report_status"] = "ready"
    assert event("poll_runner", state).handler is PerformanceState.event_handlers["load"]
    assert event("poll_runner", state) is None


@pytest.mark.parametrize("report,expected", [("unavailable", "could not be published"), ("not_generated", "No report")])
def test_terminal_report_failure_is_distinct_from_success_and_does_not_poll_history_forever(scenario, report, expected):
    state = active(scenario)
    scenario.api.status = status("failed", report=report)
    assert event("poll_runner", state).handler is PerformanceState.event_handlers["load"]
    assert expected in state.run_report_label
    for _ in range(5):
        assert event("poll_runner", state) is None
    assert not state.run_active


def test_history_refresh_does_not_happen_on_network_failure_or_active_status(scenario):
    state = active(scenario)
    assert event("poll_runner", state) is None
    scenario.api.status_error = locust_runner.RunnerError("Unavailable", code="network")
    assert event("poll_runner", state) is None
    assert not scenario.history and state.current_run["state"] == "running"


@pytest.mark.parametrize("count", [21, 50])
@pytest.mark.parametrize("mode", ["rps", "stress"])
def test_unchanged_supported_stage_defaults_are_submitted_without_truncation(scenario, count, mode):
    scenario.api.config["mode"] = mode
    field = "rps_stages" if mode == "rps" else "stress_stages"
    stages = [copy.deepcopy(scenario.api.config[field][0]) for _ in range(count)]
    scenario.api.config[field] = copy.deepcopy(stages)
    state = ready(scenario)
    rows = state.run_rps_stages if mode == "rps" else state.run_stress_stages
    assert len(rows) == count and state.run_can_start
    assert performance.MAX_STAGES == locust_runner.MAX_STAGES
    event("start_run", state)
    calls = scenario.api.of("start")
    assert len(calls) == 1 and calls[0][2]["stages"] == stages
    assert len(calls[0][2]["stages"]) == count
    assert not state.run_error and state.current_run["state"] == "accepted"


@pytest.mark.parametrize("handler", ["start_run", "stop_run"])
@pytest.mark.parametrize("action", ["same", "close", "switch"])
def test_cancelled_inflight_mutation_retains_uncertainty_only_in_its_own_generation(
        scenario, monkeypatch, handler, action):
    state = ready(scenario) if handler == "start_run" else active(scenario)
    if handler == "stop_run":
        event("set_run_stop_confirmed", state, True)
    entered, release = threading.Event(), threading.Event()
    original = getattr(scenario.api, handler)
    sent = []
    pending_submission = {}

    def blocked(*args):
        sent.append(copy.deepcopy(args))
        entered.set()
        assert release.wait(5), "test failed to release fake runner mutation"
        return original(*args)

    monkeypatch.setattr(locust_runner, handler, blocked)

    async def exercise():
        task = asyncio.create_task(PerformanceState.event_handlers[handler].fn(state))
        try:
            assert await asyncio.to_thread(entered.wait, 3), "runner mutation did not start"
            if handler == "start_run":
                pending_submission.update(state._run_pending["external_cs"])
            if action == "close":
                PerformanceState.event_handlers["set_run_open"].fn(state, False)
            elif action == "switch":
                await PerformanceState.event_handlers["open_runner"].fn(state, "okta_one")
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert not state.run_busy
            if action == "same":
                assert state.run_stale and "could not be confirmed" in state.run_error
                if handler == "start_run":
                    assert state.run_unknown and not state.run_can_start
                    assert state._run_pending["external_cs"] == pending_submission
                else:
                    assert not state.run_unknown and state.current_run["state"] == "running"
                # A cancelled coroutine does not stop its executor request. A
                # second click must not issue another mutation while uncertain.
                await PerformanceState.event_handlers[handler].fn(state)
                assert len(sent) == 1
            else:
                assert not state.run_stale and not state.run_unknown and not state.run_error
                assert not state.current_run and not state.run_rps_stages
                assert state.run_project == ("okta_one" if action == "switch" else "")
                assert state.run_open is (action == "switch")
        finally:
            release.set()
            if not task.done():
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task

    asyncio.run(exercise())
    assert len(sent) == 1
    if handler == "start_run":
        assert state._run_pending["external_cs"] == pending_submission
    # The now-completed executor response must not publish after cancellation.
    if action == "same":
        assert state.run_stale
        if handler == "start_run":
            assert state.run_unknown and not state.current_run
        else:
            assert state.current_run["state"] == "running"
    else:
        assert not state.current_run and not state.run_error and not state.run_stale


def test_busy_rejection_requires_status_refresh_and_idle_runner_before_another_start(scenario):
    state = ready(scenario)
    scenario.api.start_error = locust_runner.RunnerError("Runner busy", code="busy", status=409)
    event("start_run", state)
    assert state.run_stale and not state.run_can_start and state._run_revision == "revision-1"
    assert "external_cs" not in state._run_pending
    event("start_run", state)
    assert len(scenario.api.of("start")) == 1
    scenario.api.start_error = None
    scenario.api.status = status("running", starter="another@example.com")
    event("poll_runner", state)
    assert not state.run_stale and state.run_active and not state.run_can_start
    event("start_run", state)
    assert len(scenario.api.of("start")) == 1
    scenario.api.status = status()
    event("poll_runner", state)
    assert not state.run_stale and state.run_can_start
    event("start_run", state)
    assert len(scenario.api.of("start")) == 2


def test_revision_conflict_requires_configuration_refresh_not_just_status_refresh(scenario):
    state = ready(scenario)
    scenario.api.start_error = locust_runner.RunnerError("Configuration changed", code="revision_conflict", status=409)
    event("start_run", state)
    assert state.run_stale and not state._run_revision and not state.run_can_start
    assert "external_cs" not in state._run_pending
    event("start_run", state)
    assert len(scenario.api.of("start")) == 1
    scenario.api.start_error = None
    event("poll_runner", state)
    assert not state.run_stale and not state._run_revision and not state.run_can_start
    event("start_run", state)
    assert len(scenario.api.of("start")) == 1
    scenario.api.config["revision"] = "revision-2"
    event("load_runner", state)
    assert state.run_can_start and state._run_revision == "revision-2" and not state.run_error
    event("start_run", state)
    assert len(scenario.api.of("start")) == 2
    assert scenario.api.of("start")[-1][2]["revision"] == "revision-2"


def test_definite_error_cleanup_cannot_remove_a_different_pending_submission(scenario, monkeypatch):
    state = ready(scenario)
    replacement = {"submission_id": "newer-submission", "instance_id": "instance-1"}

    def fail_old_submission(project, payload):
        state._run_pending[project] = copy.deepcopy(replacement)
        raise locust_runner.RunnerError("Old request rejected", code="validation", status=400)

    monkeypatch.setattr(locust_runner, "start_run", fail_old_submission)
    event("start_run", state)
    assert state._run_pending["external_cs"] == replacement
    assert state.run_error == "Old request rejected" and not state.run_busy


def test_replacement_master_can_accept_start_after_last_status_read(scenario, monkeypatch):
    state = ready(scenario)
    assert state._run_instance == "instance-1"
    original_start = scenario.api.start_run

    def replacement_ack(project, payload):
        original_start(project, payload)
        scenario.api.status["instance_id"] = "replacement-master"
        return copy.deepcopy(scenario.api.status)

    monkeypatch.setattr(locust_runner, "start_run", replacement_ack)
    event("start_run", state)
    submission = scenario.api.of("start")[0][2]["submission_id"]
    assert state._run_instance == "replacement-master"
    assert state.current_run["state"] == "accepted" and state.current_run["submission_id"] == submission
    assert state.current_run["run_id"] == "run-1" and state.run_active and state.run_may_stop
    assert not state.run_unknown and not state.run_stale and not state.run_error
    assert len(scenario.api.of("start")) == 1 and len(scenario.api.of("status")) == 1


def test_uncertain_post_reconciles_matching_submission_on_replacement_master(scenario):
    state = ready(scenario)
    scenario.api.start_error = locust_runner.RunnerError("Acknowledgement timed out", code="network", uncertain=True)
    event("start_run", state)
    submission = state._run_pending["external_cs"]["submission_id"]
    assert state.run_unknown and state.run_stale
    scenario.api.status = status("waiting", submission_id=submission, instance="replacement-master")
    event("poll_runner", state)
    assert scenario.api.of("status")[-1] == ("status", "external_cs", submission)
    assert state._run_instance == "replacement-master"
    assert state.current_run["submission_id"] == submission and state.current_run["state"] == "waiting"
    assert state.run_active and state.run_may_stop and not state.run_can_start
    assert not state.run_unknown and not state.run_stale and not state.run_error
    assert len(scenario.api.of("start")) == 1


@pytest.mark.parametrize("field", ["submission_id", "run_id"])
@pytest.mark.parametrize("instance", ["instance-1", "replacement-master"])
def test_found_record_with_mismatched_submission_or_known_run_id_remains_unknown(scenario, field, instance):
    state = ready(scenario)
    event("start_run", state)
    pending = copy.deepcopy(state._run_pending["external_cs"])
    scenario.api.status = status("completed", submission_id=pending["submission_id"],
                                 run_id=pending["run_id"], instance=instance, report="ready")
    scenario.api.status["run"][field] = "different-identity"
    assert event("poll_runner", state) is None
    assert state.run_unknown and state.current_run["state"] == "unknown" and not state.run_can_start
    assert state.current_run["run_id"] == pending["run_id"]
    assert state._run_pending["external_cs"] == pending
    assert "outcome is unknown" in state.run_error
    assert len(scenario.api.of("start")) == 1 and not scenario.history


def test_unknown_submission_does_not_adopt_another_submissions_run_on_replacement_master(scenario):
    state = ready(scenario)
    scenario.api.start_error = locust_runner.RunnerError("Timeout", code="network", uncertain=True)
    event("start_run", state)
    pending = copy.deepcopy(state._run_pending["external_cs"])
    assert "run_id" not in pending
    scenario.api.status = status("running", submission_id="somebody-else", instance="replacement-master")
    event("poll_runner", state)
    assert state.run_unknown and state.current_run["state"] == "unknown" and not state.run_can_start
    assert state._run_pending["external_cs"] == pending and len(scenario.api.of("start")) == 1


def test_run_id_learned_by_reconciliation_cannot_later_change_for_same_submission(scenario):
    state = ready(scenario)
    scenario.api.start_error = locust_runner.RunnerError("Timeout", code="network", uncertain=True)
    event("start_run", state)
    submission = state._run_pending["external_cs"]["submission_id"]
    scenario.api.status = status("running", submission_id=submission, run_id="reconciled-run", instance="replacement-master")
    event("poll_runner", state)
    assert not state.run_unknown and state.current_run["run_id"] == "reconciled-run"
    scenario.api.status = status("completed", submission_id=submission, run_id="different-run", instance="replacement-master", report="ready")
    assert event("poll_runner", state) is None
    assert state.run_unknown and state.current_run["state"] == "unknown"
    assert state.current_run["run_id"] == "reconciled-run"
    assert state._run_pending["external_cs"]["submission_id"] == submission
    assert len(scenario.api.of("start")) == 1 and not scenario.history


def test_loading_shows_live_stats_logs_workers_and_safety(scenario):
    scenario.api.config["safety"] = {"abort_on_low_success": True, "fail_threshold": 20}
    state = ready(scenario)
    assert state.run_metrics == {"users": "1", "sent": "12", "failed": "1", "success": "91.7%", "rps": "0.4",
                                 "p95": "1.5s", "abort_warning": ""}
    assert [tile["value"] for tile in state.run_metric_tiles] == ["1", "12", "91.7%", "1.5s"]
    assert state.run_workers_ready == 2 and state.run_workers_expected == 2 and state.run_workers_percent == 100
    assert state.run_updated_at.endswith("UTC")
    assert state.run_safety_rows[0] == {"label": "Auto-abort", "value": "Below 20% success"}
    assert {"label": "Max users", "value": "100"} in state.run_safety_rows
    assert [line["text"] for line in state.run_visible_logs] == ["CREATE FAIL [401]", "RESPONSE [200]"]


def test_older_runner_without_safety_or_live_data_still_starts(scenario):
    scenario.api.live_error = locust_runner.RunnerError("The runner returned an unexpected response.")
    state = ready(scenario)
    assert state.run_can_start and not state.run_error
    assert state.run_metrics == {} and state.run_logs == []
    assert state.run_metrics_error.startswith("Live stats unavailable") and state.run_logs_error.startswith("Logs unavailable")
    assert all(row["label"] != "Auto-abort" for row in state.run_safety_rows)
    assert [tile["value"] for tile in state.run_metric_tiles] == ["—"] * 4


def test_a_failed_live_read_keeps_the_last_values(scenario):
    state = ready(scenario)
    scenario.api.live_error = RuntimeError("raw remote detail")
    event("poll_runner", state)
    assert state.run_metrics["sent"] == "12" and len(state.run_logs) == 2
    assert state.run_metrics_error == "Live stats unavailable." and "raw remote" not in state.run_logs_error


@pytest.mark.parametrize("level,source,search,expected", [
    (performance.ALL, performance.ALL, "", 2),
    ("WARNING", performance.ALL, "", 1),
    (performance.ALL, "master", "", 1),
    (performance.ALL, performance.ALL, "fail", 1),
    ("ERROR", performance.ALL, "", 0),
])
def test_log_filters(scenario, level, source, search, expected):
    state = ready(scenario)
    event("set_run_log_level", state, level)
    event("set_run_log_source", state, source)
    event("set_run_log_search", state, search)
    assert len(state.run_visible_logs) == expected
    assert state.run_log_summary == f"{expected} of 2 lines"


def test_log_filters_ignore_unknown_values(scenario):
    state = ready(scenario)
    event("set_run_log_level", state, "TRACE")
    event("set_run_log_source", state, "browser")
    assert state.run_log_level == performance.ALL and state.run_log_source == performance.ALL


def test_single_refresh_checks_status_without_wiping_form_edits(scenario):
    state = ready(scenario)
    event("set_run_stage", state, "rps", 0, "target_rps", "2")
    assert event("refresh_runner", state) is PerformanceState.event_handlers["poll_runner"]
    event("poll_runner", state)
    assert state.run_rps_stages[0]["target_rps"] == "2"


def test_single_refresh_reloads_configuration_when_it_is_missing(scenario):
    state = ready(scenario)
    state._run_revision = ""  # e.g. after a revision conflict
    assert event("refresh_runner", state) is PerformanceState.event_handlers["load_runner"]


def test_refresh_does_nothing_without_a_connected_runner(scenario):
    scenario.api.projects.clear()
    event("open_runner", scenario.state, "external_cs")
    assert event("refresh_runner", scenario.state) is None


def test_reset_restores_runner_defaults_in_the_form_only(scenario):
    state = ready(scenario)
    event("set_run_mode", state, "stress")
    event("set_run_stage", state, "stress", 0, "users", "50")
    calls = len(scenario.api.calls)
    event("reset_run_form", state)
    assert state.run_mode == "rps" and state.run_stress_stages[0]["users"] == "5"
    assert len(scenario.api.calls) == calls  # nothing is sent to the runner


def test_reset_is_disabled_while_a_test_runs(scenario):
    state = active(scenario)
    state.run_stress_stages[0]["users"] = "7"
    event("reset_run_form", state)
    assert state.run_stress_stages[0]["users"] == "7"


# The runner's own state names stay as labels; only the colour distinguishes them.
@pytest.mark.parametrize("state_name,label,color", [
    ("accepted", "Accepted", "violet"), ("preparing", "Preparing", "violet"), ("waiting", "Waiting", "violet"),
    ("spawning", "Spawning", "cyan"), ("running", "Running", "blue"), ("stopping", "Stopping", "orange"),
    ("finalizing", "Finalizing", "orange"), ("completed", "Completed", "green"), ("stopped", "Stopped", "gray"),
    ("failed", "Failed", "red"), ("cancelled", "Cancelled", "red"),
])
def test_status_badge_label_and_color_follow_run_state(scenario, state_name, label, color):
    state = ready(scenario)
    scenario.api.status = status(state_name)
    event("poll_runner", state)
    assert state.run_status_label == label and state.run_status_color == color


def test_starting_running_and_completed_have_different_colors():
    colors = {performance.STATE_COLORS[s] for s in ("spawning", "running", "completed")}
    assert len(colors) == 3


def test_ready_runner_is_teal_not_completed_green(scenario):
    state = ready(scenario)
    assert state.run_status_label == "Ready for a new test" and state.run_status_color == "teal"


def test_status_badge_is_amber_when_stale(scenario):
    state = ready(scenario)
    scenario.api.status_error = locust_runner.RunnerError("The runner could not be reached.")
    event("poll_runner", state)
    assert state.run_stale and state.run_status_color == "amber"


def test_losing_the_team_mid_poll_clears_live_stats_and_logs(scenario):
    state = ready(scenario)
    assert state.run_metrics and state.run_logs
    scenario.user.teams = set()
    event("poll_runner", state)
    assert not state.run_open and not state.run_metrics and not state.run_logs and not state.run_safety_rows
    assert "access" in state.run_error


def test_view_only_member_sees_status_but_cannot_edit_reset_or_start(scenario):
    scenario.user.trigger = False
    state = ready(scenario)
    assert state.run_open and state.run_metrics and not state.run_may_trigger
    assert not state.run_editable and not state.run_can_start
    before = copy.deepcopy(state.run_stress_stages)
    event("set_run_mode", state, "stress")
    event("reset_run_form", state)
    assert state.run_mode == "rps" and state.run_stress_stages == before
    event("start_run", state)
    assert not scenario.api.of("start")


@pytest.mark.parametrize("teams,expected", [
    ({"external_cs"}, ["external_cs"]), ({"okta_one"}, ["okta_one"]), ({"external_cs", "okta_one"}, ["external_cs", "okta_one"]),
])
def test_run_card_offers_only_the_users_team_projects(scenario, teams, expected):
    scenario.user.teams = teams
    event("open_default_runner", scenario.state)
    assert [p["project"] for p in scenario.state.runner_projects] == expected
    assert scenario.state.sees_all is (len(expected) == 2)


def test_whole_number_stage_values_from_the_runner_show_without_decimals(scenario):
    scenario.api.config["stress_stages"] = [{"users": 1, "duration": 30.0, "spawn_rate": 1.0}]
    scenario.api.config["rps_stages"] = [[2.0, 0.0, 29.0], [0.5, 1, 10]]
    state = ready(scenario)
    assert state.run_stress_stages == [{"users": "1", "duration": "30", "spawn_rate": "1"}]
    assert state.run_rps_stages == [{"target_rps": "2", "ramp_seconds": "0", "hold_seconds": "29"},
                                    {"target_rps": "0.5", "ramp_seconds": "1", "hold_seconds": "10"}]


# ---- Copilot review: stage numbers, live reads and the control guard ----

def test_stage_values_keep_the_runners_exact_numbers(scenario):
    scenario.api.config["stress_stages"] = [{"users": 1000001, "duration": 30.0, "spawn_rate": 2}]
    scenario.api.config["rps_stages"] = [[0.123456789, 1.5, 1000001]]
    state = ready(scenario)
    assert state.run_stress_stages == [{"users": "1000001", "duration": "30", "spawn_rate": "2"}]
    assert state.run_rps_stages == [{"target_rps": "0.123456789", "ramp_seconds": "1.5", "hold_seconds": "1000001"}]
    event("set_run_mode", state, "stress")
    event("start_run", state)
    stage = scenario.api.of("start")[0][2]["stages"][0]
    assert stage == {"users": 1000001, "duration": 30.0, "spawn_rate": 2}  # sent unrounded


@pytest.mark.parametrize("field,value,expected", [
    ("ramp_seconds", "0", "ramp seconds must be a finite positive number"),
    ("spawn_rate", "1.5", "spawn rate must be a whole number"),
    ("spawn_rate", "0", "spawn rate must be a finite positive number"),
])
def test_form_refuses_values_the_saved_profile_would_reject(scenario, field, value, expected):
    state = ready(scenario)
    mode = "rps" if field == "ramp_seconds" else "stress"
    event("set_run_mode", state, mode)
    event("set_run_stage", state, mode, 0, field, value)
    event("start_run", state)
    assert not scenario.api.of("start") and expected in state.run_error.lower()


def test_low_success_abort_has_a_readable_reason(scenario):
    state = ready(scenario)
    scenario.api.status = status("stopped")
    scenario.api.status["run"]["reason"] = "low_success_abort"
    event("poll_runner", state)
    assert "success rate stayed below" in state.run_reason_label


def test_slow_live_reads_never_hold_the_start_stop_guard(scenario, monkeypatch):
    state = ready(scenario)
    seen = {}

    def slow_live(project):
        seen["polling_while_reading"] = state.run_polling
        return None, "Live stats unavailable.", None, "Logs unavailable."

    monkeypatch.setattr(performance, "_read_live", slow_live)
    event("poll_runner", state)
    assert seen["polling_while_reading"] is False  # status is published and the guard released first
    assert not state.run_polling and state.run_can_start


def test_live_read_for_a_project_the_user_left_is_dropped(scenario, monkeypatch):
    state = ready(scenario, "external_cs")
    generation = state._run_generation

    def switch_then_answer(project):
        state._run_generation += 1  # the user picked another project while this was in flight
        return {"users": 9, "sent": 9, "failed": 0, "success_rate": 100.0, "rps": 1.0, "p95_ms": 1.0,
                "abort_warning": ""}, "", [], ""

    monkeypatch.setattr(performance, "_read_live", switch_then_answer)
    state.run_metrics = {}
    event("refresh_live", state)
    assert state._run_generation == generation + 1 and state.run_metrics == {}


def test_only_one_live_read_runs_at_a_time(scenario, monkeypatch):
    state = ready(scenario)
    calls = []
    monkeypatch.setattr(performance, "_read_live", lambda project: calls.append(project) or (None, "", None, ""))
    state._live_busy = True
    event("refresh_live", state)
    assert calls == []
    state._live_busy = False
    event("refresh_live", state)
    assert calls == ["external_cs"] and not state._live_busy


def test_a_slow_live_read_does_not_keep_the_form_loading(scenario, monkeypatch):
    """Loading ends when configuration and status are in, before the optional live read."""
    state = scenario.state
    seen = {}

    def live(project):
        seen["loading_during_live_read"] = state.run_loading
        seen["can_start_during_live_read"] = state.run_can_start
        return None, "", None, ""

    monkeypatch.setattr(performance, "_read_live", live)
    ready(scenario)
    assert seen == {"loading_during_live_read": False, "can_start_during_live_read": True}
