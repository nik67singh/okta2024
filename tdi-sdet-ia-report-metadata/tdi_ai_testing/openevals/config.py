"""Shared, agent-agnostic OpenEvals configuration utilities."""

from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tdi_ai_testing.config.loader import get_loader, load_agent_config


@dataclass
class OpenEvalsConfig:
    """Resolved OpenEvals runtime configuration for an agent/environment."""

    env: str
    env_upper: str
    agent_slug: str
    agent_id: str
    agent_name: str

    aws_region: str
    aws_profile: str
    bedrock_model_id: str

    langsmith_project: str
    langsmith_endpoint: str

    quality_gate_thresholds: dict[str, float]
    hallucination_score_limits: dict[str, float]
    regression_tolerance: float
    regression_baseline: dict[str, float]

    # Single dataset per bot — CSV path (or None → use langsmith_dataset)
    dataset_path: Path | None = None
    langsmith_dataset: str | None = None
    eval_types: list[str] = field(default_factory=lambda: ["hallucination", "llm_judge", "semantic_similarity"])

    endpoint: str = ""
    graph_id: str = ""
    deployment_name: str = ""


def _resolve_env(env: str | None) -> str:
    return (env or os.getenv("TEST_ENV") or os.getenv("DEPLOY_ENV") or "dev").lower()


def _parse_json_dict(name: str, default: dict[str, float]) -> dict[str, float]:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return default


def build_openevals_config(agent_slug: str, env: str | None = None) -> OpenEvalsConfig:
    """Build a shared OpenEvals config object for a specific agent and environment."""

    resolved_env = _resolve_env(env)
    env_upper = resolved_env.upper()

    agent_cfg = load_agent_config(agent_slug)

    aws_region = os.getenv(f"AWS_REGION_{env_upper}", os.getenv("AWS_DEFAULT_REGION", "us-west-2"))
    aws_profile = os.getenv(
        f"AWS_PROFILE_{env_upper}",
        os.getenv("AWS_PROFILE", os.getenv("DEFAULT_AWS_PROFILE", "okta-bt-genai-infra-dev")),
    )
    bedrock_model_id = os.getenv(
        f"BEDROCK_MODEL_ID_{env_upper}",
        os.getenv("BEDROCK_MODEL_ID", agent_cfg.bedrock_model_id or "anthropic.claude-3-sonnet-20240229-v1:0"),
    )

    langsmith_project = (
        os.getenv(f"OPENEVALS_LANGSMITH_PROJECT_{env_upper}")
        or os.getenv(f"LANGSMITH_PROJECT_{env_upper}")
        or os.getenv("LANGCHAIN_PROJECT")
        or f"{agent_cfg.slug}-openevals-{resolved_env}"
    )
    langsmith_endpoint = (
        os.getenv("LANGCHAIN_API_URL")
        or os.getenv("LANGCHAIN_ENDPOINT")
        or os.getenv("LANGSMITH_ENDPOINT")
        or "https://api.smith.langchain.com"
    )

    quality_gate_thresholds = _parse_json_dict(
        f"QUALITY_GATE_THRESHOLDS_{env_upper}",
        {"correctness": 0.7, "faithfulness": 0.7, "helpfulness": 0.7, "relevance": 0.7},
    )
    hallucination_score_limits = _parse_json_dict(
        f"HALLUCINATION_SCORE_LIMITS_{env_upper}",
        {"critical": 0.0, "high": 0.3, "medium": 0.5, "low": 0.7},
    )
    regression_tolerance = float(os.getenv(f"REGRESSION_TOLERANCE_{env_upper}", "0.10"))
    regression_baseline = _parse_json_dict(f"REGRESSION_BASELINE_{env_upper}", {})

    return OpenEvalsConfig(
        env=resolved_env,
        env_upper=env_upper,
        agent_slug=agent_cfg.slug,
        agent_id=agent_cfg.agent_id,
        agent_name=agent_cfg.name,
        aws_region=aws_region,
        aws_profile=aws_profile,
        bedrock_model_id=bedrock_model_id,
        langsmith_project=langsmith_project,
        langsmith_endpoint=langsmith_endpoint,
        quality_gate_thresholds=quality_gate_thresholds,
        hallucination_score_limits=hallucination_score_limits,
        regression_tolerance=regression_tolerance,
        regression_baseline=regression_baseline,
        dataset_path=agent_cfg.get_dataset_path(resolved_env, "openevals"),
        langsmith_dataset=agent_cfg.get_langsmith_dataset(),
        eval_types=agent_cfg.eval_types,
        endpoint=agent_cfg.get_endpoint(resolved_env),
        graph_id=agent_cfg.get_graph_id(resolved_env) or "",
        deployment_name=agent_cfg.deployment_name or "",
    )


def load_agent_dataset(
    agent_slug: str,
    env: str = "dev",
    test_type: str = "openevals",
) -> list[dict[str, Any]] | str:
    """
    Load the agent's dataset for *env* and *test_type*.

    Resolution order:
      1. CSV file at  bot_tests/<slug>/<test_type>/testdata/<env>/<filename>
         Returns: list[dict] parsed from the CSV rows.
      2. No CSV configured → return the LangSmith dataset name (str).
         The caller is responsible for pulling data from LangSmith.

    Raises:
        ValueError: if neither a CSV nor a LangSmith dataset is configured.
    """
    agent_cfg = load_agent_config(agent_slug)
    dataset_path = agent_cfg.get_dataset_path(env, test_type)

    if dataset_path is not None:
        with open(dataset_path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            return [row for row in reader]

    langsmith_name = agent_cfg.get_langsmith_dataset()
    if langsmith_name:
        return langsmith_name

    raise ValueError(
        f"No dataset configured for agent='{agent_slug}', env='{env}', test_type='{test_type}'. "
        f"Set environments.{env}.dataset in agents_config.json or provide a langsmith_dataset."
    )


def list_available_agents() -> list[str]:
    """List agent slugs defined in agents_config.json."""
    return get_loader().list_available_agents()
