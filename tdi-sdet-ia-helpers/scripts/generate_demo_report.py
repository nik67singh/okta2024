"""
Generate demo report from recent test run using Unified Report Generator.
"""

import sys
sys.path.insert(0, '/Users/himanshutiwari/Documents/OKTA_WORKSPACE/tdi-sdet-ia')

from tdi_ai_testing.reporting import (
    ReportGenerator,
    ReportType,
    IntegrationReportData,
    TestResult,
)
from datetime import datetime

# Create test results from the test run
test_results = [
    TestResult(
        test_name="test_external_cs_endpoint_reachable",
        status="passed",
        duration_seconds=2.1,
        metadata={
            "endpoint": "https://ai-agents.dev.agents.okta.com/api/v1/chat/wait",
            "http_status": 200,
            "response_size": "312 bytes"
        }
    ),
    TestResult(
        test_name="test_external_cs_idgw_auth_helper_init",
        status="passed",
        duration_seconds=7.8,
        metadata={
            "idgw_url": "https://ai-agents.dev.agents.okta.com/api",
            "auth_configured": True,
            "totp_configured": True
        }
    ),
    TestResult(
        test_name="test_external_cs_config_loaded",
        status="passed",
        duration_seconds=0.3,
        metadata={
            "bot_name": "external_cs",
            "endpoint": "https://ai-agents.dev.agents.okta.com/api"
        }
    ),
]

# Create integration report data
data = IntegrationReportData(
    test_suite="External CS - Simple Integration Tests",
    timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    total_tests=3,
    passed=3,
    failed=0,
    skipped=0,
    duration_seconds=12.7,
    test_results=test_results,
    metadata={
        "environment": "DEV",
        "bot": "external_cs",
        "aws_profile": "okta-bt-ia-devprod-cicd",
        "aws_region": "us-west-2"
    }
)

# Generate report
print("\n" + "="*80)
print("GENERATING INTEGRATION TEST REPORT")
print("="*80)

generator = ReportGenerator(output_dir="reports/demo")
result = generator.generate(
    report_type=ReportType.INTEGRATION,
    data=data,
    title="External CS Integration Tests - Live Run",
    filename="integration_test_demo_report.html"
)

print(f"\n✅ Report Generated Successfully!")
print(f"\n📄 HTML Report: {result['html']}")
print(f"📄 JSON Report: {result['json']}")
print(f"\n💡 Opening in browser...")

import subprocess
subprocess.run(["open", str(result['html'])])

print("\n" + "="*80)
