"""Sequential multi-category ticket creation, in ONE continuous chat session.

Unlike every other catalog test (fresh browser + login per single prompt),
this sends several DIFFERENT-category requests one after another in the same
thread — after step N's ticket is created, step N+1's prompt is sent as the
next message in that same conversation. Verifies the bot creates a genuinely
new, distinct ticket for each category switch rather than reusing/duplicating
an earlier one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import (
    load_test_data,
    run_sequential_multi_category_test,
)

_DATA_DIR = Path(__file__).parent
_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "sequential_multi_category"

_SCENARIOS = load_test_data(_DATA_DIR / "test_data.json")


@pytest.mark.catalog
@pytest.mark.sequential_multi_category
@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("scenario", _SCENARIOS, ids=lambda s: s["test_id"])
async def test_sequential_multi_category(user_creds, scenario, request, catalog_page):
    """Parametrized test for each sequential multi-category scenario."""
    await run_sequential_multi_category_test(user_creds, scenario, _SCREENSHOT_DIR, request, page=catalog_page)
