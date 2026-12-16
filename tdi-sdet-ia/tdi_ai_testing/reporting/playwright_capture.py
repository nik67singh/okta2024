"""Screenshot-per-test capture for Playwright tests (no monkey-patching).

    async def test_login(tdi_page, tdi_screenshot):     # fixture from tdi_ai_testing.pytest_fixtures
        try:
            ...
        finally:
            await tdi_screenshot(tdi_page, "REQ-12-login")

Each screenshot is saved under ``TDI_SCREENSHOT_DIR`` (default ``reports/screenshots``)
and recorded with ``record_property("screenshot", <path>)``: JUnit XML (use
``-o junit_family=legacy``; xunit2 drops properties) and pytest-html can pick it up.
The path is also attached to the test item as ``item._tdi_screenshots`` so a card
report (``report_ctx(..., screenshots=[...])``) can embed it.
"""

from __future__ import annotations

import os
import re
from pathlib import Path


def screenshot_dir() -> Path:
    return Path(os.environ.get("TDI_SCREENSHOT_DIR") or "reports/screenshots")


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:120] or "screenshot"


async def capture(page, name: str, *, record_property=None, item=None, full_page: bool = True) -> str | None:
    """Save a screenshot and record its path. Never raises: a failed screenshot must not hide the test result."""
    folder = screenshot_dir()
    path = folder / f"{_safe(name)}.png"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(path), full_page=full_page)
    except Exception as exc:
        if record_property:
            record_property("screenshot_error", str(exc)[:200])
        return None
    if record_property:
        record_property("screenshot", str(path))
    if item is not None:
        item._tdi_screenshots = [*getattr(item, "_tdi_screenshots", []), str(path)]
    return str(path)
