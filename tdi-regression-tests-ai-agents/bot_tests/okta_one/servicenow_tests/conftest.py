"""Pytest configuration for ServiceNow integration tests with enhanced reporting."""

from __future__ import annotations

import json
import os
import sys
import logging
from dataclasses import dataclass
from pathlib import Path

import pytest
import pytest_asyncio

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

from bot_tests.okta_one import _reporting
from bot_tests.okta_one._reporting import report_ctx  # noqa: F401 (pytest fixture, discovered by name)

__all__ = ["report_ctx"]


_ENV = os.getenv("TEST_ENV", "dev").upper()
_SECRET_NAME = f"Okta_One_{_ENV}_Credentials"


# Configure root logger for all test modules
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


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


@pytest.fixture(scope="session")
def user_creds() -> UserCredentials:
    """Provide user credentials from environment variables.

    Skips tests if credentials are unavailable rather than failing with KeyError.
    This ensures CI output is actionable when secrets are missing.
    """
    email = os.getenv("TEST_USER_EMAIL", "")
    password = os.getenv("TEST_USER_PASSWORD", "")
    base_url = os.getenv("BASE_URL", "https://one.dev.atko.ai/")

    missing_vars = []
    if not email:
        missing_vars.append("TEST_USER_EMAIL")
    if not password:
        missing_vars.append("TEST_USER_PASSWORD")

    if missing_vars:
        pytest.skip(
            f"❌ Missing credentials: {', '.join(missing_vars)}\n"
            f"\n"
            f"Options to fix:\n"
            f"  1. Set environment variables directly:\n"
            f"     export TEST_USER_EMAIL='your-email@okta.com'\n"
            f"     export TEST_USER_PASSWORD='your-password'\n"
            f"\n"
            f"  2. Ensure AWS Secrets Manager secret '{_SECRET_NAME}' exists with:\n"
            f"     - Key: TEST_USER_EMAIL\n"
            f"     - Key: TEST_USER_PASSWORD\n"
            f"\n"
            f"  3. Verify AWS profile has SecretsManager:GetSecretValue permission\n"
            f"     Current profile: {os.getenv('AWS_PROFILE', 'default')}"
        )

    return UserCredentials(email=email, password=password, base_url=base_url)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def catalog_page(user_creds, request):
    """One authenticated browser page, reused by every parametrized case in a
    domain module (e.g. all of benefits/test_data.json), instead of a fresh
    browser + Okta login per case.

    Each test case still gets a clean slate via start_new_chat() in
    catalog_test_runner.run_catalog_test() — it just reuses this page/session
    rather than re-authenticating.
    """
    from playwright.async_api import async_playwright

    from bot_tests.okta_one.ui_tests.pages.login_page import LoginPage

    screenshot_dir = getattr(request.module, "_SCREENSHOT_DIR", Path("reports/screenshots/catalog"))

    async with async_playwright() as p:
        headless = os.getenv("PLAYWRIGHT_HEADLESS", "1") != "0"
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        login_page = LoginPage(page, screenshot_dir)
        await login_page.login(user_creds.email, user_creds.password, user_creds.base_url)

        yield page

        await browser.close()


def pytest_configure(config):
    """Configure pytest with custom markers and settings.
    """
    config.addinivalue_line("markers", "servicenow: ServiceNow integration tests")
    config.addinivalue_line("markers", "hr: HR-related ticket tests")
    config.addinivalue_line("markers", "payroll: Payroll & benefits ticket tests")
    config.addinivalue_line("markers", "onboarding: Onboarding-related ticket tests")
    config.addinivalue_line("markers", "it: IT-related ticket tests")
    config.addinivalue_line("markers", "travel_expense: Travel & Expense ticket tests")
    config.addinivalue_line("markers", "recruiting: Recruiting-related ticket tests")
    config.addinivalue_line("markers", "leave: Leave of absence ticket tests")
    config.addinivalue_line("markers", "performance: Performance management ticket tests")
    config.addinivalue_line("markers", "travel: Travel-related ticket tests")
    config.addinivalue_line("markers", "compliance: Compliance-related ticket tests")
    config.addinivalue_line("markers", "catalog: Service catalog data-driven tests")
    config.addinivalue_line("markers", "performance_learning: OARs & Okta University tests")
    config.addinivalue_line("markers", "engagement_recognition: Oktappreciate & recognition tests")
    config.addinivalue_line("markers", "benefits: Benefits & healthcare tests")
    config.addinivalue_line("markers", "compensation: Compensation & job range tests")
    config.addinivalue_line("markers", "leave_accommodation: Leave & accommodation tests")
    config.addinivalue_line("markers", "contractor: Contractor management tests")
    config.addinivalue_line("markers", "employee_lifecycle: Onboarding, offboarding, data change tests")
    config.addinivalue_line("markers", "travel_workplace: Travel, events & workplace tests")
    config.addinivalue_line("markers", "systems_admin: LMS, Digital Solutions, Knowledge tests")
    config.addinivalue_line("markers", "people_ops: People compliance, general inquiry tests")


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Feed the shared card report via _reporting.record_result() — the single
    source of truth for this suite's results (see pytest_sessionfinish below).

    This suite has its own pytest.ini, which pins pytest's confcutdir here —
    bot_tests/okta_one/conftest.py (the root) never loads for a run scoped to
    this directory, so its report_ctx/pytest_runtest_makereport aren't
    "inherited"; they're simply absent. report_ctx is imported directly above
    to make it locally visible, and record_result() (a plain function, not a
    hook) is called explicitly here for the same reason — importing pytest's
    own pytest_runtest_makereport hook here as well would register a second,
    independent hookimpl if this suite were later run un-scoped alongside the
    root, so the hook body is called directly instead of re-declaring the hook.
    """
    outcome = yield
    _reporting.record_result(item, outcome.get_result())


def pytest_sessionfinish(session, exitstatus):
    """Write the shared card report, and derive detailed_test_results.json
    from the same rows (consumed by generate_business_report_enhanced.py).
    Report upload and Slack notification are owned by the CI workflow
    level, not this hook — see the comment further down for why."""
    shared_report_path = _reporting.write_report(
        "servicenow", title="Okta One — ServiceNow Catalog Tests"
    )
    if not shared_report_path:
        return

    results = json.loads(shared_report_path.with_suffix(".json").read_text(encoding="utf-8"))

    reports_dir = Path("reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    output_file = reports_dir / "detailed_test_results.json"
    # generate_business_report_enhanced.py expects this legacy shape (dict keyed
    # by test name, with prompt/response/error_message field names) — map onto
    # it here rather than giving that script its own second results-tracking
    # system to keep in sync with report_ctx's field names.
    serializable_results = {
        r["name"]: {
            "test_id": r["name"],
            "test_name": r["name"],
            "status": "passed" if r.get("passed") else "failed",
            "duration": r.get("duration_s", 0.0),
            "error_message": r.get("error", ""),
            "steps": [],
            "screenshots": r.get("screenshots", []),
            "logs": [],
            "prompt": r.get("question", ""),
            "response": r.get("answer", ""),
            "keywords_found": r.get("keywords_found", []),
            "ticket_indicators": r.get("ticket_indicators", {}),
        }
        for r in results
    }
    with open(output_file, 'w') as f:
        json.dump(serializable_results, f, indent=2, default=str)

    print(f"\n✅ Detailed test results saved to: {output_file}")
    print(f"   Tests captured: {len(results)}")

    total = len(results)
    passed = sum(1 for r in results if r.get("passed"))
    failed = total - passed

    # Neither an S3/CloudFront upload nor a Slack notification live here.
    # Both used to run unconditionally on every pytest session that touched
    # servicenow_tests/ (local debug runs included, since CI never gated
    # either one) and were pure overhead in every case:
    #
    # - The S3 upload wrote to a "servicenow-catalog" category nothing else
    #   in the codebase ever reads or links to — grep confirms it's the only
    #   reference. Every CI path that actually needs a report URL (the
    #   Slack message's REPORT_URL_SERVICENOW, the daily digest's
    #   report_url) gets it from the GitHub Actions workflow's own upload
    #   step instead, uploading the SAME local file to a DIFFERENT,
    #   actually-used category. This hook's own upload was a second copy of
    #   the same content nobody was ever going to open, costing a real S3
    #   PUT + a Secrets Manager fetch + a CloudFront signed-URL generation on
    #   every single run — including every local dev-loop iteration.
    # - Slack notification: every CI path that reaches this hook already
    #   owns its own, properly-coordinated Slack post at the workflow level
    #   (okta-one-ui-tests.yml's Build/Send Slack message steps for
    #   manual/push/PR runs; daily-digest / hitl-flow-test.yml's aggregate
    #   job for the scheduled rotation). This hook firing its own message
    #   in addition — once per pytest session, including once per HITL
    #   shard — duplicated or undermined those in every case: local runs
    #   posted to the real, team-visible channel exactly like a CI run
    #   would (SLACK_CHANNEL_ID is one of the 14 keys the root conftest
    #   auto-loads for every run, local or CI, so checking just for its
    #   presence never actually distinguished the two), and in CI the
    #   daily-digest's "one message for the whole day" design got 3 extra
    #   messages from the HITL shards and one more from the scheduled
    #   all_servicenow matrix instance layered on top of it.
    print(f"  Total: {total} | Passed: {passed} | Failed: {failed} "
          f"(report upload + Slack notification are handled at the CI workflow level, not here)")
