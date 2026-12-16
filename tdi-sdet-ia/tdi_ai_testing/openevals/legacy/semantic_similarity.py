"""Semantic similarity evaluator using Bedrock Titan embeddings.

Computes cosine similarity between the agent's prediction and the reference
answer using Amazon Titan Text Embeddings V2 (1024-dim, normalized vectors).
"""

from __future__ import annotations

import json
import os

import numpy as np
from langsmith.evaluation import EvaluationResult
from langsmith.schemas import Example, Run

from tdi_ai_testing.openevals.geval import _ci_get, _OUTPUT_KEYS

_EMBED_MODEL = "amazon.titan-embed-text-v2:0"
_EMBED_DIM = 1024

_bedrock_client = None


def _get_client():
    global _bedrock_client
    if _bedrock_client is None:
        import boto3

        _bedrock_client = boto3.client(
            "bedrock-runtime",
            region_name=os.getenv("AWS_REGION", "us-west-2"),
        )
    return _bedrock_client


def reset_embedding_client() -> None:
    """Reset the singleton so the next call re-creates it."""
    global _bedrock_client
    _bedrock_client = None


def _embed(text: str) -> np.ndarray:
    """Return a normalized 1024-dim embedding vector for *text*."""
    body = json.dumps({
        "inputText": text,
        "dimensions": _EMBED_DIM,
        "normalize": True,
    })
    resp = _get_client().invoke_model(modelId=_EMBED_MODEL, body=body)
    result = json.loads(resp["body"].read())
    return np.array(result["embedding"], dtype=np.float64)


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    dot = float(np.dot(a, b))
    norm = float(np.linalg.norm(a) * np.linalg.norm(b))
    if norm == 0:
        return 0.0
    return dot / norm


def semantic_similarity(run: Run, example: Example) -> EvaluationResult:
    """Cosine similarity between prediction and reference via Titan embeddings."""
    reference = _ci_get(example.outputs or {}, _OUTPUT_KEYS)
    if reference is None:
        return EvaluationResult(
            key="semantic_similarity", score=None,
            comment="No reference answer in dataset — skipping.",
        )

    prediction = _ci_get(run.outputs or {}, _OUTPUT_KEYS) or ""
    if not prediction.strip() or not reference.strip():
        return EvaluationResult(
            key="semantic_similarity", score=0.0,
            comment="Empty prediction or reference.",
        )

    vec_pred = _embed(prediction)
    vec_ref = _embed(reference)
    score = round(_cosine_similarity(vec_pred, vec_ref), 4)

    return EvaluationResult(
        key="semantic_similarity", score=score,
        comment=f"Cosine similarity: {score:.4f}",
    )
