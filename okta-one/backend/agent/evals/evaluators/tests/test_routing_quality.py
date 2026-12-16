"""Tests for routing_quality evaluator (clarification_check — G-Eval)."""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from langsmith.schemas import Run, Example

from evals.evaluators.routing_quality import clarification_check
from evals.evaluators.llm_judge import GEvalResult

_NOW = datetime.now(timezone.utc)


def _make_run(outputs: dict) -> Run:
    return Run(id=str(uuid.uuid4()), name="mock", run_type="chain",
               start_time=_NOW, inputs={}, outputs=outputs)


def _make_example(outputs: dict, metadata: dict | None = None,
                  inputs: dict | None = None) -> Example:
    return Example(id=str(uuid.uuid4()), dataset_id=str(uuid.uuid4()),
                   inputs=inputs or {"messages": [{"role": "user", "content": "I need help"}]},
                   outputs=outputs, metadata=metadata)


class TestClarificationCheck:
    def test_skips_non_ambiguous_example(self):
        r = clarification_check(
            _make_run({"final_answer": "answer"}),
            _make_example({"expected_skill": "EXPENSE"}, metadata={"category": "retrieval"}),
        )
        assert r.score is None

    def test_empty_prediction(self):
        r = clarification_check(
            _make_run({"final_answer": "", "router_result": None}),
            _make_example(
                {"expected_skill": "ask_clarifying_question"},
                metadata={"category": "ambiguous"},
            ),
        )
        assert r.score == 0.0

    def test_routed_to_skill_scores_zero(self):
        r = clarification_check(
            _make_run({
                "final_answer": "Here's the expense policy...",
                "router_result": {"skill_name": "EXPENSE"},
            }),
            _make_example(
                {"expected_skill": "ask_clarifying_question"},
                metadata={"category": "ambiguous"},
            ),
        )
        assert r.score == 0.0
        assert "EXPENSE" in r.comment

    @patch("evals.evaluators.routing_quality.CLARIFICATION_PROMPT")
    @patch("evals.evaluators.routing_quality._get_judge_llm")
    def test_good_clarification(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Agent asks what area user needs help with", score=5)

        r = clarification_check(
            _make_run({
                "final_answer": "What can I assist you with today?",
                "router_result": None,
            }),
            _make_example(
                {"expected_skill": "ask_clarifying_question"},
                metadata={"category": "ambiguous"},
            ),
        )
        assert r.score == 1.0

    @patch("evals.evaluators.routing_quality.CLARIFICATION_PROMPT")
    @patch("evals.evaluators.routing_quality._get_judge_llm")
    def test_weak_clarification(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Response is vague, doesn't really ask", score=2)

        r = clarification_check(
            _make_run({
                "final_answer": "Sure, I can help you with that.",
                "router_result": None,
            }),
            _make_example(
                {"expected_skill": "ask_clarifying_question"},
                metadata={"category": "ambiguous"},
            ),
        )
        assert r.score == 0.25  # (2-1)/4

    def test_activates_on_category_alone(self):
        """Runs when category=ambiguous even without expected_skill."""
        r = clarification_check(
            _make_run({
                "final_answer": "",
                "router_result": None,
            }),
            _make_example({}, metadata={"category": "ambiguous"}),
        )
        assert r.score == 0.0  # empty prediction
