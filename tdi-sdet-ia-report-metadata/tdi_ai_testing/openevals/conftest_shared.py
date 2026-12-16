"""Shared helpers for agent-scoped OpenEvals `conftest.py` modules."""

from __future__ import annotations

from typing import Any, Callable

import pytest

from tdi_ai_testing.openevals.fixtures import (
    configure_openevals_runtime,
    html_report,
    skip_if_no_api_key,
)


ConfigResolver = Callable[..., Any]


def create_agent_conftest(agent_slug: str, get_test_config: ConfigResolver):
    """Create common OpenEvals conftest artifacts for a specific agent."""

    resolved_cfg = get_test_config(agent_key=agent_slug)
    configure_openevals_runtime(resolved_cfg)

    @pytest.fixture(scope="session")
    def test_config():
        return resolved_cfg

    @pytest.fixture(scope="session")
    def bedrock_model():
        return resolved_cfg.bedrock_model_id

    exports = [
        "test_config",
        "bedrock_model",
        "skip_if_no_api_key",
        "html_report",
    ]

    return resolved_cfg, test_config, bedrock_model, exports


__all__ = [
    "create_agent_conftest",
    "skip_if_no_api_key",
    "html_report",
]
