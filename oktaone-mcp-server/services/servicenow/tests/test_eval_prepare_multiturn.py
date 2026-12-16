import json
import pytest

from app.discovery import FormOption
from app.tools.prepare_case import MissingField, PrepareResult
from evals.eval_prepare_multiturn import (
    Scenario,
    ScenarioResult,
    Turn,
    _handoff_block,
    _load_scenarios,
    run_scenario,
)

_VALID = [
    {
        "scenario": "address change (happy path)",
        "initial_message": "I need to update my home address",
        "user_context": {"full_name": "Jane Doe"},
        "form_id": None,
        "turns": [
            {"expect": "needs_info", "answers": {"home_address": "123 Main St"}},
            {"expect": "ready_to_submit"},
        ],
    }
]


def _write(tmp_path, payload):
    p = tmp_path / "scenarios.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    return p


def test_load_valid_scenarios(tmp_path):
    scenarios = _load_scenarios(_write(tmp_path, _VALID))
    assert len(scenarios) == 1
    s = scenarios[0]
    assert isinstance(s, Scenario)
    assert s.scenario == "address change (happy path)"
    assert s.initial_message == "I need to update my home address"
    assert s.user_context == {"full_name": "Jane Doe"}
    assert s.form_id is None
    assert len(s.turns) == 2
    assert isinstance(s.turns[0], Turn)
    assert s.turns[0].expect == "needs_info"
    assert s.turns[0].answers == {"home_address": "123 Main St"}
    assert s.turns[0].pick is None
    assert s.turns[1].expect == "ready_to_submit"
    assert s.turns[1].answers == {}


def test_missing_required_key_raises(tmp_path):
    bad = [{"scenario": "x", "turns": [{"expect": "no_match"}]}]  # no initial_message
    with pytest.raises(ValueError, match="initial_message"):
        _load_scenarios(_write(tmp_path, bad))


def test_invalid_expect_raises(tmp_path):
    bad = [{
        "scenario": "x", "initial_message": "m",
        "turns": [{"expect": "bogus"}],
    }]
    with pytest.raises(ValueError, match="invalid expect"):
        _load_scenarios(_write(tmp_path, bad))


def test_no_turns_raises(tmp_path):
    bad = [{"scenario": "x", "initial_message": "m", "turns": []}]
    with pytest.raises(ValueError, match="at least one turn"):
        _load_scenarios(_write(tmp_path, bad))


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        _load_scenarios(tmp_path / "nope.json")


class FakeTool:
    """Returns a scripted PrepareResult per call, ignoring inputs but recording them."""
    def __init__(self, results):
        self._results = list(results)
        self.calls = []

    def prepare_hr_case(self, user_message, user_context, form_id=None, collected_data=None):
        self.calls.append({
            "user_message": user_message, "user_context": user_context,
            "form_id": form_id, "collected_data": dict(collected_data or {}),
        })
        return self._results.pop(0)


def test_happy_path_two_turns_reaches_ready():
    tool = FakeTool([
        PrepareResult(status="needs_info", form_id="F1", form_name="Address Change",
                      collected_data={},
                      missing_fields=[MissingField(name="home_address", label="Home Address",
                                                   normalized_type="string", question="What is the Home Address?")]),
        PrepareResult(status="ready_to_submit", form_id="F1", form_name="Address Change",
                      collected_data={"home_address": "123 Main St"},
                      summary=[{"label": "Home Address", "value": "123 Main St"}]),
    ])
    scenario = Scenario(
        scenario="addr", initial_message="update my address",
        turns=[Turn(expect="needs_info", answers={"home_address": "123 Main St"}),
               Turn(expect="ready_to_submit")],
    )
    res = run_scenario(tool, scenario, max_turns=6)

    assert isinstance(res, ScenarioResult)
    assert res.final_status == "ready_to_submit"
    assert res.passed is True
    assert len(res.turns) == 2
    assert res.turns[0].status == "needs_info" and res.turns[0].expect_ok is True
    assert res.turns[1].status == "ready_to_submit" and res.turns[1].expect_ok is True
    assert tool.calls[1]["collected_data"] == {"home_address": "123 Main St"}
    assert tool.calls[1]["form_id"] == "F1"
    assert res.final_collected_data == {"home_address": "123 Main St"}
    assert res.final_form_id == "F1"


def test_clarification_then_pick_then_ready():
    tool = FakeTool([
        PrepareResult(status="needs_clarification",
                      options=[FormOption(form_id="F1", form_name="Pay Issue"),
                               FormOption(form_id="F2", form_name="Time Off")],
                      clarifying_question="Which one?"),
        PrepareResult(status="ready_to_submit", form_id="F2", form_name="Time Off",
                      collected_data={"start": "2026-07-01"},
                      summary=[{"label": "Start", "value": "2026-07-01"}]),
    ])
    scenario = Scenario(
        scenario="ambiguous", initial_message="pay and time off",
        turns=[Turn(expect="needs_clarification", pick="F2"),
               Turn(expect="ready_to_submit")],
    )
    res = run_scenario(tool, scenario, max_turns=6)
    assert res.final_status == "ready_to_submit"
    assert res.passed is True
    assert tool.calls[1]["form_id"] == "F2"


def test_no_match_is_terminal_pass():
    tool = FakeTool([
        PrepareResult(status="no_match", message="no form", suggestions=["General Inquiry"]),
    ])
    scenario = Scenario(scenario="adv", initial_message="weather?",
                        turns=[Turn(expect="no_match")])
    res = run_scenario(tool, scenario, max_turns=6)
    assert res.final_status == "no_match"
    assert res.passed is True
    assert len(res.turns) == 1


def test_expect_mismatch_marks_turn_but_continues():
    tool = FakeTool([
        PrepareResult(status="ready_to_submit", form_id="F1", form_name="X",
                      collected_data={}, summary=[]),
    ])
    scenario = Scenario(scenario="s", initial_message="m",
                        turns=[Turn(expect="needs_info", answers={"a": "b"})])
    res = run_scenario(tool, scenario, max_turns=6)
    assert res.turns[0].expect_ok is False
    assert res.passed is False


def test_error_during_call_marks_errored():
    class Boom:
        def prepare_hr_case(self, *a, **k):
            raise RuntimeError("bedrock down")
    scenario = Scenario(scenario="s", initial_message="m", turns=[Turn(expect="needs_info")])
    res = run_scenario(Boom(), scenario, max_turns=6)
    assert res.errored is True
    assert res.passed is False
    assert "bedrock down" in res.error


def test_handoff_block_renders_pretty_json_payload():
    text = _handoff_block("0d86f19497393110137e7c47f053af72",
                           {"home_address": "123 Main St", "effective_date": "2026-07-01"})
    assert "submit_hr_case(" in text
    assert "0d86f19497393110137e7c47f053af72" in text
    assert '"home_address": "123 Main St"' in text
    assert '"effective_date": "2026-07-01"' in text
