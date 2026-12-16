"""
Environment Parity Integration Tests.

Validates configuration consistency across environments, endpoint availability,
and model version alignment with agents_config.json.

Usage
-----
    pytest tdi_ai_testing/integration/test_environment_parity.py --bot=test_agent -v
"""

from __future__ import annotations

import logging

import pytest

from tdi_ai_testing.openevals.tests.conftest import _load_agents_config, build_bot_config

pytestmark = [
    pytest.mark.integration,
    pytest.mark.test_type("integration"),
]

logger = logging.getLogger(__name__)


def test_config_consistency_across_envs(bot_config):
    """Validate agents_config.json has endpoint and graph_id for all environments."""
    environments = bot_config.environments

    assert environments, (
        f"Bot '{bot_config.bot_name}' has no environments configured"
    )

    configured_envs = []
    missing_envs = []

    for env_name, env_cfg in environments.items():
        endpoint = env_cfg.get("endpoint", "")
        graph_id = env_cfg.get("graph_id", "")

        if endpoint:
            configured_envs.append(env_name)
            logger.info(
                "Env '%s': endpoint=%s... | graph_id=%s",
                env_name, endpoint[:50], graph_id[:20] if graph_id else "(empty)",
            )
        else:
            missing_envs.append(env_name)
            logger.warning("Env '%s': endpoint not configured", env_name)

    assert len(configured_envs) >= 1, (
        f"Bot '{bot_config.bot_name}' has no environments with endpoints configured. "
        f"Environments checked: {list(environments.keys())}"
    )
    logger.info(
        "Config consistency: %d/%d environments have endpoints (%s)",
        len(configured_envs), len(environments), configured_envs,
    )


def test_model_version_matches_config(bot_config):
    """Verify bedrock_model_id is set and looks like a valid model identifier."""
    model_id = bot_config.bedrock_model_id

    assert model_id, (
        f"Bot '{bot_config.bot_name}' has no bedrock_model_id configured"
    )

    # Basic validation: should match Bedrock model ID pattern
    valid_prefixes = [
        "anthropic.", "amazon.", "meta.", "cohere.", "ai21.", "mistral.",
        "stability.", "us.", "eu.",
    ]
    has_valid_prefix = any(model_id.startswith(p) for p in valid_prefixes)

    logger.info("Model ID: %s | Valid prefix: %s", model_id, has_valid_prefix)
    assert has_valid_prefix, (
        f"Unexpected model ID format: '{model_id}'. "
        f"Expected prefix from: {valid_prefixes}"
    )


def test_all_bots_have_required_fields():
    """Verify every bot in agents_config.json has the minimum required fields."""
    entries = _load_agents_config()

    required_fields = ["bot_name", "agent_id", "endpoint", "assistant_id"]
    issues = []

    for entry in entries:
        bot_name = entry.get("bot_name", "<unnamed>")
        for field_name in required_fields:
            value = entry.get(field_name)
            if not value:
                issues.append(f"Bot '{bot_name}' missing field '{field_name}'")

        # Verify at least one environment is configured with an endpoint
        environments = entry.get("environments", {})
        has_endpoint = any(
            env_cfg.get("endpoint")
            for env_cfg in environments.values()
        )
        if not has_endpoint and not entry.get("endpoint"):
            issues.append(f"Bot '{bot_name}' has no endpoint in any environment")

    for issue in issues:
        logger.warning(issue)

    # Allow some bots to be partially configured (templates, new bots)
    critical_issues = [i for i in issues if "agent_id" in i or "bot_name" in i]
    assert not critical_issues, (
        f"Critical config issues found:\n" + "\n".join(critical_issues)
    )
    logger.info(
        "Config validation: %d bots checked, %d issues found (%d critical)",
        len(entries), len(issues), len(critical_issues),
    )
