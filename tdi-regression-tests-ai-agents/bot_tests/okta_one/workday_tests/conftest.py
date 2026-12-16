"""Pytest configuration for Workday integration tests with enhanced reporting."""

from __future__ import annotations

import base64
import json
import os
import sys
import logging
from dataclasses import dataclass
from pathlib import Path

import nest_asyncio
import pytest

# Set environment variable to help with asyncio debugging
os.environ['PYTHONASYNCIODEBUG'] = '0'

# Apply nest_asyncio to allow nested event loops (Python 3.14 compatibility)
nest_asyncio.apply()

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

# Global test results store for enhanced reporting
_test_results = {}

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

_ENV = os.getenv("TEST_ENV", "uat").upper()
_SECRET_NAME = f"Okta_One_{_ENV}_Credentials"


@dataclass
class UserCredentials:
    """User credentials for Okta One authentication."""
    email: str
    password: str
    base_url: str


@pytest.fixture(scope="session", autouse=True)
def _load_secrets():
    """Load Okta One credentials into env from AWS Secrets Manager."""
    SecretManagerHelper.load_secrets_to_env([_SECRET_NAME])


@pytest.fixture(scope="function")
def user_creds() -> UserCredentials:
    """Provide user credentials from environment variables.

    Skips tests if credentials are unavailable rather than failing with KeyError.
    This ensures CI output is actionable when secrets are missing.
    """
    email = os.getenv("TEST_USER_EMAIL", "")
    password = os.getenv("TEST_USER_PASSWORD", "")
    base_url = os.getenv("BASE_URL", "https://one.uat.atko.ai/")

    if not email or not password:
        pytest.skip(
            f"Missing credentials in {_SECRET_NAME}. "
            f"Required: TEST_USER_EMAIL, TEST_USER_PASSWORD"
        )

    return UserCredentials(email=email, password=password, base_url=base_url)


# Configure pytest-asyncio to use function scope and register reporting plugin
def pytest_configure(config):
    """Configure pytest with asyncio settings and enhanced reporting."""
    config.option.asyncio_default_fixture_loop_scope = "function"

    # Register HTML reporter plugin
    try:
        from bot_tests.okta_one.workday_tests import pytest_html_reporter
        config.pluginmanager.register(pytest_html_reporter, "workday_html_reporter")
        pytest_html_reporter.pytest_configure(config)
        logging.info("✅ Workday HTML reporter plugin registered")
    except Exception as e:
        logging.warning(f"Could not register HTML reporter: {e}")


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Add test result information and embed screenshots in HTML report."""
    outcome = yield
    rep = outcome.get_result()

    # Add result to item for later use
    setattr(item, f"rep_{rep.when}", rep)

    # Embed screenshots after test call phase
    if rep.when == "call":
        test_id = item.nodeid.split("::")[-1]

        # Get enhanced result if available (set by test helper)
        enhanced_result = getattr(item, 'enhanced_result', None)

        if enhanced_result:
            # Embed screenshots into pytest-html report
            try:
                from pytest_html import extras as pytest_html_extras
                import html as html_module

                extra = getattr(rep, "extras", [])

                prompt_text = html_module.escape(enhanced_result.get('prompt', ''))
                response_text = html_module.escape(enhanced_result.get('response', '')[:2000])
                tool_check = enhanced_result.get('tool_check', {})
                validation = enhanced_result.get('validation', {})
                thread_url = enhanced_result.get('thread_url', '')

                # Status badge
                status_color = '#4CAF50' if rep.passed else '#f44336'
                status_label = 'PASSED' if rep.passed else 'FAILED'

                # Build screenshot timeline
                screenshot_paths = enhanced_result.get('screenshots', [])
                sorted_screenshots = sorted(screenshot_paths)

                timeline_html = '<div style="margin-top:16px; padding:16px; background:#f9f9f9; border-radius:8px;">'
                timeline_html += f'<div style="padding:12px; background:{status_color}; color:white; border-radius:4px; margin-bottom:16px; font-weight:bold;">{status_label}</div>'

                # Add test details
                timeline_html += f'<div style="margin-bottom:16px;"><strong>Prompt:</strong> {prompt_text}</div>'
                timeline_html += f'<div style="margin-bottom:16px;"><strong>Response:</strong> {response_text}</div>'

                if tool_check:
                    timeline_html += f'<div style="margin-bottom:16px;"><strong>Tool Called:</strong> {html_module.escape(str(tool_check.get("tool_name", "N/A")))}</div>'

                # Add screenshots with collapsible dropdown (same as ServiceNow)
                if sorted_screenshots:
                    timeline_html += '<h3 style="color:#333; margin:24px 0 12px 0;">📸 Test Screenshots</h3>'
                    timeline_html += '<div style="margin-top:12px;">'

                    for step_idx, ss_path in enumerate(sorted_screenshots):
                        ss_file = Path(ss_path)
                        if not (ss_file.exists() and ss_file.suffix == '.png'):
                            continue

                        try:
                            with open(ss_file, 'rb') as img_f:
                                img_data = base64.b64encode(img_f.read()).decode('utf-8')

                            # Extract step name from filename
                            stem = ss_file.stem
                            suffix = stem[len(test_id):].lstrip('_') if stem.startswith(test_id) else stem
                            # Parse: testid_00_stepname_timestamp.png -> "stepname"
                            suffix_parts = suffix.split('_')
                            name_parts = []
                            for p in suffix_parts[1:]:  # skip first numeric part
                                if len(p) >= 8 and p.isdigit():
                                    break  # timestamp starts
                                name_parts.append(p)
                            step_name = ' '.join(name_parts).title() if name_parts else f'Step {step_idx+1}'

                            # Timeline dot color
                            dot_color = '#1976D2' if step_idx == 0 else '#757575'
                            if step_idx == len(sorted_screenshots) - 1:
                                dot_color = status_color  # last step = final result color

                            timeline_html += f'''
                            <div style="display:flex;margin-bottom:12px;position:relative;">
                                <!-- Timeline line + dot -->
                                <div style="display:flex;flex-direction:column;align-items:center;margin-right:12px;min-width:24px;">
                                    <div style="width:10px;height:10px;border-radius:50%;background:{dot_color};flex-shrink:0;"></div>
                                    {"" if step_idx == len(sorted_screenshots) - 1 else '<div style="width:2px;flex:1;background:#e0e0e0;margin-top:4px;"></div>'}
                                </div>
                                <!-- Step content -->
                                <div style="flex:1;border:1px solid #e0e0e0;border-radius:8px;overflow:hidden;max-width:700px;">
                                    <div style="padding:6px 12px;background:#fafafa;border-bottom:1px solid #e0e0e0;display:flex;align-items:center;justify-content:space-between;">
                                        <span style="font-size:11px;font-weight:600;color:#333;">Step {step_idx + 1}: {html_module.escape(step_name)}</span>
                                        <span style="font-size:10px;color:#999;">#{step_idx + 1}/{len(sorted_screenshots)}</span>
                                    </div>
                                    <div style="border-top:1px solid #f0f0f0;padding:8px 12px;text-align:center;">
                                        <details>
                                            <summary style="cursor:pointer;font-size:10px;color:#777;">View Screenshot</summary>
                                            <img src="data:image/png;base64,{img_data}" style="max-width:500px;width:100%;margin-top:6px;border:1px solid #e0e0e0;border-radius:4px;" />
                                        </details>
                                    </div>
                                </div>
                            </div>
                            '''
                        except Exception as e:
                            timeline_html += f'<p style="color:#f44336;">Error loading screenshot: {html_module.escape(str(e))}</p>'

                    timeline_html += '</div>'

                timeline_html += '</div>'

                # Add the HTML block to pytest-html extras
                extra.append(pytest_html_extras.html(timeline_html))
                rep.extras = extra

            except ImportError:
                pass  # pytest-html not installed
            except Exception as e:
                logging.warning(f"Could not embed screenshots in HTML report: {e}")


def pytest_sessionfinish(session, exitstatus):
    """Generate enhanced business report at end of session."""
    try:
        from bot_tests.okta_one.workday_tests.generate_workday_report import generate_enhanced_report
        from pathlib import Path

        # Find the latest JUnit XML file. Naming/location differs depending on
        # how the run was launched — neither matches "workday_junit_*.xml":
        #   - run_all_tests.sh writes reports/workday_tests/junit_<timestamp>.xml
        #   - the CI workflow writes reports/junit_workday_<ENV>.xml (repo-root
        #     reports/, shared with other suites' junit files)
        # Anything inside the dedicated workday_tests/ dir is safe to treat as
        # ours; anything in the shared root reports/ dir must have "workday" in
        # the name too, so we don't pick up e.g. junit_okta_one_ui_UAT.xml.
        reports_dir = Path("reports/workday_tests")
        root_reports_dir = Path("reports")
        junit_files = (
            list(reports_dir.glob("*junit*.xml")) if reports_dir.exists() else []
        ) + (
            list(root_reports_dir.glob("*junit*workday*.xml")) + list(root_reports_dir.glob("*workday*junit*.xml"))
            if root_reports_dir.exists() else []
        )

        if junit_files:
            latest_junit = max(junit_files, key=lambda p: p.stat().st_mtime)
            screenshot_dir = Path("reports/screenshots/workday_probes")
            output_file = reports_dir / f"workday_business_report_{latest_junit.stem.split('_')[-1]}.html"

            env = os.getenv("TEST_ENV", "UAT").upper()

            logging.info(f"📊 Generating enhanced workday business report...")
            generate_enhanced_report(
                junit_xml_file=latest_junit,
                screenshot_dir=screenshot_dir,
                output_file=output_file,
                environment=env
            )
            logging.info(f"✅ Enhanced report generated: {output_file}")
    except Exception as e:
        logging.warning(f"Could not generate enhanced report: {e}")
