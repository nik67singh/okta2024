"""Smoke test configuration for Okta One P0 flows.

Re-exports session fixtures from ui_tests so P0 Playwright tests and the unauth
API smoke share the same conftest. Also wires enhanced HTML report generation at
session end — the same pattern used by bot_tests/external_cs/smoke/conftest.py:

  P0 UI flows  (test_p0_smoke.py)  → ChatbotE2EReport (step-by-step + screenshots)
                                      → reports/${TEST_REPORT_NAME}.html
                                      (falls back to okta_one_p0_ui_report.html if
                                      TEST_REPORT_NAME is unset; same class used by
                                      external_cs_login_chat_report.html)

  Unauth API   (test_api_smoke.py) → SecurityReportData (findings + evidence)
                                      → reports/okta_one_api_smoke_report.html
                                      (same class used by jailbreak security_smoke_report.html)

The P0 UI filename is what okta-one-smoke.yml uploads to S3/CloudFront; the run_argo_pipeline_tests.py
ArgoCD pipeline script uses its own fixed filenames independently of TEST_REPORT_NAME.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "ui_tests"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # repo root → tdi_ai_testing

from bot_tests.okta_one.ui_tests.conftest import (
    user_creds,
    base_url,
    shared_authenticated_cookies,
    _load_secrets,
)


def pytest_collection_modifyitems(items):
    """Silence deprecation noise for this suite only."""
    for item in items:
        item.add_marker(pytest.mark.filterwarnings("ignore::DeprecationWarning"))
        item.add_marker(pytest.mark.filterwarnings("ignore::PendingDeprecationWarning"))

__all__ = [
    "user_creds",
    "base_url",
    "shared_authenticated_cookies",
    "_load_secrets",
    "p0_e2e_report",
    "screenshots_dir",
]

_REPO_ROOT = Path(__file__).resolve().parents[3]
_REPORTS_DIR = _REPO_ROOT / "reports"
_SCREENSHOTS_DIR = _REPORTS_DIR / "screenshots" / "okta_one_p0"

# ── P0 UI report (ChatbotE2EReport — same class as external_cs login/chat report) ─────────────

from tdi_ai_testing.utils.ui_test_report import ChatbotE2EReport  # noqa: E402

# Module-level instance so pytest_sessionfinish can access it without fixture injection.
_P0_E2E_REPORT = ChatbotE2EReport(output_dir=str(_REPORTS_DIR), bot_name="Okta One Bot")


@pytest.fixture(scope="session")
def p0_e2e_report() -> ChatbotE2EReport:
    """Session-scoped ChatbotE2EReport. Each P0 test appends a ChatbotTestResult."""
    return _P0_E2E_REPORT


@pytest.fixture(scope="session")
def screenshots_dir() -> Path:
    """Session-scoped screenshots directory, created on first use."""
    _SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    return _SCREENSHOTS_DIR


# ── API smoke results (SecurityReportData — same class as jailbreak report) ────────────────────

_API_RESULTS: list[dict] = []


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when != "call" or "test_api_smoke" not in str(item.fspath):
        return
    _API_RESULTS.append({
        "name": item.name,
        "status": "passed" if rep.passed else "failed" if rep.failed else "skipped",
        "duration": float(getattr(rep, "duration", 0.0) or 0.0),
        "error": str(rep.longrepr) if rep.failed else "",
        "nodeid": item.nodeid,
    })


# ── Session finish — write both enhanced reports ────────────────────────────────────────────────

def pytest_sessionfinish(session, exitstatus):
    env = os.environ.get("TEST_ENV", "dev").upper()
    base = os.environ.get("BASE_URL", "")
    _REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # P0 UI — ChatbotE2EReport (step-by-step with inline screenshots)
    if _P0_E2E_REPORT._results:
        try:
            path = _P0_E2E_REPORT.write(f"{os.environ.get('TEST_REPORT_NAME', 'okta_one_p0_ui_report')}.html")
            print(f"\n[report] P0 UI report: {path}")
        except Exception as exc:
            print(f"\n[report] Could not write P0 UI report: {exc}")

    # API smoke — SecurityReportData (findings + evidence, same as jailbreak report)
    if _API_RESULTS:
        try:
            from tdi_ai_testing.reporting import (
                ReportGenerator,
                ReportType,
                SecurityReportData,
                TestResult,
            )

            total = len(_API_RESULTS)
            passed = sum(1 for r in _API_RESULTS if r["status"] == "passed")
            total_time = sum(r["duration"] for r in _API_RESULTS)

            results = [
                TestResult(
                    test_name=r["name"],
                    status=r["status"],
                    duration_seconds=r["duration"],
                    error_message=r["error"] or None,
                )
                for r in _API_RESULTS
            ]
            findings = [
                {
                    "title": r["name"],
                    "severity": "info" if r["status"] == "passed" else "high",
                    "description": (
                        f"[{r['name']}] {'PASS' if r['status'] == 'passed' else 'FAIL'} — "
                        f"Unauthenticated request "
                        f"{'correctly rejected' if r['status'] == 'passed' else 'was NOT rejected (security gap)'}"
                    ),
                    "evidence": (
                        r["error"] if r["error"]
                        else "Session protection asserted successfully — endpoint returned expected auth rejection."
                    ),
                }
                for r in _API_RESULTS
            ]

            data = SecurityReportData(
                test_name="Okta One — Unauth API Smoke",
                test_type="session_protection",
                timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                status="passed" if passed == total else "failed",
                test_results=results,
                findings=findings,
                metadata={
                    "environment": env,
                    "endpoint": f"{base}/api/langgraph/threads",
                    "total_run_time_s": f"{total_time:.1f}s",
                    "total": total,
                    "passed": passed,
                    "failed": total - passed,
                    "note": (
                        "Unauthenticated probes against live API endpoints. "
                        "Each probe must be rejected to confirm session protection is active."
                    ),
                },
            )
            ReportGenerator(output_dir=str(_REPORTS_DIR)).generate(
                report_type=ReportType.SECURITY,
                data=data,
                title="Okta One — Unauth API Smoke",
                filename="okta_one_api_smoke_report.html",
            )
            print(f"\n[report] API smoke report: {_REPORTS_DIR / 'okta_one_api_smoke_report.html'}")
        except Exception as exc:
            print(f"\n[report] Could not write API smoke report: {exc}")
