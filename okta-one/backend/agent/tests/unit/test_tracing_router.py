"""Unit tests for TracingProjectRouter — the per-category LangSmith project decision."""
import pytest

from agent_core.core.tracing import TracingProjectRouter, TracingDecision

MAIN = "skills-agent-prod"
SANDBOX = "skills-agent-prod-sandbox"


def _router() -> TracingProjectRouter:
    return TracingProjectRouter(main_project=MAIN)


def test_decide_routes_category_to_its_project():
    assert _router().decide("HR") == TracingDecision(project="Okta_one_HR", enabled=True)


def test_decide_normalizes_whitespace_in_category_name():
    d = _router().decide("Human Resources")
    assert d == TracingDecision(project="Okta_one_Human_Resources", enabled=True)


@pytest.mark.parametrize("name", [None, "", "   "])
def test_decide_without_category_name_goes_to_uncategorized(name):
    assert _router().decide(name) == TracingDecision(project="Okta_one_Uncategorized", enabled=True)


def test_main_project_property():
    assert _router().main_project == MAIN


def test_sandbox_project_defaults_to_main_with_suffix():
    assert _router().sandbox_project == SANDBOX


def test_sandbox_project_can_be_set_explicitly():
    r = TracingProjectRouter(main_project=MAIN, sandbox_project="custom-sandbox")
    assert r.sandbox_project == "custom-sandbox"


MAIN_DECISION = TracingDecision(project=MAIN, enabled=True)


@pytest.mark.parametrize("traffic", ["eval_runs", "organic_testers"])
def test_non_organic_main_decision_moves_to_sandbox_project(traffic):
    d = _router().route_by_traffic(MAIN_DECISION, traffic)
    assert d == TracingDecision(project=SANDBOX, enabled=True)


@pytest.mark.parametrize("traffic", ["organic", None, "", "something_new"])
def test_organic_or_unknown_traffic_stays_in_main(traffic):
    assert _router().route_by_traffic(MAIN_DECISION, traffic) == MAIN_DECISION


@pytest.mark.parametrize("traffic", ["eval_runs", "organic_testers"])
def test_category_project_is_not_rewritten_by_traffic_segregation(traffic):
    category = TracingDecision(project="Okta_one_HR", enabled=True)
    assert _router().route_by_traffic(category, traffic) == category


@pytest.mark.parametrize("traffic", ["eval_runs", "organic_testers"])
def test_untraced_decision_is_never_turned_back_on(traffic):
    off = TracingDecision(project=None, enabled=False)
    assert _router().route_by_traffic(off, traffic) == off
