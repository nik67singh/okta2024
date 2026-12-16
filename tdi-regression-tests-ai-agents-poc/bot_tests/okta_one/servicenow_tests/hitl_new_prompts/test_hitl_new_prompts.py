"""New HITL prompt probes provided by the dev team — one prompt per real-world
example, split out from grouped multi-topic messages so each exercises a
single, distinct form/ticket flow. Goal: confirm the bot's "a few more
details" dynamic form renders correctly for these topics and that a ticket
gets created end-to-end.

All tests run through the same catalog_test_runner as every other category.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import load_test_data, run_catalog_test

_DATA_DIR = Path(__file__).parent
_DATA_FILE = _DATA_DIR / "test_data.json"
_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "hitl_new_prompts"

_ALL_CASES = load_test_data(_DATA_FILE)


@pytest.mark.catalog
@pytest.mark.hitl_new_prompts
@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("case", _ALL_CASES, ids=lambda c: c["test_id"])
async def test_hitl_new_prompts(user_creds, case, request, catalog_page):
    """Parametrized test for all new HITL prompt probes."""
    await run_catalog_test(user_creds, case, _SCREENSHOT_DIR, request, page=catalog_page, data_file=_DATA_FILE)
