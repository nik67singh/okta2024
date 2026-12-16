"""Edge case tests — designed to expose bugs in Okta One bot.

Covers: state management, hallucination, input handling, routing,
permissions, security, ambiguity, loop behavior, and context retention.

Test data is split across batch files for organization.
All tests run through the same catalog_test_runner.
"""

from __future__ import annotations

import datetime
import os
from pathlib import Path

import pytest

from bot_tests.okta_one.servicenow_tests.catalog_test_runner import load_test_data, run_catalog_test

_DATA_DIR = Path(__file__).parent
_SCREENSHOT_DIR = Path(__file__).resolve().parents[4] / "reports" / "screenshots" / "edge_cases"

_ALL_CASES = []
for data_file in sorted(_DATA_DIR.glob("test_data*.json")):
    if "batch6" in data_file.name:
        continue  # bulk tests have their own runner (test_bulk_tickets.py)
    _ALL_CASES.extend(load_test_data(data_file))

_DAILY_BATCH_SIZE = 20


def _select_daily_cases(all_cases: list) -> list:
    """Rotate through all_cases in daily slices (day-of-year mod num_slots) so
    the pipeline doesn't run all of them every time — no cursor/state file, so
    nothing to corrupt; the same calendar day always maps to the same slice.
    Set EDGE_CASES_FULL_RUN=1 to force the complete set (e.g. for a release check).
    """
    if os.getenv("EDGE_CASES_FULL_RUN") == "1" or len(all_cases) <= _DAILY_BATCH_SIZE:
        return all_cases
    num_slots = -(-len(all_cases) // _DAILY_BATCH_SIZE)
    day_slot = datetime.date.today().timetuple().tm_yday % num_slots
    return all_cases[day_slot * _DAILY_BATCH_SIZE:(day_slot + 1) * _DAILY_BATCH_SIZE]


_DAILY_CASES = _select_daily_cases(_ALL_CASES)


@pytest.mark.catalog
@pytest.mark.edge_cases
@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("case", _DAILY_CASES, ids=lambda c: c["test_id"])
async def test_edge_cases(user_creds, case, request, catalog_page):
    """Parametrized test for today's rotating slice of edge case probes
    (see _select_daily_cases — set EDGE_CASES_FULL_RUN=1 to run all of them)."""
    await run_catalog_test(user_creds, case, _SCREENSHOT_DIR, request, page=catalog_page)
