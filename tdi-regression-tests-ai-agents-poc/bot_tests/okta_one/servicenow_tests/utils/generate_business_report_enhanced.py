#!/usr/bin/env python3
"""Enhanced business-ready HTML report for ServiceNow tests with executive summary and detailed analytics."""

import base64
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, List, Optional
import re


def encode_image(image_path: Path) -> str:
    """Encode image to base64 for embedding in HTML."""
    if not image_path.exists():
        return ""

    with open(image_path, 'rb') as f:
        encoded = base64.b64encode(f.read()).decode('utf-8')
    return f"data:image/png;base64,{encoded}"


def parse_junit_xml(xml_file: Path) -> Dict:
    """Parse JUnit XML test results."""
    if not xml_file.exists():
        return {}

    try:
        tree = ET.parse(xml_file)
        root = tree.getroot()

        results = {
            'total': int(root.get('tests', 0)),
            'passed': 0,
            'failed': int(root.get('failures', 0)),
            'errors': int(root.get('errors', 0)),
            'skipped': int(root.get('skipped', 0)),
            'time': float(root.get('time', 0)),
            'tests': []
        }

        for testcase in root.iter('testcase'):
            test = {
                'classname': testcase.get('classname', ''),
                'name': testcase.get('name', ''),
                'time': float(testcase.get('time', 0)),
                'status': 'passed'
            }

            failure = testcase.find('failure')
            error = testcase.find('error')
            skipped = testcase.find('skipped')

            if failure is not None:
                test['status'] = 'failed'
                test['message'] = failure.get('message', '')
                test['details'] = failure.text or ''
            elif error is not None:
                test['status'] = 'error'
                test['message'] = error.get('message', '')
                test['details'] = error.text or ''
            elif skipped is not None:
                test['status'] = 'skipped'
                test['message'] = skipped.get('message', '')

            results['tests'].append(test)

        results['passed'] = results['total'] - results['failed'] - results['errors'] - results['skipped']
        return results
    except Exception as e:
        print(f"Warning: Could not parse JUnit XML: {e}")
        return {}


# Maps each servicenow_tests/<domain>/ folder to a business-readable report
# category. Keyed by the JUnit classname's leading segment (e.g. "benefits" in
# "benefits.test_benefits"), which pytest derives directly from the test's
# module path — unlike keyword-matching on the test name, this can't drift out
# of sync just because a prompt/test_id happens not to contain a magic word.
_DOMAIN_CATEGORY = {
    'hr': 'HR Tickets',
    'people_ops': 'HR Tickets',
    'payroll': 'Payroll & Benefits',
    'payroll_benefits': 'Payroll & Benefits',
    'benefits': 'Payroll & Benefits',
    'compensation': 'Payroll & Benefits',
    'onboarding_workplace': 'Onboarding & Workplace',
    'employee_lifecycle': 'Onboarding & Workplace',
    'travel_workplace': 'Onboarding & Workplace',
    'contractor': 'Onboarding & Workplace',
    'leave_accommodation': 'Leave & Performance',
    'performance_learning': 'Leave & Performance',
    'engagement_recognition': 'Leave & Performance',
    'recruiting': 'Recruiting & Systems',
    'systems_admin': 'Recruiting & Systems',
    'miscellaneous': 'Miscellaneous',
}


def categorize_tests(tests: List[Dict]) -> Dict[str, List[Dict]]:
    """Categorize tests by their servicenow_tests/<domain>/ folder."""
    categories: Dict[str, List[Dict]] = {
        category: [] for category in dict.fromkeys(_DOMAIN_CATEGORY.values())
    }

    for test in tests:
        domain = test.get('classname', '').split('.')[0]
        category = _DOMAIN_CATEGORY.get(domain)
        if category is None:
            print(f"Warning: unrecognized test domain '{domain}' (test: {test.get('name')}) — filed under Miscellaneous")
            category = 'Miscellaneous'
        categories.setdefault(category, []).append(test)

    return categories


def load_detailed_results(json_file: Path) -> Dict:
    """Load detailed test results from JSON file."""
    if not json_file.exists():
        return {}

    try:
        with open(json_file, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Warning: Could not load detailed results: {e}")
        return {}


def generate_enhanced_report(
    junit_xml_file: Path,
    screenshot_dir: Path,
    output_file: Path,
    environment: str = "DEV",
    test_run_url: Optional[str] = None,
    detailed_results_json: Optional[Path] = None
) -> Path:
    """Generate enhanced business-ready HTML report."""

    # Parse test results
    results = parse_junit_xml(junit_xml_file)

    # Load detailed results if available
    detailed_results = {}
    if detailed_results_json and detailed_results_json.exists():
        detailed_results = load_detailed_results(detailed_results_json)
        print(f"✅ Loaded detailed results for {len(detailed_results)} tests")
    elif junit_xml_file.parent.exists():
        # Try to find detailed results in same directory
        default_json = junit_xml_file.parent / "detailed_test_results.json"
        if default_json.exists():
            detailed_results = load_detailed_results(default_json)
            print(f"✅ Loaded detailed results for {len(detailed_results)} tests")

    if not results:
        print("Warning: No test results found, generating empty report")
        results = {'total': 0, 'passed': 0, 'failed': 0, 'errors': 0, 'skipped': 0, 'time': 0, 'tests': []}

    # Categorize tests
    categories = categorize_tests(results['tests'])

    # Calculate success rate
    success_rate = (results['passed'] / results['total'] * 100) if results['total'] > 0 else 0

    # Determine overall status
    if results['failed'] == 0 and results['errors'] == 0:
        status_badge = "✅ ALL PASSED"
        status_color = "#4caf50"
    elif results['failed'] > 0 or results['errors'] > 0:
        status_badge = "⚠️ SOME FAILED"
        status_color = "#ff9800"
    else:
        status_badge = "❌ FAILED"
        status_color = "#f44336"

    # Generate HTML
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Okta One ServiceNow Test Report - {environment.upper()}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', 'Oxygen', 'Ubuntu', 'Cantarell', sans-serif;
            line-height: 1.6;
            color: #1a202c;
            background: #f7fafc;
        }}

        .container {{
            max-width: 1600px;
            margin: 0 auto;
            background: white;
        }}

        /* Header Section */
        .header {{
            background: linear-gradient(135deg, #007dc1 0%, #00297a 100%);
            color: white;
            padding: 50px 40px;
            position: relative;
            overflow: hidden;
        }}

        .header::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: url('data:image/svg+xml,<svg width="100" height="100" xmlns="http://www.w3.org/2000/svg"><circle cx="50" cy="50" r="40" fill="rgba(255,255,255,0.03)"/></svg>');
            opacity: 0.3;
        }}

        .header-content {{
            position: relative;
            z-index: 1;
        }}

        .logo-section {{
            display: flex;
            align-items: center;
            margin-bottom: 20px;
        }}

        .logo {{
            font-size: 3em;
            margin-right: 15px;
        }}

        .header h1 {{
            font-size: 2.8em;
            margin-bottom: 10px;
            font-weight: 600;
        }}

        .header .subtitle {{
            font-size: 1.3em;
            opacity: 0.95;
            margin-bottom: 20px;
        }}

        .header-meta {{
            display: flex;
            gap: 30px;
            font-size: 1em;
            opacity: 0.9;
            flex-wrap: wrap;
        }}

        .header-meta-item {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}

        /* Executive Summary */
        .executive-summary {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 40px;
            margin: 0;
        }}

        .summary-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 25px;
            margin-top: 30px;
        }}

        .summary-card {{
            background: rgba(255, 255, 255, 0.15);
            backdrop-filter: blur(10px);
            padding: 25px;
            border-radius: 12px;
            border: 1px solid rgba(255, 255, 255, 0.2);
            text-align: center;
            transition: transform 0.2s;
        }}

        .summary-card:hover {{
            transform: translateY(-5px);
            background: rgba(255, 255, 255, 0.2);
        }}

        .summary-card .label {{
            font-size: 0.9em;
            opacity: 0.9;
            margin-bottom: 10px;
            text-transform: uppercase;
            letter-spacing: 1px;
            font-weight: 500;
        }}

        .summary-card .value {{
            font-size: 3em;
            font-weight: 700;
            line-height: 1;
        }}

        .summary-card .subtext {{
            font-size: 0.85em;
            opacity: 0.85;
            margin-top: 8px;
        }}

        /* Status Badge */
        .status-badge {{
            display: inline-block;
            padding: 12px 24px;
            border-radius: 25px;
            font-size: 1.1em;
            font-weight: 600;
            background: {status_color};
            color: white;
            margin-top: 20px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.2);
        }}

        /* Progress Bar */
        .progress-container {{
            background: rgba(255, 255, 255, 0.15);
            border-radius: 20px;
            height: 30px;
            margin-top: 25px;
            overflow: hidden;
            border: 1px solid rgba(255, 255, 255, 0.2);
        }}

        .progress-bar {{
            height: 100%;
            background: linear-gradient(90deg, #4caf50 0%, #8bc34a 100%);
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: 600;
            font-size: 0.9em;
            transition: width 0.5s ease;
        }}

        /* Category Sections */
        .category-section {{
            padding: 40px;
            border-bottom: 2px solid #e2e8f0;
        }}

        .category-section:last-child {{
            border-bottom: none;
        }}

        .category-header {{
            display: flex;
            align-items: center;
            margin-bottom: 30px;
            padding-bottom: 15px;
            border-bottom: 3px solid #007dc1;
        }}

        .category-header h2 {{
            font-size: 2em;
            color: #007dc1;
            margin-left: 10px;
            font-weight: 600;
        }}

        .category-icon {{
            font-size: 2em;
        }}

        .category-stats {{
            display: flex;
            gap: 15px;
            margin-bottom: 25px;
            flex-wrap: wrap;
        }}

        .stat-pill {{
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 0.9em;
            font-weight: 600;
            background: #e2e8f0;
            color: #2d3748;
        }}

        .stat-pill.passed {{
            background: #c6f6d5;
            color: #22543d;
        }}

        .stat-pill.failed {{
            background: #fed7d7;
            color: #742a2a;
        }}

        /* Test Cards */
        .test-grid {{
            display: grid;
            gap: 25px;
        }}

        .test-card {{
            background: white;
            border: 2px solid #e2e8f0;
            border-radius: 12px;
            overflow: hidden;
            transition: all 0.3s;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
        }}

        .test-card:hover {{
            box-shadow: 0 8px 25px rgba(0, 0, 0, 0.1);
            transform: translateY(-2px);
        }}

        .test-card.passed {{
            border-left: 5px solid #4caf50;
        }}

        .test-card.failed {{
            border-left: 5px solid #f44336;
        }}

        .test-card.error {{
            border-left: 5px solid #ff9800;
        }}

        .test-card-header {{
            background: #f7fafc;
            padding: 20px 25px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}

        .test-name {{
            font-size: 1.3em;
            font-weight: 600;
            color: #2d3748;
        }}

        .test-status {{
            padding: 6px 14px;
            border-radius: 15px;
            font-size: 0.85em;
            font-weight: 600;
            text-transform: uppercase;
        }}

        .test-status.passed {{
            background: #c6f6d5;
            color: #22543d;
        }}

        .test-status.failed {{
            background: #fed7d7;
            color: #742a2a;
        }}

        .test-status.error {{
            background: #feebc8;
            color: #7c2d12;
        }}

        .test-card-body {{
            padding: 25px;
        }}

        .test-info {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 15px;
            margin-bottom: 20px;
        }}

        .info-item {{
            background: #f7fafc;
            padding: 12px;
            border-radius: 8px;
            border-left: 3px solid #007dc1;
        }}

        .info-label {{
            font-size: 0.75em;
            color: #718096;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 5px;
        }}

        .info-value {{
            font-size: 1.1em;
            font-weight: 600;
            color: #2d3748;
        }}

        /* Screenshots */
        .screenshots {{
            margin-top: 25px;
        }}

        .screenshots h3 {{
            font-size: 1.2em;
            color: #2d3748;
            margin-bottom: 15px;
            font-weight: 600;
        }}

        .screenshot-grid {{
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 15px;
        }}

        .screenshot-item {{
            background: #f7fafc;
            padding: 12px;
            border-radius: 8px;
            border: 1px solid #e2e8f0;
        }}

        .screenshot-item h4 {{
            font-size: 0.9em;
            color: #4a5568;
            margin-bottom: 8px;
            font-weight: 600;
        }}

        .screenshot-item img {{
            width: 100%;
            height: auto;
            border-radius: 6px;
            border: 1px solid #cbd5e0;
            cursor: pointer;
            transition: transform 0.2s;
        }}

        .screenshot-item img:hover {{
            transform: scale(1.02);
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.15);
        }}

        .screenshot-item .no-screenshot {{
            text-align: center;
            padding: 40px 20px;
            color: #a0aec0;
            font-style: italic;
        }}

        /* Error/Failure Details */
        .error-details {{
            background: #fff5f5;
            border: 1px solid #fc8181;
            border-radius: 8px;
            padding: 15px;
            margin-top: 15px;
        }}

        .error-details h4 {{
            color: #c53030;
            font-size: 1em;
            margin-bottom: 10px;
        }}

        .error-message {{
            font-family: 'Courier New', monospace;
            font-size: 0.9em;
            color: #742a2a;
            background: white;
            padding: 10px;
            border-radius: 5px;
            white-space: pre-wrap;
            max-height: 200px;
            overflow-y: auto;
        }}

        /* Footer */
        .footer {{
            background: #2d3748;
            color: white;
            padding: 40px;
            text-align: center;
        }}

        .footer-content {{
            max-width: 800px;
            margin: 0 auto;
        }}

        .footer h3 {{
            font-size: 1.5em;
            margin-bottom: 15px;
        }}

        .footer p {{
            opacity: 0.85;
            margin: 10px 0;
        }}

        .footer-links {{
            margin-top: 20px;
            padding-top: 20px;
            border-top: 1px solid rgba(255, 255, 255, 0.2);
        }}

        .footer-link {{
            color: #90cdf4;
            text-decoration: none;
            margin: 0 15px;
        }}

        .footer-link:hover {{
            text-decoration: underline;
        }}

        /* Responsive */
        @media (max-width: 768px) {{
            .summary-grid {{
                grid-template-columns: repeat(2, 1fr);
            }}

            .screenshot-grid {{
                grid-template-columns: 1fr;
            }}

            .header h1 {{
                font-size: 2em;
            }}
        }}

        /* Print Styles */
        @media print {{
            .screenshot-grid {{
                grid-template-columns: 1fr;
            }}

            .test-card {{
                page-break-inside: avoid;
            }}
        }}

        /* Animations */
        @keyframes fadeIn {{
            from {{ opacity: 0; transform: translateY(20px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}

        .test-card {{
            animation: fadeIn 0.5s ease-out;
        }}
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <div class="header">
            <div class="header-content">
                <div class="logo-section">
                    <div class="logo">🎫</div>
                    <div>
                        <h1>Okta One ServiceNow Test Report</h1>
                        <div class="subtitle">Automated Integration Testing Suite</div>
                    </div>
                </div>
                <div class="header-meta">
                    <div class="header-meta-item">
                        <span>📅</span>
                        <span>{datetime.now(timezone.utc).strftime('%B %d, %Y at %I:%M %p UTC')}</span>
                    </div>
                    <div class="header-meta-item">
                        <span>🌍</span>
                        <span>Environment: <strong>{environment.upper()}</strong></span>
                    </div>
                    <div class="header-meta-item">
                        <span>⏱️</span>
                        <span>Duration: <strong>{results['time']:.2f}s</strong></span>
                    </div>
                </div>
            </div>
        </div>

        <!-- Executive Summary -->
        <div class="executive-summary">
            <h2 style="font-size: 2em; margin-bottom: 10px;">Executive Summary</h2>
            <p style="opacity: 0.95; font-size: 1.1em;">Comprehensive test results for ServiceNow ticket creation workflows</p>

            <div class="summary-grid">
                <div class="summary-card">
                    <div class="label">Total Tests</div>
                    <div class="value">{results['total']}</div>
                    <div class="subtext">Test Cases Executed</div>
                </div>
                <div class="summary-card">
                    <div class="label">Passed</div>
                    <div class="value">✅ {results['passed']}</div>
                    <div class="subtext">{success_rate:.1f}% Success Rate</div>
                </div>
                <div class="summary-card">
                    <div class="label">Failed</div>
                    <div class="value">❌ {results['failed']}</div>
                    <div class="subtext">Failures Detected</div>
                </div>
                <div class="summary-card">
                    <div class="label">Errors</div>
                    <div class="value">⚠️ {results['errors']}</div>
                    <div class="subtext">Test Errors</div>
                </div>
                <div class="summary-card">
                    <div class="label">Skipped</div>
                    <div class="value">⏭️ {results['skipped']}</div>
                    <div class="subtext">Tests Skipped</div>
                </div>
                <div class="summary-card">
                    <div class="label">Duration</div>
                    <div class="value">{results['time']:.1f}s</div>
                    <div class="subtext">Total Execution Time</div>
                </div>
            </div>

            <div class="progress-container">
                <div class="progress-bar" style="width: {success_rate}%;">
                    {success_rate:.1f}% Success Rate
                </div>
            </div>

            <div style="text-align: center;">
                <div class="status-badge">{status_badge}</div>
            </div>
        </div>
"""

    # Generate category sections
    for category_name, category_tests in categories.items():
        if not category_tests:
            continue

        category_passed = sum(1 for t in category_tests if t['status'] == 'passed')
        category_failed = sum(1 for t in category_tests if t['status'] in ['failed', 'error'])

        # Determine category icon
        icons = {
            'HR Tickets': '👥',
            'Payroll & Benefits': '💰',
            'Onboarding & Workplace': '🏢',
            'Miscellaneous': '📋'
        }
        icon = icons.get(category_name, '📋')

        html += f"""
        <div class="category-section">
            <div class="category-header">
                <span class="category-icon">{icon}</span>
                <h2>{category_name}</h2>
            </div>

            <div class="category-stats">
                <div class="stat-pill">Total: {len(category_tests)}</div>
                <div class="stat-pill passed">Passed: {category_passed}</div>
                <div class="stat-pill failed">Failed: {category_failed}</div>
            </div>

            <div class="test-grid">
"""

        # Add test cards
        for test in category_tests:
            test_name = test['name'].replace('_', ' ').replace('test ', '').title()
            status = test['status']
            status_icon = {'passed': '✅', 'failed': '❌', 'error': '⚠️', 'skipped': '⏭️'}.get(status, '❓')
            test_id = test['name']

            # Get detailed results for this test
            detailed = detailed_results.get(test_id, {})

            html += f"""
                <div class="test-card {status}">
                    <div class="test-card-header">
                        <div class="test-name">{test_name}</div>
                        <div class="test-status {status}">{status_icon} {status.upper()}</div>
                    </div>
                    <div class="test-card-body">
                        <div class="test-info">
                            <div class="info-item">
                                <div class="info-label">Class</div>
                                <div class="info-value">{test['classname'].split('.')[-1] if test['classname'] else 'N/A'}</div>
                            </div>
                            <div class="info-item">
                                <div class="info-label">Duration</div>
                                <div class="info-value">{test['time']:.2f}s</div>
                            </div>
                            <div class="info-item">
                                <div class="info-label">Status</div>
                                <div class="info-value">{status.upper()}</div>
                            </div>
                        </div>
"""

            # Add prompt if available
            if detailed.get('prompt'):
                html += f"""
                        <div style="background: #f7fafc; padding: 15px; border-radius: 8px; margin: 15px 0; border-left: 3px solid #667eea;">
                            <h4 style="color: #667eea; font-size: 1em; margin-bottom: 8px;">📝 Test Prompt</h4>
                            <p style="font-size: 0.95em; color: #2d3748; margin: 0;">{detailed['prompt']}</p>
                        </div>
"""

            # Add execution steps if available
            if detailed.get('steps'):
                html += """
                        <div style="margin: 20px 0;">
                            <h4 style="color: #667eea; font-size: 1.1em; margin-bottom: 12px;">🔄 Execution Steps</h4>
                            <div style="background: #f7fafc; border-radius: 8px; padding: 12px;">
"""
                for step in detailed['steps']:
                    step_status_color = {
                        'success': '#4caf50',
                        'failed': '#f44336',
                        'warning': '#ff9800',
                        'info': '#2196f3',
                        'waiting': '#9e9e9e'
                    }.get(step.get('status', 'info'), '#2196f3')

                    html += f"""
                                <div style="padding: 8px 12px; margin: 5px 0; background: white; border-left: 3px solid {step_status_color}; border-radius: 4px; font-size: 0.9em;">
                                    <span style="color: #718096; font-size: 0.85em;">[{step.get('timestamp', '')}]</span>
                                    <span style="margin: 0 8px;">{step.get('icon', 'ℹ️')}</span>
                                    <strong>{step.get('name', '')}</strong>
                                    {f'<span style="color: #718096; margin-left: 8px;">- {step.get("details", "")}</span>' if step.get('details') else ''}
                                </div>
"""
                html += """
                            </div>
                        </div>
"""

            # Add response details if available
            if detailed.get('response'):
                response_preview = detailed['response'][:500] + ('...' if len(detailed['response']) > 500 else '')
                html += f"""
                        <div style="background: #e8f5e9; padding: 15px; border-radius: 8px; margin: 15px 0; border-left: 3px solid #4caf50;">
                            <h4 style="color: #2e7d32; font-size: 1em; margin-bottom: 8px;">💬 AI Response Preview</h4>
                            <p style="font-size: 0.9em; color: #1b5e20; margin: 0; white-space: pre-wrap;">{response_preview}</p>
                        </div>
"""

            # Add ticket indicators if available
            if detailed.get('ticket_indicators'):
                html += """
                        <div style="margin: 15px 0;">
                            <h4 style="color: #667eea; font-size: 1em; margin-bottom: 10px;">🎯 Ticket Validation Indicators</h4>
                            <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px;">
"""
                for indicator_key, indicator_value in detailed['ticket_indicators'].items():
                    indicator_name = indicator_key.replace('_', ' ').title()
                    indicator_color = '#4caf50' if indicator_value else '#f44336'
                    indicator_icon = '✅' if indicator_value else '❌'
                    html += f"""
                                <div style="background: white; border: 2px solid {indicator_color}; border-radius: 8px; padding: 10px; text-align: center;">
                                    <div style="font-size: 0.8em; color: #718096; margin-bottom: 5px;">{indicator_name}</div>
                                    <div style="font-size: 1.5em;">{indicator_icon}</div>
                                </div>
"""
                html += """
                            </div>
                        </div>
"""

            # Add keywords found if available
            if detailed.get('keywords_found'):
                html += """
                        <div style="background: #e3f2fd; padding: 12px; border-radius: 8px; margin: 15px 0;">
                            <h4 style="color: #1976d2; font-size: 0.95em; margin-bottom: 8px;">🔑 Keywords Detected</h4>
                            <div style="display: flex; flex-wrap: wrap; gap: 8px;">
"""
                for keyword in detailed['keywords_found']:
                    html += f"""
                                <span style="background: #1976d2; color: white; padding: 4px 12px; border-radius: 12px; font-size: 0.85em;">{keyword}</span>
"""
                html += """
                            </div>
                        </div>
"""

            # Add error details if failed
            if status in ['failed', 'error']:
                error_msg = test.get('message', detailed.get('error_message', 'No error message available'))
                html += f"""
                        <div class="error-details">
                            <h4>❌ Error Details</h4>
                            <div class="error-message">{error_msg}</div>
                        </div>
"""

            # Add screenshots - prioritize final state and failure screenshots
            screenshots_exist = False
            critical_screenshots = []

            screenshot_html = """
                        <div class="screenshots">
                            <h3>📸 Test Execution Screenshots</h3>
"""

            # Use detailed results screenshots if available
            if detailed.get('screenshots'):
                # Collect critical screenshots (final response, success/failure)
                for screenshot in detailed['screenshots']:
                    screenshot_path = Path(screenshot['path'])
                    if screenshot_path.exists():
                        # Prioritize final, success, and failure screenshots
                        label_lower = screenshot['label'].lower()
                        is_critical = any(word in label_lower for word in
                            ['final', 'success', 'failed', 'error', 'response', 'ticket'])

                        if is_critical:
                            critical_screenshots.append(screenshot)

                        screenshots_exist = True

                # Show critical screenshots first in a highlighted section
                if critical_screenshots:
                    screenshot_html += """
                            <div style="background: #fffacd; padding: 12px; border-radius: 8px; margin-bottom: 15px; border: 2px solid #ffd700;">
                                <h4 style="color: #b8860b; font-size: 1em; margin-bottom: 10px;">⭐ Key Moments</h4>
                                <div class="screenshot-grid">
"""
                    for screenshot in critical_screenshots:
                        encoded_img = encode_image(Path(screenshot['path']))
                        screenshot_html += f"""
                                    <div class="screenshot-item" style="border: 2px solid #ffd700;">
                                        <h4>{screenshot['label']} <span style="font-size: 0.8em; color: #718096;">({screenshot['timestamp']})</span></h4>
                                        <p style="font-size: 0.85em; color: #718096; margin: 5px 0;">{screenshot['step_name']}</p>
                                        <img src="{encoded_img}" alt="{screenshot['label']}" loading="lazy">
                                    </div>
"""
                    screenshot_html += """
                                </div>
                            </div>
"""

                # Show all screenshots in chronological order
                screenshot_html += """
                            <details style="margin-top: 10px;">
                                <summary style="cursor: pointer; color: #667eea; font-weight: 600; padding: 10px; background: #f7fafc; border-radius: 5px;">
                                    📂 View All Screenshots (Click to expand)
                                </summary>
                                <div class="screenshot-grid" style="margin-top: 15px;">
"""
                for screenshot in detailed['screenshots']:
                    screenshot_path = Path(screenshot['path'])
                    if screenshot_path.exists():
                        encoded_img = encode_image(screenshot_path)
                        screenshot_html += f"""
                                    <div class="screenshot-item">
                                        <h4>{screenshot['label']} <span style="font-size: 0.8em; color: #718096;">({screenshot['timestamp']})</span></h4>
                                        <p style="font-size: 0.85em; color: #718096; margin: 5px 0;">{screenshot['step_name']}</p>
                                        <img src="{encoded_img}" alt="{screenshot['label']}" loading="lazy">
                                    </div>
"""
                screenshot_html += """
                                </div>
                            </details>
"""
            else:
                # Fallback: Look for critical screenshots first
                critical_patterns = [
                    (f"{test_id}_08_final_response.png", "Final Response - Ticket Creation"),
                    (f"{test_id}_10_SUCCESS.png", "✅ Test Success"),
                    (f"{test_id}_10_FAILED.png", "❌ Test Failure"),
                    (f"{test_id}_09_analysis_complete.png", "Analysis Complete"),
                    (f"{test_id}_99_final_state.png", "Final State")
                ]

                screenshot_html += """
                            <div style="background: #fffacd; padding: 12px; border-radius: 8px; margin-bottom: 15px; border: 2px solid #ffd700;">
                                <h4 style="color: #b8860b; font-size: 1em; margin-bottom: 10px;">⭐ Critical Screenshots</h4>
                                <div class="screenshot-grid">
"""

                for pattern, title in critical_patterns:
                    screenshot_path = screenshot_dir / pattern
                    if screenshot_path.exists():
                        screenshots_exist = True
                        encoded_img = encode_image(screenshot_path)
                        screenshot_html += f"""
                                    <div class="screenshot-item" style="border: 2px solid #ffd700;">
                                        <h4>{title}</h4>
                                        <img src="{encoded_img}" alt="{title}" loading="lazy">
                                    </div>
"""

                if not screenshots_exist:
                    screenshot_html += """
                                    <div style="grid-column: 1/-1; text-align: center; padding: 40px; color: #a0aec0;">
                                        <p style="font-size: 1.2em; margin-bottom: 10px;">📸 No screenshots available</p>
                                        <p style="font-size: 0.9em;">Screenshots will be captured when tests run</p>
                                    </div>
"""

                screenshot_html += """
                                </div>
                            </div>
"""

                # All screenshots section (collapsed by default)
                all_patterns = [
                    ("01_landing", "Landing Page"),
                    ("02_prompt_entered", "Prompt Entered"),
                    ("03_response_loading", "Response Loading"),
                    ("04_final_response", "Final Response")
                ]

                other_screenshots_exist = False
                other_screenshots_html = """
                            <details>
                                <summary style="cursor: pointer; color: #667eea; font-weight: 600; padding: 10px; background: #f7fafc; border-radius: 5px;">
                                    📂 View All Screenshots (Click to expand)
                                </summary>
                                <div class="screenshot-grid" style="margin-top: 15px;">
"""

                for suffix, title in all_patterns:
                    screenshot_path = screenshot_dir / f"{test_id}_{suffix}.png"
                    if screenshot_path.exists():
                        other_screenshots_exist = True
                        encoded_img = encode_image(screenshot_path)
                        other_screenshots_html += f"""
                                    <div class="screenshot-item">
                                        <h4>{title}</h4>
                                        <img src="{encoded_img}" alt="{title}" loading="lazy">
                                    </div>
"""

                other_screenshots_html += """
                                </div>
                            </details>
"""

                if other_screenshots_exist:
                    screenshot_html += other_screenshots_html

            screenshot_html += """
                            </div>
                        </div>
"""

            if screenshots_exist:
                html += screenshot_html

            html += """
                    </div>
                </div>
"""

        html += """
            </div>
        </div>
"""

    # Footer
    workflow_link = f'<a href="{test_run_url}" class="footer-link" target="_blank">View Workflow Run</a>' if test_run_url else ''

    html += f"""
        <div class="footer">
            <div class="footer-content">
                <h3>Okta One ServiceNow Integration Tests</h3>
                <p>Automated testing suite for ServiceNow ticket creation workflows</p>
                <p>Testing Environment: <strong>{environment.upper()}</strong></p>
                <p style="font-size: 0.9em; margin-top: 15px;">
                    Report Generated: {datetime.now(timezone.utc).strftime('%B %d, %Y at %I:%M %p UTC')}
                </p>
                <div class="footer-links">
                    {workflow_link}
                    <a href="https://one.{environment.lower()}.atko.ai" class="footer-link" target="_blank">View Application</a>
                </div>
            </div>
        </div>
    </div>
</body>
</html>
"""

    # Write to file
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"✅ Enhanced business report generated: {output_file}")
    print(f"   Total tests: {results['total']}")
    print(f"   Passed: {results['passed']} ({success_rate:.1f}%)")
    print(f"   Failed: {results['failed']}")
    print(f"   Errors: {results['errors']}")

    return output_file


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description='Generate enhanced business report for ServiceNow tests')
    parser.add_argument('--junit-xml', required=True, help='Path to JUnit XML file')
    parser.add_argument('--screenshot-dir', required=True, help='Directory containing screenshots')
    parser.add_argument('--output', required=True, help='Output HTML file path')
    parser.add_argument('--environment', default='DEV', help='Test environment (DEV, UAT, PROD)')
    parser.add_argument('--workflow-url', default=None, help='GitHub workflow run URL')
    parser.add_argument('--detailed-json', default=None, help='Path to detailed test results JSON')

    args = parser.parse_args()

    junit_xml = Path(args.junit_xml)
    screenshot_dir = Path(args.screenshot_dir)
    output_file = Path(args.output)
    detailed_json = Path(args.detailed_json) if args.detailed_json else None

    generate_enhanced_report(
        junit_xml_file=junit_xml,
        screenshot_dir=screenshot_dir,
        output_file=output_file,
        environment=args.environment,
        test_run_url=args.workflow_url,
        detailed_results_json=detailed_json
    )
