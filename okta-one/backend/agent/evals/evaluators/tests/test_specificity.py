"""Tests for specificity evaluator (mocked Bedrock)."""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from langsmith.schemas import Run, Example

from evals.evaluators.specificity import specificity
from evals.evaluators.llm_judge import GEvalResult

_NOW = datetime.now(timezone.utc)


def _make_run(outputs: dict) -> Run:
    return Run(id=str(uuid.uuid4()), name="mock", run_type="chain",
               start_time=_NOW, inputs={}, outputs=outputs)


def _make_example(outputs: dict, inputs: dict | None = None,
                  metadata: dict | None = None) -> Example:
    return Example(id=str(uuid.uuid4()), dataset_id=str(uuid.uuid4()),
                   inputs=inputs or {"messages": [{"role": "user", "content": "test"}]},
                   outputs=outputs, metadata=metadata)


class TestSpecificity:
    def test_skips_when_no_reference(self):
        r = specificity(_make_run({"final_answer": "answer"}), _make_example({}))
        assert r.score is None
        assert "skipping" in r.comment.lower()

    def test_skips_ambiguous_category(self):
        r = specificity(
            _make_run({"final_answer": "What can I help you with?"}),
            _make_example({"final_answer": "ref"}, metadata={"category": "ambiguous"}),
        )
        assert r.score is None
        assert "not applicable" in r.comment.lower()

    def test_skips_normal_talk_category(self):
        r = specificity(
            _make_run({"final_answer": "Hello!"}),
            _make_example({"final_answer": "ref"}, metadata={"category": "normal_talk"}),
        )
        assert r.score is None

    def test_empty_prediction(self):
        r = specificity(_make_run({"final_answer": ""}),
                       _make_example({"final_answer": "ref"}))
        assert r.score == 0.0

    @patch("evals.evaluators.specificity.SPECIFICITY_PROMPT")
    @patch("evals.evaluators.specificity._get_judge_llm")
    def test_high_specificity(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Very specific answer", score=5)

        r = specificity(
            _make_run({"final_answer": "Submit via Workday by April 30, max $500"}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 1.0

    @patch("evals.evaluators.specificity.SPECIFICITY_PROMPT")
    @patch("evals.evaluators.specificity._get_judge_llm")
    def test_low_specificity(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Very generic", score=1)

        r = specificity(
            _make_run({"final_answer": "Please check the portal."}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 0.0
