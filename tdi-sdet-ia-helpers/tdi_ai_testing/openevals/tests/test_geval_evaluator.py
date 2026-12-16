"""Tests for G-Eval LLM-judge evaluators (mocked Bedrock calls)."""

import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from langsmith.schemas import Example, Run
from pydantic import ValidationError

from tdi_ai_testing.openevals.geval import (
    GEvalResult,
    _extract_qa,
    _geval_score_to_normalized,
    correctness,
    hallucination,
    relevance,
    CORRECTNESS_GEVAL_PROMPT,
    HALLUCINATION_GEVAL_PROMPT,
    RELEVANCE_GEVAL_PROMPT,
)

_NOW = datetime.now(timezone.utc)


# -- Factories -----------------------------------------------------------------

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


def _mock_geval_result(score: int, cot: str = "mock reasoning") -> GEvalResult:
    return GEvalResult(chain_of_thought=cot, score=score)


# -- GEvalResult schema --------------------------------------------------------

class TestGEvalResult:
    def test_valid_boundaries(self):
        assert GEvalResult(chain_of_thought="ok", score=1).score == 1
        assert GEvalResult(chain_of_thought="ok", score=5).score == 5

    def test_valid_middle(self):
        assert GEvalResult(chain_of_thought="ok", score=3).score == 3

    def test_rejects_score_below_1(self):
        with pytest.raises(ValidationError):
            GEvalResult(chain_of_thought="ok", score=0)

    def test_rejects_score_above_5(self):
        with pytest.raises(ValidationError):
            GEvalResult(chain_of_thought="ok", score=6)


# -- Score normalisation -------------------------------------------------------

class TestScoreNormalization:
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


# -- _extract_qa ---------------------------------------------------------------

class TestExtractQA:
    def test_returns_none_when_no_reference(self):
        result = _extract_qa(
            _make_run({"output": "answer"}),
            _make_example({}),
        )
        assert result is None

    def test_extracts_question_prediction_reference(self):
        result = _extract_qa(
            _make_run({"output": "predicted answer"}),
            _make_example(
                {"output": "reference answer"},
                {"messages": [{"role": "user", "content": "How do I reset password?"}]},
            ),
        )
        assert result is not None
        question, prediction, reference = result
        assert question == "How do I reset password?"
        assert prediction == "predicted answer"
        assert reference == "reference answer"

    def test_finds_reference_under_answer_key(self):
        result = _extract_qa(
            _make_run({"answer": "pred"}),
            _make_example({"answer": "ref"}),
        )
        assert result is not None
        assert result[2] == "ref"

    def test_finds_reference_under_final_answer_key(self):
        result = _extract_qa(
            _make_run({"final_answer": "pred"}),
            _make_example({"final_answer": "ref"}),
        )
        assert result is not None
        assert result[2] == "ref"

    def test_finds_reference_under_reference_key(self):
        result = _extract_qa(
            _make_run({"output": "pred"}),
            _make_example({"reference": "ref"}),
        )
        assert result is not None
        assert result[2] == "ref"

    def test_question_from_direct_input_key(self):
        result = _extract_qa(
            _make_run({"output": "pred"}),
            _make_example({"output": "ref"}, {"input": "my question"}),
        )
        assert result is not None
        assert result[0] == "my question"

    def test_question_from_query_key(self):
        result = _extract_qa(
            _make_run({"output": "pred"}),
            _make_example({"output": "ref"}, {"query": "my question"}),
        )
        assert result is not None
        assert result[0] == "my question"

    def test_empty_prediction_defaults_to_empty_string(self):
        result = _extract_qa(
            _make_run({}),
            _make_example({"output": "ref"}),
        )
        assert result is not None
        assert result[1] == ""

    def test_empty_messages_gives_empty_question(self):
        result = _extract_qa(
            _make_run({"output": "answer"}),
            _make_example({"output": "ref"}, {"messages": []}),
        )
        assert result is not None
        assert result[0] == ""

    def test_case_insensitive_keys(self):
        result = _extract_qa(
            _make_run({"Output": "pred"}),
            _make_example({"Output": "ref"}, {"Question": "q"}),
        )
        assert result is not None
        assert result[0] == "q"
        assert result[1] == "pred"
        assert result[2] == "ref"


# -- Skip behaviour (shared across evaluators) ---------------------------------

class TestSkipBehavior:
    def test_correctness_skips(self):
        r = correctness(
            _make_run({"output": "answer"}),
            _make_example({}),
        )
        assert r.score is None
        assert "skipping" in r.comment.lower()

    def test_hallucination_skips(self):
        r = hallucination(
            _make_run({"output": "answer"}),
            _make_example({}),
        )
        assert r.score is None
        assert "skipping" in r.comment.lower()

    def test_relevance_skips(self):
        r = relevance(
            _make_run({"output": "answer"}),
            _make_example({}),
        )
        assert r.score is None
        assert "skipping" in r.comment.lower()


# -- Correctness (mocked scoring) ----------------------------------------------

class TestCorrectness:
    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_perfect_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(5)
        r = correctness(
            _make_run({"output": "predicted"}),
            _make_example({"output": "reference"}),
        )
        assert r.score == 1.0
        assert r.key == "correctness"
        assert r.comment == "mock reasoning"

    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_lowest_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(1)
        r = correctness(
            _make_run({"output": "wrong"}),
            _make_example({"output": "reference"}),
        )
        assert r.score == 0.0

    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_mid_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(3, "some issues found")
        r = correctness(
            _make_run({"output": "partial"}),
            _make_example({"output": "reference"}),
        )
        assert r.score == 0.5
        assert r.comment == "some issues found"

    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_uses_correctness_prompt(self, mock_run):
        mock_run.return_value = _mock_geval_result(4)
        correctness(
            _make_run({"output": "pred"}),
            _make_example({"output": "ref"}),
        )
        mock_run.assert_called_once()
        assert mock_run.call_args[0][0] is CORRECTNESS_GEVAL_PROMPT


# -- Hallucination (mocked scoring) --------------------------------------------

class TestHallucination:
    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_faithful_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(5)
        r = hallucination(
            _make_run({"output": "faithful answer"}),
            _make_example({"output": "reference"}),
        )
        assert r.score == 1.0
        assert r.key == "hallucination"

    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_mid_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(3)
        r = hallucination(
            _make_run({"output": "partial"}),
            _make_example({"output": "reference"}),
        )
        assert r.score == 0.5

    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_uses_hallucination_prompt(self, mock_run):
        mock_run.return_value = _mock_geval_result(4)
        hallucination(
            _make_run({"output": "pred"}),
            _make_example({"output": "ref"}),
        )
        assert mock_run.call_args[0][0] is HALLUCINATION_GEVAL_PROMPT


# -- Relevance (mocked scoring) ------------------------------------------------

class TestRelevance:
    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_relevant_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(4)
        r = relevance(
            _make_run({"output": "mostly relevant"}),
            _make_example({"output": "reference"}),
        )
        assert r.score == 0.75
        assert r.key == "relevance"

    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_lowest_score(self, mock_run):
        mock_run.return_value = _mock_geval_result(1)
        r = relevance(
            _make_run({"output": "irrelevant"}),
            _make_example({"output": "reference"}),
        )
        assert r.score == 0.0

    @patch("tdi_ai_testing.openevals.geval._run_geval")
    def test_uses_relevance_prompt(self, mock_run):
        mock_run.return_value = _mock_geval_result(4)
        relevance(
            _make_run({"output": "pred"}),
            _make_example({"output": "ref"}),
        )
        assert mock_run.call_args[0][0] is RELEVANCE_GEVAL_PROMPT


# -- Prompt template structure --------------------------------------------------

class TestPromptTemplates:
    def test_correctness_prompt_variables(self):
        assert set(CORRECTNESS_GEVAL_PROMPT.input_variables) == {
            "question", "reference", "prediction",
        }

    def test_hallucination_prompt_variables(self):
        assert set(HALLUCINATION_GEVAL_PROMPT.input_variables) == {
            "question", "reference", "prediction",
        }

    def test_relevance_prompt_variables(self):
        assert set(RELEVANCE_GEVAL_PROMPT.input_variables) == {
            "question", "reference", "prediction",
        }
