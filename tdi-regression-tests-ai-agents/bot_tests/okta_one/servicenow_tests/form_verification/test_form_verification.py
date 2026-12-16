"""Form/Category verification batch.

Three verification layers per case, only the last of which can fail a test:
  1. Expected Category  — informational only, logged as [FORM CHECK]
  2. Expected Form name — informational only, logged as [FORM CHECK]
  3. Ticket creation    — the hard pass/fail (same case-number-or-error rule
     used by every other catalog test)

Category/Form are read from the bot's own confirmation-card ("Summary of
form") text — when the bot never shows one (e.g. it declines or errors out
before reaching a confirmation card), the check reports "not visible"
rather than failing the test.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import load_test_data, run_form_category_test

_DATA_DIR = Path(__file__).parent
_DATA_FILE = _DATA_DIR / "test_data.json"
_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "form_verification"

_ALL_CASES = load_test_data(_DATA_FILE)


@pytest.mark.catalog
@pytest.mark.form_verification
@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("case", _ALL_CASES, ids=lambda c: c["test_id"])
async def test_form_verification(user_creds, case, request, catalog_page):
    """Parametrized test for all form/category verification probes."""
    await run_form_category_test(user_creds, case, _SCREENSHOT_DIR, request, page=catalog_page)
