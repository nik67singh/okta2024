"""Unit tests for agent_core.services.status — thinking step accumulation & consolidation."""
import threading
from unittest.mock import patch, MagicMock

import pytest

from agent_core.services.status import (
    THINKING_MESSAGE_ID,
    _step_accumulators,
    _registry_lock,
    push_thinking_step,
    get_thinking_steps,
    get_all_thinking_steps,
    get_branch_message_ids,
    reset_thinking_steps,
    team_label,
)

# ── Helpers ──────────────────────────────────────────────────────────────────

FAKE_RUN_ID = "test-run-abc"


@pytest.fixture(autouse=True)
def _clean_accumulators():
    """Ensure a clean accumulator state for every test."""
    with _registry_lock:
        _step_accumulators.clear()
    yield
    with _registry_lock:
        _step_accumulators.clear()


@pytest.fixture(autouse=True)
def _mock_run_id():
    """Patch _get_run_id to return a deterministic value."""
    with patch("agent_core.services.status._get_run_id", return_value=FAKE_RUN_ID):
        yield


@pytest.fixture(autouse=True)
def _mock_push_ui():
    """Suppress push_ui_message so tests don't need a LangGraph stream context."""
    with patch("agent_core.services.status.push_ui_message", create=True):
        yield


# ── push_thinking_step ───────────────────────────────────────────────────────

class TestPushThinkingStep:
    def test_appends_to_default_message_id(self):
        push_thinking_step("setup", "starting")
        steps = get_thinking_steps(THINKING_MESSAGE_ID)
        assert len(steps) == 1
        assert steps[0]["node"] == "setup"
        assert steps[0]["text"] == "starting"

    def test_multiple_steps_accumulate(self):
        push_thinking_step("setup", "step 1")
        push_thinking_step("intent_check", "step 2")
        steps = get_thinking_steps(THINKING_MESSAGE_ID)
        assert len(steps) == 2

    def test_branch_specific_message_id(self):
        push_thinking_step("retrieval_executor", "fetching", message_id="agent-thinking-skill-a")
        # Default key should be empty
        assert get_thinking_steps(THINKING_MESSAGE_ID) == []
        # Branch key should have the step
        steps = get_thinking_steps("agent-thinking-skill-a")
        assert len(steps) == 1
        assert steps[0]["node"] == "retrieval_executor"

    def test_seq_not_exposed_in_get_thinking_steps(self):
        """get_thinking_steps returns raw accumulator entries (with _seq) — used internally."""
        push_thinking_step("setup", "s1")
        steps = get_thinking_steps(THINKING_MESSAGE_ID)
        # get_thinking_steps returns raw dicts — _seq IS present
        assert "_seq" in steps[0]


# ── get_all_thinking_steps ───────────────────────────────────────────────────

class TestGetAllThinkingSteps:
    def test_collects_across_all_message_ids(self):
        push_thinking_step("setup", "outer 1")
        push_thinking_step("retrieval_executor", "branch A", message_id="agent-thinking-a")
        push_thinking_step("retrieval_executor", "branch B", message_id="agent-thinking-b")
        push_thinking_step("reasoner_think", "outer 2")

        all_steps = get_all_thinking_steps()
        assert len(all_steps) == 4

    def test_chronological_order_across_branches(self):
        """Steps from different branches should appear in the order they were pushed."""
        push_thinking_step("setup", "outer 1")                                      # seq 0
        push_thinking_step("intent_check", "outer 2")                              # seq 1
        push_thinking_step("reasoner_think", "dispatching")                        # seq 2
        push_thinking_step("retrieval_executor", "branch A done", message_id="a")  # seq 3
        push_thinking_step("retrieval_executor", "branch B done", message_id="b")  # seq 4
        push_thinking_step("reasoner_think", "combining")                          # seq 5

        all_steps = get_all_thinking_steps()
        texts = [s["text"] for s in all_steps]
        assert texts == [
            "outer 1",
            "outer 2",
            "dispatching",
            "branch A done",
            "branch B done",
            "combining",
        ]

    def test_seq_stripped_from_output(self):
        push_thinking_step("setup", "s1")
        push_thinking_step("setup", "s2", message_id="branch")

        all_steps = get_all_thinking_steps()
        for step in all_steps:
            assert "_seq" not in step

    def test_only_returns_node_and_text(self):
        push_thinking_step("setup", "hello")
        all_steps = get_all_thinking_steps()
        assert set(all_steps[0].keys()) == {"node", "text"}

    def test_empty_when_no_steps(self):
        assert get_all_thinking_steps() == []


# ── get_branch_message_ids ───────────────────────────────────────────────────

class TestGetBranchMessageIds:
    def test_excludes_default_message_id(self):
        push_thinking_step("setup", "outer")
        push_thinking_step("retrieval_executor", "branch", message_id="agent-thinking-expense")

        ids = get_branch_message_ids()
        assert THINKING_MESSAGE_ID not in ids
        assert "agent-thinking-expense" in ids

    def test_returns_all_branch_ids(self):
        push_thinking_step("retrieval_executor", "a", message_id="agent-thinking-skill-a")
        push_thinking_step("retrieval_executor", "b", message_id="agent-thinking-skill-b")

        ids = get_branch_message_ids()
        assert set(ids) == {"agent-thinking-skill-a", "agent-thinking-skill-b"}

    def test_empty_when_only_default(self):
        push_thinking_step("setup", "outer")
        assert get_branch_message_ids() == []

    def test_empty_when_no_steps(self):
        assert get_branch_message_ids() == []


# ── reset_thinking_steps ─────────────────────────────────────────────────────

class TestResetThinkingSteps:
    def test_clears_all_keys_for_run(self):
        push_thinking_step("setup", "outer")
        push_thinking_step("retrieval_executor", "branch", message_id="agent-thinking-x")

        reset_thinking_steps()

        assert get_thinking_steps(THINKING_MESSAGE_ID) == []
        assert get_thinking_steps("agent-thinking-x") == []
        assert get_all_thinking_steps() == []
        assert get_branch_message_ids() == []

    def test_does_not_clear_other_runs(self):
        """Steps from a different run_id should not be affected."""
        push_thinking_step("setup", "this run")

        # Manually inject a step for a different run
        with _registry_lock:
            _step_accumulators["other-run:other-msg"] = [{"node": "x", "text": "y", "_seq": 999}]

        reset_thinking_steps()

        # Our run's steps should be gone
        assert get_thinking_steps(THINKING_MESSAGE_ID) == []
        # Other run's steps should survive
        with _registry_lock:
            assert "other-run:other-msg" in _step_accumulators


# ── team_label ───────────────────────────────────────────────────────────────

class TestTeamLabel:
    """The one place category → team-name mapping happens."""

    def test_appends_team_suffix(self):
        assert team_label("Finance") == "Finance team"

    def test_does_not_double_the_suffix(self):
        assert team_label("People team") == "People team"
        assert team_label("People Team") == "People Team"

    def test_strips_surrounding_whitespace(self):
        assert team_label("  Travel & expense  ") == "Travel & expense team"

    @pytest.mark.parametrize("value", [None, "", "   "])
    def test_missing_category_returns_empty_for_teamless_phrasing(self, value):
        # Callers must fall back to team-less copy — never the skill slug.
        assert team_label(value) == ""


# ── Integration scenario ─────────────────────────────────────────────────────

class TestEndToEndConsolidation:
    """Simulates the full multi-skill parallel execution flow."""

    def test_parallel_skill_steps_consolidate_chronologically(self):
        # Setup phase (outer graph)
        push_thinking_step("setup", "On it — let me find the right team for this.")
        push_thinking_step("setup", "All good — looking into it")

        # Intent check (outer graph)
        push_thinking_step("intent_check", "Covers Finance and IT Support")

        # Reasoner dispatches parallel skills (outer graph)
        push_thinking_step("reasoner_think", "Checking with Finance team, IT team…")

        # Parallel branch A (Finance) completes
        push_thinking_step("retrieval_executor", "Heard back from Finance team", message_id="agent-thinking-expense")

        # Parallel branch B (IT) completes
        push_thinking_step("retrieval_executor", "Heard back from IT team", message_id="agent-thinking-ask_bt")

        # Reasoner combines (outer graph, after fan-in)
        push_thinking_step("reasoner_think", "Putting together a comprehensive answer")

        # PostprocessNode would now call get_all_thinking_steps()
        all_steps = get_all_thinking_steps()

        # Verify: all 7 steps, in chronological order
        assert len(all_steps) == 7
        texts = [s["text"] for s in all_steps]
        assert texts == [
            "On it — let me find the right team for this.",
            "All good — looking into it",
            "Covers Finance and IT Support",
            "Checking with Finance team, IT team…",
            "Heard back from Finance team",
            "Heard back from IT team",
            "Putting together a comprehensive answer",
        ]

        # Verify: no _seq leaked to consumers
        for step in all_steps:
            assert "_seq" not in step
            assert set(step.keys()) == {"node", "text"}

        # Verify: branch IDs available for neutralization
        branch_ids = get_branch_message_ids()
        assert set(branch_ids) == {"agent-thinking-expense", "agent-thinking-ask_bt"}
