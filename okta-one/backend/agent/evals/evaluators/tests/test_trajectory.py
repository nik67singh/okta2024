"""Tests for trajectory evaluators.

These tests use mock Run/Example objects — no LangSmith API calls needed.
The LangSmith client calls in trajectory.py are patched where needed.
"""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock

from langsmith.schemas import Run, Example
from evals.evaluators.trajectory import (
    _get_run_nodes,
    _get_run_tool_calls,
    _fetch_child_runs,
    _child_run_cache,
    routing_match,
    node_sequence,
    step_count,
    tool_call_presence,
    trajectory_score,
)

_NOW = datetime.now(timezone.utc)


def _make_run(outputs: dict, child_runs: list | None = None) -> Run:
    run = Run(
        id=str(uuid.uuid4()), name="mock", run_type="chain",
        start_time=_NOW, inputs={}, outputs=outputs,
    )
    run.child_runs = child_runs or []
    return run


def _make_example(outputs: dict) -> Example:
    return Example(
        id=str(uuid.uuid4()),
        dataset_id=str(uuid.uuid4()),
        inputs={"messages": [{"role": "user", "content": "test"}]},
        outputs=outputs,
    )


def _make_child_run(name: str, run_type: str = "chain", outputs: dict | None = None):
    run = MagicMock()
    run.name = name
    run.run_type = run_type
    run.outputs = outputs or {}
    run.child_runs = []
    return run


# ── routing_match ────────────────────────────────────────────────────────────

class TestRoutingMatch:
    def test_correct_routing_from_outputs(self):
        r = routing_match(
            _make_run({"router_result": {"skill_name": "EXPENSE"}}),
            _make_example({"expected_skill": "EXPENSE"}),
        )
        assert r.score == 1.0

    def test_case_insensitive(self):
        r = routing_match(
            _make_run({"router_result": {"skill_name": "expense"}}),
            _make_example({"expected_skill": "EXPENSE"}),
        )
        assert r.score == 1.0

    def test_wrong_routing(self):
        r = routing_match(
            _make_run({"router_result": {"skill_name": "POPS"}}),
            _make_example({"expected_skill": "EXPENSE"}),
        )
        assert r.score == 0.0
        assert "Expected EXPENSE" in r.comment

    def test_routing_from_child_run(self):
        """When router_result is not in top-level outputs, check child runs."""
        intent_child = _make_child_run(
            "intent_check",
            outputs={"router_result": {"skill_name": "NEXUS"}},
        )
        r = routing_match(
            _make_run({}, child_runs=[intent_child]),
            _make_example({"expected_skill": "NEXUS"}),
        )
        assert r.score == 1.0

    def test_skips_when_no_expected_skill(self):
        r = routing_match(
            _make_run({"router_result": {"skill_name": "EXPENSE"}}),
            _make_example({"final_answer": "some answer"}),
        )
        assert r.score is None

    @patch("evals.evaluators.trajectory._fetch_child_runs", return_value=[])
    def test_no_routing_info(self, mock_fetch):
        r = routing_match(
            _make_run({}),
            _make_example({"expected_skill": "EXPENSE"}),
        )
        assert r.score == 0.0


# ── node_sequence ────────────────────────────────────────────────────────────

class TestNodeSequence:
    def test_full_match(self):
        children = [
            _make_child_run("setup"),
            _make_child_run("intent_check"),
            _make_child_run("postprocess"),
        ]
        r = node_sequence(
            _make_run({}, child_runs=children),
            _make_example({"expected_nodes": ["setup", "intent_check", "postprocess"]}),
        )
        assert r.score == 1.0

    def test_subsequence_match(self):
        children = [
            _make_child_run("setup"),
            _make_child_run("summarize"),
            _make_child_run("intent_check"),
            _make_child_run("load_skill"),
            _make_child_run("postprocess"),
        ]
        r = node_sequence(
            _make_run({}, child_runs=children),
            _make_example({"expected_nodes": ["setup", "intent_check", "postprocess"]}),
        )
        assert r.score == 1.0

    def test_partial_match(self):
        children = [_make_child_run("setup"), _make_child_run("postprocess")]
        r = node_sequence(
            _make_run({}, child_runs=children),
            _make_example({"expected_nodes": ["setup", "intent_check", "postprocess"]}),
        )
        # Subsequence: setup matches at 0, intent_check not found (postprocess!=intent_check),
        # then postprocess can't be found after exhausting the list → 1 of 3
        assert abs(r.score - 1 / 3) < 0.01

    def test_no_match(self):
        children = [_make_child_run("unrelated")]
        r = node_sequence(
            _make_run({}, child_runs=children),
            _make_example({"expected_nodes": ["setup", "intent_check"]}),
        )
        assert r.score == 0.0

    def test_skips_when_no_expected_nodes(self):
        r = node_sequence(
            _make_run({}),
            _make_example({"final_answer": "answer"}),
        )
        assert r.score is None

    @patch("evals.evaluators.trajectory._fetch_child_runs", return_value=[])
    def test_empty_child_runs(self, mock_fetch):
        r = node_sequence(
            _make_run({}),
            _make_example({"expected_nodes": ["setup"]}),
        )
        assert r.score == 0.0


# ── step_count ───────────────────────────────────────────────────────────────

class TestStepCount:
    def test_within_budget(self):
        r = step_count(
            _make_run({"iteration_count": 3}),
            _make_example({"max_steps": 10}),
        )
        assert r.score == 1.0

    def test_at_budget(self):
        r = step_count(
            _make_run({"iteration_count": 10}),
            _make_example({"max_steps": 10}),
        )
        assert r.score == 1.0

    def test_over_budget(self):
        r = step_count(
            _make_run({"iteration_count": 20}),
            _make_example({"max_steps": 10}),
        )
        assert r.score == 0.5

    def test_skips_when_no_max_steps(self):
        r = step_count(
            _make_run({"iteration_count": 5}),
            _make_example({"final_answer": "answer"}),
        )
        assert r.score is None


# ── trajectory_score ─────────────────────────────────────────────────────────

class TestTrajectoryScore:
    def test_all_perfect(self):
        children = [_make_child_run("setup"), _make_child_run("postprocess")]
        r = trajectory_score(
            _make_run(
                {"router_result": {"skill_name": "EXPENSE"}, "iteration_count": 2},
                child_runs=children,
            ),
            _make_example({
                "expected_skill": "EXPENSE",
                "expected_nodes": ["setup", "postprocess"],
                "max_steps": 10,
            }),
        )
        assert r.score == 1.0

    def test_skips_on_output_quality_dataset(self):
        r = trajectory_score(
            _make_run({"final_answer": "answer"}),
            _make_example({"final_answer": "reference"}),
        )
        assert r.score is None

    def test_includes_tool_component(self):
        """trajectory_score includes tool_call_presence when expected_tools present."""
        children = [_make_child_run("setup"), _make_child_run("postprocess")]
        r = trajectory_score(
            _make_run(
                {"router_result": {"skill_name": "EXPENSE"}, "iteration_count": 2},
                child_runs=children,
            ),
            _make_example({
                "expected_skill": "EXPENSE",
                "expected_nodes": ["setup", "postprocess"],
                "expected_tools": [],  # no tools expected, none called → 1.0
                "max_steps": 10,
            }),
        )
        assert r.score is not None
        assert "tools=" in r.comment


# ── _get_run_nodes (recursive) ──────────────────────────────────────────────

class TestGetRunNodesRecursive:
    def test_flat_nodes_no_skill_execution(self):
        """No skill_execution → no recursion, just outer nodes."""
        children = [
            _make_child_run("setup"),
            _make_child_run("intent_check"),
            _make_child_run("fallback"),
            _make_child_run("postprocess"),
        ]
        run = _make_run({}, child_runs=children)
        nodes = _get_run_nodes(run)
        assert nodes == ["setup", "intent_check", "fallback", "postprocess"]

    def test_skill_execution_expands_inner_nodes(self):
        """skill_execution child triggers recursive fetch of inner nodes."""
        inner_children = (
            _make_child_run("load_skill"),
            _make_child_run("retrieval_executor"),
            _make_child_run("model_node"),
            _make_child_run("collect_result"),
        )
        se_child = _make_child_run("skill_execution")
        se_child.id = str(uuid.uuid4())

        children = [
            _make_child_run("setup"),
            _make_child_run("intent_check"),
            se_child,
            _make_child_run("postprocess"),
        ]
        run = _make_run({}, child_runs=children)

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = inner_children
            nodes = _get_run_nodes(run)

        assert nodes == [
            "setup", "intent_check", "skill_execution",
            "load_skill", "retrieval_executor", "model_node", "collect_result",
            "postprocess",
        ]
        mock_fetch.assert_called_once_with(se_child.id, trace_id=run.trace_id)

    def test_skill_execution_kept_in_list(self):
        """skill_execution stays in the list for backward compat with old templates."""
        se_child = _make_child_run("skill_execution")
        se_child.id = str(uuid.uuid4())
        children = [se_child, _make_child_run("postprocess")]
        run = _make_run({}, child_runs=children)

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = (_make_child_run("load_skill"),)
            nodes = _get_run_nodes(run)

        assert "skill_execution" in nodes
        assert "load_skill" in nodes

    def test_fallback_path_no_recursion(self):
        """Fallback path has no skill_execution → no inner fetch."""
        children = [
            _make_child_run("setup"),
            _make_child_run("fallback"),
            _make_child_run("postprocess"),
        ]
        run = _make_run({}, child_runs=children)

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            nodes = _get_run_nodes(run)

        mock_fetch.assert_not_called()
        assert nodes == ["setup", "fallback", "postprocess"]

    @patch("evals.evaluators.trajectory._fetch_child_runs")
    def test_api_fetch_fallback_when_no_child_runs(self, mock_fetch):
        """When run.child_runs is empty, fetches from API."""
        mock_fetch.return_value = (
            _make_child_run("setup"),
            _make_child_run("postprocess"),
        )
        run = _make_run({})
        nodes = _get_run_nodes(run)
        assert nodes == ["setup", "postprocess"]
        mock_fetch.assert_called_once_with(str(run.id), trace_id=run.trace_id)

    def test_no_inner_expansion_when_skill_execution_has_no_id(self):
        """If skill_execution child has no id attr, skip inner expansion."""
        se_child = _make_child_run("skill_execution")
        # MagicMock auto-creates .id, so explicitly set to None
        se_child.id = None
        children = [se_child, _make_child_run("postprocess")]
        run = _make_run({}, child_runs=children)

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            nodes = _get_run_nodes(run)

        mock_fetch.assert_not_called()
        assert nodes == ["skill_execution", "postprocess"]


# ── _get_run_tool_calls ─────────────────────────────────────────────────────

class TestGetRunToolCalls:
    def test_tool_calls_from_inner_subgraph(self):
        """Tools in inner subgraph are found via recursive fetch."""
        inner_children = (
            _make_child_run("load_skill"),
            _make_child_run("KendraAdvancedRAGQuery", run_type="tool"),
            _make_child_run("model_node"),
        )
        se_child = _make_child_run("skill_execution")
        se_child.id = str(uuid.uuid4())
        children = [se_child]
        run = _make_run({}, child_runs=children)

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = inner_children
            tools = _get_run_tool_calls(run)

        assert tools == ["KendraAdvancedRAGQuery"]

    def test_no_tool_calls(self):
        """No tool-type runs → empty list."""
        children = [_make_child_run("setup"), _make_child_run("postprocess")]
        run = _make_run({}, child_runs=children)
        tools = _get_run_tool_calls(run)
        assert tools == []


# ── tool_call_presence ──────────────────────────────────────────────────────

class TestToolCallPresence:
    def test_all_expected_tools_present(self):
        """All expected tools called → score=1.0."""
        inner_children = (_make_child_run("KendraAdvancedRAGQuery", run_type="tool"),)
        se_child = _make_child_run("skill_execution")
        se_child.id = str(uuid.uuid4())
        run = _make_run({}, child_runs=[se_child])

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = inner_children
            r = tool_call_presence(
                run, _make_example({"expected_tools": ["KendraAdvancedRAGQuery"]}),
            )

        assert r.score == 1.0

    def test_no_expected_tools_field(self):
        """No expected_tools in dataset → skip (backward compat)."""
        r = tool_call_presence(
            _make_run({}),
            _make_example({"expected_skill": "EXPENSE"}),
        )
        assert r.score is None

    def test_empty_expected_tools_none_called(self):
        """Both empty → 1.0 (correct for non-tool paths)."""
        children = [_make_child_run("setup"), _make_child_run("fallback")]
        r = tool_call_presence(
            _make_run({}, child_runs=children),
            _make_example({"expected_tools": []}),
        )
        assert r.score == 1.0

    def test_missing_tool(self):
        """Expected tool not called → recall < 1."""
        children = [_make_child_run("setup")]
        r = tool_call_presence(
            _make_run({}, child_runs=children),
            _make_example({"expected_tools": ["KendraAdvancedRAGQuery"]}),
        )
        assert r.score == 0.0
        assert "missing=" in r.comment

    def test_extra_tool(self):
        """Unexpected tool called → precision < 1."""
        inner_children = (
            _make_child_run("KendraAdvancedRAGQuery", run_type="tool"),
            _make_child_run("unexpected_tool", run_type="tool"),
        )
        se_child = _make_child_run("skill_execution")
        se_child.id = str(uuid.uuid4())
        run = _make_run({}, child_runs=[se_child])

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = inner_children
            r = tool_call_presence(
                run, _make_example({"expected_tools": ["KendraAdvancedRAGQuery"]}),
            )

        # precision=1/2, recall=1/1, F1=2*(0.5*1)/(0.5+1) ≈ 0.6667
        assert 0.66 < r.score < 0.67
        assert "extra=" in r.comment

    def test_no_tools_expected_but_tool_called(self):
        """No tools expected but one called → precision=0, F1=0."""
        inner_children = (_make_child_run("KendraAdvancedRAGQuery", run_type="tool"),)
        se_child = _make_child_run("skill_execution")
        se_child.id = str(uuid.uuid4())
        run = _make_run({}, child_runs=[se_child])

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = inner_children
            r = tool_call_presence(
                run, _make_example({"expected_tools": []}),
            )

        assert r.score == 0.0


# ── Cross-project trace_id fetch (remote mode) ─────────────────────────────

class TestTraceIdFetch:
    """Verify that trace_id is passed to _fetch_child_runs for cross-project queries."""

    def setup_method(self):
        """Clear the child run cache before each test."""
        _child_run_cache.clear()

    def test_get_run_nodes_passes_trace_id(self):
        """When run has trace_id, _fetch_child_runs receives it."""
        run = _make_run({})
        run.trace_id = "trace-abc-123"

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = (
                _make_child_run("setup"),
                _make_child_run("postprocess"),
            )
            nodes = _get_run_nodes(run)

        mock_fetch.assert_called_once_with(str(run.id), trace_id="trace-abc-123")
        assert nodes == ["setup", "postprocess"]

    def test_default_trace_id_equals_run_id(self):
        """Run objects have trace_id == run.id by default; this gets passed through."""
        run = _make_run({})
        # LangSmith Run schema sets trace_id = run.id for root runs

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = (
                _make_child_run("setup"),
                _make_child_run("postprocess"),
            )
            nodes = _get_run_nodes(run)

        mock_fetch.assert_called_once_with(str(run.id), trace_id=run.trace_id)
        assert nodes == ["setup", "postprocess"]

    def test_get_run_tool_calls_passes_trace_id(self):
        """_get_run_tool_calls passes trace_id for cross-project tool discovery."""
        inner_children = (
            _make_child_run("KendraAdvancedRAGQuery", run_type="tool"),
        )
        se_child = _make_child_run("skill_execution")
        se_child.id = str(uuid.uuid4())
        run = _make_run({}, child_runs=[se_child])
        run.trace_id = "trace-xyz-456"

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = inner_children
            tools = _get_run_tool_calls(run)

        # Called for skill_execution inner fetch with trace_id
        mock_fetch.assert_called_once_with(str(se_child.id), trace_id="trace-xyz-456")
        assert tools == ["KendraAdvancedRAGQuery"]

    def test_trajectory_nodes_from_outputs_fast_path(self):
        """_get_run_nodes returns _trajectory_nodes from outputs without API calls."""
        streamed_nodes = [
            "setup", "summarize", "followup_check", "intent_check",
            "load_skill", "retrieval_executor", "collect_result",
            "skill_execution", "postprocess",
        ]
        run = _make_run({"_trajectory_nodes": streamed_nodes})

        # Should NOT call _fetch_child_runs at all
        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            nodes = _get_run_nodes(run)

        mock_fetch.assert_not_called()
        assert nodes == streamed_nodes

    def test_node_sequence_with_trajectory_nodes(self):
        """node_sequence evaluator works with _trajectory_nodes from remote streaming."""
        streamed_nodes = [
            "setup", "summarize", "followup_check", "intent_check",
            "load_skill", "retrieval_executor", "collect_result",
            "skill_execution", "postprocess",
        ]
        run = _make_run({"_trajectory_nodes": streamed_nodes})
        example = _make_example({
            "expected_nodes": [
                "setup", "summarize", "followup_check", "intent_check",
                "load_skill", "retrieval_executor", "collect_result",
                "skill_execution", "postprocess",
            ],
        })
        r = node_sequence(run, example)
        assert r.score == 1.0

    def test_routing_match_uses_trace_id_for_child_scan(self):
        """routing_match passes trace_id when scanning child runs."""
        intent_child = _make_child_run(
            "intent_check",
            outputs={"router_result": {"skill_name": "EXPENSE"}},
        )
        run = _make_run({})
        run.trace_id = "trace-routing-789"

        with patch("evals.evaluators.trajectory._fetch_child_runs") as mock_fetch:
            mock_fetch.return_value = (intent_child,)
            r = routing_match(
                run, _make_example({"expected_skill": "EXPENSE"}),
            )

        mock_fetch.assert_called_once_with(str(run.id), trace_id="trace-routing-789")
        assert r.score == 1.0
