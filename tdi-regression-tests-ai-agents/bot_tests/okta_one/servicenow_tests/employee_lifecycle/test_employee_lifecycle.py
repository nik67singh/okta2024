"""Employee Lifecycle catalog tests — Data Change, Verification, Immigration, Onboarding, Offboarding, Resignation.

Test data lives in test_data.json. Add/edit prompts there without touching this file.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import load_test_data, run_catalog_test

_DATA_FILE = Path(__file__).parent / "test_data.json"
_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "employee_lifecycle"
_TEST_CASES = load_test_data(_DATA_FILE)


@pytest.mark.catalog
@pytest.mark.employee_lifecycle
@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("case", _TEST_CASES, ids=lambda c: c["test_id"])
async def test_employee_lifecycle(user_creds, case, request, catalog_page):
    """Parametrized test for employee lifecycle catalog cases."""
    await run_catalog_test(user_creds, case, _SCREENSHOT_DIR, request, page=catalog_page)
