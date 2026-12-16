"""Tests for the semantic similarity evaluator (mocked Bedrock Titan embeddings)."""
import json
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from langsmith.schemas import Run, Example

from evals.evaluators.semantic import semantic_similarity, _cosine_similarity

_NOW = datetime.now(timezone.utc)

# Simple unit vectors for deterministic cosine-similarity checks
_VEC_A = [1.0, 0.0, 0.0]
_VEC_B = [0.0, 1.0, 0.0]
_VEC_C = [1.0, 0.0, 0.0]  # identical to A


def _make_run(outputs: dict) -> Run:
    return Run(
        id=str(uuid.uuid4()), name="mock", run_type="chain",
        start_time=_NOW, inputs={}, outputs=outputs,
    )


def _make_example(outputs: dict) -> Example:
    return Example(
        id=str(uuid.uuid4()),
        dataset_id=str(uuid.uuid4()),
        inputs={"messages": [{"role": "user", "content": "test"}]},
        outputs=outputs,
    )


def _mock_bedrock_response(vector: list[float]):
    """Build a mock Bedrock invoke_model response for a single embedding."""
    body = MagicMock()
    body.read.return_value = json.dumps({"embedding": vector}).encode()
    return {"body": body}


# ── _cosine_similarity unit tests ───────────────────────────────────────────

class TestCosineSimilarity:
    def test_identical_vectors(self):
        assert _cosine_similarity(_VEC_A, _VEC_C) == 1.0

    def test_orthogonal_vectors(self):
        assert _cosine_similarity(_VEC_A, _VEC_B) == 0.0

    def test_zero_vector(self):
        assert _cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0


# ── semantic_similarity evaluator tests ──────────────────────────────────────

class TestSemanticSimilarity:
    def test_skips_when_no_reference(self):
        r = semantic_similarity(
            _make_run({"final_answer": "some answer"}),
            _make_example({}),  # no final_answer
        )
        assert r.score is None
        assert "skipping" in r.comment.lower()

    def test_missing_prediction_scores_zero(self):
        r = semantic_similarity(
            _make_run({}),  # no final_answer
            _make_example({"final_answer": "reference"}),
        )
        assert r.score == 0.0
        assert "missing" in r.comment.lower()

    def test_empty_prediction_scores_zero(self):
        r = semantic_similarity(
            _make_run({"final_answer": ""}),
            _make_example({"final_answer": "reference"}),
        )
        assert r.score == 0.0

    @patch("evals.evaluators.semantic._get_client")
    def test_identical_texts_high_similarity(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.invoke_model.side_effect = [
            _mock_bedrock_response(_VEC_A),
            _mock_bedrock_response(_VEC_C),
        ]
        mock_get_client.return_value = mock_client

        r = semantic_similarity(
            _make_run({"final_answer": "same text"}),
            _make_example({"final_answer": "same text"}),
        )
        assert r.score == 1.0
        assert mock_client.invoke_model.call_count == 2

    @patch("evals.evaluators.semantic._get_client")
    def test_orthogonal_texts_zero_similarity(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.invoke_model.side_effect = [
            _mock_bedrock_response(_VEC_A),
            _mock_bedrock_response(_VEC_B),
        ]
        mock_get_client.return_value = mock_client

        r = semantic_similarity(
            _make_run({"final_answer": "apples"}),
            _make_example({"final_answer": "oranges"}),
        )
        assert r.score == 0.0

    @patch("evals.evaluators.semantic._get_client")
    def test_embeds_both_texts(self, mock_get_client):
        """Verify both texts are embedded via Bedrock invoke_model."""
        mock_client = MagicMock()
        mock_client.invoke_model.side_effect = [
            _mock_bedrock_response(_VEC_A),
            _mock_bedrock_response(_VEC_C),
        ]
        mock_get_client.return_value = mock_client

        semantic_similarity(
            _make_run({"final_answer": "prediction"}),
            _make_example({"final_answer": "reference"}),
        )

        assert mock_client.invoke_model.call_count == 2
        # Verify each call sent the correct text
        calls = mock_client.invoke_model.call_args_list
        assert json.loads(calls[0].kwargs["body"])["inputText"] == "prediction"
        assert json.loads(calls[1].kwargs["body"])["inputText"] == "reference"
