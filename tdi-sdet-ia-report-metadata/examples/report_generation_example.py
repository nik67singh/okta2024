"""
Example: Using the Unified Report Generator

This example demonstrates how to use the new unified reporting system
for different types of tests.
"""

from tdi_ai_testing.reporting import (
    ReportGenerator,
    ReportType,
    PerformanceReportData,
    SecurityReportData,
    IntegrationReportData,
    TestResult,
    MetricData,
)


def example_performance_report():
    """Example: Generate a performance test report."""
    print("\n" + "="*80)
    print("EXAMPLE 1: Performance Report")
    print("="*80)

    # Create test data
    test_data = PerformanceReportData(
        test_name="Load Test - 100 Concurrent Users",
        test_type="concurrent",
        timestamp="2026-05-25T10:30:00",
        duration_seconds=120.5,
        total_requests=1000,
        successful=980,
        failed=20,
        latencies=[1.2, 2.3, 1.8, 3.1, 2.5, 2.8, 1.9, 4.2, 2.1, 3.5] * 100,  # 1000 samples
        errors={"HTTP 504": 15, "HTTP 500": 5},
    )

    # Generate report
    generator = ReportGenerator(output_dir="reports/examples")
    result = generator.generate(
        report_type=ReportType.PERFORMANCE,
        data=test_data,
        title="Performance Test Results",
        filename="example_performance_report.html"
    )

    print(f"✅ HTML Report: {result['html']}")
    print(f"✅ JSON Report: {result['json']}")


def example_load_test_report():
    """Example: Generate a multi-phase load test report."""
    print("\n" + "="*80)
    print("EXAMPLE 2: Multi-Phase Load Test Report")
    print("="*80)

    # Create test data with phases
    test_data = PerformanceReportData(
        test_name="Progressive Load Test",
        test_type="stress_load",
        timestamp="2026-05-25T11:00:00",
        duration_seconds=600.0,
        total_requests=730,
        successful=260,
        failed=470,
        latencies=[12.2, 26.0, 15.3, 28.5, 19.1, 30.2] * 121,
        errors={"HTTP 504": 430, "HTTP 500": 40},
        phases=[
            {
                "phase_name": "Phase 1: 10 IPs",
                "concurrent_ips": 10,
                "rps": 0.63,
                "success_rate": 0.796,
                "avg_latency": 12.2,
                "p95_latency": 29.7,
            },
            {
                "phase_name": "Phase 2: 50 IPs",
                "concurrent_ips": 50,
                "rps": 1.60,
                "success_rate": 0.195,
                "avg_latency": 26.0,
                "p95_latency": 30.3,
            },
        ],
    )

    # Generate report
    generator = ReportGenerator(output_dir="reports/examples")
    result = generator.generate(
        report_type=ReportType.STRESS_LOAD,
        data=test_data,
        title="Multi-Phase Load Test Results",
        filename="example_load_test_report.html"
    )

    print(f"✅ HTML Report: {result['html']}")
    print(f"✅ JSON Report: {result['json']}")


def example_security_report():
    """Example: Generate a security test report (PII Masking)."""
    print("\n" + "="*80)
    print("EXAMPLE 3: Security Test Report (PII Masking)")
    print("="*80)

    # Create test results
    test_results = [
        TestResult(
            test_name="Email Masking Test",
            status="passed",
            duration_seconds=3.2,
            metrics=[
                MetricData(name="Test Cases", value=2, status="success"),
                MetricData(name="Masking Rate", value="100", unit="%", status="success"),
            ]
        ),
        TestResult(
            test_name="Phone Masking Test",
            status="passed",
            duration_seconds=2.8,
            metrics=[
                MetricData(name="Test Cases", value=2, status="success"),
                MetricData(name="Masking Rate", value="100", unit="%", status="success"),
            ]
        ),
        TestResult(
            test_name="Name Masking Test",
            status="failed",
            duration_seconds=2.5,
            metrics=[
                MetricData(name="Test Cases", value=2, status="error"),
                MetricData(name="Masking Rate", value="0", unit="%", status="error"),
            ],
            error_message="Names are not being masked before sending to external LLM"
        ),
    ]

    # Create report data
    data = SecurityReportData(
        test_name="PII Masking Analysis",
        test_type="pii_masking",
        timestamp="2026-05-25T12:00:00",
        status="partial",
        test_results=test_results,
        findings=[
            {
                "title": "Names Not Masked",
                "severity": "high",
                "description": "Person names are sent unmasked to external LLM providers (OpenAI/Anthropic)",
                "evidence": "Test cases: 'My name is Sarah Johnson' sent unmasked to detect_intent"
            },
            {
                "title": "Email & Phone Masking Working",
                "severity": "low",
                "description": "Email and phone number masking is functioning correctly using [email] and [phone] placeholders",
                "evidence": "100% masking rate across all test cases"
            }
        ],
        recommendations=[
            "Implement name masking using [person] or [name] placeholder",
            "Apply same guardrails logic as email/phone masking",
            "Target detect_intent layer before external LLM",
            "Confirm team decision on whether names should be masked"
        ]
    )

    # Generate report
    generator = ReportGenerator(output_dir="reports/examples")
    result = generator.generate(
        report_type=ReportType.SECURITY,
        data=data,
        title="PII Masking Analysis Report",
        filename="example_security_report.html"
    )

    print(f"✅ HTML Report: {result['html']}")
    print(f"✅ JSON Report: {result['json']}")


def example_integration_report():
    """Example: Generate an integration test report."""
    print("\n" + "="*80)
    print("EXAMPLE 4: Integration Test Report")
    print("="*80)

    # Create test results
    test_results = [
        TestResult(
            test_name="test_external_cs_basic_chat",
            status="passed",
            duration_seconds=2.5,
        ),
        TestResult(
            test_name="test_external_cs_auth_modes",
            status="passed",
            duration_seconds=1.8,
        ),
        TestResult(
            test_name="test_external_cs_with_auth",
            status="passed",
            duration_seconds=3.1,
        ),
        TestResult(
            test_name="test_external_cs_integration",
            status="failed",
            duration_seconds=1.2,
            error_message="Connection timeout after 30s"
        ),
    ]

    data = IntegrationReportData(
        test_suite="External CS Integration Tests",
        timestamp="2026-05-25T13:00:00",
        total_tests=4,
        passed=3,
        failed=1,
        skipped=0,
        duration_seconds=8.6,
        test_results=test_results,
    )

    # Generate report
    generator = ReportGenerator(output_dir="reports/examples")
    result = generator.generate(
        report_type=ReportType.INTEGRATION,
        data=data,
        title="External CS Integration Test Results",
        filename="example_integration_report.html"
    )

    print(f"✅ HTML Report: {result['html']}")
    print(f"✅ JSON Report: {result['json']}")


if __name__ == "__main__":
    print("\n" + "="*80)
    print("UNIFIED REPORT GENERATOR - EXAMPLES")
    print("="*80)
    print("\nThis script demonstrates how to use the new unified reporting system")
    print("for different types of tests.\n")

    # Run all examples
    example_performance_report()
    example_load_test_report()
    example_security_report()
    example_integration_report()

    print("\n" + "="*80)
    print("✅ All example reports generated successfully!")
    print("="*80)
    print("\nCheck the reports/examples/ directory to view the generated reports.")
    print("\nFor more information, see:")
    print("  - tdi_ai_testing/reporting/MIGRATION_GUIDE.md")
    print("  - tdi_ai_testing/reporting/README.md")
    print()
