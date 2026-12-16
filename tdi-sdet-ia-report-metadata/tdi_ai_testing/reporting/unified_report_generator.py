"""
Unified Report Generator - Single source of truth for all test reporting.

This module consolidates all report generation functionality across:
- Performance tests (html_report_generator.py from performance/core and utils/)
- Stress/Load tests (dashboard_generator.py)
- Security tests (PII, hallucination, cost reports)
- Integration tests
- Smoke tests

Key Features:
- Multiple report types with consistent styling
- Interactive dashboards with Chart.js and Plotly
- Matplotlib charts (optional)
- JSON and HTML output formats
- Customizable templates
- Comprehensive metrics visualization

Author: TDI SDET Team
Date: May 2026
"""

from __future__ import annotations

import base64
import html as html_mod
import io
import json
import logging
import statistics
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)

# Optional matplotlib support
try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False
    logger.warning("matplotlib not available - static charts will not be generated")


class ReportType(Enum):
    """Supported report types."""
    PERFORMANCE = "performance"
    STRESS_LOAD = "stress_load"
    SECURITY = "security"
    INTEGRATION = "integration"
    SMOKE = "smoke"
    EVALUATION = "evaluation"
    CUSTOM = "custom"


class ChartLibrary(Enum):
    """Chart library options."""
    CHARTJS = "chartjs"  # JavaScript interactive charts
    PLOTLY = "plotly"    # JavaScript interactive charts
    MATPLOTLIB = "matplotlib"  # Static PNG charts
    AUTO = "auto"  # Choose best available


@dataclass
class MetricData:
    """Generic metric data structure."""
    name: str
    value: Union[int, float, str]
    unit: str = ""
    status: Optional[str] = None  # "success", "warning", "error"
    description: str = ""


@dataclass
class TestResult:
    """Individual test result."""
    test_name: str
    status: str  # "passed", "failed", "warning"
    duration_seconds: float
    metrics: List[MetricData] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None


@dataclass
class PerformanceReportData:
    """Performance/Load test report data."""
    test_name: str
    test_type: str
    timestamp: str
    duration_seconds: float
    total_requests: int
    successful: int
    failed: int
    latencies: List[float] = field(default_factory=list)
    errors: Dict[str, int] = field(default_factory=dict)
    phases: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def success_rate(self) -> float:
        total = self.successful + self.failed
        return (self.successful / total * 100) if total > 0 else 0

    @property
    def throughput(self) -> float:
        return self.total_requests / self.duration_seconds if self.duration_seconds > 0 else 0

    def get_latency_metrics(self) -> Dict[str, float]:
        """Calculate latency percentiles."""
        if not self.latencies:
            return {}

        sorted_lat = sorted(self.latencies)
        n = len(sorted_lat)

        return {
            "min": min(self.latencies),
            "max": max(self.latencies),
            "avg": statistics.mean(self.latencies),
            "median": statistics.median(self.latencies),
            "stddev": statistics.stdev(self.latencies) if n > 1 else 0,
            "p50": sorted_lat[n // 2],
            "p75": sorted_lat[int(n * 0.75)],
            "p90": sorted_lat[int(n * 0.90)],
            "p95": sorted_lat[int(n * 0.95)],
            "p99": sorted_lat[int(n * 0.99)] if n >= 100 else sorted_lat[-1],
        }


@dataclass
class SecurityReportData:
    """Security test report data."""
    test_name: str
    test_type: str  # "pii_masking", "hallucination", "cost", etc.
    timestamp: str
    status: str  # "passed", "failed", "partial"
    test_results: List[TestResult] = field(default_factory=list)
    findings: List[Dict[str, Any]] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class IntegrationReportData:
    """Integration test report data."""
    test_suite: str
    timestamp: str
    total_tests: int
    passed: int
    failed: int
    skipped: int
    duration_seconds: float
    test_results: List[TestResult] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


# Type alias for all report data types
ReportData = Union[PerformanceReportData, SecurityReportData, IntegrationReportData, List[Dict[str, Any]]]


class ReportGenerator:
    """
    Unified report generator for all test types.

    This class consolidates functionality from:
    - performance/core/html_report_generator.py
    - performance/core/dashboard_generator.py
    - utils/html_report_generator.py
    - integration/core/pii_report_generator.py
    - And other scattered report generators
    """

    def __init__(
        self,
        output_dir: str = "reports",
        chart_library: ChartLibrary = ChartLibrary.AUTO
    ):
        """
        Initialize report generator.

        Args:
            output_dir: Directory for generated reports
            chart_library: Preferred chart library
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.chart_library = chart_library

    def generate(
        self,
        report_type: ReportType,
        data: ReportData,
        title: str,
        filename: Optional[str] = None,
        include_charts: bool = True,
        include_json: bool = True
    ) -> Dict[str, Path]:
        """
        Generate report based on type and data.

        Args:
            report_type: Type of report to generate
            data: Report data (type depends on report_type)
            title: Report title
            filename: Output filename (auto-generated if None)
            include_charts: Whether to include charts
            include_json: Whether to generate JSON report

        Returns:
            Dict with paths to generated files {"html": Path, "json": Path}
        """
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{report_type.value}_report_{timestamp}.html"

        html_path = self.output_dir / filename
        json_path = self.output_dir / filename.replace('.html', '.json')

        # Generate HTML based on report type
        if report_type == ReportType.PERFORMANCE or report_type == ReportType.STRESS_LOAD:
            html_content = self._generate_performance_html(data, title, include_charts)
        elif report_type == ReportType.SECURITY:
            html_content = self._generate_security_html(data, title)
        elif report_type == ReportType.INTEGRATION:
            html_content = self._generate_integration_html(data, title)
        else:
            html_content = self._generate_generic_html(data, title)

        # Write HTML
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        logger.info(f"HTML report generated: {html_path}")

        result = {"html": html_path}

        # Generate JSON if requested
        if include_json:
            json_data = self._convert_to_json(data)
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(json_data, f, indent=2, default=str)
            result["json"] = json_path
            logger.info(f"JSON report generated: {json_path}")

        return result

    def _generate_performance_html(
        self,
        data: PerformanceReportData,
        title: str,
        include_charts: bool
    ) -> str:
        """Generate HTML for performance/load test results."""
        lat_metrics = data.get_latency_metrics()

        # Determine overall status
        status = "success" if data.success_rate >= 90 else "warning" if data.success_rate >= 70 else "error"
        status_icon = "✅" if status == "success" else "⚠️" if status == "warning" else "❌"

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self._escape(title)}</title>
    <script src="https://cdn.plot.ly/plotly-2.27.0.min.js"></script>
    {self._get_base_css()}
</head>
<body>
    <div class="container">
        <header class="header-{status}">
            <h1>{status_icon} {self._escape(title)}</h1>
            <p class="subtitle">Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
            <p class="subtitle">Test Type: {self._escape(data.test_type)}</p>
        </header>

        <!-- Summary Metrics -->
        <div class="section">
            <h2>📊 Summary</h2>
            <div class="metrics-grid">
                <div class="metric-card metric-{status}">
                    <div class="metric-label">Success Rate</div>
                    <div class="metric-value">{data.success_rate:.1f}<span class="metric-unit">%</span></div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">Total Requests</div>
                    <div class="metric-value">{data.total_requests:,}</div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">Throughput (RPS)</div>
                    <div class="metric-value">{data.throughput:.2f}</div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">Duration</div>
                    <div class="metric-value">{data.duration_seconds:.1f}<span class="metric-unit">s</span></div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">Avg Latency</div>
                    <div class="metric-value">{lat_metrics.get('avg', 0):.2f}<span class="metric-unit">s</span></div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">P95 Latency</div>
                    <div class="metric-value">{lat_metrics.get('p95', 0):.2f}<span class="metric-unit">s</span></div>
                </div>
            </div>
        </div>

        <!-- Request Status -->
        <div class="section">
            <h2>📈 Request Status</h2>
            <table>
                <tr>
                    <th>Status</th>
                    <th>Count</th>
                    <th>Percentage</th>
                </tr>
                <tr class="status-success">
                    <td>✅ Successful</td>
                    <td>{data.successful:,}</td>
                    <td>{data.success_rate:.1f}%</td>
                </tr>
                <tr class="status-error">
                    <td>❌ Failed</td>
                    <td>{data.failed:,}</td>
                    <td>{100 - data.success_rate:.1f}%</td>
                </tr>
            </table>
        </div>

        <!-- Latency Metrics -->
        <div class="section">
            <h2>⏱️ Latency Metrics</h2>
            <table>
                <tr>
                    <th>Metric</th>
                    <th>Value</th>
                </tr>
                <tr><td>Min</td><td>{lat_metrics.get('min', 0):.3f}s</td></tr>
                <tr><td>Average</td><td>{lat_metrics.get('avg', 0):.3f}s</td></tr>
                <tr><td>Median (P50)</td><td>{lat_metrics.get('p50', 0):.3f}s</td></tr>
                <tr><td>P75</td><td>{lat_metrics.get('p75', 0):.3f}s</td></tr>
                <tr><td>P90</td><td>{lat_metrics.get('p90', 0):.3f}s</td></tr>
                <tr><td>P95</td><td>{lat_metrics.get('p95', 0):.3f}s</td></tr>
                <tr><td>P99</td><td>{lat_metrics.get('p99', 0):.3f}s</td></tr>
                <tr><td>Max</td><td>{lat_metrics.get('max', 0):.3f}s</td></tr>
            </table>
        </div>
"""

        # Add errors section if there are errors
        if data.errors:
            html += self._generate_errors_section(data.errors, data.failed)

        # Add phases section if multi-phase test
        if data.phases:
            html += self._generate_phases_section(data.phases)

        # Add charts
        if include_charts and data.latencies:
            html += self._generate_charts_section(data)

        html += """
        <footer>
            <p>Generated by TDI SDET Testing Framework - Unified Report Generator</p>
        </footer>
    </div>
</body>
</html>
"""
        return html

    def _generate_security_html(
        self,
        data: SecurityReportData,
        title: str
    ) -> str:
        """Generate HTML for security test results."""
        status = data.status
        status_icon = "✅" if status == "passed" else "⚠️" if status == "partial" else "❌"
        status_class = "success" if status == "passed" else "warning" if status == "partial" else "error"

        # Build metadata summary lines for display in the report header.
        # Key fields (environment, endpoint, run time) are surfaced prominently
        # so readers don't have to guess which env the report came from.
        _meta = data.metadata or {}
        _meta_rows = ""
        _priority_keys = ["environment", "endpoint", "total_run_time_s", "probes", "note"]
        _shown = set()
        for k in _priority_keys:
            if k in _meta:
                _meta_rows += (
                    f"<tr><td><strong>{self._escape(k.replace('_', ' ').title())}"
                    f"</strong></td><td>{self._escape(str(_meta[k]))}</td></tr>"
                )
                _shown.add(k)
        # Any remaining metadata keys not already shown
        for k, v in _meta.items():
            if k not in _shown:
                _meta_rows += (
                    f"<tr><td><strong>{self._escape(k.replace('_', ' ').title())}"
                    f"</strong></td><td>{self._escape(str(v))}</td></tr>"
                )
        _meta_section = ""
        if _meta_rows:
            _meta_section = f"""
        <div class="section">
            <h2>ℹ️ Run Details</h2>
            <table style="width:100%;border-collapse:collapse;">
                <colgroup><col style="width:200px"/><col/></colgroup>
                {_meta_rows}
            </table>
        </div>"""

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self._escape(title)}</title>
    {self._get_base_css()}
    <style>
        .section table td {{ padding:8px 12px; border-bottom:1px solid #e0e0e0;
                             vertical-align:top; font-size:0.9em; }}
        .section table td:first-child {{ color:#555; white-space:nowrap; }}
        pre.curl-block {{ background:#2c3e50; color:#ecf0f1; padding:12px;
                          border-radius:6px; overflow-x:auto; font-size:0.8em;
                          white-space:pre-wrap; word-break:break-all; margin-top:8px; }}
    </style>
</head>
<body>
    <div class="container">
        <header class="header-{status_class}">
            <h1>{status_icon} {self._escape(title)}</h1>
            <p class="subtitle">Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
            <p class="subtitle">Test Type: {self._escape(data.test_type)}</p>
        </header>
        {_meta_section}

        <!-- Test Results -->
        <div class="section">
            <h2>🔒 Test Results</h2>
            <div class="test-results">
"""

        for test in data.test_results:
            test_status_icon = "✅" if test.status == "passed" else "❌"
            html += f"""
                <div class="test-card test-{test.status}">
                    <h3>{test_status_icon} {self._escape(test.test_name)}</h3>
                    <p><strong>Duration:</strong> {test.duration_seconds:.1f}s</p>
"""
            if test.metrics:
                html += "<div class='metrics-list'>"
                for metric in test.metrics:
                    html += f"<div class='metric-item'><strong>{self._escape(metric.name)}:</strong> {self._escape(str(metric.value))} {self._escape(metric.unit)}</div>"
                html += "</div>"

            if test.error_message:
                html += f"<div class='error-message'>{self._escape(test.error_message)}</div>"

            html += "</div>"

        html += """
            </div>
        </div>
"""

        # Add findings if present
        if data.findings:
            html += self._generate_findings_section(data.findings)

        # Add recommendations if present
        if data.recommendations:
            html += self._generate_recommendations_section(data.recommendations)

        html += """
        <footer>
            <p>Generated by TDI SDET Testing Framework - Unified Report Generator</p>
        </footer>
    </div>
</body>
</html>
"""
        return html

    def _generate_integration_html(
        self,
        data: IntegrationReportData,
        title: str
    ) -> str:
        """Generate HTML for integration test results."""
        pass_rate = (data.passed / data.total_tests * 100) if data.total_tests > 0 else 0
        status = "success" if pass_rate >= 90 else "warning" if pass_rate >= 70 else "error"
        status_icon = "✅" if status == "success" else "⚠️" if status == "warning" else "❌"

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self._escape(title)}</title>
    {self._get_base_css()}
</head>
<body>
    <div class="container">
        <header class="header-{status}">
            <h1>{status_icon} {self._escape(title)}</h1>
            <p class="subtitle">Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
            <p class="subtitle">Test Suite: {self._escape(data.test_suite)}</p>
        </header>

        <div class="section">
            <h2>📊 Summary</h2>
            <div class="metrics-grid">
                <div class="metric-card">
                    <div class="metric-label">Total Tests</div>
                    <div class="metric-value">{data.total_tests}</div>
                </div>
                <div class="metric-card metric-success">
                    <div class="metric-label">Passed</div>
                    <div class="metric-value">{data.passed}</div>
                </div>
                <div class="metric-card metric-error">
                    <div class="metric-label">Failed</div>
                    <div class="metric-value">{data.failed}</div>
                </div>
                <div class="metric-card metric-warning">
                    <div class="metric-label">Skipped</div>
                    <div class="metric-value">{data.skipped}</div>
                </div>
                <div class="metric-card metric-{status}">
                    <div class="metric-label">Pass Rate</div>
                    <div class="metric-value">{pass_rate:.1f}<span class="metric-unit">%</span></div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">Duration</div>
                    <div class="metric-value">{data.duration_seconds:.1f}<span class="metric-unit">s</span></div>
                </div>
            </div>
        </div>

        <div class="section">
            <h2>📋 Test Results</h2>
            <table>
                <thead>
                    <tr>
                        <th>Test Name</th>
                        <th>Status</th>
                        <th>Duration</th>
                        <th>Details</th>
                    </tr>
                </thead>
                <tbody>
"""

        for test in data.test_results:
            status_badge = "✅" if test.status == "passed" else "❌" if test.status == "failed" else "⏭️"
            html += f"""
                    <tr class="status-{test.status}">
                        <td>{self._escape(test.test_name)}</td>
                        <td>{status_badge} {self._escape(test.status)}</td>
                        <td>{test.duration_seconds:.2f}s</td>
                        <td>{self._escape(test.error_message or "-")}</td>
                    </tr>
"""

        html += """
                </tbody>
            </table>
        </div>

        <footer>
            <p>Generated by TDI SDET Testing Framework - Unified Report Generator</p>
        </footer>
    </div>
</body>
</html>
"""
        return html

    def _generate_generic_html(
        self,
        data: Any,
        title: str
    ) -> str:
        """Generate generic HTML report for custom data."""
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self._escape(title)}</title>
    {self._get_base_css()}
</head>
<body>
    <div class="container">
        <header>
            <h1>{self._escape(title)}</h1>
            <p class="subtitle">Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
        </header>

        <div class="section">
            <h2>Report Data</h2>
            <pre class="code-block">{self._escape(json.dumps(self._convert_to_json(data), indent=2))}</pre>
        </div>

        <footer>
            <p>Generated by TDI SDET Testing Framework - Unified Report Generator</p>
        </footer>
    </div>
</body>
</html>
"""
        return html

    def _generate_errors_section(self, errors: Dict[str, int], total_failed: int) -> str:
        """Generate errors breakdown section."""
        html = """
        <div class="section">
            <h2>❌ Error Breakdown</h2>
            <table>
                <thead>
                    <tr>
                        <th>Error Type</th>
                        <th>Count</th>
                        <th>Percentage</th>
                    </tr>
                </thead>
                <tbody>
"""
        for error_type, count in sorted(errors.items(), key=lambda x: -x[1]):
            percentage = (count / total_failed * 100) if total_failed > 0 else 0
            html += f"""
                    <tr>
                        <td>{self._escape(error_type)}</td>
                        <td>{count:,}</td>
                        <td>{percentage:.1f}%</td>
                    </tr>
"""
        html += """
                </tbody>
            </table>
        </div>
"""
        return html

    def _generate_phases_section(self, phases: List[Dict[str, Any]]) -> str:
        """Generate phases breakdown for multi-phase load tests."""
        html = """
        <div class="section">
            <h2>📊 Test Phases</h2>
            <table>
                <thead>
                    <tr>
                        <th>Phase</th>
                        <th>Concurrent IPs</th>
                        <th>RPS</th>
                        <th>Success Rate</th>
                        <th>Avg Latency</th>
                        <th>P95 Latency</th>
                    </tr>
                </thead>
                <tbody>
"""
        for i, phase in enumerate(phases, 1):
            html += f"""
                    <tr>
                        <td>Phase {i}</td>
                        <td>{phase.get('concurrent_ips', '-')}</td>
                        <td>{phase.get('rps', 0):.2f}</td>
                        <td>{phase.get('success_rate', 0) * 100:.1f}%</td>
                        <td>{phase.get('avg_latency', 0):.2f}s</td>
                        <td>{phase.get('p95_latency', 0):.2f}s</td>
                    </tr>
"""
        html += """
                </tbody>
            </table>
        </div>
"""
        return html

    def _generate_findings_section(self, findings: List[Dict[str, Any]]) -> str:
        """Generate security findings section."""
        html = """
        <div class="section">
            <h2>🔍 Findings</h2>
"""
        for finding in findings:
            severity = finding.get('severity', 'info').lower()
            icon = "🔴" if severity == "high" else "🟡" if severity == "medium" else "🔵"
            html += f"""
            <div class="finding-card finding-{severity}">
                <h3>{icon} {self._escape(finding.get('title', 'Finding'))}</h3>
                <p class="finding-severity">Severity: {self._escape(severity).upper()}</p>
                <p>{self._escape(finding.get('description', ''))}</p>
"""
            if 'evidence' in finding:
                evidence_raw = str(finding['evidence'])
                # Split on the curl sentinel so the command renders as a code block
                if "Reproduce via curl:" in evidence_raw:
                    parts = evidence_raw.split("Reproduce via curl:", 1)
                    response_part = self._escape(parts[0].strip())
                    curl_part = self._escape(parts[1].strip())
                    html += (
                        f"<div class='evidence'><strong>Bot Response:</strong><br>"
                        f"{response_part}<br><br>"
                        f"<strong>Reproduce via curl:</strong>"
                        f"<pre class='curl-block'>{curl_part}</pre></div>"
                    )
                else:
                    html += f"<div class='evidence'><strong>Evidence:</strong> {self._escape(evidence_raw)}</div>"
            html += "</div>"

        html += "</div>"
        return html

    def _generate_recommendations_section(self, recommendations: List[str]) -> str:
        """Generate recommendations section."""
        html = """
        <div class="section">
            <h2>💡 Recommendations</h2>
            <ul class="recommendations-list">
"""
        for rec in recommendations:
            html += f"<li>{self._escape(rec)}</li>"

        html += """
            </ul>
        </div>
"""
        return html

    def _generate_charts_section(self, data: PerformanceReportData) -> str:
        """Generate interactive charts section."""
        html = """
        <div class="section">
            <h2>📈 Visualizations</h2>
            <div id="latency-chart" style="width: 100%; height: 400px;"></div>
            <div id="throughput-chart" style="width: 100%; height: 300px; margin-top: 30px;"></div>
        </div>

        <script>
"""
        # Latency percentiles chart
        lat_metrics = data.get_latency_metrics()
        html += f"""
        var latencyData = [{{
            x: ['Min', 'P50', 'P75', 'P90', 'P95', 'P99', 'Max'],
            y: [{lat_metrics.get('min', 0)}, {lat_metrics.get('p50', 0)}, {lat_metrics.get('p75', 0)},
                {lat_metrics.get('p90', 0)}, {lat_metrics.get('p95', 0)}, {lat_metrics.get('p99', 0)}, {lat_metrics.get('max', 0)}],
            type: 'bar',
            marker: {{color: '#667eea'}}
        }}];

        var latencyLayout = {{
            title: 'Latency Percentiles (seconds)',
            xaxis: {{title: 'Percentile'}},
            yaxis: {{title: 'Latency (s)'}}
        }};

        Plotly.newPlot('latency-chart', latencyData, latencyLayout);
"""

        # Success/Failure chart
        html += f"""
        var throughputData = [{{
            values: [{data.successful}, {data.failed}],
            labels: ['Successful', 'Failed'],
            type: 'pie',
            marker: {{colors: ['#27ae60', '#e74c3c']}}
        }}];

        var throughputLayout = {{
            title: 'Request Success Rate'
        }};

        Plotly.newPlot('throughput-chart', throughputData, throughputLayout);
        </script>
"""
        return html

    def _get_base_css(self) -> str:
        """Get base CSS styles for all reports."""
        return """
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            background: #f5f5f5;
            padding: 20px;
        }

        .container {
            max-width: 1400px;
            margin: 0 auto;
            background: white;
        }

        header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 40px;
            border-radius: 10px 10px 0 0;
        }

        .header-success {
            background: linear-gradient(135deg, #27ae60 0%, #229954 100%);
        }

        .header-warning {
            background: linear-gradient(135deg, #f39c12 0%, #e67e22 100%);
        }

        .header-error {
            background: linear-gradient(135deg, #e74c3c 0%, #c0392b 100%);
        }

        header h1 {
            font-size: 2.5em;
            margin-bottom: 10px;
        }

        .subtitle {
            opacity: 0.9;
            font-size: 1.1em;
        }

        .section {
            padding: 30px;
            border-bottom: 1px solid #e0e0e0;
        }

        .section h2 {
            color: #667eea;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #667eea;
        }

        .metrics-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-top: 20px;
        }

        .metric-card {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            border-left: 4px solid #667eea;
        }

        .metric-card.metric-success {
            border-left-color: #27ae60;
        }

        .metric-card.metric-warning {
            border-left-color: #f39c12;
        }

        .metric-card.metric-error {
            border-left-color: #e74c3c;
        }

        .metric-label {
            font-size: 0.9em;
            color: #666;
            margin-bottom: 5px;
        }

        .metric-value {
            font-size: 2em;
            font-weight: bold;
            color: #333;
        }

        .metric-unit {
            font-size: 0.6em;
            color: #888;
            margin-left: 5px;
        }

        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 20px;
        }

        th {
            background-color: #667eea;
            color: white;
            padding: 12px;
            text-align: left;
            font-weight: 600;
        }

        td {
            padding: 12px;
            border-bottom: 1px solid #ddd;
        }

        tr:hover {
            background-color: #f5f5f5;
        }

        .status-success {
            color: #27ae60;
        }

        .status-warning {
            color: #f39c12;
        }

        .status-error {
            color: #e74c3c;
        }

        .test-card {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            margin-bottom: 15px;
            border-left: 4px solid #667eea;
        }

        .test-card.test-passed {
            border-left-color: #27ae60;
        }

        .test-card.test-failed {
            border-left-color: #e74c3c;
        }

        .test-card h3 {
            color: #333;
            margin-bottom: 10px;
        }

        .finding-card {
            background: #fff3cd;
            border-left: 4px solid #ffc107;
            padding: 20px;
            border-radius: 8px;
            margin-bottom: 15px;
        }

        .finding-card.finding-high {
            background: #fadbd8;
            border-left-color: #e74c3c;
        }

        .finding-card.finding-medium {
            background: #fff3cd;
            border-left-color: #f39c12;
        }

        .finding-card.finding-low {
            background: #d1ecf1;
            border-left-color: #17a2b8;
        }

        .finding-severity {
            font-weight: bold;
            margin: 10px 0;
        }

        .evidence {
            background: #f8f9fa;
            padding: 10px;
            border-radius: 5px;
            margin-top: 10px;
            font-family: 'Courier New', monospace;
        }

        .recommendations-list {
            list-style: none;
            padding: 0;
        }

        .recommendations-list li {
            background: #d1ecf1;
            padding: 15px;
            border-left: 4px solid #17a2b8;
            margin-bottom: 10px;
            border-radius: 5px;
        }

        .recommendations-list li:before {
            content: "💡 ";
        }

        .code-block {
            background: #2c3e50;
            color: #ecf0f1;
            padding: 20px;
            border-radius: 8px;
            overflow-x: auto;
            font-family: 'Courier New', monospace;
            font-size: 0.9em;
        }

        .error-message {
            background: #fadbd8;
            color: #c0392b;
            padding: 10px;
            border-radius: 5px;
            margin-top: 10px;
        }

        footer {
            text-align: center;
            padding: 30px;
            color: #666;
            font-size: 0.9em;
            background: #f8f9fa;
            border-radius: 0 0 10px 10px;
        }

        @media (max-width: 768px) {
            .metrics-grid {
                grid-template-columns: 1fr;
            }

            header h1 {
                font-size: 1.8em;
            }
        }
    </style>
"""

    def _escape(self, text: str) -> str:
        """HTML-escape text to prevent XSS."""
        return html_mod.escape(str(text)) if text else ""

    def _convert_to_json(self, data: Any) -> Dict[str, Any]:
        """Convert report data to JSON-serializable format."""
        if isinstance(data, (PerformanceReportData, SecurityReportData, IntegrationReportData)):
            return {
                k: v for k, v in data.__dict__.items()
                if not k.startswith('_')
            }
        elif isinstance(data, list):
            return {"data": [self._convert_to_json(item) for item in data]}
        elif isinstance(data, dict):
            return data
        else:
            return {"value": str(data)}
