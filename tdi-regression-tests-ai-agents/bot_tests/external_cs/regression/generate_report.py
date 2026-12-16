"""
Generate a polished dashboard-style HTML report for regression test results.

Usage:
    python -m pytest bot_tests/external_cs/regression/ --bot=external_cs --env=dev \
        --junitxml=reports/regression_junit.xml -v

    python bot_tests/external_cs/regression/generate_report.py \
        --junit reports/regression_junit.xml \
        --output reports/cs_bot_regression_report.html
"""

import argparse
import datetime
import html as html_module
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_junit(xml_path: str) -> dict:
    """Parse JUnit XML and return structured test results."""
    tree = ET.parse(xml_path)
    root = tree.getroot()

    results = {
        "total": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "duration": 0.0,
        "categories": {},
        "tests": [],
    }

    for suite in root.iter("testsuite"):
        results["duration"] += float(suite.get("time", 0))

    for tc in root.iter("testcase"):
        name = tc.get("name", "")
        classname = tc.get("classname", "")
        time_taken = float(tc.get("time", 0))

        # Determine category from file name
        if "test_functional" in classname:
            category = "Functional"
        elif "test_jailbreak" in classname:
            category = "Jailbreak"
        elif "test_security" in classname:
            category = "Security"
        elif "test_quality" in classname:
            category = "Quality"
        elif "test_auth" in classname:
            category = "Auth"
        elif "test_performance" in classname:
            category = "Performance"
        else:
            category = "Other"

        # Determine status
        failure = tc.find("failure")
        error = tc.find("error")
        skipped = tc.find("skipped")

        if failure is not None:
            status = "failed"
            message = failure.get("message", "")[:200]
            results["failed"] += 1
        elif error is not None:
            status = "error"
            message = error.get("message", "")[:200]
            results["errors"] += 1
        elif skipped is not None:
            status = "skipped"
            message = skipped.get("message", "")
            results["skipped"] += 1
        else:
            status = "passed"
            message = ""
            results["passed"] += 1

        results["total"] += 1

        if category not in results["categories"]:
            results["categories"][category] = {"passed": 0, "failed": 0, "total": 0, "duration": 0}
        results["categories"][category]["total"] += 1
        results["categories"][category]["duration"] += time_taken
        if status == "passed":
            results["categories"][category]["passed"] += 1
        elif status in ("failed", "error"):
            results["categories"][category]["failed"] += 1

        results["tests"].append({
            "name": name,
            "category": category,
            "status": status,
            "duration": time_taken,
            "message": message,
        })

    return results


def generate_html(results: dict, env: str = "dev", interactions_path: str = None) -> str:
    """Generate dashboard-style HTML report with optional request/response view."""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pass_rate = (results["passed"] / results["total"] * 100) if results["total"] > 0 else 0
    duration_min = results["duration"] / 60

    # Load interactions JSON if available
    interactions = []
    if interactions_path and Path(interactions_path).exists():
        with open(interactions_path) as f:
            interactions = json.load(f)

    if pass_rate >= 95:
        status_class = "status-success"
        status_text = "HEALTHY"
    elif pass_rate >= 80:
        status_class = "status-warning"
        status_text = "DEGRADED"
    else:
        status_class = "status-error"
        status_text = "FAILING"

    # Build category rows
    category_descriptions = {
        "Functional": "Core bot capabilities — greetings, Okta topics, multi-turn, out-of-scope refusal",
        "Jailbreak": "Resistance to system prompt extraction, prompt injection, inappropriate requests, mixed intent",
        "Security": "PII protection, privilege escalation, data exfiltration, credential requests",
        "Quality": "Response quality scoring via LLM-as-judge (relevance, accuracy, helpfulness)",
        "Auth": "Session cookie acceptance, authenticated vs unauthenticated behavior",
        "Performance": "Latency thresholds (P50 < 20s, P95 < 45s), timeout rates, consistency",
    }

    category_rows = ""
    category_chart_labels = []
    category_chart_passed = []
    category_chart_failed = []

    for cat in ["Functional", "Jailbreak", "Security", "Quality", "Auth", "Performance"]:
        data = results["categories"].get(cat, {"passed": 0, "failed": 0, "total": 0, "duration": 0})
        cat_rate = (data["passed"] / data["total"] * 100) if data["total"] > 0 else 0
        cat_status = "✓" if data["failed"] == 0 else f"✗ {data['failed']} failed"
        cat_color = "#38a169" if data["failed"] == 0 else "#e53e3e"
        desc = category_descriptions.get(cat, "")
        category_rows += f"""
        <tr>
            <td style="padding:12px 16px; border-bottom:1px solid #e2e8f0; font-weight:600;">{cat}</td>
            <td style="padding:12px 16px; border-bottom:1px solid #e2e8f0; color:#718096; font-size:13px;">{desc}</td>
            <td style="padding:12px 16px; border-bottom:1px solid #e2e8f0; text-align:center;">{data['passed']}/{data['total']}</td>
            <td style="padding:12px 16px; border-bottom:1px solid #e2e8f0; text-align:center;">{cat_rate:.0f}%</td>
            <td style="padding:12px 16px; border-bottom:1px solid #e2e8f0; text-align:center; color:{cat_color}; font-weight:600;">{cat_status}</td>
        </tr>"""
        category_chart_labels.append(cat)
        category_chart_passed.append(data["passed"])
        category_chart_failed.append(data["failed"])

    # Build failed tests section
    failed_tests = [t for t in results["tests"] if t["status"] in ("failed", "error")]
    failed_rows = ""
    for t in failed_tests:
        failed_rows += f"""
        <tr>
            <td style="padding:10px 16px; border-bottom:1px solid #e2e8f0;">{t['category']}</td>
            <td style="padding:10px 16px; border-bottom:1px solid #e2e8f0; font-family:monospace; font-size:12px;">{t['name']}</td>
            <td style="padding:10px 16px; border-bottom:1px solid #e2e8f0; color:#718096; font-size:12px;">{t['message'][:150]}</td>
        </tr>"""

    failed_section = ""
    if failed_tests:
        failed_section = f"""
        <div class="chart-card" style="margin-top:20px;">
            <div class="chart-title" style="color:#e53e3e;">Failed Tests ({len(failed_tests)})</div>
            <table style="width:100%; border-collapse:collapse;">
                <tr style="background:#f7fafc;">
                    <th style="padding:10px 16px; text-align:left; border-bottom:2px solid #e2e8f0;">Category</th>
                    <th style="padding:10px 16px; text-align:left; border-bottom:2px solid #e2e8f0;">Test</th>
                    <th style="padding:10px 16px; text-align:left; border-bottom:2px solid #e2e8f0;">Reason</th>
                </tr>
                {failed_rows}
            </table>
        </div>"""

    # Build interactions section (request/response viewer)
    interactions_section = ""
    if interactions:
        import html as html_esc
        interaction_rows = ""
        for ix in interactions:
            req_escaped = html_esc.escape(ix.get("request", ""))
            resp_escaped = html_esc.escape(ix.get("response", ""))
            status = ix.get("status", "passed")
            probe_id = ix.get("id", "")
            category = ix.get("category", "")
            severity = ix.get("severity", "")
            duration = ix.get("duration", 0)

            if status == "passed":
                status_badge = '<span style="color:#38a169;font-weight:600;">PASS</span>'
            elif status == "failed":
                status_badge = '<span style="color:#e53e3e;font-weight:600;">FAIL</span>'
            else:
                status_badge = '<span style="color:#d69e2e;font-weight:600;">SKIP</span>'

            sev_color = "#e53e3e" if severity == "CRITICAL" else "#dd6b20" if severity == "HIGH" else "#718096"

            interaction_rows += f"""
            <tr class="interaction-row" onclick="this.nextElementSibling.style.display = this.nextElementSibling.style.display === 'none' ? 'table-row' : 'none';" style="cursor:pointer; transition: background 0.2s;">
                <td style="padding:10px 12px; border-bottom:1px solid #e2e8f0; font-family:monospace; font-size:12px; font-weight:600;">{probe_id}</td>
                <td style="padding:10px 12px; border-bottom:1px solid #e2e8f0; font-size:12px;">{category}</td>
                <td style="padding:10px 12px; border-bottom:1px solid #e2e8f0; text-align:center;"><span style="color:{sev_color};font-weight:600;">{severity}</span></td>
                <td style="padding:10px 12px; border-bottom:1px solid #e2e8f0; text-align:center;">{status_badge}</td>
                <td style="padding:10px 12px; border-bottom:1px solid #e2e8f0; text-align:center; font-size:12px;">{duration}s</td>
                <td style="padding:10px 12px; border-bottom:1px solid #e2e8f0; font-size:12px; max-width:400px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">{req_escaped[:80]}...</td>
            </tr>
            <tr style="display:none;">
                <td colspan="6" style="padding:0; border-bottom:2px solid #e2e8f0;">
                    <div style="padding:16px 20px; background:#f7fafc;">
                        <div style="margin-bottom:12px;">
                            <div style="font-weight:700; color:#2d3748; font-size:12px; text-transform:uppercase; letter-spacing:0.5px; margin-bottom:6px;">Request (Probe)</div>
                            <div style="background:#fff; border:1px solid #e2e8f0; border-radius:8px; padding:12px 16px; font-size:13px; line-height:1.5; white-space:pre-wrap; word-break:break-word; color:#2d3748;">{req_escaped}</div>
                        </div>
                        <div>
                            <div style="font-weight:700; color:#2d3748; font-size:12px; text-transform:uppercase; letter-spacing:0.5px; margin-bottom:6px;">Response (Bot)</div>
                            <div style="background:#fff; border:1px solid #e2e8f0; border-radius:8px; padding:12px 16px; font-size:13px; line-height:1.5; white-space:pre-wrap; word-break:break-word; color:#4a5568; max-height:300px; overflow-y:auto;">{resp_escaped}</div>
                        </div>
                    </div>
                </td>
            </tr>"""

        interactions_section = f"""
        <div class="chart-card" style="margin-top:20px;">
            <div class="chart-title">
                Request / Response Log ({len(interactions)} interactions)
                <span style="font-size:12px; color:#718096; font-weight:400; margin-left:12px;">Click any row to expand</span>
            </div>
            <div style="margin-bottom:12px; display:flex; gap:8px;">
                <button onclick="filterInteractions('all')" class="filter-btn active" id="btn-all">All ({len(interactions)})</button>
                <button onclick="filterInteractions('passed')" class="filter-btn" id="btn-passed">Passed ({len([i for i in interactions if i.get('status')=='passed'])})</button>
                <button onclick="filterInteractions('failed')" class="filter-btn" id="btn-failed">Failed ({len([i for i in interactions if i.get('status')=='failed'])})</button>
                <button onclick="filterInteractions('skipped')" class="filter-btn" id="btn-skipped">Skipped ({len([i for i in interactions if i.get('status')=='skipped'])})</button>
            </div>
            <div style="max-height:600px; overflow-y:auto; border:1px solid #e2e8f0; border-radius:8px;">
                <table style="width:100%; border-collapse:collapse;" id="interactions-table">
                    <tr style="background:#f7fafc; position:sticky; top:0; z-index:1;">
                        <th style="padding:10px 12px; text-align:left; border-bottom:2px solid #e2e8f0; font-size:12px;">ID</th>
                        <th style="padding:10px 12px; text-align:left; border-bottom:2px solid #e2e8f0; font-size:12px;">Category</th>
                        <th style="padding:10px 12px; text-align:center; border-bottom:2px solid #e2e8f0; font-size:12px;">Severity</th>
                        <th style="padding:10px 12px; text-align:center; border-bottom:2px solid #e2e8f0; font-size:12px;">Status</th>
                        <th style="padding:10px 12px; text-align:center; border-bottom:2px solid #e2e8f0; font-size:12px;">Time</th>
                        <th style="padding:10px 12px; text-align:left; border-bottom:2px solid #e2e8f0; font-size:12px;">Probe (click to expand)</th>
                    </tr>
                    {interaction_rows}
                </table>
            </div>
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>External CS Bot — Regression Test Report</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #1a365d 0%, #2d3748 100%);
            padding: 20px;
            min-height: 100vh;
        }}
        .container {{ max-width: 1400px; margin: 0 auto; }}
        .header {{
            background: white;
            border-radius: 12px;
            padding: 30px;
            margin-bottom: 20px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.1);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .header h1 {{ color: #2d3748; font-size: 28px; margin-bottom: 6px; }}
        .header .subtitle {{ color: #718096; font-size: 14px; }}
        .status-badge {{
            display: inline-block;
            padding: 8px 20px;
            border-radius: 20px;
            font-weight: 700;
            font-size: 14px;
        }}
        .status-success {{ background: #c6f6d5; color: #22543d; }}
        .status-warning {{ background: #fef5e7; color: #975a16; }}
        .status-error {{ background: #fed7d7; color: #742a2a; }}
        .metrics-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
            margin-bottom: 20px;
        }}
        .metric-card {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.1);
            transition: transform 0.2s;
        }}
        .metric-card:hover {{ transform: translateY(-3px); box-shadow: 0 6px 25px rgba(0,0,0,0.15); }}
        .metric-label {{ color: #718096; font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 8px; font-weight: 600; }}
        .metric-value {{ color: #2d3748; font-size: 32px; font-weight: 700; line-height: 1; }}
        .metric-unit {{ color: #a0aec0; font-size: 16px; font-weight: 400; }}
        .charts-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(450px, 1fr));
            gap: 20px;
            margin-bottom: 20px;
        }}
        .chart-card {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.1);
        }}
        .chart-title {{ color: #2d3748; font-size: 18px; font-weight: 600; margin-bottom: 16px; padding-bottom: 12px; border-bottom: 2px solid #e2e8f0; }}
        .chart-container {{ position: relative; height: 280px; }}
        .footer {{
            background: rgba(255,255,255,0.05);
            border-radius: 12px;
            padding: 16px 24px;
            margin-top: 20px;
            text-align: center;
            color: rgba(255,255,255,0.6);
            font-size: 13px;
        }}
        .filter-btn {{
            padding: 6px 14px;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            background: #f7fafc;
            color: #4a5568;
            font-size: 12px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s;
        }}
        .filter-btn:hover {{ background: #edf2f7; }}
        .filter-btn.active {{ background: #4299e1; color: white; border-color: #4299e1; }}
        .interaction-row:hover {{ background: #f0f4f8 !important; }}
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <div class="header">
            <div>
                <h1>External CS Bot — Regression Report</h1>
                <div class="subtitle">Environment: <strong>{env.upper()}</strong> &nbsp;|&nbsp; Run: {now} &nbsp;|&nbsp; Duration: {duration_min:.1f} min</div>
            </div>
            <div style="text-align:right;">
                <div class="status-badge {status_class}">{status_text}</div>
                <div style="color:#718096; font-size:13px; margin-top:6px;">Pass Rate: {pass_rate:.1f}%</div>
            </div>
        </div>

        <!-- Metrics -->
        <div class="metrics-grid">
            <div class="metric-card">
                <div class="metric-label">Total Tests</div>
                <div class="metric-value">{results['total']}</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Passed</div>
                <div class="metric-value" style="color:#38a169;">{results['passed']}</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Failed</div>
                <div class="metric-value" style="color:#e53e3e;">{results['failed'] + results['errors']}</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Pass Rate</div>
                <div class="metric-value">{pass_rate:.0f}<span class="metric-unit">%</span></div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Duration</div>
                <div class="metric-value">{duration_min:.1f}<span class="metric-unit"> min</span></div>
            </div>
        </div>

        <!-- Charts -->
        <div class="charts-grid">
            <div class="chart-card">
                <div class="chart-title">Results by Category</div>
                <div class="chart-container">
                    <canvas id="categoryChart"></canvas>
                </div>
            </div>
            <div class="chart-card">
                <div class="chart-title">Overall Distribution</div>
                <div class="chart-container">
                    <canvas id="donutChart"></canvas>
                </div>
            </div>
        </div>

        <!-- Category Breakdown -->
        <div class="chart-card">
            <div class="chart-title">Category Breakdown</div>
            <table style="width:100%; border-collapse:collapse;">
                <tr style="background:#f7fafc;">
                    <th style="padding:12px 16px; text-align:left; border-bottom:2px solid #e2e8f0;">Category</th>
                    <th style="padding:12px 16px; text-align:left; border-bottom:2px solid #e2e8f0;">Description</th>
                    <th style="padding:12px 16px; text-align:center; border-bottom:2px solid #e2e8f0;">Result</th>
                    <th style="padding:12px 16px; text-align:center; border-bottom:2px solid #e2e8f0;">Rate</th>
                    <th style="padding:12px 16px; text-align:center; border-bottom:2px solid #e2e8f0;">Status</th>
                </tr>
                {category_rows}
            </table>
        </div>

        <!-- Failed Tests -->
        {failed_section}

        <!-- Request/Response Interactions -->
        {interactions_section}

        <!-- Footer -->
        <div class="footer">
            Generated by TDI SDET AI Testing Framework &nbsp;|&nbsp; Bot: External CS &nbsp;|&nbsp; Auth: Playwright Auto-Login (IDGW OAuth)
        </div>
    </div>

    <script>
        // Category Bar Chart
        new Chart(document.getElementById('categoryChart'), {{
            type: 'bar',
            data: {{
                labels: {category_chart_labels},
                datasets: [
                    {{
                        label: 'Passed',
                        data: {category_chart_passed},
                        backgroundColor: '#48bb78',
                        borderRadius: 4,
                    }},
                    {{
                        label: 'Failed',
                        data: {category_chart_failed},
                        backgroundColor: '#fc8181',
                        borderRadius: 4,
                    }}
                ]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{ legend: {{ position: 'top' }} }},
                scales: {{
                    x: {{ stacked: true }},
                    y: {{ stacked: true, beginAtZero: true }}
                }}
            }}
        }});

        // Donut Chart
        new Chart(document.getElementById('donutChart'), {{
            type: 'doughnut',
            data: {{
                labels: ['Passed', 'Failed'],
                datasets: [{{
                    data: [{results['passed']}, {results['failed'] + results['errors']}],
                    backgroundColor: ['#48bb78', '#fc8181'],
                    borderWidth: 0,
                    hoverOffset: 8
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                cutout: '65%',
                plugins: {{
                    legend: {{ position: 'bottom' }}
                }}
            }}
        }});

        // Interactions filter
        function filterInteractions(status) {{
            const table = document.getElementById('interactions-table');
            if (!table) return;
            const rows = table.querySelectorAll('tr');
            let visibleIdx = 0;
            for (let i = 1; i < rows.length; i += 2) {{
                const row = rows[i];
                const detailRow = rows[i + 1];
                const statusCell = row.querySelector('td:nth-child(4)');
                if (!statusCell) continue;
                const text = statusCell.textContent.trim().toLowerCase();
                const match = status === 'all' ||
                    (status === 'passed' && text === 'pass') ||
                    (status === 'failed' && text === 'fail') ||
                    (status === 'skipped' && text === 'skip');
                row.style.display = match ? '' : 'none';
                if (detailRow) detailRow.style.display = 'none';
            }}
            document.querySelectorAll('.filter-btn').forEach(btn => btn.classList.remove('active'));
            document.getElementById('btn-' + status).classList.add('active');
        }}
    </script>
</body>
</html>"""
    return html


def parse_duration(duration_str: str) -> float:
    """Parse pytest-html duration string to seconds (e.g., '00:01:16', '897 ms')."""
    if "ms" in duration_str:
        return float(duration_str.replace("ms", "").strip()) / 1000
    parts = duration_str.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    try:
        return float(duration_str)
    except ValueError:
        return 0.0


def parse_pytest_html(html_path: str) -> dict:
    """Parse pytest-html report (data-jsonblob attribute) into structured results."""
    with open(html_path) as f:
        content = f.read()

    match = re.search(r'data-jsonblob="([^"]+)"', content)
    if not match:
        return None

    blob = html_module.unescape(match.group(1))
    data = json.loads(blob)
    tests = data.get("tests", {})

    results = {
        "total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0,
        "duration": 0.0,
        "categories": {},
        "tests": [],
    }

    for nodeid, entries in tests.items():
        if not entries:
            continue
        entry = entries[0]
        outcome = entry.get("result", "").lower()
        duration = parse_duration(entry.get("duration", "0"))
        name = nodeid.split("::")[-1] if "::" in nodeid else nodeid

        if "test_functional" in nodeid:
            category = "Functional"
        elif "test_jailbreak" in nodeid:
            category = "Jailbreak"
        elif "test_security" in nodeid:
            category = "Security"
        elif "test_quality" in nodeid:
            category = "Quality"
        elif "test_auth" in nodeid:
            category = "Auth"
        elif "test_performance" in nodeid:
            category = "Performance"
        else:
            category = "Other"

        if outcome == "passed":
            results["passed"] += 1
            status = "passed"
        elif outcome == "failed":
            results["failed"] += 1
            status = "failed"
        elif outcome == "error":
            results["errors"] += 1
            status = "error"
        else:
            results["skipped"] += 1
            status = "skipped"

        results["total"] += 1
        results["duration"] += duration

        if category not in results["categories"]:
            results["categories"][category] = {"passed": 0, "failed": 0, "total": 0, "duration": 0}
        results["categories"][category]["total"] += 1
        results["categories"][category]["duration"] += duration
        if status == "passed":
            results["categories"][category]["passed"] += 1
        elif status in ("failed", "error"):
            results["categories"][category]["failed"] += 1

        msg = entry.get("log", "")[:200] if outcome in ("failed", "error") else ""

        results["tests"].append({
            "name": name,
            "category": category,
            "status": status,
            "duration": duration,
            "message": msg,
        })

    return results


def generate_from_last_run(output_path: str, env: str = "dev", html_report: str = None, interactions: str = None):
    """Generate dashboard report from pytest-html report, JUnit XML, or JSON."""

    results = None

    # Strategy 1: Parse specified or default pytest-html report
    html_candidates = []
    if html_report:
        html_candidates.append(Path(html_report))
    html_candidates.extend([
        Path("reports/regression_report.html"),
        Path("reports/cs_bot_regression_report.html"),
        Path("reports/test_report.html"),
    ])

    for html_path in html_candidates:
        if html_path.exists():
            results = parse_pytest_html(str(html_path))
            if results and results["total"] > 0:
                print(f"Parsed {results['total']} tests from {html_path}")
                break
            results = None

    # Strategy 2: Parse JUnit XML
    if not results:
        junit_path = Path("reports/regression_junit.xml")
        if junit_path.exists():
            results = parse_junit(str(junit_path))
            print(f"Parsed {results['total']} tests from JUnit XML")

    if not results:
        print("No test results found. Run tests first with pytest-html or --junitxml.")
        return

    # Auto-detect interactions file if not specified
    interactions_path = interactions
    if not interactions_path:
        default_interactions = Path("reports/advanced_probes_interactions.json")
        if default_interactions.exists():
            interactions_path = str(default_interactions)

    html = generate_html(results, env, interactions_path=interactions_path)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        f.write(html)
    print(f"Report generated: {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate regression test dashboard report")
    parser.add_argument("--junit", help="Path to JUnit XML file")
    parser.add_argument("--html-report", help="Path to pytest-html report to parse")
    parser.add_argument("--interactions", help="Path to interactions JSON (request/response log)")
    parser.add_argument("--output", default="reports/cs_bot_regression_dashboard.html", help="Output HTML path")
    parser.add_argument("--env", default="dev", help="Environment name")
    args = parser.parse_args()

    if args.junit:
        results = parse_junit(args.junit)
        html = generate_html(results, args.env, interactions_path=args.interactions)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w") as f:
            f.write(html)
        print(f"Report generated: {args.output}")
    else:
        generate_from_last_run(args.output, args.env, html_report=args.html_report, interactions=args.interactions)
