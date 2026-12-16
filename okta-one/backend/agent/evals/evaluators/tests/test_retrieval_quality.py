"""Tests for retrieval_quality evaluator (answer_grounding)."""
import json
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from langsmith.schemas import Run, Example

from evals.evaluators.retrieval_quality import (
    answer_grounding,
    _extract_from_retrieval_context,
    _extract_source_content,
)
from evals.evaluators.llm_judge import GEvalResult

_NOW = datetime.now(timezone.utc)

# Sample Kendra response JSON matching the real format from the agent state.
_KENDRA_RESULTS_JSON = json.dumps({
    "original_query": None,
    "queries": ["How do I reset my password?"],
    "total_raw_results": 10,
    "combined_documents": 5,
    "final_results_count": 3,
    "results": [
        {
            "id": "doc-001",
            "text": "To reset your Okta password, go to Settings > Security > Change Password.",
            "title": "Password Reset Guide",
            "uri": "https://wiki.okta.com/password-reset",
            "confidence": "HIGH",
            "relevance_score": 0.85,
        },
        {
            "id": "doc-002",
            "text": "If you are locked out, contact IT support at #ask-tech-support.",
            "title": "Account Lockout FAQ",
            "uri": "https://wiki.okta.com/lockout-faq",
            "confidence": "MEDIUM",
            "relevance_score": 0.65,
        },
    ],
})

_RETRIEVAL_CONTEXT = f"[1] Document 1\n{_KENDRA_RESULTS_JSON}"


def _make_run(outputs: dict) -> Run:
    return Run(id=str(uuid.uuid4()), name="mock", run_type="chain",
               start_time=_NOW, inputs={}, outputs=outputs)


def _make_example(outputs: dict, inputs: dict | None = None) -> Example:
    return Example(id=str(uuid.uuid4()), dataset_id=str(uuid.uuid4()),
                   inputs=inputs or {"messages": [{"role": "user", "content": "test"}]},
                   outputs=outputs)


class TestExtractFromRetrievalContext:
    """Tests for _extract_from_retrieval_context parsing."""

    def test_extracts_documents_from_kendra_json(self):
        result = _extract_from_retrieval_context(_RETRIEVAL_CONTEXT)
        assert result is not None
        assert "Password Reset Guide" in result
        assert "Account Lockout FAQ" in result
        assert "https://wiki.okta.com/password-reset" in result
        assert "To reset your Okta password" in result

    def test_returns_none_for_empty(self):
        assert _extract_from_retrieval_context("") is None
        assert _extract_from_retrieval_context(None) is None

    def test_returns_none_for_no_json(self):
        assert _extract_from_retrieval_context("plain text with no json") is None

    def test_returns_none_for_empty_results(self):
        ctx = '[1] Document 1\n{"results": []}'
        assert _extract_from_retrieval_context(ctx) is None

    def test_returns_none_for_invalid_json(self):
        ctx = "[1] Document 1\n{not valid json"
        assert _extract_from_retrieval_context(ctx) is None

    def test_handles_brace_in_document_title(self):
        """Prefix containing '{' must not confuse the JSON boundary search."""
        ctx = '[1] Document {Okta} Guide\n' + json.dumps({
            "results": [{"id": "1", "title": "Guide", "text": "Content here", "uri": ""}]
        })
        result = _extract_from_retrieval_context(ctx)
        assert result is not None
        assert "Content here" in result

    def test_falls_back_to_bare_brace_when_no_newline_prefix(self):
        """Raw JSON with no '[N] Document' prefix should still be parsed."""
        ctx = json.dumps({
            "results": [{"id": "1", "title": "Direct", "text": "Direct content", "uri": ""}]
        })
        result = _extract_from_retrieval_context(ctx)
        assert result is not None
        assert "Direct content" in result

    def test_skips_results_without_text(self):
        ctx = '[1] Document 1\n' + json.dumps({
            "results": [
                {"id": "1", "title": "No text", "uri": "https://x.com"},
                {"id": "2", "title": "Has text", "text": "Some content", "uri": ""},
            ]
        })
        result = _extract_from_retrieval_context(ctx)
        assert result is not None
        assert "No text" not in result
        assert "Some content" in result


class TestExtractSourceContent:
    """Tests for _extract_source_content (fallback path)."""

    def test_extracts_real_excerpts(self):
        sources = [{"excerpt": "Real document content here."}]
        assert _extract_source_content(sources) == "Real document content here."

    def test_skips_kendra_metadata(self):
        sources = [{"excerpt": '{"original_query":null,"queries":["test"]}'}]
        assert _extract_source_content(sources) is None

    def test_returns_none_for_empty(self):
        assert _extract_source_content([]) is None
        assert _extract_source_content([{"excerpt": ""}]) is None


class TestAnswerGrounding:
    def test_skips_when_no_reference(self):
        r = answer_grounding(
            _make_run({"final_answer": "answer", "sources": ["doc.pdf"]}),
            _make_example({}),
        )
        assert r.score is None

    def test_skips_when_no_sources_and_no_retrieval_context(self):
        r = answer_grounding(
            _make_run({"final_answer": "answer", "sources": []}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score is None
        assert "no usable source content" in r.comment.lower()

    def test_skips_kendra_metadata_sources_without_retrieval_context(self):
        """Sources containing Kendra query metadata should be skipped
        when retrieval_context is also absent."""
        r = answer_grounding(
            _make_run({
                "final_answer": "The policy allows...",
                "sources": [{"uri": "", "title": "Document 1",
                             "excerpt": '{"original_query":null,"queries":["test"]}',
                             "confidence": ""}],
            }),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score is None
        assert "no usable source content" in r.comment.lower()

    def test_empty_prediction(self):
        r = answer_grounding(
            _make_run({"final_answer": "", "sources": ["doc.pdf"]}),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 0.0

    @patch("evals.evaluators.retrieval_quality.ANSWER_GROUNDING_PROMPT")
    @patch("evals.evaluators.retrieval_quality._get_judge_llm")
    def test_uses_retrieval_context_over_sources(self, mock_llm, mock_prompt):
        """retrieval_context should be preferred over top-level sources."""
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="All claims supported", score=5)

        r = answer_grounding(
            _make_run({
                "final_answer": "Go to Settings > Security to reset password",
                "sources": [],  # empty — would skip without retrieval_context
                "retrieval_context": _RETRIEVAL_CONTEXT,
            }),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 1.0
        # Verify the prompt received Kendra document text
        call_args = mock_chain.invoke.call_args[0][0]
        assert "Password Reset Guide" in call_args["sources"]

    @patch("evals.evaluators.retrieval_quality.ANSWER_GROUNDING_PROMPT")
    @patch("evals.evaluators.retrieval_quality._get_judge_llm")
    def test_falls_back_to_source_excerpts(self, mock_llm, mock_prompt):
        """When retrieval_context is absent, fall back to source excerpts."""
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="Claims supported by excerpt", score=4)

        r = answer_grounding(
            _make_run({
                "final_answer": "The policy allows $500 per year",
                "sources": [{"uri": "https://wiki/expense",
                             "title": "Expense Policy",
                             "excerpt": "Employees may expense up to $500 per year.",
                             "confidence": "HIGH"}],
            }),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 0.75  # 4/5 * (5/5) → 0.75

    @patch("evals.evaluators.retrieval_quality.ANSWER_GROUNDING_PROMPT")
    @patch("evals.evaluators.retrieval_quality._get_judge_llm")
    def test_well_grounded(self, mock_llm, mock_prompt):
        mock_chain = mock_prompt.__or__.return_value
        mock_chain.invoke.return_value = GEvalResult(
            chain_of_thought="All claims supported", score=5)

        r = answer_grounding(
            _make_run({
                "final_answer": "The policy allows $500 per year",
                "sources": [{"uri": "https://wiki/expense",
                             "title": "Expense Policy",
                             "excerpt": "Employees may expense up to $500 per year.",
                             "confidence": "HIGH"}],
            }),
            _make_example({"final_answer": "ref"}),
        )
        assert r.score == 1.0
