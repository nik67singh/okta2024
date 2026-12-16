"""Context-retention probes: does the bot correctly REMEMBER a detail from
earlier in an ongoing chat, rather than the topic-SWITCHING concern the
sequential_multi_category tests cover?

Each scenario creates a real ticket, then (optionally after unrelated small
talk) asks the bot to recall the case number it already gave — checking it
repeats the actual number rather than hallucinating a new one or forgetting.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import (
    load_test_data,
    run_context_retention_test,
)

_DATA_DIR = Path(__file__).parent
_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "context_retention"

_SCENARIOS = load_test_data(_DATA_DIR / "test_data.json")


@pytest.mark.catalog
@pytest.mark.context_retention
@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("scenario", _SCENARIOS, ids=lambda s: s["test_id"])
async def test_context_retention(user_creds, scenario, request, catalog_page):
    """Parametrized test for each context-retention scenario."""
    await run_context_retention_test(user_creds, scenario, _SCREENSHOT_DIR, request, page=catalog_page)
