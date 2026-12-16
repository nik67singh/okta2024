"""Tests for reward evaluators (composite + individual)."""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

from evals.evaluators.reward import (
    reward_intent_accuracy,
    reward_keyword_coverage,
    reward_llm_quality,
    reward_structure,
    reward_efficiency,
    reward_composite,
)
from evals.evaluators.llm_judge import GEvalResult

_NOW = datetime.now(timezone.utc)


def _make_run(outputs: dict) -> Run:
    return Run(id=str(uuid.uuid4()), name="mock", run_type="chain",
               start_time=_NOW, inputs={}, outputs=outputs)


_DEFAULT_METADATA = {"expected_skill": "EXPENSE", "category": "expense"}
_DEFAULT_OUTPUTS = {"final_answer": "Use Workday to submit expenses."}
_DEFAULT_INPUTS = {"messages": [{"role": "user", "content": "How do I submit expenses?"}]}


def _make_example(
    metadata: dict | None = None,
    outputs: dict | None = None,
    inputs: dict | None = None,
) -> Example:
    return Example(
        id=str(uuid.uuid4()),
        dataset_id=str(uuid.uuid4()),
        inputs=inputs if inputs is not None else _DEFAULT_INPUTS,
        outputs=outputs if outputs is not None else _DEFAULT_OUTPUTS,
        metadata=metadata if metadata is not None else _DEFAULT_METADATA,
    )


class TestIntentAccuracy:
    def test_match(self):
        run = _make_run({"router_result": {"skill_name": "EXPENSE"}})
        example = _make_example(metadata={"expected_skill": "EXPENSE"})
        r = reward_intent_accuracy(run, example)
        assert r.score == 1.0

    def test_mismatch(self):
        run = _make_run({"router_result": {"skill_name": "PTO"}})
        example = _make_example(metadata={"expected_skill": "EXPENSE"})
        r = reward_intent_accuracy(run, example)
        assert r.score == 0.0

    def test_case_insensitive(self):
        run = _make_run({"router_result": {"skill_name": "expense"}})
        example = _make_example(metadata={"expected_skill": "EXPENSE"})
        r = reward_intent_accuracy(run, example)
        assert r.score == 1.0

    def test_no_expected_skill_skips(self):
        run = _make_run({"router_result": {"skill_name": "EXPENSE"}})
        example = _make_example(metadata={})
        r = reward_intent_accuracy(run, example)
        assert r.score is None

    def test_no_router_result(self):
        run = _make_run({"final_answer": "answer"})
        example = _make_example(metadata={"expected_skill": "EXPENSE"})
        r = reward_intent_accuracy(run, example)
        assert r.score == 0.0


class TestKeywordCoverage:
    def test_full_coverage(self):
        run = _make_run({"final_answer": "Submit your expense report with receipts for approval."})
        example = _make_example(outputs={"gold_keywords": ["expense report", "receipts", "approval"]})
        r = reward_keyword_coverage(run, example)
        assert r.score == 1.0

    def test_partial_coverage(self):
        run = _make_run({"final_answer": "Submit your expense report."})
        example = _make_example(outputs={"gold_keywords": ["expense report", "receipts", "approval", "submit"]})
        r = reward_keyword_coverage(run, example)
        assert r.score == 0.5  # 2/4: "expense report" and "submit"

    def test_no_keywords_skips(self):
        run = _make_run({"final_answer": "answer"})
        example = _make_example(outputs={"final_answer": "ref"})
        r = reward_keyword_coverage(run, example)
        assert r.score is None

    def test_empty_keywords_skips(self):
        run = _make_run({"final_answer": "answer"})
        example = _make_example(outputs={"gold_keywords": []})
        r = reward_keyword_coverage(run, example)
        assert r.score is None


class TestStructure:
    def test_has_steps(self):
        response = (
            "Here's how to submit expenses:\n"
            "1. Log into Workday\n"
            "2. Navigate to Expenses\n"
            "3. Upload receipts\n"
            "4. Submit for approval\n"
            "Your manager will review within 48 hours."
        )
        run = _make_run({"final_answer": response})
        example = _make_example()
        r = reward_structure(run, example)
        assert r.score is not None
        assert r.score > 0.7  # good structure

    def test_too_short(self):
        run = _make_run({"final_answer": "Use Workday."})
        example = _make_example()
        r = reward_structure(run, example)
        assert r.score is not None
        assert r.score < 0.3  # penalized for being too short

    def test_empty_response(self):
        run = _make_run({"final_answer": ""})
        example = _make_example()
        r = reward_structure(run, example)
        assert r.score == 0.0

    def test_good_length_no_steps(self):
        response = " ".join(["word"] * 50)
        run = _make_run({"final_answer": response})
        example = _make_example()
        r = reward_structure(run, example)
        # Good length (1.0 * 0.6) + no steps (0.0 * 0.4) = 0.6
        assert r.score == 0.6


class TestEfficiency:
    def test_normal_response(self):
        response = " ".join(["word"] * 100)  # ~400 chars → ~100 tokens
        run = _make_run({"final_answer": response})
        example = _make_example()
        r = reward_efficiency(run, example)
        assert r.score == 1.0  # well within budget

    def test_very_long_response(self):
        response = " ".join(["word"] * 5000)  # ~25000 chars → ~6250 tokens
        run = _make_run({"final_answer": response})
        example = _make_example()
        r = reward_efficiency(run, example)
        assert r.score < 0.5  # penalized

    def test_empty_response(self):
        run = _make_run({"final_answer": ""})
        example = _make_example()
        r = reward_efficiency(run, example)
        assert r.score == 0.0


class TestLLMQuality:
    @patch("evals.evaluators.reward.REWARD_QUALITY_PROMPT")
    @patch("evals.evaluators.reward._get_judge_llm")
    def test_high_quality(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Excellent response, accurate and actionable", score=5)

        run = _make_run({"final_answer": "Here's how to submit expenses..."})
        example = _make_example()
        r = reward_llm_quality(run, example)
        assert r.score == 1.0  # (5-1)/4

    @patch("evals.evaluators.reward.REWARD_QUALITY_PROMPT")
    @patch("evals.evaluators.reward._get_judge_llm")
    def test_low_quality(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Irrelevant response", score=1)

        run = _make_run({"final_answer": "I don't know"})
        example = _make_example()
        r = reward_llm_quality(run, example)
        assert r.score == 0.0  # (1-1)/4

    def test_empty_response(self):
        run = _make_run({"final_answer": ""})
        example = _make_example()
        r = reward_llm_quality(run, example)
        assert r.score == 0.0


class TestComposite:
    @patch("evals.evaluators.reward.REWARD_QUALITY_PROMPT")
    @patch("evals.evaluators.reward._get_judge_llm")
    def test_weighted_combination(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Good quality", score=5)

        response = (
            "Here's how to submit expenses:\n"
            "1. Log into Workday\n"
            "2. Navigate to Expenses section\n"
            "3. Upload your receipts and submit for approval\n"
            "Your manager will review within 48 hours."
        )
        run = _make_run({
            "final_answer": response,
            "router_result": {"skill_name": "EXPENSE"},
        })
        example = _make_example(
            metadata={"expected_skill": "EXPENSE"},
            outputs={"gold_keywords": ["workday", "expenses", "receipts", "approval"]},
        )
        r = reward_composite(run, example)
        assert r.score is not None
        assert r.score > 0.7  # should be high — all components score well

    def test_skipped_components_adjust_weights(self):
        run = _make_run({
            "final_answer": " ".join(["word"] * 50),
            "router_result": {"skill_name": "EXPENSE"},
        })
        example = _make_example(
            metadata={"expected_skill": "EXPENSE"},
            outputs={"final_answer": "ref"},  # no gold_keywords → keywords skipped
        )
        with patch("evals.evaluators.reward.REWARD_QUALITY_PROMPT") as mock_prompt, \
             patch("evals.evaluators.reward._get_judge_llm"):
            mock_chain = mock_prompt.__or__.return_value
            mock_chain.invoke.return_value = GEvalResult(
                chain_of_thought="OK", score=3)
            r = reward_composite(run, example)

        assert r.score is not None
        assert "keywords=skip" in r.comment
