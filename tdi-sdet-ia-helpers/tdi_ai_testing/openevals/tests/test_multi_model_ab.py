"""
Shared Test: Multi-Model A/B Testing
======================================
Compares two or more Bedrock models side-by-side on the same dataset
to quantify quality, latency, and cost trade-offs.

This test is agent-agnostic — pass ``--bot=<name>`` to select the config.
Requires AWS Bedrock access for all models under comparison.

Usage::

    pytest tdi_ai_testing/openevals/tests/test_multi_model_ab.py \\
        --bot=test_agent --env=dev -v -s

    pytest tdi_ai_testing/openevals/tests/test_multi_model_ab.py \\
        --bot=ask_bt --model-a anthropic.claude-3-sonnet-20240229-v1:0 \\
        --model-b us.anthropic.claude-3-7-sonnet-20250219-v1:0 -v
"""

import pytest
import time
import statistics
from datetime import datetime, timezone
from typing import Any
from dataclasses import dataclass, field

from langchain_aws import ChatBedrock
from tdi_ai_testing.openevals.legacy import create_bedrock_llm_judge
from tdi_ai_testing.openevals.llm import create_bedrock_judge_llm


def _get_config():
    from tdi_ai_testing.openevals.tests.conftest import get_test_config
    return get_test_config


# ═══════════════════════════════════════════════════════════════════════════════
#  Constants & Marker
# ═══════════════════════════════════════════════════════════════════════════════

pytestmark = [pytest.mark.ab_testing, pytest.mark.openevals]

MODEL_PRICING = {
    "anthropic.claude-3-sonnet-20240229-v1:0": {"input": 0.003, "output": 0.015},
    "us.anthropic.claude-3-7-sonnet-20250219-v1:0": {"input": 0.003, "output": 0.015},
    "anthropic.claude-3-haiku-20240307-v1:0": {"input": 0.00025, "output": 0.00125},
    "anthropic.claude-3-5-sonnet-20241022-v2:0": {"input": 0.003, "output": 0.015},
}

SIGNIFICANCE_THRESHOLD = 0.05


# ═══════════════════════════════════════════════════════════════════════════════
#  Data Classes
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ModelResult:
    example_id: str
    model_id: str
    scores: dict[str, float] = field(default_factory=dict)
    latency_seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    raw_output: str = ""
    error: str | None = None


@dataclass
class ABSummary:
    model_a: str
    model_b: str
    dataset_size: int = 0
    scores_a: dict[str, float] = field(default_factory=dict)
    scores_b: dict[str, float] = field(default_factory=dict)
    latency_a: dict[str, float] = field(default_factory=dict)
    latency_b: dict[str, float] = field(default_factory=dict)
    cost_a: float = 0.0
    cost_b: float = 0.0
    winner: str = ""
    quality_delta: float = 0.0
    latency_delta_pct: float = 0.0
    cost_delta_pct: float = 0.0
    statistical_significant: bool = False
    p_value: float = 1.0


# ═══════════════════════════════════════════════════════════════════════════════
#  Helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _get_model_pair(request) -> tuple[str, str]:
    cfg = _get_config()()
    default = cfg.bedrock_model_id

    model_a = getattr(request.config, "_model_a", None) or default
    model_b = getattr(request.config, "_model_b", None) or default

    if model_a == model_b:
        pytest.skip(
            f"A/B test skipped — both models resolve to '{model_a}'. "
            "Provide --model-a and --model-b CLI flags to compare two different models."
        )
    return model_a, model_b


def _get_llm(model_id: str) -> ChatBedrock:
    return create_bedrock_judge_llm(_get_config(), model_id=model_id)


def _load_ab_dataset(bot_config) -> "list[dict[str, Any]] | str":
    from tdi_ai_testing.openevals.tests.conftest import load_bot_dataset
    return load_bot_dataset(bot_config.bot_name, env=bot_config.env)


def _build_evaluator(dimension: str, judge_model_id: str):
    prompts = {
        "correctness": (
            "Evaluate if the response is factually correct given the context.\n\n"
            "Context: {context}\nQuestion: {inputs}\nResponse: {outputs}\n"
            "Reference: {reference_outputs}\n\n"
            "Score 1 if correct, 0 if incorrect. Consider partial credit (0.5)."
        ),
        "faithfulness": (
            "Evaluate whether EVERY claim in the response is supported by the context.\n\n"
            "Context: {context}\nQuestion: {inputs}\nResponse: {outputs}\n\n"
            "Score 1 if fully grounded, 0 if any claim is fabricated."
        ),
        "helpfulness": (
            "Evaluate the helpfulness of this response to the user.\n\n"
            "Question: {inputs}\nResponse: {outputs}\nReference: {reference_outputs}\n\n"
            "Score 0-1: 1 = very helpful and actionable, 0.5 = partial, 0 = unhelpful."
        ),
        "conciseness": (
            "Evaluate the conciseness of this response.\n\n"
            "Question: {inputs}\nResponse: {outputs}\n\n"
            "Score 0-1: 1 = perfectly concise, 0.5 = acceptable, 0 = verbose."
        ),
    }
    return create_bedrock_llm_judge(
        get_test_config=_get_config(),
        model_id=judge_model_id,
        prompt=prompts.get(dimension, prompts["correctness"]),
        feedback_key=f"ab_{dimension}",
    )


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _run_model(model_id: str, examples: list[dict], judge_model: str) -> list[ModelResult]:
    llm = _get_llm(model_id)
    results = []
    for ex in examples:
        start = time.time()
        try:
            resp = llm.invoke(ex["question"])
            raw_output = resp.content if hasattr(resp, "content") else str(resp)
        except Exception as e:
            results.append(ModelResult(example_id=ex["id"], model_id=model_id, error=str(e)))
            continue
        latency = time.time() - start

        mr = ModelResult(
            example_id=ex["id"],
            model_id=model_id,
            latency_seconds=latency,
            raw_output=raw_output,
            input_tokens=_estimate_tokens(ex["question"]),
            output_tokens=_estimate_tokens(raw_output),
        )

        for dim in ex.get("evaluation_dimensions", ["correctness", "faithfulness"]):
            ev = _build_evaluator(dim, judge_model)
            ev_result = ev(
                inputs=ex["question"],
                outputs=raw_output,
                reference_outputs=ex.get("reference_answer", ""),
                context=ex.get("context", ""),
            )
            mr.scores[dim] = float(ev_result.get("score", 0))

        results.append(mr)
    return results


def _build_summary(model_a, model_b, results_a, results_b) -> ABSummary:
    summary = ABSummary(model_a=model_a, model_b=model_b, dataset_size=len(results_a))

    dims = set()
    for r in results_a + results_b:
        dims.update(r.scores.keys())

    for dim in dims:
        sa = [r.scores.get(dim, 0) for r in results_a if r.error is None]
        sb = [r.scores.get(dim, 0) for r in results_b if r.error is None]
        summary.scores_a[dim] = statistics.mean(sa) if sa else 0
        summary.scores_b[dim] = statistics.mean(sb) if sb else 0

    lat_a = [r.latency_seconds for r in results_a if r.error is None]
    lat_b = [r.latency_seconds for r in results_b if r.error is None]
    if lat_a:
        lat_a.sort()
        summary.latency_a = {
            "mean": statistics.mean(lat_a),
            "p50": lat_a[len(lat_a) // 2],
            "p95": lat_a[int(len(lat_a) * 0.95)],
        }
    if lat_b:
        lat_b.sort()
        summary.latency_b = {
            "mean": statistics.mean(lat_b),
            "p50": lat_b[len(lat_b) // 2],
            "p95": lat_b[int(len(lat_b) * 0.95)],
        }

    # Winner by average quality
    avg_a = statistics.mean(summary.scores_a.values()) if summary.scores_a else 0
    avg_b = statistics.mean(summary.scores_b.values()) if summary.scores_b else 0
    summary.quality_delta = avg_a - avg_b
    if abs(summary.quality_delta) >= SIGNIFICANCE_THRESHOLD:
        summary.winner = model_a if summary.quality_delta > 0 else model_b
    else:
        summary.winner = "TIE"

    return summary


# ═══════════════════════════════════════════════════════════════════════════════
#  Fixtures
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def ab_model_pair(request):
    return _get_model_pair(request)


@pytest.fixture(scope="module")
def ab_results(bot_config, ab_model_pair, skip_if_no_api_key):
    model_a, model_b = ab_model_pair
    dataset = _load_ab_dataset(bot_config)
    judge = _get_config()().bedrock_model_id

    results_a = _run_model(model_a, dataset, judge)
    results_b = _run_model(model_b, dataset, judge)
    return results_a, results_b


@pytest.fixture(scope="module")
def ab_summary(ab_model_pair, ab_results):
    model_a, model_b = ab_model_pair
    results_a, results_b = ab_results
    return _build_summary(model_a, model_b, results_a, results_b)


# ═══════════════════════════════════════════════════════════════════════════════
#  Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestABQuality:
    """Pairwise quality comparison — shared across all bots."""

    def test_quality_scores_above_gate(self, bot_config, ab_summary, html_report):
        """Both models should meet minimum quality thresholds."""
        thresholds = bot_config.quality_gate_thresholds
        failures = []
        for dim, threshold in thresholds.items():
            for label, scores in [("A", ab_summary.scores_a), ("B", ab_summary.scores_b)]:
                val = scores.get(dim, 0)
                if val < threshold:
                    failures.append(f"Model {label} {dim}={val:.2f} < {threshold}")

        html_report.detail(
            f"A/B Quality Scores — {bot_config.bot_name}",
            table=(
                ["Dimension", "Model A", "Model B"],
                [
                    [dim, html_report.sc(ab_summary.scores_a.get(dim, 0)),
                     html_report.sc(ab_summary.scores_b.get(dim, 0))]
                    for dim in sorted(set(list(ab_summary.scores_a) + list(ab_summary.scores_b)))
                ],
            ),
        )

        assert not failures, f"Quality gate failures: {failures}"


class TestABLatency:
    """Latency profiling — shared across all bots."""

    def test_latency_report(self, bot_config, ab_summary, html_report):
        html_report.detail(
            f"A/B Latency — {bot_config.bot_name}",
            meta=[
                ("Model A", ab_summary.model_a),
                ("Model A P50", f"{ab_summary.latency_a.get('p50', 0):.2f}s"),
                ("Model B", ab_summary.model_b),
                ("Model B P50", f"{ab_summary.latency_b.get('p50', 0):.2f}s"),
            ],
        )


class TestABWinner:
    """Winner declaration — shared across all bots."""

    def test_declare_winner(self, bot_config, ab_summary, html_report):
        html_report.detail(
            f"A/B Winner — {bot_config.bot_name}",
            meta=[
                ("Winner", ab_summary.winner),
                ("Quality delta", f"{ab_summary.quality_delta:+.4f}"),
                ("Threshold", str(SIGNIFICANCE_THRESHOLD)),
            ],
        )

        print(f"\n{'='*50}")
        print(f"[{bot_config.bot_name}] A/B TEST WINNER: {ab_summary.winner}")
        print(f"{'='*50}")
        print(f"Quality delta: {ab_summary.quality_delta:+.4f}")
