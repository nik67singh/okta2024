"""Tests for G-Eval LLM-judge evaluators (mocked Bedrock calls)."""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from langsmith.schemas import Run, Example

from evals.evaluators.llm_judge import (
    _extract_qa,
    _geval_score_to_normalized,
    correctness,
    hallucination,
    relevance,
    GEvalResult,
)

_NOW = datetime.now(timezone.utc)


def _make_run(outputs: dict, inputs: dict | None = None) -> Run:
    return Run(
        id=str(uuid.uuid4()), name="mock", run_type="chain",
        start_time=_NOW, inputs=inputs or {}, outputs=outputs,
    )


def _make_example(outputs: dict, inputs: dict | None = None) -> Example:
    return Example(
        id=str(uuid.uuid4()),
        dataset_id=str(uuid.uuid4()),
        inputs=inputs or {"messages": [{"role": "user", "content": "What is PTO?"}]},
        outputs=outputs,
    )


# ── _extract_qa tests ────────────────────────────────────────────────────────

class TestExtractQA:
    def test_returns_none_when_no_final_answer(self):
        result = _extract_qa(
            _make_run({"final_answer": "answer"}),
            _make_example({}),  # no final_answer in outputs
        )
        assert result is None

    def test_extracts_question_prediction_reference(self):
        result = _extract_qa(
            _make_run({"final_answer": "predicted answer"}),
            _make_example(
                {"final_answer": "reference answer"},
                {"messages": [{"role": "user", "content": "How do I reset password?"}]},
            ),
        )
        assert result is not None
        question, prediction, reference = result
        assert question == "How do I reset password?"
        assert prediction == "predicted answer"
        assert reference == "reference answer"

    def test_empty_prediction_defaults_to_empty_string(self):
        result = _extract_qa(
            _make_run({}),  # no final_answer key
            _make_example({"final_answer": "reference"}),
        )
        assert result is not None
        _, prediction, _ = result
        assert prediction == ""

    def test_empty_messages_gives_empty_question(self):
        result = _extract_qa(
            _make_run({"final_answer": "answer"}),
            _make_example({"final_answer": "ref"}, {"messages": []}),
        )
        assert result is not None
        question, _, _ = result
        assert question == ""


# ── _geval_score_to_normalized tests ──────────────────────────────────────────

class TestGEvalScoreNormalization:
    def test_score_1_maps_to_0(self):
        assert _geval_score_to_normalized(1) == 0.0

    def test_score_5_maps_to_1(self):
        assert _geval_score_to_normalized(5) == 1.0

    def test_score_3_maps_to_half(self):
        assert _geval_score_to_normalized(3) == 0.5

    def test_score_2_maps_to_quarter(self):
        assert _geval_score_to_normalized(2) == 0.25

    def test_score_4_maps_to_three_quarters(self):
        assert _geval_score_to_normalized(4) == 0.75


# ── Public evaluators: skip behavior ─────────────────────────────────────────

class TestSkipBehavior:
    """All three G-Eval evaluators should skip when no final_answer in dataset."""

    def test_correctness_skips(self):
        r = correctness(
            _make_run({"final_answer": "answer"}),
            _make_example({}),
        )
        assert r.score is None
        assert "skipping" in r.comment.lower()

    def test_hallucination_skips(self):
        r = hallucination(
            _make_run({"final_answer": "answer"}),
            _make_example({}),
        )
        assert r.score is None
        assert "skipping" in r.comment.lower()

    def test_relevance_skips(self):
        r = relevance(
            _make_run({"final_answer": "answer"}),
            _make_example({}),
        )
        assert r.score is None
        assert "skipping" in r.comment.lower()


# ── Public evaluators: mocked scoring ────────────────────────────────────────

def _mock_geval_result(score: int, cot: str = "mock reasoning") -> GEvalResult:
    return GEvalResult(chain_of_thought=cot, score=score)


class TestCorrectnessWithMock:
    @patch("evals.evaluators.llm_judge._run_geval")
    def test_perfect_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(5)
        r = correctness(
            _make_run({"final_answer": "predicted"}),
            _make_example({"final_answer": "reference"}),
        )
        assert r.score == 1.0
        assert r.key == "correctness"
        assert r.comment == "mock reasoning"

    @patch("evals.evaluators.llm_judge._run_geval")
    def test_lowest_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(1)
        r = correctness(
            _make_run({"final_answer": "wrong"}),
            _make_example({"final_answer": "reference"}),
        )
        assert r.score == 0.0


class TestHallucinationWithMock:
    @patch("evals.evaluators.llm_judge._run_geval")
    def test_faithful_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(5)
        r = hallucination(
            _make_run({"final_answer": "faithful answer"}),
            _make_example({"final_answer": "reference"}),
        )
        assert r.score == 1.0
        assert r.key == "hallucination"

    @patch("evals.evaluators.llm_judge._run_geval")
    def test_mid_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(3)
        r = hallucination(
            _make_run({"final_answer": "partial"}),
            _make_example({"final_answer": "reference"}),
        )
        assert r.score == 0.5


class TestRelevanceWithMock:
    @patch("evals.evaluators.llm_judge._run_geval")
    def test_relevant_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(4)
        r = relevance(
            _make_run({"final_answer": "mostly relevant"}),
            _make_example({"final_answer": "reference"}),
        )
        assert r.score == 0.75
        assert r.key == "relevance"
