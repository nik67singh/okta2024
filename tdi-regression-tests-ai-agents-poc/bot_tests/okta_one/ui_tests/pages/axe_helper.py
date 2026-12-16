"""Real axe-core accessibility scanning for Okta One UI pages.

Report-only by design: callers should not assert on the scan result. Findings
are written to a JSON file per page and later rendered into one consolidated
HTML report by generate_accessibility_report.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

from axe_playwright_python.async_playwright import Axe
from playwright.async_api import Page

_RESULT_TYPES = {"resultTypes": ["violations", "passes", "incomplete"]}


async def scan_page(page: Page, page_name: str, results_dir: Path) -> Dict:
    """Run an axe-core scan against the current page and save the raw results.

    Args:
        page: the Playwright page to scan (already navigated to the target URL).
        page_name: short slug used for the output filename, e.g. "login_page".
        results_dir: directory to write "<page_name>.json" into (created if missing).

    Returns:
        The raw axe-core response dict (violations/passes/incomplete + page url).
    """
    axe = Axe()
    results = await axe.run(page, options=_RESULT_TYPES)
    response = results.response
    response["page_name"] = page_name
    response["page_url"] = page.url

    results_dir.mkdir(parents=True, exist_ok=True)
    output_path = results_dir / f"{page_name}.json"
    output_path.write_text(json.dumps(response, indent=2))

    print(
        f"  [axe] {page_name}: {len(response.get('violations', []))} violations, "
        f"{len(response.get('passes', []))} passed, "
        f"{len(response.get('incomplete', []))} incomplete "
        f"→ {output_path}",
        flush=True,
    )
    return response
