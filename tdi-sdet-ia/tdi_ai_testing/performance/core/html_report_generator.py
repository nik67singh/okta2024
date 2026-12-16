"""
HTML Performance Report Generator.

Generates visual HTML reports with charts for performance test results.

Usage
-----
    from tdi_ai_testing.performance.core.html_report_generator import (
        HTMLReportGenerator,
        PerformanceTestData,
    )

    # Create report generator
    generator = HTMLReportGenerator(output_dir="test_reports")

    # Add test data
    test_data = PerformanceTestData(
        test_name="concurrent_100_users",
        test_type="concurrent",
        timestamp="2024-04-23T10:30:00",
        duration_seconds=120.5,
        total_requests=1000,
        successful=980,
        failed=20,
        latencies=[1.2, 2.3, 1.8, ...],
    )

    generator.add_test(test_data)

    # Generate HTML report
    report_path = generator.generate_report(title="Performance Test Results")
    print(f"Report saved to: {report_path}")
"""

from __future__ import annotations

import base64
import io
import logging
import statistics
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Try to import matplotlib, but make it optional
try:
    import matplotlib
    matplotlib.use('Agg')  # Non-interactive backend
    import matplotlib.pyplot as plt
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False
    logger.warning("matplotlib not available - charts will not be generated")


@dataclass
class PerformanceTestData:
    """
    Performance test data for reporting.

    Attributes
    ----------
    test_name : str
        Test identifier
    test_type : str
        Type of test (concurrent, multiturn, spike, etc.)
    timestamp : str
        Test execution time
    duration_seconds : float
        Test duration
    total_requests : int
        Total requests executed
    successful : int
        Successful requests
    failed : int
        Failed requests
    latencies : list[float]
        Latency data
    metadata : dict, optional
        Additional test metadata
    """
    test_name: str
    test_type: str
    timestamp: str
    duration_seconds: float
    total_requests: int
    successful: int
    failed: int
    latencies: list[float] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def success_rate(self) -> float:
        total = self.successful + self.failed
        return (self.successful / total * 100) if total > 0 else 0

    @property
    def throughput(self) -> float:
        return self.total_requests / self.duration_seconds if self.duration_seconds > 0 else 0

    def get_latency_metrics(self) -> dict[str, float]:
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
            "p50": sorted_lat[n // 2],
            "p75": sorted_lat[int(n * 0.75)],
            "p90": sorted_lat[int(n * 0.90)],
            "p95": sorted_lat[int(n * 0.95)],
            "p99": sorted_lat[int(n * 0.99)],
        }


class HTMLReportGenerator:
    """
    Generates HTML performance reports with charts.
    """

    def __init__(self, output_dir: str = "test_reports"):
        """
        Initialize report generator.

        Parameters
        ----------
        output_dir : str
            Directory for generated reports
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.tests: list[PerformanceTestData] = []

    def add_test(self, test_data: PerformanceTestData):
        """
        Add test data to report.

        Parameters
        ----------
        test_data : PerformanceTestData
            Test data to include in report
        """
        self.tests.append(test_data)

    def generate_report(
        self,
        title: str = "Performance Test Report",
        filename: str | None = None,
    ) -> Path:
        """
        Generate HTML report.

        Parameters
        ----------
        title : str
            Report title
        filename : str, optional
            Output filename (auto-generated if not provided)

        Returns
        -------
        Path
            Path to generated report
        """
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"performance_report_{timestamp}.html"

        report_path = self.output_dir / filename

        html_content = self._generate_html(title)

        with open(report_path, 'w') as f:
            f.write(html_content)

        logger.info(f"HTML report generated: {report_path}")

        return report_path

    def _generate_html(self, title: str) -> str:
        """Generate HTML content."""
        # Generate charts
        charts = {}
        if MATPLOTLIB_AVAILABLE and self.tests:
            charts = self._generate_charts()

        html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        {self._get_css_styles()}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>{title}</h1>
            <p class="subtitle">Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
        </header>

        {self._generate_summary_section()}

        {self._generate_charts_section(charts)}

        {self._generate_tests_table()}

        {self._generate_details_section()}

        <footer>
            <p>Generated by Performance Test Framework</p>
        </footer>
    </div>
</body>
</html>
"""
        return html

    def _get_css_styles(self) -> str:
        """Get CSS styles for report."""
        return """
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
            line-height: 1.6;
            color: #333;
            background-color: #f5f5f5;
        }

        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }

        header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 40px;
            border-radius: 10px;
            margin-bottom: 30px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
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
            background: white;
            padding: 30px;
            margin-bottom: 30px;
            border-radius: 10px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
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
            font-size: 0.8em;
            color: #888;
        }

        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 20px;
        }

        th, td {
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }

        th {
            background-color: #667eea;
            color: white;
            font-weight: 600;
        }

        tr:hover {
            background-color: #f5f5f5;
        }

        .status-pass {
            color: #28a745;
            font-weight: bold;
        }

        .status-fail {
            color: #dc3545;
            font-weight: bold;
        }

        .chart-container {
            margin: 20px 0;
            text-align: center;
        }

        .chart-container img {
            max-width: 100%;
            height: auto;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }

        footer {
            text-align: center;
            padding: 20px;
            color: #666;
            font-size: 0.9em;
        }

        .test-details {
            background: #f8f9fa;
            padding: 15px;
            border-radius: 8px;
            margin-top: 10px;
        }

        .test-details h4 {
            color: #667eea;
            margin-bottom: 10px;
        }

        .detail-row {
            display: flex;
            justify-content: space-between;
            padding: 5px 0;
            border-bottom: 1px solid #e0e0e0;
        }

        .detail-label {
            font-weight: 600;
            color: #666;
        }

        .detail-value {
            color: #333;
        }
        """

    def _generate_summary_section(self) -> str:
        """Generate summary metrics section."""
        if not self.tests:
            return ""

        total_requests = sum(t.total_requests for t in self.tests)
        total_successful = sum(t.successful for t in self.tests)
        total_failed = sum(t.failed for t in self.tests)
        overall_success_rate = (total_successful / (total_successful + total_failed) * 100) if (total_successful + total_failed) > 0 else 0

        all_latencies = []
        for t in self.tests:
            all_latencies.extend(t.latencies)

        avg_latency = statistics.mean(all_latencies) if all_latencies else 0
        p95_latency = sorted(all_latencies)[int(len(all_latencies) * 0.95)] if all_latencies else 0

        total_duration = sum(t.duration_seconds for t in self.tests)

        return f"""
        <div class="section">
            <h2>📊 Overall Summary</h2>
            <div class="metrics-grid">
                <div class="metric-card">
                    <div class="metric-label">Total Tests</div>
                    <div class="metric-value">{len(self.tests)}</div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">Total Requests</div>
                    <div class="metric-value">{total_requests:,}</div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">Success Rate</div>
                    <div class="metric-value">{overall_success_rate:.1f}<span class="metric-unit">%</span></div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">Avg Latency</div>
                    <div class="metric-value">{avg_latency:.2f}<span class="metric-unit">s</span></div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">P95 Latency</div>
                    <div class="metric-value">{p95_latency:.2f}<span class="metric-unit">s</span></div>
                </div>
                <div class="metric-card">
                    <div class="metric-label">Total Duration</div>
                    <div class="metric-value">{total_duration / 60:.1f}<span class="metric-unit">min</span></div>
                </div>
            </div>
        </div>
        """

    def _generate_charts_section(self, charts: dict[str, str]) -> str:
        """Generate charts section."""
        if not charts:
            return ""

        html = '<div class="section"><h2>📈 Performance Charts</h2>'

        for chart_name, chart_data in charts.items():
            html += f'<div class="chart-container"><img src="{chart_data}" alt="{chart_name}"></div>'

        html += '</div>'

        return html

    def _generate_tests_table(self) -> str:
        """Generate table of all tests."""
        if not self.tests:
            return ""

        rows = ""
        for test in self.tests:
            lat_metrics = test.get_latency_metrics()
            status_class = "status-pass" if test.success_rate >= 90 else "status-fail"

            rows += f"""
            <tr>
                <td>{test.test_name}</td>
                <td>{test.test_type}</td>
                <td>{test.total_requests:,}</td>
                <td class="{status_class}">{test.success_rate:.1f}%</td>
                <td>{lat_metrics.get('avg', 0):.2f}s</td>
                <td>{lat_metrics.get('p95', 0):.2f}s</td>
                <td>{test.throughput:.2f}</td>
                <td>{test.duration_seconds:.1f}s</td>
            </tr>
            """

        return f"""
        <div class="section">
            <h2>📋 Test Results</h2>
            <table>
                <thead>
                    <tr>
                        <th>Test Name</th>
                        <th>Type</th>
                        <th>Requests</th>
                        <th>Success Rate</th>
                        <th>Avg Latency</th>
                        <th>P95 Latency</th>
                        <th>Throughput</th>
                        <th>Duration</th>
                    </tr>
                </thead>
                <tbody>
                    {rows}
                </tbody>
            </table>
        </div>
        """

    def _generate_details_section(self) -> str:
        """Generate detailed section for each test."""
        if not self.tests:
            return ""

        html = '<div class="section"><h2>🔍 Detailed Results</h2>'

        for test in self.tests:
            lat_metrics = test.get_latency_metrics()

            html += f"""
            <div class="test-details">
                <h4>{test.test_name}</h4>
                <div class="detail-row">
                    <span class="detail-label">Test Type:</span>
                    <span class="detail-value">{test.test_type}</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">Timestamp:</span>
                    <span class="detail-value">{test.timestamp}</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">Duration:</span>
                    <span class="detail-value">{test.duration_seconds:.2f}s</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">Total Requests:</span>
                    <span class="detail-value">{test.total_requests}</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">Successful:</span>
                    <span class="detail-value">{test.successful} ({test.success_rate:.1f}%)</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">Failed:</span>
                    <span class="detail-value">{test.failed}</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">Throughput:</span>
                    <span class="detail-value">{test.throughput:.2f} req/s</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">Min Latency:</span>
                    <span class="detail-value">{lat_metrics.get('min', 0):.3f}s</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">Avg Latency:</span>
                    <span class="detail-value">{lat_metrics.get('avg', 0):.3f}s</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">P50 Latency:</span>
                    <span class="detail-value">{lat_metrics.get('p50', 0):.3f}s</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">P95 Latency:</span>
                    <span class="detail-value">{lat_metrics.get('p95', 0):.3f}s</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">P99 Latency:</span>
                    <span class="detail-value">{lat_metrics.get('p99', 0):.3f}s</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label">Max Latency:</span>
                    <span class="detail-value">{lat_metrics.get('max', 0):.3f}s</span>
                </div>
            </div>
            """

        html += '</div>'

        return html

    def _generate_charts(self) -> dict[str, str]:
        """Generate charts as base64 encoded images."""
        if not MATPLOTLIB_AVAILABLE:
            return {}

        charts = {}

        # Chart 1: Success rate by test
        charts["success_rate"] = self._generate_success_rate_chart()

        # Chart 2: Latency comparison
        charts["latency_comparison"] = self._generate_latency_chart()

        # Chart 3: Throughput comparison
        charts["throughput"] = self._generate_throughput_chart()

        return charts

    def _generate_success_rate_chart(self) -> str:
        """Generate success rate bar chart."""
        fig, ax = plt.subplots(figsize=(10, 6))

        test_names = [t.test_name[:30] for t in self.tests]
        success_rates = [t.success_rate for t in self.tests]

        colors = ['#28a745' if sr >= 90 else '#dc3545' for sr in success_rates]

        ax.barh(test_names, success_rates, color=colors)
        ax.set_xlabel('Success Rate (%)')
        ax.set_title('Success Rate by Test')
        ax.set_xlim(0, 100)
        ax.grid(axis='x', alpha=0.3)

        return self._fig_to_base64(fig)

    def _generate_latency_chart(self) -> str:
        """Generate latency comparison chart."""
        fig, ax = plt.subplots(figsize=(10, 6))

        test_names = [t.test_name[:30] for t in self.tests]
        p50_latencies = [t.get_latency_metrics().get('p50', 0) for t in self.tests]
        p95_latencies = [t.get_latency_metrics().get('p95', 0) for t in self.tests]
        p99_latencies = [t.get_latency_metrics().get('p99', 0) for t in self.tests]

        x = range(len(test_names))
        width = 0.25

        ax.bar([i - width for i in x], p50_latencies, width, label='P50', color='#667eea')
        ax.bar(x, p95_latencies, width, label='P95', color='#764ba2')
        ax.bar([i + width for i in x], p99_latencies, width, label='P99', color='#f093fb')

        ax.set_ylabel('Latency (seconds)')
        ax.set_title('Latency Percentiles by Test')
        ax.set_xticks(x)
        ax.set_xticklabels(test_names, rotation=45, ha='right')
        ax.legend()
        ax.grid(axis='y', alpha=0.3)

        plt.tight_layout()

        return self._fig_to_base64(fig)

    def _generate_throughput_chart(self) -> str:
        """Generate throughput bar chart."""
        fig, ax = plt.subplots(figsize=(10, 6))

        test_names = [t.test_name[:30] for t in self.tests]
        throughputs = [t.throughput for t in self.tests]

        ax.barh(test_names, throughputs, color='#667eea')
        ax.set_xlabel('Throughput (req/s)')
        ax.set_title('Throughput by Test')
        ax.grid(axis='x', alpha=0.3)

        return self._fig_to_base64(fig)

    def _fig_to_base64(self, fig) -> str:
        """Convert matplotlib figure to base64 string."""
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig)

        return f"data:image/png;base64,{img_base64}"
