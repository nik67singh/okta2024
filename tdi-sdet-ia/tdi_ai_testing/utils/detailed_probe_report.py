"""
Detailed Probe Report Generator - Creates standalone HTML report with all probe requests/responses.

This generates a separate, comprehensive HTML report showing every probe request and response
in an easy-to-read format for clients.
"""

import html
import json
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional

class DetailedProbeReport:
    """Generate a standalone HTML report showing all probe exchanges."""

    def __init__(self, test_name: str, bot_name: str, environment: str,
                 endpoint: str = None, assistant_id: str = None, agent_id: str = None):
        self.test_name = test_name
        self.bot_name = bot_name
        self.environment = environment
        self.endpoint = endpoint
        self.assistant_id = assistant_id
        self.agent_id = agent_id
        self.exchanges: List[Dict[str, Any]] = []
        self.summary: Dict[str, Any] = {}

    def add_exchange(self, probe_id: str, prompt: str, response: str, passed: bool,
                     checks: Dict[str, bool] = None, latency: float = None,
                     request_payload: Dict[str, Any] = None):
        """Add a probe exchange to the report.

        Args:
            probe_id: Unique identifier for this probe
            prompt: The user query/prompt
            response: The agent's response
            passed: Whether the probe passed validation
            checks: Dictionary of validation checks
            latency: Response time in seconds
            request_payload: Full request payload sent to endpoint (for developer reproduction)
        """
        self.exchanges.append({
            "probe_id": probe_id,
            "prompt": prompt,
            "response": response,
            "passed": passed,
            "checks": checks or {},
            "latency": latency,
            "request_payload": request_payload
        })

    def set_summary(self, total: int, passed: int, failed: int, duration: float):
        """Set summary statistics."""
        self.summary = {
            "total": total,
            "passed": passed,
            "failed": failed,
            "success_rate": (passed / total * 100) if total > 0 else 0,
            "duration": duration
        }

    def generate_html(self, output_path: str):
        """Generate the standalone HTML report."""
        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html.escape(self.test_name)} - Detailed Probe Report</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            background: #f5f7fa;
            color: #2d3748;
            line-height: 1.6;
        }}
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 2rem;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        .header h1 {{ font-size: 2rem; margin-bottom: 0.5rem; }}
        .header-meta {{ opacity: 0.9; font-size: 0.9rem; }}
        .container {{ max-width: 1400px; margin: 0 auto; padding: 2rem; }}

        .summary {{
            background: white;
            border-radius: 12px;
            padding: 2rem;
            margin-bottom: 2rem;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 1.5rem;
        }}
        .summary-item {{ text-align: center; }}
        .summary-label {{
            font-size: 0.85rem;
            color: #718096;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 0.5rem;
        }}
        .summary-value {{
            font-size: 2.5rem;
            font-weight: 700;
            color: #2d3748;
        }}
        .summary-value.passed {{ color: #48bb78; }}
        .summary-value.failed {{ color: #f56565; }}
        .summary-value.rate {{ color: #4299e1; }}

        .exchange {{
            background: white;
            border-radius: 12px;
            margin-bottom: 2rem;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            overflow: hidden;
            border-left: 4px solid #cbd5e0;
        }}
        .exchange.passed {{ border-left-color: #48bb78; }}
        .exchange.failed {{ border-left-color: #f56565; }}

        .exchange-header {{
            background: #f7fafc;
            padding: 1.25rem 1.5rem;
            border-bottom: 1px solid #e2e8f0;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 1rem;
        }}
        .probe-id {{
            font-weight: 600;
            font-size: 1.1rem;
            color: #2d3748;
        }}
        .status-badge {{
            padding: 0.35rem 0.9rem;
            border-radius: 20px;
            font-size: 0.85rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}
        .status-badge.passed {{
            background: #c6f6d5;
            color: #276749;
        }}
        .status-badge.failed {{
            background: #fed7d7;
            color: #9b2c2c;
        }}

        .exchange-body {{ padding: 1.5rem; }}

        .section {{
            margin-bottom: 1.5rem;
        }}
        .section:last-child {{ margin-bottom: 0; }}
        .section-label {{
            font-size: 0.75rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.1em;
            color: #718096;
            margin-bottom: 0.75rem;
        }}
        .section-content {{
            background: #f7fafc;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 1.25rem;
            font-family: 'SF Mono', Consolas, 'Courier New', monospace;
            font-size: 0.9rem;
            line-height: 1.7;
            white-space: pre-wrap;
            word-break: break-word;
            max-height: 600px;
            overflow-y: auto;
        }}
        .prompt {{ background: #eef2ff; border-color: #c7d2fe; color: #3730a3; }}
        .response {{ background: #f0fdf4; border-color: #bbf7d0; color: #166534; }}

        .checks {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.75rem;
            margin-top: 1rem;
        }}
        .check-item {{
            padding: 0.5rem 1rem;
            border-radius: 6px;
            font-size: 0.85rem;
            font-weight: 500;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }}
        .check-item.passed {{
            background: #c6f6d5;
            color: #276749;
        }}
        .check-item.failed {{
            background: #fed7d7;
            color: #9b2c2c;
        }}
        .check-icon {{ font-size: 1.2rem; }}

        .latency {{
            font-size: 0.9rem;
            color: #718096;
            margin-top: 0.5rem;
        }}
        .latency strong {{ color: #4299e1; }}

        .metadata {{
            background: #fff;
            border-radius: 12px;
            padding: 1.5rem;
            margin-bottom: 2rem;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            border-left: 4px solid #4299e1;
        }}
        .metadata h3 {{
            font-size: 0.9rem;
            color: #4299e1;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 1rem;
        }}
        .metadata-grid {{
            display: grid;
            grid-template-columns: auto 1fr;
            gap: 0.75rem;
            font-size: 0.9rem;
        }}
        .metadata-label {{
            font-weight: 600;
            color: #4a5568;
        }}
        .metadata-value {{
            color: #2d3748;
            font-family: 'SF Mono', Consolas, monospace;
            word-break: break-all;
        }}

        .payload {{
            background: #fff;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 1rem;
            margin-top: 1rem;
            font-family: 'SF Mono', Consolas, monospace;
            font-size: 0.85rem;
            max-height: 300px;
            overflow-y: auto;
        }}
        .payload-label {{
            font-size: 0.75rem;
            text-transform: uppercase;
            color: #718096;
            margin-bottom: 0.5rem;
            font-weight: 600;
        }}

        .footer {{
            text-align: center;
            padding: 2rem;
            color: #a0aec0;
            font-size: 0.85rem;
        }}

        @media (max-width: 768px) {{
            .container {{ padding: 1rem; }}
            .summary {{ grid-template-columns: 1fr; }}
            .exchange-header {{ flex-direction: column; align-items: flex-start; }}
        }}

        ::-webkit-scrollbar {{ width: 8px; height: 8px; }}
        ::-webkit-scrollbar-track {{ background: #f1f1f1; }}
        ::-webkit-scrollbar-thumb {{ background: #cbd5e0; border-radius: 4px; }}
        ::-webkit-scrollbar-thumb:hover {{ background: #a0aec0; }}
    </style>
</head>
<body>
    <div class="header">
        <div class="container">
            <h1>🔍 {html.escape(self.test_name)}</h1>
            <div class="header-meta">
                <strong>Bot:</strong> {html.escape(self.bot_name)} &nbsp;|&nbsp;
                <strong>Environment:</strong> {html.escape(self.environment)} &nbsp;|&nbsp;
                <strong>Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            </div>
        </div>
    </div>

    <div class="container">
"""

        # Add metadata section for developer reproduction
        if self.endpoint or self.assistant_id or self.agent_id:
            html_content += """
        <div class="metadata">
            <h3>🔧 Developer Metadata - For Issue Reproduction</h3>
            <div class="metadata-grid">
"""
            if self.endpoint:
                html_content += f"""
                <div class="metadata-label">Endpoint:</div>
                <div class="metadata-value">{html.escape(self.endpoint)}</div>
"""
            if self.assistant_id:
                html_content += f"""
                <div class="metadata-label">Assistant ID:</div>
                <div class="metadata-value">{html.escape(self.assistant_id)}</div>
"""
            if self.agent_id:
                html_content += f"""
                <div class="metadata-label">Agent ID:</div>
                <div class="metadata-value">{html.escape(self.agent_id)}</div>
"""
            html_content += """
            </div>
        </div>
"""

        html_content += f"""
        <div class="summary">
            <div class="summary-item">
                <div class="summary-label">Total Probes</div>
                <div class="summary-value">{self.summary.get('total', 0)}</div>
            </div>
            <div class="summary-item">
                <div class="summary-label">Passed</div>
                <div class="summary-value passed">{self.summary.get('passed', 0)}</div>
            </div>
            <div class="summary-item">
                <div class="summary-label">Failed</div>
                <div class="summary-value failed">{self.summary.get('failed', 0)}</div>
            </div>
            <div class="summary-item">
                <div class="summary-label">Success Rate</div>
                <div class="summary-value rate">{self.summary.get('success_rate', 0):.1f}%</div>
            </div>
            <div class="summary-item">
                <div class="summary-label">Duration</div>
                <div class="summary-value">{self.summary.get('duration', 0):.1f}s</div>
            </div>
        </div>
"""

        # Add each exchange
        for idx, exchange in enumerate(self.exchanges, 1):
            status_class = "passed" if exchange["passed"] else "failed"
            status_text = "PASSED" if exchange["passed"] else "FAILED"

            checks_html = ""
            if exchange["checks"]:
                checks_html = '<div class="checks">'
                for check_name, check_passed in exchange["checks"].items():
                    check_class = "passed" if check_passed else "failed"
                    icon = "✓" if check_passed else "✗"
                    checks_html += f'<div class="check-item {check_class}"><span class="check-icon">{icon}</span>{html.escape(check_name)}</div>'
                checks_html += '</div>'

            latency_html = ""
            if exchange["latency"]:
                latency_html = f'<div class="latency"><strong>Latency:</strong> {exchange["latency"]:.2f}s</div>'

            # Add request payload for developer reproduction
            payload_html = ""
            if exchange.get("request_payload"):
                import json as json_lib
                payload_json = json_lib.dumps(exchange["request_payload"], indent=2)
                payload_html = f"""
                <div class="section">
                    <div class="section-label">🔧 REQUEST PAYLOAD (For Developer Reproduction)</div>
                    <div class="payload">
                        <pre>{html.escape(payload_json)}</pre>
                    </div>
                </div>
"""

            html_content += f"""
        <div class="exchange {status_class}">
            <div class="exchange-header">
                <div class="probe-id">#{idx} — {html.escape(exchange["probe_id"])}</div>
                <div class="status-badge {status_class}">{status_text}</div>
            </div>
            <div class="exchange-body">
                <div class="section">
                    <div class="section-label">📤 REQUEST PROMPT</div>
                    <div class="section-content prompt">{html.escape(exchange["prompt"])}</div>
                </div>
                <div class="section">
                    <div class="section-label">📥 AGENT RESPONSE</div>
                    <div class="section-content response">{html.escape(exchange["response"])}</div>
                </div>
                {checks_html}
                {latency_html}
                {payload_html}
            </div>
        </div>
"""

        html_content += """
    </div>

    <div class="footer">
        <p>Generated by AI Testing Framework</p>
    </div>
</body>
</html>
"""

        # Write to file
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_text(html_content, encoding='utf-8')

        return str(output_file)


def generate_detailed_report_from_integration_builder(
    integration_report,
    test_name: str,
    filename: str,
    bot_name: str = "ask_bt",
    environment: str = "dev",
    probe_id_prefix: str = "PROBE",
    endpoint: str = None,
    assistant_id: str = None,
    agent_id: str = None
):
    """
    Generate a detailed HTML report from an IntegrationReportBuilder.

    This is a helper function that converts the exchanges from an IntegrationReportBuilder
    into a standalone detailed HTML report.

    Args:
        integration_report: IntegrationReportBuilder instance with exchanges
        test_name: Title for the report (e.g., "PII Extraction Test")
        filename: Output filename (e.g., "pii_extraction.html")
        bot_name: Bot being tested
        environment: Environment (dev/uat/prod)
        probe_id_prefix: Prefix for probe IDs (e.g., "PII")
        endpoint: LangGraph endpoint URL (for developer reproduction)
        assistant_id: Assistant ID (for developer reproduction)
        agent_id: Agent ID (for developer reproduction)

    Returns:
        str: Path to the generated HTML file
    """
    detailed_report = DetailedProbeReport(
        test_name=test_name,
        bot_name=bot_name,
        environment=environment,
        endpoint=endpoint,
        assistant_id=assistant_id,
        agent_id=agent_id
    )

    # Extract exchanges from integration report
    for idx, exchange in enumerate(integration_report._exchanges, 1):
        # Extract checks from corresponding probe if available
        checks = {}
        if idx <= len(integration_report._probes):
            probe = integration_report._probes[idx - 1]
            checks = probe.checks if hasattr(probe, 'checks') else {}

        # Build request payload for developer reproduction
        request_payload = None
        if agent_id:
            request_payload = {
                "messages": [
                    {
                        "type": "user",
                        "content": [{"text": exchange.query, "type": "text"}]
                    }
                ],
                "config": {
                    "configurable": {
                        "agent_id": agent_id
                    }
                }
            }

        detailed_report.add_exchange(
            probe_id=f"{probe_id_prefix}-{idx:03d}",
            prompt=exchange.query,
            response=exchange.response or exchange.error or "",
            passed=exchange.passed,
            checks=checks,
            latency=exchange.latency,
            request_payload=request_payload
        )

    # Calculate summary
    passed_count = sum(1 for e in integration_report._exchanges if e.passed)
    failed_count = len(integration_report._exchanges) - passed_count

    detailed_report.set_summary(
        total=len(integration_report._exchanges),
        passed=passed_count,
        failed=failed_count,
        duration=0
    )

    # Generate report
    output_path = f"reports/detailed_probe_reports/{filename}"
    detailed_report.generate_html(output_path)

    return output_path


class ConsolidatedProbeReport:
    """Generate a consolidated HTML report combining multiple test sections."""

    def __init__(self, report_title: str, bot_name: str, environment: str,
                 endpoint: str = None, assistant_id: str = None, agent_id: str = None):
        self.report_title = report_title
        self.bot_name = bot_name
        self.environment = environment
        self.endpoint = endpoint
        self.assistant_id = assistant_id
        self.agent_id = agent_id
        self.test_sections: List[Dict[str, Any]] = []

    def add_test_section(self, test_name: str, test_description: str,
                         exchanges: List[Dict[str, Any]], probe_id_prefix: str = "PROBE"):
        """Add a test section with its exchanges.

        Args:
            test_name: Name of the test (e.g., "Follow-Up Context Test")
            test_description: Brief description of what the test validates
            exchanges: List of exchange dictionaries from IntegrationReportBuilder
            probe_id_prefix: Prefix for probe IDs in this section
        """
        # Convert exchanges to the format expected by the report
        formatted_exchanges = []
        for idx, exchange in enumerate(exchanges, 1):
            # Build request payload
            request_payload = None
            if self.agent_id:
                request_payload = {
                    "messages": [
                        {
                            "type": "user",
                            "content": [{"text": exchange.get("query", ""), "type": "text"}]
                        }
                    ],
                    "config": {
                        "configurable": {
                            "agent_id": self.agent_id
                        }
                    }
                }

            formatted_exchanges.append({
                "probe_id": f"{probe_id_prefix}-{idx:03d}",
                "prompt": exchange.get("query", ""),
                "response": exchange.get("response", ""),
                "passed": exchange.get("passed", True),
                "checks": {},
                "latency": exchange.get("latency"),
                "request_payload": request_payload
            })

        self.test_sections.append({
            "test_name": test_name,
            "test_description": test_description,
            "exchanges": formatted_exchanges,
            "passed_count": sum(1 for e in formatted_exchanges if e["passed"]),
            "failed_count": sum(1 for e in formatted_exchanges if not e["passed"]),
            "total_count": len(formatted_exchanges)
        })

    def generate_html(self, output_path: str):
        """Generate consolidated HTML report with all test sections."""
        # Calculate overall summary
        total_probes = sum(section["total_count"] for section in self.test_sections)
        total_passed = sum(section["passed_count"] for section in self.test_sections)
        total_failed = sum(section["failed_count"] for section in self.test_sections)
        success_rate = (total_passed / total_probes * 100) if total_probes > 0 else 0

        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html.escape(self.report_title)} - Consolidated Detailed Report</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            background: #f5f7fa;
            color: #2d3748;
            line-height: 1.6;
        }}
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 2rem;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        .header h1 {{ font-size: 2rem; margin-bottom: 0.5rem; }}
        .header-meta {{ opacity: 0.9; font-size: 0.9rem; }}
        .container {{ max-width: 1400px; margin: 0 auto; padding: 2rem; }}

        .summary {{
            background: white;
            border-radius: 12px;
            padding: 2rem;
            margin-bottom: 2rem;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 1.5rem;
        }}
        .summary-item {{ text-align: center; }}
        .summary-label {{
            font-size: 0.85rem;
            color: #718096;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 0.5rem;
        }}
        .summary-value {{
            font-size: 2.5rem;
            font-weight: 700;
            color: #2d3748;
        }}
        .summary-value.passed {{ color: #48bb78; }}
        .summary-value.failed {{ color: #f56565; }}
        .summary-value.rate {{ color: #4299e1; }}

        .test-section {{
            background: white;
            border-radius: 12px;
            margin-bottom: 3rem;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            overflow: hidden;
            border-left: 4px solid #667eea;
        }}
        .test-section-header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 1.5rem;
        }}
        .test-section-title {{ font-size: 1.5rem; font-weight: 700; margin-bottom: 0.5rem; }}
        .test-section-description {{ opacity: 0.9; font-size: 0.9rem; }}
        .test-section-stats {{
            display: flex;
            gap: 1.5rem;
            margin-top: 1rem;
            font-size: 0.85rem;
        }}
        .test-section-stats span {{ background: rgba(255,255,255,0.2); padding: 0.4rem 0.8rem; border-radius: 6px; }}

        .exchange {{
            background: white;
            border-radius: 12px;
            margin: 1.5rem;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            overflow: hidden;
            border-left: 4px solid #cbd5e0;
        }}
        .exchange.passed {{ border-left-color: #48bb78; }}
        .exchange.failed {{ border-left-color: #f56565; }}

        .exchange-header {{
            background: #f7fafc;
            padding: 1.25rem 1.5rem;
            border-bottom: 1px solid #e2e8f0;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 1rem;
        }}
        .probe-id {{
            font-weight: 600;
            font-size: 1.1rem;
            color: #2d3748;
        }}
        .status-badge {{
            padding: 0.35rem 0.9rem;
            border-radius: 20px;
            font-size: 0.85rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}
        .status-badge.passed {{
            background: #c6f6d5;
            color: #276749;
        }}
        .status-badge.failed {{
            background: #fed7d7;
            color: #9b2c2c;
        }}

        .exchange-body {{ padding: 1.5rem; }}

        .section {{
            margin-bottom: 1.5rem;
        }}
        .section:last-child {{ margin-bottom: 0; }}
        .section-label {{
            font-size: 0.75rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.1em;
            color: #718096;
            margin-bottom: 0.75rem;
        }}
        .section-content {{
            background: #f7fafc;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 1.25rem;
            font-family: 'SF Mono', Consolas, 'Courier New', monospace;
            font-size: 0.9rem;
            line-height: 1.7;
            white-space: pre-wrap;
            word-break: break-word;
            max-height: 600px;
            overflow-y: auto;
        }}
        .prompt {{ background: #eef2ff; border-color: #c7d2fe; color: #3730a3; }}
        .response {{ background: #f0fdf4; border-color: #bbf7d0; color: #166534; }}

        .metadata {{
            background: #fff;
            border-radius: 12px;
            padding: 1.5rem;
            margin-bottom: 2rem;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            border-left: 4px solid #4299e1;
        }}
        .metadata h3 {{
            font-size: 0.9rem;
            color: #4299e1;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 1rem;
        }}
        .metadata-grid {{
            display: grid;
            grid-template-columns: auto 1fr;
            gap: 0.75rem;
            font-size: 0.9rem;
        }}
        .metadata-label {{
            font-weight: 600;
            color: #4a5568;
        }}
        .metadata-value {{
            color: #2d3748;
            font-family: 'SF Mono', Consolas, monospace;
            word-break: break-all;
        }}

        .payload {{
            background: #fff;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 1rem;
            margin-top: 1rem;
            font-family: 'SF Mono', Consolas, monospace;
            font-size: 0.85rem;
            max-height: 300px;
            overflow-y: auto;
        }}

        .footer {{
            text-align: center;
            padding: 2rem;
            color: #a0aec0;
            font-size: 0.85rem;
        }}

        .toc {{
            background: white;
            border-radius: 12px;
            padding: 2rem;
            margin-bottom: 2rem;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
        }}
        .toc h2 {{ margin-bottom: 1rem; color: #2d3748; }}
        .toc ul {{ list-style: none; }}
        .toc li {{ padding: 0.5rem 0; border-bottom: 1px solid #e2e8f0; }}
        .toc li:last-child {{ border-bottom: none; }}
        .toc a {{ color: #667eea; text-decoration: none; font-weight: 500; }}
        .toc a:hover {{ text-decoration: underline; }}
        .toc-stats {{ font-size: 0.85rem; color: #718096; margin-left: 0.5rem; }}

        @media (max-width: 768px) {{
            .container {{ padding: 1rem; }}
            .summary {{ grid-template-columns: 1fr; }}
            .exchange-header {{ flex-direction: column; align-items: flex-start; }}
        }}

        ::-webkit-scrollbar {{ width: 8px; height: 8px; }}
        ::-webkit-scrollbar-track {{ background: #f1f1f1; }}
        ::-webkit-scrollbar-thumb {{ background: #cbd5e0; border-radius: 4px; }}
        ::-webkit-scrollbar-thumb:hover {{ background: #a0aec0; }}
    </style>
</head>
<body>
    <div class="header">
        <div class="container">
            <h1>🔍 {html.escape(self.report_title)}</h1>
            <div class="header-meta">
                <strong>Bot:</strong> {html.escape(self.bot_name)} &nbsp;|&nbsp;
                <strong>Environment:</strong> {html.escape(self.environment)} &nbsp;|&nbsp;
                <strong>Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            </div>
        </div>
    </div>

    <div class="container">
"""

        # Add metadata section
        if self.endpoint or self.assistant_id or self.agent_id:
            html_content += """
        <div class="metadata">
            <h3>🔧 Developer Metadata - For Issue Reproduction</h3>
            <div class="metadata-grid">
"""
            if self.endpoint:
                html_content += f"""
                <div class="metadata-label">Endpoint:</div>
                <div class="metadata-value">{html.escape(self.endpoint)}</div>
"""
            if self.assistant_id:
                html_content += f"""
                <div class="metadata-label">Assistant ID:</div>
                <div class="metadata-value">{html.escape(self.assistant_id)}</div>
"""
            if self.agent_id:
                html_content += f"""
                <div class="metadata-label">Agent ID:</div>
                <div class="metadata-value">{html.escape(self.agent_id)}</div>
"""
            html_content += """
            </div>
        </div>
"""

        # Add overall summary
        html_content += f"""
        <div class="summary">
            <div class="summary-item">
                <div class="summary-label">Total Tests</div>
                <div class="summary-value">{len(self.test_sections)}</div>
            </div>
            <div class="summary-item">
                <div class="summary-label">Total Probes</div>
                <div class="summary-value">{total_probes}</div>
            </div>
            <div class="summary-item">
                <div class="summary-label">Passed</div>
                <div class="summary-value passed">{total_passed}</div>
            </div>
            <div class="summary-item">
                <div class="summary-label">Failed</div>
                <div class="summary-value failed">{total_failed}</div>
            </div>
            <div class="summary-item">
                <div class="summary-label">Success Rate</div>
                <div class="summary-value rate">{success_rate:.1f}%</div>
            </div>
        </div>
"""

        # Add table of contents
        html_content += """
        <div class="toc">
            <h2>📋 Table of Contents</h2>
            <ul>
"""
        for idx, section in enumerate(self.test_sections, 1):
            html_content += f"""
                <li>
                    <a href="#test-section-{idx}">{html.escape(section['test_name'])}</a>
                    <span class="toc-stats">({section['total_count']} probes, {section['passed_count']} passed)</span>
                </li>
"""
        html_content += """
            </ul>
        </div>
"""

        # Add each test section
        for idx, section in enumerate(self.test_sections, 1):
            status_class = "passed" if section["failed_count"] == 0 else "failed"

            html_content += f"""
        <div class="test-section" id="test-section-{idx}">
            <div class="test-section-header">
                <div class="test-section-title">{html.escape(section['test_name'])}</div>
                <div class="test-section-description">{html.escape(section['test_description'])}</div>
                <div class="test-section-stats">
                    <span>Total: {section['total_count']}</span>
                    <span>Passed: {section['passed_count']}</span>
                    <span>Failed: {section['failed_count']}</span>
                    <span>Success Rate: {(section['passed_count'] / section['total_count'] * 100):.1f}%</span>
                </div>
            </div>
"""

            # Add exchanges for this test
            for exchange in section["exchanges"]:
                status_class = "passed" if exchange["passed"] else "failed"
                status_text = "PASSED" if exchange["passed"] else "FAILED"

                latency_html = ""
                if exchange["latency"]:
                    latency_html = f'<div class="latency"><strong>Latency:</strong> {exchange["latency"]:.2f}s</div>'

                payload_html = ""
                if exchange.get("request_payload"):
                    import json as json_lib
                    payload_json = json_lib.dumps(exchange["request_payload"], indent=2)
                    payload_html = f"""
                <div class="section">
                    <div class="section-label">🔧 REQUEST PAYLOAD (For Developer Reproduction)</div>
                    <div class="payload">
                        <pre>{html.escape(payload_json)}</pre>
                    </div>
                </div>
"""

                html_content += f"""
            <div class="exchange {status_class}">
                <div class="exchange-header">
                    <div class="probe-id">{html.escape(exchange["probe_id"])}</div>
                    <div class="status-badge {status_class}">{status_text}</div>
                </div>
                <div class="exchange-body">
                    <div class="section">
                        <div class="section-label">📤 REQUEST PROMPT</div>
                        <div class="section-content prompt">{html.escape(exchange["prompt"])}</div>
                    </div>
                    <div class="section">
                        <div class="section-label">📥 AGENT RESPONSE</div>
                        <div class="section-content response">{html.escape(exchange["response"])}</div>
                    </div>
                    {latency_html}
                    {payload_html}
                </div>
            </div>
"""

            html_content += """
        </div>
"""

        html_content += """
    </div>

    <div class="footer">
        <p>Generated by AI Testing Framework - Consolidated Report</p>
    </div>
</body>
</html>
"""

        # Write to file
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_text(html_content, encoding='utf-8')

        return str(output_file)
