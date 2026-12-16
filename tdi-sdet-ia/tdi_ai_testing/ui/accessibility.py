"""axe-core accessibility scans for Playwright pages (needs the ``regression-tests`` extra).

    from tdi_ai_testing.ui.accessibility import scan_page, assert_no_violations

    result = await scan_page(page, "login_page", Path("reports/axe"))   # saves <name>.json
    assert_no_violations(result)                                         # fail on critical/serious

``scan_page`` only reports. Use ``assert_no_violations`` where a test should actually fail
on accessibility regressions.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from playwright.async_api import Page

_RESULT_TYPES = {"resultTypes": ["violations", "passes", "incomplete"]}
DEFAULT_FAIL_IMPACTS = ("critical", "serious")


async def scan_page(page: Page, page_name: str, results_dir: Path | None = None) -> dict:
    """Run axe-core on the current page; optionally save ``<results_dir>/<page_name>.json``."""
    from axe_playwright_python.async_playwright import Axe  # imported here: optional dependency

    results = await Axe().run(page, options=_RESULT_TYPES)
    response = results.response
    response["page_name"] = page_name
    response["page_url"] = page.url
    if results_dir is not None:
        results_dir = Path(results_dir)
        results_dir.mkdir(parents=True, exist_ok=True)
        (results_dir / f"{page_name}.json").write_text(json.dumps(response, indent=2))
    return response


def violations_by_impact(response: dict) -> dict[str, list[dict]]:
    """``{impact: [violation, ...]}`` from an axe response (impact may be 'minor'..'critical' or None)."""
    grouped: dict[str, list[dict]] = {}
    for violation in response.get("violations", []):
        grouped.setdefault(violation.get("impact") or "unknown", []).append(violation)
    return grouped


def assert_no_violations(response: dict, impacts: Iterable[str] = DEFAULT_FAIL_IMPACTS) -> None:
    """Fail with a readable list if the scan found violations of the given impacts."""
    impacts = tuple(impacts)
    found = [v for impact, items in violations_by_impact(response).items() if impact in impacts for v in items]
    if found:
        lines = [f"- [{v.get('impact')}] {v.get('id')}: {v.get('help', '')} ({len(v.get('nodes', []))} element(s))"
                 for v in found]
        raise AssertionError(f"{len(found)} accessibility violation(s) on {response.get('page_url', '?')}:\n"
                             + "\n".join(lines))
