"""Tests for memory_quality evaluator (context_retention)."""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from langsmith.schemas import Run, Example

from evals.evaluators.memory_quality import context_retention
from evals.evaluators.llm_judge import GEvalResult

_NOW = datetime.now(timezone.utc)


def _make_run(outputs: dict) -> Run:
    return Run(id=str(uuid.uuid4()), name="mock", run_type="chain",
               start_time=_NOW, inputs={}, outputs=outputs)


def _make_example(outputs: dict, inputs: dict | None = None) -> Example:
    return Example(id=str(uuid.uuid4()), dataset_id=str(uuid.uuid4()),
                   inputs=inputs or {"messages": [{"role": "user", "content": "test"}]},
                   outputs=outputs)


class TestContextRetention:
    def test_skips_when_no_reference(self):
        r = context_retention(
            _make_run({"final_answer": "answer"}),
            _make_example({}),
        )
        assert r.score is None
        assert "skipping" in r.comment.lower()

    def test_skips_single_turn(self):
        r = context_retention(
            _make_run({"final_answer": "answer"}),
            _make_example(
                {"final_answer": "ref"},
                {"messages": [{"role": "user", "content": "one question"}]},
            ),
        )
        assert r.score is None
        assert "single-turn" in r.comment.lower()

    def test_empty_prediction(self):
        r = context_retention(
            _make_run({"final_answer": ""}),
            _make_example(
                {"final_answer": "ref"},
                {"messages": [
                    {"role": "user", "content": "first question"},
                    {"role": "assistant", "content": "first answer"},
                    {"role": "user", "content": "follow up"},
                ]},
            ),
        )
        assert r.score == 0.0

    @patch("evals.evaluators.memory_quality.CONTEXT_RETENTION_PROMPT")
    @patch("evals.evaluators.memory_quality._get_judge_llm")
    def test_good_retention(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Builds on prior context", score=5)

        r = context_retention(
            _make_run({"final_answer": "Building on your earlier question about expenses..."}),
            _make_example(
                {"final_answer": "ref"},
                {"messages": [
                    {"role": "user", "content": "What is the expense policy?"},
                    {"role": "assistant", "content": "The policy allows..."},
                    {"role": "user", "content": "What about international travel?"},
                ]},
            ),
        )
        assert r.score == 1.0
