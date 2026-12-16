"""Build the unified integration-test HTML + JSON report from pytest-json output.

Extracted from the inline heredoc in
``.github/workflows/integration-with-unified-reporting.yml``. The heredoc broke
the workflow because the embedded Python sat at column 1 — outside the ``run: |``
block scalar — making the file invalid YAML. As a standalone script it is valid,
lintable, and testable.

Reads ``reports/pytest_report.json`` and writes
``reports/unified_integration_report.html`` (+ JSON) via the unified reporting
system. Reads run context from env: AGENT, TEST_ENV, PROFILE, TEST_TIMESTAMP.

    python tdi_ai_testing/tools/build_unified_integration_report.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from tdi_ai_testing.reporting import (  # noqa: E402
    IntegrationReportData,
    ReportGenerator,
    ReportType,
    TestResult,
)


def main() -> None:
    json_file = Path("reports/pytest_report.json")
    if not json_file.exists():
        print("⚠️ JSON report not found, skipping unified report generation")
        return

    with open(json_file) as f:
        pytest_data = json.load(f)

    # Convert pytest results to IntegrationReportData
    test_results = []
    for test in pytest_data.get("tests", []):
        outcome = test["outcome"]
        status = "passed" if outcome == "passed" else "failed" if outcome == "failed" else "skipped"
        test_results.append(TestResult(
            test_name=test["nodeid"].split("::")[-1],
            status=status,
            duration_seconds=test.get("call", {}).get("duration", 0) if status != "skipped" else 0,
            error_message=test.get("call", {}).get("longrepr", None) if status == "failed" else None,
            metadata={
                "test_file": test["nodeid"].split("::")[0],
                "outcome": outcome,
            },
        ))

    summary = pytest_data.get("summary", {})
    data = IntegrationReportData(
        test_suite=f"{os.environ.get('AGENT', 'external_cs')} Integration Tests",
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        total_tests=summary.get("total", 0),
        passed=summary.get("passed", 0),
        failed=summary.get("failed", 0),
        skipped=summary.get("skipped", 0),
        duration_seconds=pytest_data.get("duration", 0),
        test_results=test_results,
        metadata={
            "agent": os.environ.get("AGENT", "external_cs"),
            "environment": os.environ.get("TEST_ENV", "dev"),
            "profile": os.environ.get("PROFILE", "smoke"),
            "test_timestamp": os.environ.get("TEST_TIMESTAMP", ""),
        },
    )

    generator = ReportGenerator(output_dir="reports")
    result = generator.generate(
        report_type=ReportType.INTEGRATION,
        data=data,
        title=f"Integration Tests - {data.metadata['agent']} [{data.metadata['environment']}]",
        filename="unified_integration_report.html",
    )
    print(f"✅ Unified report generated: {result['html']}")
    print(f"✅ JSON data exported: {result['json']}")


if __name__ == "__main__":
    main()
