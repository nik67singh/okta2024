"""Okta One's binding of the shared card-report engine (tdi_ai_testing/reporting/pytest_card_report.py).

Every subsuite conftest imports report_ctx / pytest_runtest_makereport from here and calls
write_report() once at pytest_sessionfinish, instead of hand-rolling its own fixture and its own
HTML renderer. The rendering/hook logic itself now lives in the shared engine — this module just
pre-binds Okta One's filename/title/footer conventions so none of the existing call sites
(bot_tests/okta_one/conftest.py, security/conftest.py, servicenow_tests/conftest.py,
ui_tests/conftest.py) need to change: same names, same defaults, same output filenames as before
this file became a wrapper.
"""

from __future__ import annotations

from pathlib import Path

from tdi_ai_testing.reporting.pytest_card_report import (  # noqa: F401
    _RESULTS,
    pytest_runtest_makereport,
    record_result,
    report_ctx,
)
from tdi_ai_testing.reporting.pytest_card_report import write_report as _write_report
from tdi_ai_testing.reporting.pytest_card_report import write_report_from_results as _write_report_from_results

_FOOTER_LABEL = "Okta One"


def write_report(
    suite_name: str,
    output_dir: str = "reports",
    *,
    title: str | None = None,
    filename: str | None = None,
) -> Path | None:
    """Flush this session's accumulated results into one shared-layout HTML report."""
    return _write_report(
        suite_name,
        output_dir,
        title=title or f"Okta One — {suite_name.replace('_', ' ').title()} Report",
        filename=filename or f"okta_one_{suite_name}_report.html",
        footer_label=_FOOTER_LABEL,
    )


def write_report_from_results(
    results: list[dict],
    suite_name: str,
    output_dir: str = "reports",
    *,
    title: str | None = None,
    filename: str | None = None,
) -> Path | None:
    """Render an externally-supplied results list with the same shared layout.

    For merging results collected across separate pytest sessions — e.g. HITL's
    3 parallel shards each write their own ``okta_one_servicenow_report.json``
    sidecar; the aggregate job concatenates those and calls this to produce one
    combined report instead of uploading 3 separate shard reports.
    """
    return _write_report_from_results(
        results,
        suite_name,
        output_dir,
        title=title or f"Okta One — {suite_name.replace('_', ' ').title()} Report",
        filename=filename or f"okta_one_{suite_name}_report.html",
        footer_label=_FOOTER_LABEL,
    )
