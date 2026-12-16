"""
Pytest configuration for security tests.
"""
import os

import pytest

from tdi_ai_testing.reporting.pytest_card_report import (  # noqa: F401
    pytest_runtest_makereport,
    report_ctx,
    write_report,
)

# No parent conftest already registers pytest_runtest_makereport/report_ctx for this subtree
# (unlike bot_tests/okta_one/security/conftest.py, which inherits them from
# bot_tests/okta_one/conftest.py) — tdi_ai_testing/integration/conftest.py is shared by other
# bots' integration tests and is deliberately left untouched, so this is the one place they must
# be registered for tdi_ai_testing/integration/security/.


def pytest_configure(config):
    """Load AWS-Secrets-Manager-backed env vars (SMOKE_TEST_BASE_URL, credentials, …)
    before any fixture in this subtree resolves.

    tdi-sdet-ia's own root conftest.py does this same load in its pytest_configure — but
    that file lives at the repo root, is NOT part of the tdi_ai_testing package, and is
    never shipped in the wheel (pyproject.toml's package-data only ships pytest.ini). A
    consumer repo that runs pytest directly against the installed package (e.g.
    tdi-regression-tests-ai-agents's external-cs-security-tests.yml, which points pytest
    at site-packages/tdi_ai_testing/integration/security/*.py) therefore never gets that
    hook — SECRET_NAME_LOCATOR is set by CI, but nothing ever calls
    load_secrets_to_env(), so integration_endpoint's agents_config.json fallback (which
    has no 'endpoint' key at all — only graph_id/dataset) stays empty and every endpoint-
    dependent test (all 3 in this suite: test_pii_masking_in_user_response,
    test_pii_external_llm_masking, test_pii_external_boundary_smoke) skips with "No
    endpoint configured for this bot/environment" (reproduced 2026-09-11 dev run,
    security_external_cs_dev_2026-09-11T08-33-11.166Z: 0 passed, 0 failed, 3 skipped in
    0.28s — the whole suite runs before any secret fetch could plausibly happen).
    Mirrors that same guard here so this subtree is self-sufficient regardless of
    whether the caller repo has an equivalent root-level hook.
    """
    if os.environ.get("SECRET_NAME_LOCATOR"):
        try:
            from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
            SecretManagerHelper.load_secrets_to_env()
        except Exception as exc:
            print(f"Secret auto-load skipped/failed: {exc}")


def pytest_sessionfinish(session, exitstatus):
    write_report(
        "security",
        title="External CS — Security Test Report",
        filename="external_cs_security_report.html",
        footer_label="External CS",
    )


def pytest_addoption(parser):
    """Add custom CLI options for security tests."""
    parser.addoption(
        "--num-profiles",
        action="store",
        default="10",
        help="Number of test profiles to use (default: 10)"
    )
    parser.addoption(
        "--use-shared-project",
        action="store_true",
        default=False,
        help="Use shared Langsmith project instead of dedicated (default: False)"
    )


@pytest.fixture(scope="module")
def langsmith_client():
    """Initialize LangSmith client."""
    api_key = os.getenv("LANGSMITH_API_KEY")
    if not api_key:
        pytest.skip("LANGSMITH_API_KEY not set")

    from langsmith import Client
    return Client(api_key=api_key)


@pytest.fixture(scope="module")
def num_profiles(request):
    """Number of test profiles to generate."""
    return int(request.config.getoption("--num-profiles"))


@pytest.fixture(scope="module")
def use_dedicated_project(request):
    """Whether to use dedicated Langsmith project."""
    return not request.config.getoption("--use-shared-project")
