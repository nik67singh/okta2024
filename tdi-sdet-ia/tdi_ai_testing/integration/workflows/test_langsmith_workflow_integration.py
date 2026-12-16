"""LangSmith workflow integration checks migrated from OpenEvals integration tests."""

from __future__ import annotations

import json
import statistics
import uuid
from datetime import datetime, timezone

import pytest

from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge


pytestmark = [
    pytest.mark.integration,
    pytest.mark.test_type("integration"),
]


@pytest.fixture
def skip_if_no_langsmith():
    """Skip LangSmith workflow checks when API key/SDK are unavailable."""
    import os

    api_key = os.getenv("LANGCHAIN_API_KEY") or os.getenv("LANGSMITH_API_KEY")
    if not api_key:
        pytest.skip("LangSmith API key not configured")

    try:
        import langsmith  # noqa: F401
    except ImportError:
        pytest.skip("langsmith package not installed")


def _build_evaluator(integration_config, prompt: str, feedback_key: str):
    return create_bedrock_llm_judge(
        get_test_config=lambda: integration_config,
        prompt=prompt,
        feedback_key=feedback_key,
    )


def test_traced_evaluation_run(skip_if_no_aws_credentials, skip_if_no_langsmith, integration_config):
    """Execute traced LLM evaluation call and validate result payload."""
    from langsmith.run_helpers import traceable

    run_id = str(uuid.uuid4())
    question = "How do I reset my Okta password?"
    answer = (
        "Go to the sign-in page, click 'Need help signing in?', "
        "select 'Forgot password', and follow the email instructions."
    )

    @traceable(
        name="eval-integration-test",
        project_name=integration_config.langsmith_project,
        run_type="chain",
        metadata={"test_run_id": run_id, "triggered_by": "pytest"},
    )
    def _run_evaluation(q: str, a: str):
        evaluator = _build_evaluator(
            integration_config,
            prompt=(
                "Is this answer helpful?\n\nQuestion: {inputs}\nAnswer: {outputs}\n\n"
                "Score 1 if helpful, 0 otherwise."
            ),
            feedback_key="helpfulness",
        )
        return evaluator(inputs=q, outputs=a)

    result = _run_evaluation(question, answer)
    score = result.get("score", 0)
    score = float(score) if not isinstance(score, bool) else (1.0 if score else 0.0)

    assert 0 <= score <= 1
    assert score >= 0.6


def test_feedback_scoring_pipeline(skip_if_no_aws_credentials, skip_if_no_langsmith, integration_config):
    """Run multi-dimension scoring pipeline and validate composite output."""
    question = "What is Okta Verify?"
    context = (
        "Okta Verify is a mobile app that provides push-notification MFA. "
        "Users approve sign-in requests from their phone."
    )
    answer = (
        "Okta Verify is a mobile authenticator app that sends push notifications "
        "to approve sign-in requests for MFA."
    )

    evaluators = {
        "faithfulness": _build_evaluator(
            integration_config,
            prompt=(
                "Is the answer grounded in the context?\n\n"
                "Question: {inputs}\nContext: {context}\nAnswer: {outputs}\n\n"
                "Score 1 if faithful, 0 if hallucinated."
            ),
            feedback_key="faithfulness",
        ),
        "helpfulness": _build_evaluator(
            integration_config,
            prompt=(
                "Is this answer helpful for the question?\n\n"
                "Question: {inputs}\nAnswer: {outputs}\n\n"
                "Score 1 if helpful, 0 otherwise."
            ),
            feedback_key="helpfulness",
        ),
    }

    scores = {}
    for name, evaluator in evaluators.items():
        kwargs = {"inputs": question, "outputs": answer}
        if name == "faithfulness":
            kwargs["context"] = context
        res = evaluator(**kwargs)
        value = res.get("score", 0)
        scores[name] = float(value) if not isinstance(value, bool) else (1.0 if value else 0.0)

    scores["composite"] = statistics.mean(scores.values())

    for value in scores.values():
        assert 0 <= value <= 1
    assert scores["composite"] >= 0.6


def test_dataset_snapshot_evaluation(skip_if_no_aws_credentials, integration_config):
    """Evaluate a small in-memory snapshot and validate aggregate score contract."""
    dataset = integration_config
    evaluator = _build_evaluator(
        integration_config,
        prompt=(
            "Is the answer correct?\n\n"
            "Question: {inputs}\nAnswer: {outputs}\nReference: {reference_outputs}\n\n"
            "Score 1 if correct, 0 otherwise."
        ),
        feedback_key="correctness",
    )

    from tdi_ai_testing.openevals.config import load_agent_dataset

    golden = load_agent_dataset(
        agent_slug=integration_config.agent_slug,
        env=integration_config.env,
        test_type="openevals",
    )

    snapshot = [
        {"q": e["question"], "a": e["reference_answer"], "ref": e["reference_answer"]}
        for e in golden[:3]
    ]

    scores = []
    for example in snapshot:
        result = evaluator(inputs=example["q"], outputs=example["a"], reference_outputs=example["ref"])
        score = result.get("score", 0)
        score = float(score) if not isinstance(score, bool) else (1.0 if score else 0.0)
        scores.append(score)

    avg = statistics.mean(scores)
    assert 0 <= avg <= 1
    assert avg >= 0.6


def test_threshold_alert_hooks(skip_if_no_aws_credentials, integration_config):
    """Ensure threshold breach payload is emitted for intentionally irrelevant output."""
    evaluator = _build_evaluator(
        integration_config,
        prompt=(
            "Is the answer relevant?\n\nQuestion: {inputs}\nAnswer: {outputs}\n\n"
            "Score 1 if relevant, 0 otherwise."
        ),
        feedback_key="relevance",
    )

    question = "How do I configure Okta RADIUS agent?"
    irrelevant_answer = "Bananas are a good source of potassium and are yellow in colour."

    result = evaluator(inputs=question, outputs=irrelevant_answer)
    score = result.get("score", 0)
    score = float(score) if not isinstance(score, bool) else (1.0 if score else 0.0)

    threshold = integration_config.quality_gate_thresholds.get("relevance", 0.60)
    breached = score < threshold

    alert_payload = {
        "alert_id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "environment": integration_config.env,
        "agent": integration_config.agent_name,
        "dimension": "relevance",
        "score": score,
        "threshold": threshold,
        "breached": breached,
    }

    assert isinstance(alert_payload["alert_id"], str)
    assert alert_payload["dimension"] == "relevance"
    assert breached


def test_evaluation_report_generation(skip_if_no_aws_credentials, integration_config):
    """Generate structured evaluation report payload for CI artifact checks."""
    from tdi_ai_testing.openevals.config import load_agent_dataset

    evaluators = {
        "faithfulness": _build_evaluator(
            integration_config,
            prompt=(
                "Is the answer grounded in the context?\n\n"
                "Question: {inputs}\nContext: {context}\nAnswer: {outputs}\n\n"
                "Score 1 if faithful, 0 if hallucinated."
            ),
            feedback_key="faithfulness",
        ),
        "relevance": _build_evaluator(
            integration_config,
            prompt=(
                "Evaluate if the answer is relevant to the question.\n\n"
                "Question: {inputs}\nAnswer: {outputs}\n\n"
                "Score 1 if directly relevant, 0.5 if partially, 0 if off-topic."
            ),
            feedback_key="relevance",
        ),
        "correctness": _build_evaluator(
            integration_config,
            prompt=(
                "Evaluate factual correctness against the reference.\n\n"
                "Question: {inputs}\nAnswer: {outputs}\nReference: {reference_outputs}\n\n"
                "Score 1 if correct, 0.5 if partially, 0 if wrong."
            ),
            feedback_key="correctness",
        ),
    }

    dataset = load_agent_dataset(
        agent_slug=integration_config.agent_slug,
        env=integration_config.env,
        test_type="openevals",
    )

    per_example = []
    for example in dataset[:3]:
        row = {"id": example["id"], "category": example["category"]}
        for dim_name, evaluator in evaluators.items():
            kwargs = {"inputs": example["question"], "outputs": example["reference_answer"]}
            if dim_name == "faithfulness":
                kwargs["context"] = example["context"]
            if dim_name == "correctness":
                kwargs["reference_outputs"] = example["reference_answer"]
            result = evaluator(**kwargs)
            score = result.get("score", 0)
            row[dim_name] = float(score) if not isinstance(score, bool) else (1.0 if score else 0.0)
        row["composite"] = statistics.mean([row[d] for d in evaluators])
        per_example.append(row)

    aggregate_scores = {
        dim: statistics.mean([row[dim] for row in per_example])
        for dim in [*evaluators.keys(), "composite"]
    }

    report = {
        "report_id": str(uuid.uuid4()),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": integration_config.env,
        "langsmith_project": integration_config.langsmith_project,
        "agent": integration_config.agent_name,
        "agent_id": integration_config.agent_id,
        "aggregate_scores": aggregate_scores,
        "quality_gate": {
            "thresholds": integration_config.quality_gate_thresholds,
            "passed": all(
                aggregate_scores.get(key, 0) >= threshold
                for key, threshold in integration_config.quality_gate_thresholds.items()
            ),
        },
        "per_example": per_example,
    }

    json.dumps(report, default=str)

    assert report["report_id"]
    assert len(report["per_example"]) == 3
    assert set(integration_config.quality_gate_thresholds.keys()).issubset(report["aggregate_scores"].keys())
