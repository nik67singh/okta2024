"""Shared Playwright fixtures and report hooks for UI tests.

Generates a rich custom HTML report with inline screenshots at:
  reports/ui_report_<timestamp>.html

Run with:
  pytest ui_tests/ -v                  # headless (default)
  pytest ui_tests/ -v --headed         # watch the browser
  pytest ui_tests/ -v --browser firefox
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from ui_tests.ui_report import UITestReport

_TRACE_DIR = Path("reports/playwright-traces")

# Session-level report collector
_report: UITestReport | None = None


def _get_report() -> UITestReport:
    global _report
    if _report is None:
        _report = UITestReport(title="UI Test Report — Okta")
    return _report


# ── Browser configuration ────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {
        **browser_context_args,
        "viewport": {"width": 1280, "height": 720},
        "ignore_https_errors": True,
    }


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    return {**browser_type_launch_args}


# ── Per-test fixtures ─────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _start_tracing(request, context):
    context.tracing.start(screenshots=True, snapshots=True, sources=False)
    request.node._tracing_stopped = False
    yield
    if not getattr(request.node, "_tracing_stopped", False):
        _stop_tracing(context)


@pytest.fixture
def assert_log(request):
    """Fixture that lets tests record what they checked.

    Usage inside a test::

        def test_example(page, assert_log):
            page.goto(URL)
            assert_log("Page title contains 'Okta'", page.title())
            expect(page).to_have_title(re.compile(r"Okta"))
    """
    request.node._ui_assertions = []

    def _log(check: str, actual: str = ""):
        request.node._ui_assertions.append({"check": check, "actual": actual})

    return _log


# ── Report hook: capture artifacts + write custom report ──────────────────────

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Capture screenshots/traces and collect results for the custom report."""
    outcome = yield
    report = outcome.get_result()

    if report.when != "call":
        return

    page = item.funcargs.get("page")
    context = item.funcargs.get("context")
    if page is None:
        return

    # -- Capture artifacts -----------------------------------------------------
    try:
        url = page.url
    except Exception:
        url = ""

    browser_name = (
        item.callspec.params.get("browser_name", "chromium")
        if hasattr(item, "callspec") else "chromium"
    )

    # Always capture a viewport screenshot (pass or fail)
    screenshot_bytes = None
    try:
        screenshot_bytes = page.screenshot(type="png")
    except Exception:
        pass

    full_screenshot_bytes = None
    trace_path = None

    if report.failed:
        try:
            full_screenshot_bytes = page.screenshot(type="png", full_page=True)
        except Exception:
            pass

        if context:
            try:
                _TRACE_DIR.mkdir(parents=True, exist_ok=True)
                safe_name = item.name.replace("[", "_").replace("]", "")
                trace_path = str(_TRACE_DIR / f"{safe_name}.zip")
                context.tracing.stop(path=trace_path)
                item._tracing_stopped = True
            except Exception:
                _stop_tracing(context)
                item._tracing_stopped = True
                trace_path = None
    else:
        _stop_tracing(context)
        item._tracing_stopped = True

    error_text = ""
    if report.failed and report.longreprtext:
        error_text = report.longreprtext

    assertions = getattr(item, "_ui_assertions", [])

    _get_report().add_result(
        name=item.name,
        passed=report.passed,
        duration_s=report.duration,
        url=url,
        browser=browser_name,
        error=error_text,
        screenshot_png=screenshot_bytes,
        full_page_screenshot_png=full_screenshot_bytes,
        trace_path=trace_path,
        assertions=assertions,
    )

    # Also embed in pytest-html (if active)
    _embed_in_pytest_html(report, item, screenshot_bytes, url, browser_name)


def pytest_sessionfinish(session, exitstatus):
    """Write the custom HTML report and upload to S3 (primary + backup)."""
    report = _get_report()
    if not report._results:
        return

    ui_report_path = report.write()
    print(f"\n  UI Report (primary): {ui_report_path}")

    try:
        from tdi_ai_testing.utils.report_publisher import upload_file_to_s3

        key = upload_file_to_s3(
            str(ui_report_path),
            category="ui-tests",
            metadata={"report_type": "primary", "framework": "playwright"},
        )
        if key:
            print(f"  Uploaded UI report to S3: {key}")
        else:
            # Primary upload failed — fall back to basic pytest-html report
            pytest_html_path = getattr(session.config.option, "htmlpath", None)
            if pytest_html_path and Path(pytest_html_path).exists():
                backup_key = upload_file_to_s3(
                    pytest_html_path,
                    category="ui-tests",
                    metadata={"report_type": "fallback", "framework": "pytest-html"},
                )
                if backup_key:
                    print(f"  Uploaded fallback pytest-html report to S3: {backup_key}")
    except Exception as exc:
        print(f"  S3 upload skipped: {exc}")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _stop_tracing(context):
    try:
        context.tracing.stop()
    except Exception:
        pass


def _embed_in_pytest_html(report, item, screenshot_bytes, url, browser_name):
    """Embed test details as a structured card in the pytest-html report."""
    try:
        import base64
        import html as html_module
        from pytest_html import extras as px

        extra = getattr(report, "extras", [])

        status_color = '#4CAF50' if report.passed else '#f44336'
        status_label = 'PASSED' if report.passed else 'FAILED'
        test_name = item.name

        error_html = ''
        if report.failed and report.longreprtext:
            error_text = html_module.escape(report.longreprtext[:1500])
            error_html = f'''
            <div style="padding:10px 14px;border-bottom:1px solid #f0f0f0;background:#fff8f8;">
                <div style="font-size:10px;font-weight:bold;color:#d32f2f;text-transform:uppercase;margin-bottom:4px;">Error Details</div>
                <div style="padding:8px;background:#ffebee;border-radius:4px;font-family:monospace;font-size:11px;white-space:pre-wrap;max-height:200px;overflow-y:auto;color:#c62828;">{error_text}</div>
            </div>'''

        screenshot_html = ''
        if screenshot_bytes:
            b64 = base64.b64encode(screenshot_bytes).decode()
            screenshot_html = f'''
            <div style="padding:10px 14px;">
                <details>
                    <summary style="cursor:pointer;font-size:10px;font-weight:bold;color:#6A1B9A;text-transform:uppercase;">Screenshot</summary>
                    <img src="data:image/png;base64,{b64}" style="max-width:500px;width:100%;margin-top:6px;border:1px solid #e0e0e0;border-radius:4px;" />
                </details>
            </div>'''

        card_html = f'''
        <div style="border:2px solid #e0e0e0;border-radius:10px;margin:12px 0;overflow:hidden;font-family:-apple-system,BlinkMacSystemFont,sans-serif;box-shadow:0 2px 8px rgba(0,0,0,0.06);">
            <div style="padding:10px 14px;background:linear-gradient(135deg,#f8f9fa,#fff);border-bottom:1px solid #e0e0e0;display:flex;align-items:center;justify-content:space-between;">
                <div>
                    <span style="font-size:13px;font-weight:700;color:#222;">{html_module.escape(test_name)}</span>
                </div>
                <span style="background:{status_color};color:#fff;padding:3px 10px;border-radius:12px;font-size:10px;font-weight:bold;">{status_label}</span>
            </div>
            <div style="padding:10px 14px;border-bottom:1px solid #f0f0f0;font-size:11px;color:#666;">
                <b>URL:</b> {html_module.escape(url or 'N/A')} | <b>Browser:</b> {html_module.escape(browser_name)}
            </div>
            {error_html}
            {screenshot_html}
        </div>'''

        extra.append(px.html(card_html))
        report.extras = extra
    except Exception:
        pass
