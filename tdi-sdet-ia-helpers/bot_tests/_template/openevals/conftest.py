"""Pytest configuration scaffold for [AGENT-SLUG] OpenEvals tests."""

from tdi_ai_testing.openevals.config import build_openevals_config
from tdi_ai_testing.openevals.conftest_shared import (
    create_agent_conftest,
    html_report,
    skip_if_no_api_key,
)


def _get_test_config(env: str | None = None, agent_key: str | None = None):
    return build_openevals_config(agent_slug=(agent_key or "[AGENT-SLUG]"), env=env)


_RESOLVED_CFG, test_config, bedrock_model, _exports = create_agent_conftest(
    "[AGENT-SLUG]",
    _get_test_config,
)


__all__ = [
    *_exports,
]
