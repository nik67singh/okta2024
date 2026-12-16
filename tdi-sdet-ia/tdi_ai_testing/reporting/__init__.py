"""
Unified Reporting Module for TDI SDET Testing Framework.

This module provides a centralized reporting system for all test types:
- Performance tests (load, stress, concurrent)
- Security tests (PII, hallucination, cost)
- Integration tests
- Smoke tests
- Evaluation tests

Usage:
    from tdi_ai_testing.reporting import ReportGenerator, ReportType, ReportData

    generator = ReportGenerator(output_dir="reports")
    report = generator.generate(
        report_type=ReportType.PERFORMANCE,
        data=report_data,
        title="Load Test Results"
    )
"""

from .unified_report_generator import (
    ReportGenerator,
    ReportType,
    ReportData,
    PerformanceReportData,
    SecurityReportData,
    IntegrationReportData,
    TestResult,
    MetricData,
)

__all__ = [
    "ReportGenerator",
    "ReportType",
    "ReportData",
    "PerformanceReportData",
    "SecurityReportData",
    "IntegrationReportData",
    "TestResult",
    "MetricData",
]
