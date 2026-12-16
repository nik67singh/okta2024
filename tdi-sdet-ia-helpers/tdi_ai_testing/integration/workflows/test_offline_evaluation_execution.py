"""Offline evaluator execution checks migrated from OpenEvals integration flows."""

from __future__ import annotations

import statistics

import pytest

from tdi_ai_testing.openevals.config import load_agent_dataset
from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge


pytestmark = [
    pytest.mark.integration,
    pytest.mark.test_type("integration"),
]


def _as_float(score) -> float:
    if isinstance(score, bool):
        return 1.0 if score else 0.0
    return float(score)


def _build_evaluators(integration_config):
    get_test_config = lambda: integration_config
    return {
        "faithfulness": create_bedrock_llm_judge(
            get_test_config=get_test_config,
            prompt=(
                "You are evaluating faithfulness. Is the answer grounded in the context?\n\n"
                "Question: {inputs}\nContext: {context}\nAnswer: {outputs}\n\n"
                "Score 1 if every claim is supported by the context, 0 if hallucinated."
            ),
            feedback_key="faithfulness",
        ),
        "relevance": create_bedrock_llm_judge(
            get_test_config=get_test_config,
            prompt=(
                "Evaluate if the answer is relevant to the question.\n\n"
                "Question: {inputs}\nAnswer: {outputs}\n\n"
                "Score 1 if directly relevant, 0.5 if partially, 0 if off-topic."
            ),
            feedback_key="relevance",
        ),
        "correctness": create_bedrock_llm_judge(
            get_test_config=get_test_config,
            prompt=(
                "Evaluate factual correctness against the reference.\n\n"
                "Question: {inputs}\nAnswer: {outputs}\nReference: {reference_outputs}\n\n"
                "Score 1 if correct, 0.5 if partially, 0 if wrong."
            ),
            feedback_key="correctness",
        ),
    }


def test_golden_batch_execution_matrix(skip_if_no_aws_credentials, integration_config):
    """Run evaluators on a sampled golden batch and validate scoring output shape."""
    dataset = load_agent_dataset(
        agent_slug=integration_config.agent_slug,
        env=integration_config.env,
        test_type="openevals",
    )
    evaluators = _build_evaluators(integration_config)

    sampled = dataset[:3]
    assert sampled

    rows = []
    for example in sampled:
        row = {"id": example["id"], "category": example["category"]}
        simulated_answer = example["reference_answer"]

        for dimension, evaluator in evaluators.items():
            kwargs = {
                "inputs": example["question"],
                "outputs": simulated_answer,
            }
            if dimension == "faithfulness":
                kwargs["context"] = example["context"]
            if dimension == "correctness":
                kwargs["reference_outputs"] = example["reference_answer"]

            result = evaluator(**kwargs)
            row[dimension] = _as_float(result.get("score", 0))

        row["composite"] = statistics.mean(row[d] for d in evaluators)
        rows.append(row)

    assert rows
    for row, example in zip(rows, sampled):
        for dimension in [*evaluators.keys(), "composite"]:
            assert 0 <= row[dimension] <= 1
        expected_min = float(example.get("expected_min_score", 0.0))
        assert row["composite"] >= expected_min * 0.7


def test_quality_gate_execution_scoring(skip_if_no_aws_credentials, integration_config):
    """Execute quality-gate scoring pass and validate computed score coverage."""
    dataset = load_agent_dataset(
        agent_slug=integration_config.agent_slug,
        env=integration_config.env,
        test_type="openevals",
    )
    evaluators = _build_evaluators(integration_config)

    sampled = dataset[:3]
    dim_scores: dict[str, list[float]] = {name: [] for name in evaluators}

    for example in sampled:
        answer = example["reference_answer"]
        for dimension, evaluator in evaluators.items():
            kwargs = {
                "inputs": example["question"],
                "outputs": answer,
            }
            if dimension == "faithfulness":
                kwargs["context"] = example["context"]
            if dimension == "correctness":
                kwargs["reference_outputs"] = example["reference_answer"]

            result = evaluator(**kwargs)
            dim_scores[dimension].append(_as_float(result.get("score", 0)))

    avg_scores = {name: statistics.mean(values) for name, values in dim_scores.items()}
    avg_scores["composite"] = statistics.mean(avg_scores.values())

    thresholds = integration_config.quality_gate_thresholds
    for threshold_key in thresholds.keys():
        assert threshold_key in avg_scores
        assert 0 <= avg_scores[threshold_key] <= 1
