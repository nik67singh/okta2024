"""
Unified HTML Report Generator for Load Testing.

This module provides a centralized, generic HTML report generation
for all types of load tests: concurrent, sequential, sustained, and ramp-up.

Usage:
    from tdi_ai_testing.utils.html_report_generator import HTMLReportGenerator

    # For concurrent/sequential tests
    html = HTMLReportGenerator.generate_concurrent_report(results, "Test Name")

    # For sustained tests
    html = HTMLReportGenerator.generate_sustained_report(summary)

    # For ramp-up tests
    html = HTMLReportGenerator.generate_rampup_report(results, "Test Name")
"""

import html as html_mod
import statistics
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol
from datetime import datetime


# ============================================================
# Protocol Definitions for Type Safety
# ============================================================

class HasLatencyMetrics(Protocol):
    """Protocol for objects with latency metrics."""
    @property
    def min_latency(self) -> float: ...
    @property
    def max_latency(self) -> float: ...
    @property
    def avg_latency(self) -> float: ...
    @property
    def p95_latency(self) -> float: ...
    @property
    def success_rate(self) -> float: ...


# ============================================================
# Utility Functions
# ============================================================

def _safe_median(latencies: list) -> float:
    """Compute median from a list of latencies, returning 0.0 if empty."""
    if not latencies:
        return 0.0
    return statistics.median(latencies)


def _safe_stdev(latencies: list) -> float:
    """Compute standard deviation, returning 0.0 if fewer than 2 values."""
    if len(latencies) < 2:
        return 0.0
    return statistics.stdev(latencies)


def _safe_percentile(latencies: list, pct: float) -> float:
    """Compute a percentile from sorted latencies."""
    if not latencies:
        return 0.0
    sorted_lat = sorted(latencies)
    idx = int(len(sorted_lat) * pct / 100)
    idx = min(idx, len(sorted_lat) - 1)
    return sorted_lat[idx]


def _escape(text: str) -> str:
    """HTML-escape user-provided text to prevent XSS."""
    return html_mod.escape(str(text)) if text else ""


def _escape_attr(value: str) -> str:
    """Sanitise a value for use inside an HTML attribute (class, style).

    Strips everything except alphanumerics, ``#``, spaces, commas, dots,
    hyphens, colons, semicolons, and percent signs.
    """
    if not value:
        return ""
    import re
    return re.sub(r"[^a-zA-Z0-9#.,;:% -]", "", str(value))


def _latency_color(latency: float) -> str:
    """Return a CSS color based on latency value."""
    if latency < 5.0:
        return "#27ae60"  # green
    if latency < 15.0:
        return "#f39c12"  # orange
    return "#e74c3c"  # red


# ============================================================
# Base Styles and Components
# ============================================================

class HTMLStyles:
    """Centralized CSS styles for HTML reports."""

    BASE_STYLES = """
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }

        .report-container {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            padding: 24px;
            background: #f5f7fa;
            min-height: 100vh;
        }

        .report-header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 32px;
            border-radius: 16px;
            margin-bottom: 24px;
            box-shadow: 0 4px 15px rgba(102, 126, 234, 0.4);
        }

        .report-header h1 {
            margin: 0 0 8px 0;
            font-size: 28px;
            font-weight: 700;
        }

        .report-header p {
            margin: 0;
            opacity: 0.9;
            font-size: 14px;
        }

        .summary-cards {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }

        .card {
            background: white;
            padding: 20px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            text-align: center;
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }

        .card:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 16px rgba(0,0,0,0.12);
        }

        .card-label {
            font-size: 11px;
            color: #666;
            text-transform: uppercase;
            letter-spacing: 1px;
            margin-bottom: 8px;
        }

        .card-value {
            font-size: 32px;
            font-weight: 700;
            color: #2c3e50;
        }

        .card-sub {
            font-size: 11px;
            color: #999;
            margin-top: 4px;
        }

        .card-blue { border-left: 4px solid #3498db; }
        .card-green { border-left: 4px solid #2ecc71; }
        .card-orange { border-left: 4px solid #e67e22; }
        .card-purple { border-left: 4px solid #9b59b6; }
        .card-red { border-left: 4px solid #e74c3c; }
        .card-teal { border-left: 4px solid #1abc9c; }

        .section {
            background: white;
            padding: 24px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            margin-bottom: 24px;
        }

        .section-title {
            color: #2c3e50;
            margin: 0 0 20px 0;
            font-size: 16px;
            display: flex;
            align-items: center;
        }

        .section-icon {
            width: 28px;
            height: 28px;
            border-radius: 6px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            margin-right: 10px;
            font-size: 14px;
            color: white;
        }

        .icon-blue { background: #3498db; }
        .icon-green { background: #2ecc71; }
        .icon-orange { background: #e67e22; }
        .icon-purple { background: #9b59b6; }
        .icon-teal { background: #1abc9c; }

        /* 6-column metrics grid for extended latency stats */
        .metrics-grid-6 {
            display: grid;
            grid-template-columns: repeat(6, 1fr);
            gap: 12px;
        }

        .metrics-grid {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 16px;
        }

        .metric-box {
            background: #f8f9fa;
            padding: 16px;
            border-radius: 8px;
            text-align: center;
        }

        .metric-label {
            font-size: 11px;
            color: #666;
            margin-bottom: 4px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }

        .metric-value {
            font-size: 22px;
            font-weight: 700;
        }

        .metric-min { color: #27ae60; }
        .metric-avg { color: #3498db; }
        .metric-median { color: #8e44ad; }
        .metric-p95 { color: #f39c12; }
        .metric-p99 { color: #c0392b; }
        .metric-max { color: #e74c3c; }
        .metric-stdev { color: #7f8c8d; }

        /* Config table */
        .config-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 12px;
        }

        .config-item {
            display: flex;
            flex-direction: column;
            padding: 12px 16px;
            background: #f8f9fa;
            border-radius: 8px;
            border-left: 3px solid #667eea;
        }

        .config-key {
            font-size: 10px;
            text-transform: uppercase;
            letter-spacing: 1px;
            color: #999;
            margin-bottom: 4px;
        }

        .config-val {
            font-size: 14px;
            font-weight: 600;
            color: #2c3e50;
            word-break: break-all;
        }

        .two-columns {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 24px;
            margin-bottom: 24px;
        }

        .pie-chart-container {
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 40px;
        }

        .legend-item {
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 12px;
        }

        .legend-color {
            width: 16px;
            height: 16px;
            border-radius: 4px;
        }

        .bar-chart-item {
            display: flex;
            align-items: center;
            margin-bottom: 12px;
        }

        .bar-label {
            width: 100px;
            font-size: 13px;
            color: #666;
        }

        .bar-track {
            flex: 1;
            background: #f0f0f0;
            border-radius: 6px;
            height: 28px;
            overflow: hidden;
        }

        .bar-fill {
            height: 100%;
            border-radius: 6px;
            display: flex;
            align-items: center;
            justify-content: flex-end;
            padding-right: 10px;
            transition: width 0.3s ease;
        }

        .bar-value {
            color: white;
            font-weight: 600;
            font-size: 12px;
        }

        .gradient-purple { background: linear-gradient(90deg, #667eea, #764ba2); }
        .gradient-green { background: linear-gradient(90deg, #2ecc71, #27ae60); }
        .gradient-blue { background: linear-gradient(90deg, #3498db, #2980b9); }

        .data-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }

        .data-table th {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 12px 14px;
            text-align: left;
            font-weight: 600;
            position: sticky;
            top: 0;
            z-index: 1;
        }

        .data-table th:first-child { border-radius: 8px 0 0 0; }
        .data-table th:last-child { border-radius: 0 8px 0 0; }

        .data-table td {
            padding: 12px 14px;
            border-bottom: 1px solid #eee;
            vertical-align: top;
        }

        .data-table tr:hover {
            background: rgba(102, 126, 234, 0.05);
        }

        .data-table tr:nth-child(even) {
            background: #fafbfc;
        }

        .data-table tr:nth-child(even):hover {
            background: rgba(102, 126, 234, 0.08);
        }

        .status-badge {
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 11px;
            font-weight: 600;
            white-space: nowrap;
        }

        .status-success {
            background: rgba(46, 204, 113, 0.15);
            color: #27ae60;
        }

        .status-failed {
            background: rgba(231, 76, 60, 0.15);
            color: #e74c3c;
        }

        /* Expandable request/response details */
        details.req-detail {
            margin-top: 4px;
        }

        details.req-detail summary {
            cursor: pointer;
            font-size: 11px;
            color: #667eea;
            font-weight: 600;
            user-select: none;
            padding: 2px 0;
        }

        details.req-detail summary:hover {
            color: #764ba2;
        }

        .detail-block {
            margin-top: 8px;
            padding: 10px 12px;
            border-radius: 6px;
            font-size: 12px;
            line-height: 1.5;
            font-family: 'SF Mono', 'Fira Code', 'Consolas', monospace;
            white-space: pre-wrap;
            word-break: break-word;
            max-height: 300px;
            overflow-y: auto;
        }

        .detail-request {
            background: #eef2ff;
            border: 1px solid #c7d2fe;
            color: #3730a3;
        }

        .detail-response {
            background: #f0fdf4;
            border: 1px solid #bbf7d0;
            color: #166534;
        }

        .detail-error {
            background: #fef2f2;
            border: 1px solid #fecaca;
            color: #991b1b;
        }

        .detail-label {
            font-size: 10px;
            text-transform: uppercase;
            letter-spacing: 1px;
            color: #6b7280;
            margin-bottom: 4px;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            font-weight: 600;
        }

        .report-footer {
            text-align: center;
            padding: 24px;
            color: #999;
            font-size: 12px;
        }

        @media (max-width: 768px) {
            .two-columns { grid-template-columns: 1fr; }
            .summary-cards { grid-template-columns: repeat(2, 1fr); }
            .metrics-grid { grid-template-columns: 1fr; }
            .metrics-grid-6 { grid-template-columns: repeat(3, 1fr); }
            .config-grid { grid-template-columns: 1fr; }
        }
    </style>
    """


class HTMLComponents:
    """Reusable HTML components for reports."""

    @staticmethod
    def header(title: str, subtitle: str, icon: str = "") -> str:
        """Generate report header."""
        return f"""
        <div class="report-header">
            <h1>{_escape(icon)} {_escape(title)}</h1>
            <p>{_escape(subtitle)} &bull; {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        </div>
        """

    @staticmethod
    def summary_card(label: str, value: str, sub: str = "", color: str = "blue") -> str:
        """Generate a summary card."""
        sub_html = f'<div class="card-sub">{_escape(sub)}</div>' if sub else ''
        return f"""
        <div class="card card-{_escape_attr(color)}">
            <div class="card-label">{_escape(label)}</div>
            <div class="card-value">{_escape(value)}</div>
            {sub_html}
        </div>
        """

    @staticmethod
    def section_start(title: str, icon: str, icon_color: str = "blue") -> str:
        """Start a section."""
        return f"""
        <div class="section">
            <h3 class="section-title">
                <span class="section-icon icon-{_escape_attr(icon_color)}">{_escape(icon)}</span>
                {_escape(title)}
            </h3>
        """

    @staticmethod
    def section_end() -> str:
        """End a section."""
        return "</div>"

    @staticmethod
    def test_config(config: Dict[str, str]) -> str:
        """Generate a test configuration section with key-value pairs."""
        if not config:
            return ""
        items = ""
        for key, val in config.items():
            items += f"""
            <div class="config-item">
                <span class="config-key">{_escape(key)}</span>
                <span class="config-val">{_escape(str(val))}</span>
            </div>
            """
        return f"""
        <div class="section">
            <h3 class="section-title">
                <span class="section-icon icon-teal">&#9881;</span>
                Test Configuration
            </h3>
            <div class="config-grid">
                {items}
            </div>
        </div>
        """

    @staticmethod
    def extended_latency_metrics(
        min_val: float, avg_val: float, median_val: float,
        p95_val: float, p99_val: float, max_val: float,
        stdev_val: Optional[float] = None,
    ) -> str:
        """Generate extended 6-box latency metrics grid with optional stddev."""
        stdev_row = ""
        if stdev_val is not None:
            stdev_row = f"""
            <div style="margin-top: 12px; text-align: center;">
                <span style="font-size: 12px; color: #7f8c8d;">
                    Std Dev: <strong>{stdev_val:.2f}s</strong>
                </span>
            </div>
            """
        return f"""
        <div class="metrics-grid-6">
            <div class="metric-box">
                <div class="metric-label">Min</div>
                <div class="metric-value metric-min">{min_val:.2f}s</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">Avg</div>
                <div class="metric-value metric-avg">{avg_val:.2f}s</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">Median</div>
                <div class="metric-value metric-median">{median_val:.2f}s</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">P95</div>
                <div class="metric-value metric-p95">{p95_val:.2f}s</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">P99</div>
                <div class="metric-value metric-p99">{p99_val:.2f}s</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">Max</div>
                <div class="metric-value metric-max">{max_val:.2f}s</div>
            </div>
        </div>
        {stdev_row}
        """

    @staticmethod
    def latency_metrics(min_val: float, avg_val: float, p95_val: float, max_val: float) -> str:
        """Generate latency metrics grid (legacy 4-box)."""
        return f"""
        <div class="metrics-grid">
            <div class="metric-box">
                <div class="metric-label">Minimum</div>
                <div class="metric-value metric-min">{min_val:.2f}s</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">Average</div>
                <div class="metric-value metric-avg">{avg_val:.2f}s</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">P95</div>
                <div class="metric-value metric-p95">{p95_val:.2f}s</div>
            </div>
            <div class="metric-box">
                <div class="metric-label">Maximum</div>
                <div class="metric-value metric-max">{max_val:.2f}s</div>
            </div>
        </div>
        """

    @staticmethod
    def pie_chart(success_pct: float, successful: int, failed: int) -> str:
        """Generate SVG pie chart for success distribution."""
        return f"""
        <div class="pie-chart-container">
            <svg width="140" height="140" viewBox="0 0 100 100">
                <circle cx="50" cy="50" r="40" fill="none" stroke="#e6e6e6" stroke-width="12"/>
                <circle cx="50" cy="50" r="40" fill="none" stroke="#2ecc71" stroke-width="12"
                    stroke-dasharray="{success_pct * 2.512} 251.2"
                    stroke-linecap="round"
                    transform="rotate(-90 50 50)"/>
                <text x="50" y="50" text-anchor="middle" font-size="18" font-weight="bold" fill="#2c3e50" dy="6">{success_pct:.0f}%</text>
            </svg>
            <div>
                <div class="legend-item">
                    <div class="legend-color" style="background: #2ecc71;"></div>
                    <span style="color: #333; font-size: 14px;">Successful: <strong>{successful}</strong></span>
                </div>
                <div class="legend-item">
                    <div class="legend-color" style="background: #e74c3c;"></div>
                    <span style="color: #333; font-size: 14px;">Failed: <strong>{failed}</strong></span>
                </div>
            </div>
        </div>
        """

    @staticmethod
    def bar_chart_item(label: str, value: float, max_value: float, gradient: str = "purple") -> str:
        """Generate a single bar chart item."""
        width_pct = (value / max_value * 100) if max_value > 0 else 0
        return f"""
        <div class="bar-chart-item">
            <div class="bar-label">{_escape(label)}</div>
            <div class="bar-track">
                <div class="bar-fill gradient-{_escape_attr(gradient)}" style="width: {width_pct}%;">
                    <span class="bar-value">{value:.2f}</span>
                </div>
            </div>
        </div>
        """

    @staticmethod
    def request_detail_cell(query: str, response: Optional[str] = None, error: Optional[str] = None) -> str:
        """Generate an expandable request/response detail cell."""
        parts = []
        parts.append(f'<div class="detail-label">Request</div>')
        parts.append(f'<div class="detail-block detail-request">{_escape(query)}</div>')
        if response:
            parts.append(f'<div class="detail-label" style="margin-top: 8px;">Response</div>')
            parts.append(f'<div class="detail-block detail-response">{_escape(response)}</div>')
        if error:
            parts.append(f'<div class="detail-label" style="margin-top: 8px;">Error</div>')
            parts.append(f'<div class="detail-block detail-error">{_escape(error)}</div>')
        inner = "\n".join(parts)
        return f"""
        <details class="req-detail">
            <summary>View Details</summary>
            {inner}
        </details>
        """

    @staticmethod
    def footer(test_type: str = "Load Test") -> str:
        """Generate report footer."""
        return f"""
        <div class="report-footer">
            <p>Generated by LangGraph {_escape(test_type)} Framework &bull; {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        </div>
        """


# ============================================================
# Main Report Generator Class
# ============================================================

class HTMLReportGenerator:
    """
    Unified HTML Report Generator for all test types.

    Supports:
    - Concurrent load tests
    - Sequential load tests
    - Sustained load tests
    - Ramp-up load tests
    """

    @staticmethod
    def generate_concurrent_report(
        results: Any,
        test_name: str = "Concurrent Load Test",
        test_config: Optional[Dict[str, str]] = None,
    ) -> str:
        """
        Generate HTML report for concurrent load test results.

        Args:
            results: LoadTestResults object with test data
            test_name: Display name for the test
            test_config: Optional dict of configuration key-value pairs

        Returns:
            HTML string for the report
        """
        success_color = "green" if results.success_rate >= 80 else "red"

        # Compute extended metrics from latencies list
        latencies = list(results.latencies) if hasattr(results, 'latencies') else [r.latency for r in results.results]
        median_val = _safe_median(latencies)
        stdev_val = _safe_stdev(latencies)
        p99_val = _safe_percentile(latencies, 99)

        # Generate request rows with expandable details
        request_rows = ""
        for r in results.results:
            status = "success" if r.success else "failed"
            status_text = "&#10003; Success" if r.success else "&#10007; Failed"
            lat_color = _latency_color(r.latency)
            detail = HTMLComponents.request_detail_cell(r.query, r.response, r.error)
            request_rows += f"""
            <tr>
                <td style="font-weight: 600;">#{r.query_id}</td>
                <td><span class="status-badge status-{status}">{status_text}</span></td>
                <td style="font-family: monospace; color: {lat_color}; font-weight: 600;">{r.latency:.2f}s</td>
                <td>{detail}</td>
            </tr>
            """

        # Generate latency bar chart
        max_latency = max(r.latency for r in results.results) if results.results else 1
        latency_bars = ""
        for r in results.results:
            bar_color = "#2ecc71" if r.success else "#e74c3c"
            width_pct = (r.latency / max_latency * 100) if max_latency > 0 else 0
            latency_bars += f"""
            <div class="bar-chart-item">
                <div class="bar-label">Query {r.query_id}</div>
                <div class="bar-track">
                    <div class="bar-fill" style="width: {width_pct}%; background: {bar_color};">
                        <span class="bar-value">{r.latency:.2f}s</span>
                    </div>
                </div>
            </div>
            """

        throughput = results.total_requests / results.total_time if results.total_time > 0 else 0
        config_section = HTMLComponents.test_config(test_config) if test_config else ""

        html = f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>{_escape(test_name)} Report</title>
            {HTMLStyles.BASE_STYLES}
        </head>
        <body>
        <div class="report-container">
            {HTMLComponents.header(test_name, "LangGraph Agent Performance Analysis")}

            {config_section}

            <div class="summary-cards">
                {HTMLComponents.summary_card("Total Requests", str(results.total_requests), "", "blue")}
                {HTMLComponents.summary_card("Success Rate", f"{results.success_rate:.1f}%", f"{results.successful} passed / {results.failed} failed", success_color)}
                {HTMLComponents.summary_card("Total Time", f"{results.total_time:.1f}s", "", "purple")}
                {HTMLComponents.summary_card("Throughput", f"{throughput:.2f}", "requests/second", "orange")}
                {HTMLComponents.summary_card("Std Dev", f"{stdev_val:.2f}s", "latency spread", "teal")}
            </div>

            <div class="two-columns">
                {HTMLComponents.section_start("Latency Metrics", "&#9201;", "blue")}
                    {HTMLComponents.extended_latency_metrics(
                        results.min_latency, results.avg_latency, median_val,
                        results.p95_latency, p99_val, results.max_latency, stdev_val
                    )}
                {HTMLComponents.section_end()}

                {HTMLComponents.section_start("Success Distribution", "&#9650;", "green")}
                    {HTMLComponents.pie_chart(results.success_rate, results.successful, results.failed)}
                {HTMLComponents.section_end()}
            </div>

            {HTMLComponents.section_start("Latency Distribution", "&#9644;", "purple")}
                {latency_bars}
            {HTMLComponents.section_end()}

            {HTMLComponents.section_start("Request Details", "&#9776;", "orange")}
                <div style="overflow-x: auto; max-height: 600px; overflow-y: auto;">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th style="width: 60px;">#</th>
                                <th style="width: 110px;">Status</th>
                                <th style="width: 100px;">Latency</th>
                                <th>Request / Response</th>
                            </tr>
                        </thead>
                        <tbody>
                            {request_rows}
                        </tbody>
                    </table>
                </div>
            {HTMLComponents.section_end()}

            {HTMLComponents.footer("Concurrent Load Testing")}
        </div>
        </body>
        </html>
        """

        return html

    @staticmethod
    def generate_sequential_report(
        results: Any,
        test_name: str = "Sequential Load Test",
        test_config: Optional[Dict[str, str]] = None,
    ) -> str:
        """
        Generate HTML report for sequential load test results.

        Args:
            results: SequentialTestResults object with test data
            test_name: Display name for the test
            test_config: Optional dict of configuration key-value pairs

        Returns:
            HTML string for the report
        """
        success_color = "green" if results.success_rate >= 80 else "red"
        duration_minutes = results.duration_seconds / 60 if hasattr(results, 'duration_seconds') else 0
        throughput = results.total_requests / results.duration_seconds if hasattr(results, 'duration_seconds') and results.duration_seconds > 0 else 0

        # Compute extended metrics
        latencies = list(results.latencies) if hasattr(results, 'latencies') else [r.latency for r in results.results]
        median_val = _safe_median(latencies)
        stdev_val = _safe_stdev(latencies)
        p99_val = _safe_percentile(latencies, 99)

        # Generate request rows with expandable details
        request_rows = ""
        for r in results.results:
            status = "success" if r.success else "failed"
            status_text = "&#10003; Success" if r.success else "&#10007; Failed"
            lat_color = _latency_color(r.latency)
            detail = HTMLComponents.request_detail_cell(r.query, r.response, r.error)
            request_rows += f"""
            <tr>
                <td style="font-weight: 600;">{r.query_id}</td>
                <td><span class="status-badge status-{status}">{status_text}</span></td>
                <td style="font-family: monospace; color: {lat_color}; font-weight: 600;">{r.latency:.2f}s</td>
                <td>{detail}</td>
            </tr>
            """

        config_section = HTMLComponents.test_config(test_config) if test_config else ""

        html = f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>{_escape(test_name)} Report</title>
            {HTMLStyles.BASE_STYLES}
        </head>
        <body>
        <div class="report-container">
            {HTMLComponents.header(test_name, "Sequential Execution Analysis")}

            {config_section}

            <div class="summary-cards">
                {HTMLComponents.summary_card("Duration", f"{results.duration_seconds:.1f}s", f"({duration_minutes:.1f} minutes)", "blue")}
                {HTMLComponents.summary_card("Total Requests", str(results.total_requests), "", "purple")}
                {HTMLComponents.summary_card("Success Rate", f"{results.success_rate:.1f}%", f"{results.successful} passed / {results.failed} failed", success_color)}
                {HTMLComponents.summary_card("Throughput", f"{throughput:.3f}", "requests/second", "orange")}
                {HTMLComponents.summary_card("Std Dev", f"{stdev_val:.2f}s", "latency spread", "teal")}
            </div>

            <div class="two-columns">
                {HTMLComponents.section_start("Latency Metrics", "&#9201;", "blue")}
                    {HTMLComponents.extended_latency_metrics(
                        results.min_latency, results.avg_latency, median_val,
                        results.p95_latency, p99_val, results.max_latency, stdev_val
                    )}
                {HTMLComponents.section_end()}

                {HTMLComponents.section_start("Success Distribution", "&#9650;", "green")}
                    {HTMLComponents.pie_chart(results.success_rate, results.successful, results.failed)}
                {HTMLComponents.section_end()}
            </div>

            {HTMLComponents.section_start(f"Request Details ({len(results.results)} total)", "&#9776;", "orange")}
                <div style="max-height: 600px; overflow-y: auto;">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th style="width: 60px;">#</th>
                                <th style="width: 110px;">Status</th>
                                <th style="width: 100px;">Latency</th>
                                <th>Request / Response</th>
                            </tr>
                        </thead>
                        <tbody>
                            {request_rows}
                        </tbody>
                    </table>
                </div>
            {HTMLComponents.section_end()}

            {HTMLComponents.footer("Sequential Load Testing")}
        </div>
        </body>
        </html>
        """

        return html

    @staticmethod
    def generate_sustained_report(
        summary: Any,
        test_name: str = "Sustained Load Test",
        test_config: Optional[Dict[str, str]] = None,
    ) -> str:
        """
        Generate HTML report for sustained load test results.

        Args:
            summary: SustainedTestSummary object with test data
            test_name: Display name for the test
            test_config: Optional dict of configuration key-value pairs

        Returns:
            HTML string for the report
        """
        success_color = "green" if summary.success_rate >= 80 else "red"

        # Get p50 and p99 if available, else compute
        latencies = list(summary.latencies) if hasattr(summary, 'latencies') else []
        p50 = summary.p50_latency if hasattr(summary, 'p50_latency') else _safe_median(latencies)
        p99 = summary.p99_latency if hasattr(summary, 'p99_latency') else _safe_percentile(latencies, 99)
        stdev_val = _safe_stdev(latencies)

        # Generate request rows with expandable details
        request_rows = ""
        for r in summary.results:
            status = "success" if r.success else "failed"
            status_text = "&#10003;" if r.success else "&#10007;"
            lat_color = _latency_color(r.latency)
            # SustainedTestResult has response_length but not full response text
            response_text = f"[{r.response_length} chars]" if hasattr(r, 'response_length') else None
            error_text = r.error if r.error else None
            # Build detail with query and error (no full response available)
            detail = HTMLComponents.request_detail_cell(r.query, response_text, error_text)
            request_rows += f"""
            <tr>
                <td style="font-weight: 600;">{r.query_number}</td>
                <td><span class="status-badge status-{status}">{status_text}</span></td>
                <td style="font-family: monospace; color: {lat_color}; font-weight: 600;">{r.latency:.2f}s</td>
                <td style="text-align: center;">{r.response_length}</td>
                <td>{detail}</td>
            </tr>
            """

        config_section = HTMLComponents.test_config(test_config) if test_config else ""

        html = f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>{_escape(test_name)} Report</title>
            {HTMLStyles.BASE_STYLES}
        </head>
        <body>
        <div class="report-container">
            {HTMLComponents.header(test_name, f"{summary.duration_minutes:.0f} Minute Sustained Test")}

            {config_section}

            <div class="summary-cards">
                {HTMLComponents.summary_card("Duration", f"{summary.duration_minutes:.0f} min", f"({summary.actual_duration_seconds:.1f}s actual)", "blue")}
                {HTMLComponents.summary_card("Total Requests", str(summary.total_requests), "", "purple")}
                {HTMLComponents.summary_card("Success Rate", f"{summary.success_rate:.1f}%", f"{summary.successful_requests} / {summary.failed_requests}", success_color)}
                {HTMLComponents.summary_card("Throughput", f"{summary.throughput:.3f}", "requests/second", "orange")}
                {HTMLComponents.summary_card("Std Dev", f"{stdev_val:.2f}s", "latency spread", "teal")}
            </div>

            {HTMLComponents.section_start("Latency Statistics", "&#9644;", "blue")}
                {HTMLComponents.extended_latency_metrics(
                    summary.min_latency, summary.avg_latency, p50,
                    summary.p95_latency, p99, summary.max_latency, stdev_val
                )}
            {HTMLComponents.section_end()}

            {HTMLComponents.section_start("Success Distribution", "&#9650;", "green")}
                {HTMLComponents.pie_chart(summary.success_rate, summary.successful_requests, summary.failed_requests)}
            {HTMLComponents.section_end()}

            {HTMLComponents.section_start("Request Details", "&#9776;", "orange")}
                <div style="max-height: 600px; overflow-y: auto;">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th style="width: 50px;">#</th>
                                <th style="width: 90px;">Status</th>
                                <th style="width: 100px;">Latency</th>
                                <th style="width: 100px;">Resp Len</th>
                                <th>Details</th>
                            </tr>
                        </thead>
                        <tbody>
                            {request_rows}
                        </tbody>
                    </table>
                </div>
            {HTMLComponents.section_end()}

            {HTMLComponents.footer("Sustained Load Testing")}
        </div>
        </body>
        </html>
        """

        return html

    @staticmethod
    def generate_rampup_report(
        results: Any,
        test_name: str = "Ramp-Up Load Test",
        test_config: Optional[Dict[str, str]] = None,
    ) -> str:
        """
        Generate HTML report for ramp-up load test results.

        Args:
            results: RampUpTestResults object with test data
            test_name: Display name for the test
            test_config: Optional dict of configuration key-value pairs

        Returns:
            HTML string for the report
        """
        success_color = "green" if results.success_rate >= 80 else "red"

        # Compute extended metrics
        latencies = list(results.all_latencies) if hasattr(results, 'all_latencies') else []
        if not latencies and hasattr(results, 'all_results'):
            latencies = [r.latency for r in results.all_results if r.success]
        median_val = _safe_median(latencies)
        stdev_val = _safe_stdev(latencies)
        p99_val = _safe_percentile(latencies, 99)

        # Build stage rows
        stage_rows = ""
        for stage in results.stages:
            status_color = "#2ecc71" if stage.success_rate >= 90 else "#f39c12" if stage.success_rate >= 70 else "#e74c3c"
            stage_stdev = _safe_stdev(list(stage.latencies)) if hasattr(stage, 'latencies') else 0.0
            stage_rows += f"""
            <tr>
                <td style="font-weight: 600;">Stage {stage.stage}</td>
                <td style="text-align: center;"><span style="background: #667eea; color: white; padding: 4px 12px; border-radius: 20px; font-weight: 600;">{stage.concurrency}</span></td>
                <td style="text-align: center;">{stage.requests}</td>
                <td style="text-align: center;"><span style="color: {status_color}; font-weight: 600;">{stage.success_rate:.1f}%</span></td>
                <td style="text-align: center; font-family: monospace;">{stage.avg_latency:.2f}s</td>
                <td style="text-align: center; font-family: monospace;">{stage.min_latency:.2f}s</td>
                <td style="text-align: center; font-family: monospace;">{stage.max_latency:.2f}s</td>
                <td style="text-align: center; font-family: monospace; color: #7f8c8d;">{stage_stdev:.2f}s</td>
                <td style="text-align: center;">{stage.throughput:.2f}</td>
            </tr>
            """

        # Build throughput chart
        max_throughput = max(s.throughput for s in results.stages) if results.stages else 1
        throughput_bars = ""
        for stage in results.stages:
            throughput_bars += HTMLComponents.bar_chart_item(
                f"C={stage.concurrency}",
                stage.throughput,
                max_throughput,
                "purple"
            )

        # Build latency trend chart
        max_latency = max(s.max_latency for s in results.stages) if results.stages else 1
        latency_bars = ""
        for stage in results.stages:
            latency_bars += HTMLComponents.bar_chart_item(
                f"C={stage.concurrency}",
                stage.avg_latency,
                max_latency,
                "green"
            )

        # Build individual request rows (if all_results available)
        individual_rows = ""
        if hasattr(results, 'all_results') and results.all_results:
            for r in results.all_results:
                status = "success" if r.success else "failed"
                status_text = "&#10003;" if r.success else "&#10007;"
                lat_color = _latency_color(r.latency)
                response_text = r.response if hasattr(r, 'response') else None
                error_text = r.error if hasattr(r, 'error') else None
                detail = HTMLComponents.request_detail_cell(r.query, response_text, error_text)
                concurrency = r.concurrency if hasattr(r, 'concurrency') else "-"
                individual_rows += f"""
                <tr>
                    <td style="font-weight: 600;">#{r.query_id}</td>
                    <td style="text-align: center;">{concurrency}</td>
                    <td><span class="status-badge status-{status}">{status_text}</span></td>
                    <td style="font-family: monospace; color: {lat_color}; font-weight: 600;">{r.latency:.2f}s</td>
                    <td>{detail}</td>
                </tr>
                """

        individual_section = ""
        if individual_rows:
            individual_section = f"""
            {HTMLComponents.section_start(f"Individual Requests ({len(results.all_results)} total)", "&#9776;", "teal")}
                <div style="max-height: 600px; overflow-y: auto;">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th style="width: 60px;">#</th>
                                <th style="width: 90px;">Concurrency</th>
                                <th style="width: 90px;">Status</th>
                                <th style="width: 100px;">Latency</th>
                                <th>Details</th>
                            </tr>
                        </thead>
                        <tbody>
                            {individual_rows}
                        </tbody>
                    </table>
                </div>
            {HTMLComponents.section_end()}
            """

        config_section = HTMLComponents.test_config(test_config) if test_config else ""

        html = f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>{_escape(test_name)} Report</title>
            {HTMLStyles.BASE_STYLES}
        </head>
        <body>
        <div class="report-container">
            {HTMLComponents.header(test_name, "Scaling Performance Analysis")}

            {config_section}

            <div class="summary-cards">
                {HTMLComponents.summary_card("Total Stages", str(len(results.stages)), "", "purple")}
                {HTMLComponents.summary_card("Total Requests", str(results.total_requests), "", "blue")}
                {HTMLComponents.summary_card("Success Rate", f"{results.success_rate:.1f}%", "", success_color)}
                {HTMLComponents.summary_card("Total Time", f"{results.total_time:.1f}s", "", "orange")}
                {HTMLComponents.summary_card("Avg Throughput", f"{results.throughput:.2f}", "req/s", "teal")}
            </div>

            {HTMLComponents.section_start("Overall Latency Metrics", "&#9201;", "blue")}
                {HTMLComponents.extended_latency_metrics(
                    results.min_latency, results.avg_latency, median_val,
                    results.p95_latency, p99_val, results.max_latency, stdev_val
                )}
            {HTMLComponents.section_end()}

            {HTMLComponents.section_start("Success Distribution", "&#9650;", "green")}
                {HTMLComponents.pie_chart(results.success_rate, results.successful, results.failed)}
            {HTMLComponents.section_end()}

            <div class="two-columns">
                {HTMLComponents.section_start("Throughput by Concurrency", "&#9650;", "purple")}
                    {throughput_bars}
                {HTMLComponents.section_end()}

                {HTMLComponents.section_start("Avg Latency by Concurrency", "&#9201;", "green")}
                    {latency_bars}
                {HTMLComponents.section_end()}
            </div>

            {HTMLComponents.section_start("Stage-by-Stage Results", "&#9776;", "orange")}
                <div style="overflow-x: auto;">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>Stage</th>
                                <th style="text-align: center;">Concurrency</th>
                                <th style="text-align: center;">Requests</th>
                                <th style="text-align: center;">Success Rate</th>
                                <th style="text-align: center;">Avg Latency</th>
                                <th style="text-align: center;">Min</th>
                                <th style="text-align: center;">Max</th>
                                <th style="text-align: center;">Std Dev</th>
                                <th style="text-align: center;">Throughput</th>
                            </tr>
                        </thead>
                        <tbody>
                            {stage_rows}
                        </tbody>
                    </table>
                </div>
            {HTMLComponents.section_end()}

            {individual_section}

            {HTMLComponents.footer("Ramp-Up Load Testing")}
        </div>
        </body>
        </html>
        """

        return html


# ============================================================
# Convenience Functions
# ============================================================

def generate_concurrent_html_report(
    results: Any,
    test_name: str = "Concurrent Load Test",
    test_config: Optional[Dict[str, str]] = None,
) -> str:
    """Convenience function to generate concurrent test HTML report."""
    return HTMLReportGenerator.generate_concurrent_report(results, test_name, test_config)


def generate_sequential_html_report(
    results: Any,
    test_name: str = "Sequential Load Test",
    test_config: Optional[Dict[str, str]] = None,
) -> str:
    """Convenience function to generate sequential test HTML report."""
    return HTMLReportGenerator.generate_sequential_report(results, test_name, test_config)


def generate_sustained_html_report(
    summary: Any,
    test_name: str = "Sustained Load Test",
    test_config: Optional[Dict[str, str]] = None,
) -> str:
    """Convenience function to generate sustained test HTML report."""
    return HTMLReportGenerator.generate_sustained_report(summary, test_name, test_config)


def generate_rampup_html_report(
    results: Any,
    test_name: str = "Ramp-Up Load Test",
    test_config: Optional[Dict[str, str]] = None,
) -> str:
    """Convenience function to generate ramp-up test HTML report."""
    return HTMLReportGenerator.generate_rampup_report(results, test_name, test_config)


# ============================================================
# JSON Report Generators
# ============================================================

def _build_request_details(results_list: list) -> List[Dict[str, Any]]:
    """Build a list of per-request detail dicts from result objects."""
    details = []
    for r in results_list:
        entry: Dict[str, Any] = {
            "query_id": getattr(r, "query_id", None),
            "query": getattr(r, "query", ""),
            "success": getattr(r, "success", False),
            "latency_seconds": round(r.latency, 3),
        }
        if getattr(r, "response", None):
            entry["response"] = r.response
        if getattr(r, "error", None):
            entry["error"] = r.error
        if hasattr(r, "response_length"):
            entry["response_length"] = r.response_length
        if hasattr(r, "concurrency"):
            entry["concurrency"] = r.concurrency
        details.append(entry)
    return details


def generate_concurrent_json_report(
    results: Any,
    test_name: str = "Concurrent Load Test",
    test_config: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Generate a structured JSON report for concurrent load test results."""
    latencies = list(results.latencies) if hasattr(results, "latencies") else [r.latency for r in results.results]
    throughput = results.total_requests / results.total_time if results.total_time > 0 else 0

    return {
        "schema_version": "1.0",
        "source": "performance",
        "test_type": "concurrent",
        "test_name": test_name,
        "generated_at_utc": datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"),
        **({"config": test_config} if test_config else {}),
        "summary": {
            "total_requests": results.total_requests,
            "successful": results.successful,
            "failed": results.failed,
            "success_rate": round(results.success_rate, 2),
            "total_time_seconds": round(results.total_time, 3),
            "throughput_rps": round(throughput, 3),
        },
        "latency_seconds": {
            "min": round(results.min_latency, 3),
            "avg": round(results.avg_latency, 3),
            "median": round(_safe_median(latencies), 3),
            "p95": round(results.p95_latency, 3),
            "p99": round(_safe_percentile(latencies, 99), 3),
            "max": round(results.max_latency, 3),
            "stdev": round(_safe_stdev(latencies), 3),
        },
        "requests": _build_request_details(results.results),
    }


def generate_sequential_json_report(
    results: Any,
    test_name: str = "Sequential Load Test",
    test_config: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Generate a structured JSON report for sequential load test results."""
    latencies = list(results.latencies) if hasattr(results, "latencies") else [r.latency for r in results.results]
    throughput = results.total_requests / results.duration_seconds if hasattr(results, "duration_seconds") and results.duration_seconds > 0 else 0

    return {
        "schema_version": "1.0",
        "source": "performance",
        "test_type": "sequential",
        "test_name": test_name,
        "generated_at_utc": datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"),
        **({"config": test_config} if test_config else {}),
        "summary": {
            "duration_seconds": round(results.duration_seconds, 3) if hasattr(results, "duration_seconds") else None,
            "total_requests": results.total_requests,
            "successful": results.successful,
            "failed": results.failed,
            "success_rate": round(results.success_rate, 2),
            "throughput_rps": round(throughput, 3),
        },
        "latency_seconds": {
            "min": round(results.min_latency, 3),
            "avg": round(results.avg_latency, 3),
            "median": round(_safe_median(latencies), 3),
            "p95": round(results.p95_latency, 3),
            "p99": round(_safe_percentile(latencies, 99), 3),
            "max": round(results.max_latency, 3),
            "stdev": round(_safe_stdev(latencies), 3),
        },
        "requests": _build_request_details(results.results),
    }


def generate_sustained_json_report(
    summary: Any,
    test_name: str = "Sustained Load Test",
    test_config: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Generate a structured JSON report for sustained load test results."""
    latencies = list(summary.latencies) if hasattr(summary, "latencies") else []
    p50 = summary.p50_latency if hasattr(summary, "p50_latency") else _safe_median(latencies)
    p99 = summary.p99_latency if hasattr(summary, "p99_latency") else _safe_percentile(latencies, 99)

    return {
        "schema_version": "1.0",
        "source": "performance",
        "test_type": "sustained",
        "test_name": test_name,
        "generated_at_utc": datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"),
        **({"config": test_config} if test_config else {}),
        "summary": {
            "duration_minutes": round(summary.duration_minutes, 1),
            "actual_duration_seconds": round(summary.actual_duration_seconds, 3),
            "total_requests": summary.total_requests,
            "successful": summary.successful_requests,
            "failed": summary.failed_requests,
            "success_rate": round(summary.success_rate, 2),
            "throughput_rps": round(summary.throughput, 3),
        },
        "latency_seconds": {
            "min": round(summary.min_latency, 3),
            "avg": round(summary.avg_latency, 3),
            "median": round(p50, 3),
            "p95": round(summary.p95_latency, 3),
            "p99": round(p99, 3),
            "max": round(summary.max_latency, 3),
            "stdev": round(_safe_stdev(latencies), 3),
        },
        "requests": _build_request_details(summary.results),
    }


def generate_rampup_json_report(
    results: Any,
    test_name: str = "Ramp-Up Load Test",
    test_config: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Generate a structured JSON report for ramp-up load test results."""
    latencies = list(results.all_latencies) if hasattr(results, "all_latencies") else []
    if not latencies and hasattr(results, "all_results"):
        latencies = [r.latency for r in results.all_results if r.success]

    stages = []
    for stage in results.stages:
        stage_latencies = list(stage.latencies) if hasattr(stage, "latencies") else []
        stages.append({
            "stage": stage.stage,
            "concurrency": stage.concurrency,
            "requests": stage.requests,
            "success_rate": round(stage.success_rate, 2),
            "throughput_rps": round(stage.throughput, 3),
            "latency_seconds": {
                "min": round(stage.min_latency, 3),
                "avg": round(stage.avg_latency, 3),
                "max": round(stage.max_latency, 3),
                "stdev": round(_safe_stdev(stage_latencies), 3),
            },
        })

    payload: Dict[str, Any] = {
        "schema_version": "1.0",
        "source": "performance",
        "test_type": "rampup",
        "test_name": test_name,
        "generated_at_utc": datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"),
        **({"config": test_config} if test_config else {}),
        "summary": {
            "total_stages": len(results.stages),
            "total_requests": results.total_requests,
            "successful": results.successful,
            "failed": results.failed,
            "success_rate": round(results.success_rate, 2),
            "total_time_seconds": round(results.total_time, 3),
            "throughput_rps": round(results.throughput, 3),
        },
        "latency_seconds": {
            "min": round(results.min_latency, 3),
            "avg": round(results.avg_latency, 3),
            "median": round(_safe_median(latencies), 3),
            "p95": round(results.p95_latency, 3),
            "p99": round(_safe_percentile(latencies, 99), 3),
            "max": round(results.max_latency, 3),
            "stdev": round(_safe_stdev(latencies), 3),
        },
        "stages": stages,
    }

    if hasattr(results, "all_results") and results.all_results:
        payload["requests"] = _build_request_details(results.all_results)

    return payload
