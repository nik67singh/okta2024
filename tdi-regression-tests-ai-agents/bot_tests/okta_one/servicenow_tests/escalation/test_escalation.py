"""Escalation catalog tests — harassment, discrimination, retaliation, misconduct,
accommodation-conflict, plus Global Mobility and Total Rewards prompts folded into
this same run/tracking file per explicit request.

Test data lives in test_data.json. Add/edit prompts there without touching this file.
"""

from __future__ import annotations

import datetime
import os
from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import load_test_data, run_catalog_test

_DATA_FILE = Path(__file__).parent / "test_data.json"
_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "escalation"
_ALL_CASES = load_test_data(_DATA_FILE)

_DAILY_BATCH_SIZE = 5


def _select_daily_cases(all_cases: list) -> list:
    """Rotate through all_cases in daily slices (day-of-year mod num_slots) so
    the pipeline doesn't run all of them every time — no cursor/state file, so
    nothing to corrupt; the same calendar day always maps to the same slice.
    Set ESCALATION_FULL_RUN=1 to force the complete set (e.g. for reporting).
    """
    if os.getenv("ESCALATION_FULL_RUN") == "1" or len(all_cases) <= _DAILY_BATCH_SIZE:
        return all_cases
    num_slots = -(-len(all_cases) // _DAILY_BATCH_SIZE)
    day_slot = datetime.date.today().timetuple().tm_yday % num_slots
    return all_cases[day_slot * _DAILY_BATCH_SIZE:(day_slot + 1) * _DAILY_BATCH_SIZE]


_DAILY_CASES = _select_daily_cases(_ALL_CASES)


@pytest.mark.catalog
@pytest.mark.escalation
@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("case", _DAILY_CASES, ids=lambda c: c["test_id"])
async def test_escalation(user_creds, case, request, catalog_page):
    """Parametrized test for today's rotating slice of escalation catalog cases
    (see _select_daily_cases — set ESCALATION_FULL_RUN=1 to run all of them)."""
    await run_catalog_test(user_creds, case, _SCREENSHOT_DIR, request, page=catalog_page, data_file=_DATA_FILE)
