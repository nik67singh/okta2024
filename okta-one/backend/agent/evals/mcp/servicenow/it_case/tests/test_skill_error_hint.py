"""Tests for ``grading.skill_error_hint``.

Read only when the driver has concluded the graph is stuck (empty answer, no
pending interrupt), to name a probable cause in the ERROR text instead of
sending the operator to the trace.

Nothing branches on the result, so the contract is narrow: never raise on
whatever shape state happens to be in, and return None rather than a misleading
string when there is nothing to say.
"""
from __future__ import annotations

from evals.mcp.servicenow.it_case.src.core.grading import skill_error_hint


class TestNoSignal:
    def test_empty_state_is_none(self):
        assert skill_error_hint({}) is None

    def test_healthy_state_is_none(self):
        state = {
            "skill_status": "",
            "consecutive_errors": 0,
            "guardrail_status": "ok",
            "last_turn_tool_calls": [
                {"name": "prepare_it_case", "status": "success"},
            ],
        }
        assert skill_error_hint(state) is None

    def test_passing_guardrail_is_not_reported(self):
        for ok in ("ok", "OK", "pass", "passed"):
            assert skill_error_hint({"guardrail_status": ok}) is None


class TestSignals:
    def test_reports_skill_status(self):
        assert "skill_status=error" in skill_error_hint({"skill_status": "error"})

    def test_reports_consecutive_errors(self):
        assert "consecutive_errors=3" in skill_error_hint({"consecutive_errors": 3})

    def test_reports_a_failing_guardrail(self):
        hint = skill_error_hint({"guardrail_status": "blocked"})
        assert "guardrail_status=blocked" in hint

    def test_reports_any_errored_tool_not_only_prepare(self):
        """The whole point: a *different* tool failing is what
        extract_prepare_error_text cannot see, and is what stalled real rows."""
        state = {"last_turn_tool_calls": [
            {"name": "create_incident", "status": "error", "error": "403 Forbidden"},
        ]}
        hint = skill_error_hint(state)
        assert "create_incident errored" in hint
        assert "403 Forbidden" in hint

    def test_unnamed_errored_tool_still_reported(self):
        hint = skill_error_hint({"last_turn_tool_calls": [{"status": "error"}]})
        assert "unknown tool errored" in hint

    def test_combines_multiple_signals(self):
        state = {
            "skill_status": "error",
            "consecutive_errors": 2,
            "last_turn_tool_calls": [{"name": "get_incident", "status": "error"}],
        }
        hint = skill_error_hint(state)
        for expected in ("skill_status=error", "consecutive_errors=2",
                         "get_incident errored"):
            assert expected in hint


class TestRobustness:
    """State shape is not guaranteed; a diagnostic must never break a row."""

    def test_tolerates_wrong_types_throughout(self):
        for state in (
            {"skill_status": 123},
            {"consecutive_errors": "many"},
            {"guardrail_status": []},
            {"last_turn_tool_calls": "not a list"},
            {"last_turn_tool_calls": [None, "str", 42]},
            {"last_turn_tool_calls": [{"name": None, "status": "error"}]},
        ):
            skill_error_hint(state)  # must not raise

    def test_respects_the_length_limit(self):
        state = {"skill_status": "e" * 500, "consecutive_errors": 9}
        assert len(skill_error_hint(state, limit=80)) <= 80

    def test_truncates_a_long_tool_error(self):
        state = {"last_turn_tool_calls": [
            {"name": "prepare_it_case", "status": "error", "error": "x" * 400},
        ]}
        assert len(skill_error_hint(state)) <= 300

    def test_collapses_whitespace_in_tool_errors(self):
        state = {"last_turn_tool_calls": [
            {"name": "t", "status": "error", "error": "line one\n\n   line two"},
        ]}
        assert "line one line two" in skill_error_hint(state)
