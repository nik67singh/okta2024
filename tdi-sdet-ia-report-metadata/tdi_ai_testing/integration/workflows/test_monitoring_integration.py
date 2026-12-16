"""Dedicated integration suite split from OpenEvals integration-style checks."""

from __future__ import annotations

import os
import statistics

import pytest

from tdi_ai_testing.openevals.config import load_agent_dataset


pytestmark = [
    pytest.mark.integration,
    pytest.mark.test_type("integration"),
]


def test_langsmith_tracing_runtime_enabled(integration_config):
    """Validate tracing-related environment configuration is correctly applied."""
    assert os.getenv("LANGCHAIN_TRACING_V2", "").lower() == "true"
    assert os.getenv("LANGCHAIN_PROJECT") == integration_config.langsmith_project
    assert os.getenv("LANGCHAIN_ENDPOINT") == integration_config.langsmith_endpoint
    assert os.getenv("LANGSMITH_ENDPOINT") == integration_config.langsmith_endpoint


def test_project_routing_for_current_environment(integration_config):
    """Ensure environment-specific LangSmith project routing is present."""
    project = integration_config.langsmith_project
    env = integration_config.env

    assert project
    assert env in {"dev", "uat", "prod", "test", "eval"}
    assert (
        project.startswith("openevals")
        or project.startswith("react-agent")
        or project.startswith(integration_config.agent_slug)
        or project == "ai-testing"
    )


def test_golden_dataset_contract(integration_config):
    """Verify golden dataset structure for selected agent/environment."""
    dataset = load_agent_dataset(
        agent_slug=integration_config.agent_slug,
        env=integration_config.env,
        test_type="openevals",
    )

    assert dataset
    required_keys = {"id", "category", "question", "context", "reference_answer"}
    for example in dataset:
        assert required_keys.issubset(example.keys())


def test_quality_gate_configuration_contract(integration_config):
    """Validate quality gate threshold config expected by integration flows."""
    thresholds = integration_config.quality_gate_thresholds
    required_dims = {"correctness", "faithfulness", "relevance", "composite"}

    assert required_dims.issubset(thresholds.keys())
    for dim in required_dims:
        value = thresholds[dim]
        assert isinstance(value, (int, float))
        assert 0 <= float(value) <= 1


def test_regression_baseline_contract(integration_config):
    """Validate regression-related config contract for integration gate checks."""
    tolerance = integration_config.regression_tolerance
    baseline = integration_config.regression_baseline

    assert isinstance(tolerance, float)
    assert 0 <= tolerance <= 1
    assert isinstance(baseline, dict)

    for key, value in baseline.items():
        assert isinstance(key, str)
        assert isinstance(value, (int, float))
        assert 0 <= float(value) <= 1


def test_category_breakdown_from_expected_scores(integration_config):
    """Migrate category-breakdown style check using dataset expected score contracts."""
    dataset = load_agent_dataset(
        agent_slug=integration_config.agent_slug,
        env=integration_config.env,
        test_type="openevals",
    )

    category_scores: dict[str, list[float]] = {}
    for example in dataset:
        category = example["category"]
        expected_min = float(example.get("expected_min_score", 0.0))
        category_scores.setdefault(category, []).append(expected_min)

    assert category_scores

    weakest_category = None
    weakest_avg = 1.0
    for category, scores in category_scores.items():
        avg_score = statistics.mean(scores)
        if avg_score < weakest_avg:
            weakest_avg = avg_score
            weakest_category = category

    assert weakest_category is not None
    assert 0 <= weakest_avg <= 1
