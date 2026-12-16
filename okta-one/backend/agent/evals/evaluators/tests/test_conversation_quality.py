"""Tests for conversation_quality evaluators (conversation_classification, fallback_quality)."""
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from langsmith.schemas import Run, Example

from evals.evaluators.conversation_quality import conversation_classification, fallback_quality
from evals.evaluators.llm_judge import GEvalResult

_NOW = datetime.now(timezone.utc)


def _make_run(outputs: dict) -> Run:
    return Run(id=str(uuid.uuid4()), name="mock", run_type="chain",
               start_time=_NOW, inputs={}, outputs=outputs)


def _make_example(outputs: dict, inputs: dict | None = None, metadata: dict | None = None) -> Example:
    return Example(id=str(uuid.uuid4()), dataset_id=str(uuid.uuid4()),
                   inputs=inputs or {"messages": [{"role": "user", "content": "test"}]},
                   outputs=outputs, metadata=metadata)


# ── conversation_classification ──────────────────────────────────────────────

class TestConversationClassification:
    def test_skips_when_no_expected(self):
        r = conversation_classification(
            _make_run({"followup_classification": "direct"}),
            _make_example({}),  # no expected_classification
        )
        assert r.score is None

    def test_exact_match(self):
        r = conversation_classification(
            _make_run({"followup_classification": "direct"}),
            _make_example({"expected_classification": "direct"}),
        )
        assert r.score == 1.0

    def test_mismatch(self):
        r = conversation_classification(
            _make_run({"followup_classification": "followup"}),
            _make_example({"expected_classification": "unrelated"}),
        )
        assert r.score == 0.0

    def test_case_insensitive(self):
        r = conversation_classification(
            _make_run({"followup_classification": "DIRECT"}),
            _make_example({"expected_classification": "direct"}),
        )
        assert r.score == 1.0


# ── fallback_quality ─────────────────────────────────────────────────────────

class TestFallbackQuality:
    def test_skips_non_fallback_example(self):
        r = fallback_quality(
            _make_run({"final_answer": "answer"}),
            _make_example({"expected_skill": "EXPENSE"}, metadata={"category": "retrieval"}),
        )
        assert r.score is None

    def test_skips_ambiguous_category(self):
        """Ambiguous examples are handled by clarification_check, not fallback_quality."""
        r = fallback_quality(
            _make_run({"final_answer": "What can I help with?"}),
            _make_example({}, metadata={"category": "ambiguous"}),
        )
        assert r.score is None

    def test_empty_prediction_scores_zero(self):
        r = fallback_quality(
            _make_run({"final_answer": ""}),
            _make_example({}, metadata={"category": "normal_talk"}),
        )
        assert r.score == 0.0

    @patch("evals.evaluators.conversation_quality.FALLBACK_QUALITY_PROMPT")
    @patch("evals.evaluators.conversation_quality._get_judge_llm")
    def test_good_fallback(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Polite and helpful", score=5)

        r = fallback_quality(
            _make_run({"final_answer": "I can't help with that, try #it-helpdesk"}),
            _make_example({}, metadata={"category": "normal_talk"}),
        )
        assert r.score == 1.0
