"""
Semantic similarity evaluator using AWS Bedrock Titan embeddings.

Computes cosine similarity between the agent's final_answer and the
reference output.  Uses Amazon Titan Text Embeddings V2 via Bedrock,
keeping all eval infrastructure on AWS (same auth as the G-Eval judge).

Each evaluator is a callable compatible with the LangSmith ``evaluate()``
function signature: ``(run, example) -> EvaluationResult``.
"""
import json
import os

import numpy as np
from langsmith.schemas import Run, Example
from langsmith.evaluation import EvaluationResult

_EMBEDDING_MODEL = "amazon.titan-embed-text-v2:0"

# Lazy singleton to avoid creating a client at import time
_client = None


def _get_client():
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config as BotoConfig
        boto_config = BotoConfig(
            connect_timeout=15,
            read_timeout=30,
            retries={"max_attempts": 3, "mode": "adaptive"},
        )
        _client = boto3.client(
            "bedrock-runtime",
            region_name=os.getenv("AWS_REGION", "us-west-2"),
            config=boto_config,
        )
    return _client


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two vectors."""
    va = np.array(a)
    vb = np.array(b)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


def _embed_text(text: str) -> list[float]:
    """Get embedding for a single text via Bedrock Titan."""
    response = _get_client().invoke_model(
        modelId=_EMBEDDING_MODEL,
        body=json.dumps({"inputText": text, "dimensions": 1024, "normalize": True}),
        contentType="application/json",
        accept="application/json",
    )
    result = json.loads(response["body"].read())
    return result["embedding"]


def _embed_batch(texts: list[str]) -> list[list[float]]:
    """Get embeddings for multiple texts (one Bedrock call per text)."""
    return [_embed_text(t) for t in texts]


def semantic_similarity(run: Run, example: Example) -> EvaluationResult:
    """Compute semantic similarity between prediction and reference.

    Returns a score in [0, 1] where 1 means identical meaning.
    Skips (score=None) if the dataset example has no final_answer or
    the agent returned an error.
    """
    reference = (example.outputs or {}).get("final_answer")
    if reference is None:
        return EvaluationResult(
            key="semantic_similarity", score=None,
            comment="No final_answer in dataset — skipping.",
        )

    outputs = run.outputs or {}
    if outputs.get("_agent_error"):
        return EvaluationResult(
            key="semantic_similarity", score=None,
            comment="Agent error — skipping.",
        )
    prediction = outputs.get("final_answer", "")

    if not prediction or not reference:
        return EvaluationResult(
            key="semantic_similarity",
            score=None,
            comment="Empty prediction (agent error) — skipping.",
        )

    pred_embedding, ref_embedding = _embed_batch([prediction, reference])
    score = _cosine_similarity(pred_embedding, ref_embedding)

    return EvaluationResult(
        key="semantic_similarity",
        score=round(score, 4),
        comment=None,
    )
