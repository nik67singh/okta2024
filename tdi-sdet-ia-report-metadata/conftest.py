"""
AI Testing Framework — Root conftest.py
========================================
Shared fixtures and hooks for all test suites.

This file is automatically loaded by pytest and provides:
  - AWS credential verification fixtures
  - Common Bedrock model fixtures
  - HTML report hooks
  - Session-scoped environment setup
"""

# Apply nest_asyncio FIRST before any other imports
import nest_asyncio
import asyncio

# Apply nest_asyncio globally
nest_asyncio.apply()

# More aggressive patching for Python 3.14 compatibility
try:
    # Patch asyncio.run to use nest_asyncio
    _original_asyncio_run = asyncio.run

    def patched_asyncio_run(coro, *, debug=None):
        """Patched asyncio.run that works with nest_asyncio."""
        try:
            loop = asyncio.get_running_loop()
            # If we're already in a loop, use nest_asyncio
            nest_asyncio.apply(loop)
            return loop.run_until_complete(coro)
        except RuntimeError:
            # No running loop, use original
            return _original_asyncio_run(coro, debug=debug)

    asyncio.run = patched_asyncio_run

    # Patch asyncio.Runner.run as well
    if hasattr(asyncio, 'Runner'):
        original_runner_run = asyncio.Runner.run

        def patched_runner_run(self, coro, *, context=None):
            """Patched Runner.run that handles nested event loops."""
            try:
                loop = asyncio.get_running_loop()
                nest_asyncio.apply(loop)
                return loop.run_until_complete(coro)
            except RuntimeError:
                return original_runner_run(self, coro, context=context)

        asyncio.Runner.run = patched_runner_run
except Exception as e:
    import sys
    print(f"Warning: Could not patch asyncio: {e}", file=sys.stderr)

import os
import sys
import pytest
import logging
from pathlib import Path
from dotenv import load_dotenv

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper
from tdi_ai_testing.config.loader import load_agent_config
from tdi_ai_testing.utils.report_publisher import (
    build_pytest_metrics_payload,
    publish_report_with_json,
)

# Register custom pytest plugin
pytest_plugins = ["pytest_plugins.nest_asyncio_plugin"]

logger = logging.getLogger(__name__)


def pytest_collection_modifyitems(items):
    """Apply nest_asyncio for each async test item."""
    nest_asyncio.apply()


@pytest.fixture(scope="function", autouse=True)
def ensure_nest_asyncio():
    """Ensure nest_asyncio is applied before each test."""
    nest_asyncio.apply()
    yield

# Load environment variables from config/.env (single source of truth)
config_dir = Path(__file__).parent / "config"
dotenv_path = config_dir / ".env"
if dotenv_path.exists():
    load_dotenv(dotenv_path)
else:
    print(f"⚠️  Warning: {dotenv_path} not found. Create config/.env with required values.")


# ── Ensure both sub-packages are importable ──────────────────────────────────
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT_DIR)

REACT_AGENT_DIR = os.path.abspath(
    os.path.join(ROOT_DIR, "..", "ai-doc-chat", "langgraph_agent", "react_agent")
)
if os.path.isdir(REACT_AGENT_DIR):
    sys.path.insert(0, REACT_AGENT_DIR)


def _should_validate_aws_credentials(config) -> bool:
    """Validate AWS credentials for default or AWS-backed test selections."""
    args = [str(arg) for arg in getattr(config, "args", [])]
    if not args:
        return True
    aws_paths = ("bot_tests", "tdi_ai_testing")
    return any(path in arg for arg in args for path in aws_paths)


def pytest_addoption(parser):
    """Register custom CLI options."""
    parser.addoption(
        "--agent",
        action="store",
        default=None,
        help="Run bot_tests only for the specified agent slug (e.g., external_cs, okta_one).",
    )
    try:
        parser.addoption(
            "--bot",
            action="store",
            default=None,
            help="Bot name to load from agents_config.json for shared openevals tests.",
        )
    except ValueError:
        pass  # already registered by tdi_ai_testing/openevals/tests/conftest.py

    try:
        parser.addoption(
            "--env",
            action="store",
            default="dev",
            help="Environment to use (dev, uat, prod). Default: dev.",
        )
    except ValueError:
        pass  # already registered


_SUPPORTED_TEST_TYPES = ("smoke", "integration", "performance", "openevals")


def _resolve_selected_agent(config) -> str:
    return (
        config.getoption("--agent")
        or os.getenv("AGENT_KEY")
        or "external_cs"
    )


def _resolve_test_type_from_markers(node) -> str:
    explicit = node.get_closest_marker("test_type")
    if explicit and explicit.args:
        candidate = str(explicit.args[0]).strip().lower()
        if candidate in _SUPPORTED_TEST_TYPES:
            return candidate
        raise ValueError(
            f"Unsupported test_type marker '{candidate}'. "
            f"Supported values: {', '.join(_SUPPORTED_TEST_TYPES)}"
        )

    for marker_name in _SUPPORTED_TEST_TYPES:
        if node.get_closest_marker(marker_name):
            return marker_name

    return "openevals"


# ═══════════════════════════════════════════════════════════════════════════════
#  Session-wide fixtures
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="session")
def aws_profile():
    """Return the active AWS_PROFILE (or default)."""
    return os.environ.get("AWS_PROFILE", "(not set)")


@pytest.fixture(scope="session")
def aws_region():
    """Return the active AWS region."""
    return os.environ.get("AWS_DEFAULT_REGION", "us-west-2")


@pytest.fixture(scope="session")
def verify_aws_credentials(aws_profile, aws_region):
    """
    Verify that valid AWS credentials exist for the session.
    Skip the entire session if credentials are missing.
    """
    import boto3
    try:
        session = boto3.Session(profile_name=aws_profile, region_name=aws_region)
        sts = session.client("sts")
        identity = sts.get_caller_identity()
        print(f"\n✅ AWS authenticated — Account: {identity['Account']}")
        return identity
    except Exception as e:
        pytest.skip(f"AWS credentials not available (profile={aws_profile}): {e}")


@pytest.fixture(scope="session")
def bedrock_model_id():
    """Default Bedrock model ID used across evaluator tests."""
    return os.environ.get(
        "BEDROCK_MODEL_ID",
        "anthropic.claude-3-sonnet-20240229-v1:0",
    )


@pytest.fixture(scope="session")
def agent_config(request):
    """Provide selected agent configuration for shared framework tests."""
    selected_agent = _resolve_selected_agent(request.config)
    return load_agent_config(selected_agent)


@pytest.fixture(scope="session")
def agent_id(agent_config):
    return agent_config.agent_id


@pytest.fixture(scope="session")
def agent_name(agent_config):
    return agent_config.name


@pytest.fixture(scope="session")
def agent_endpoint(agent_config, request):
    env = request.config.getoption("--env", default="dev")
    return agent_config.get_endpoint(env)


@pytest.fixture(scope="session")
def agent_graph_id(agent_config, request):
    env = request.config.getoption("--env", default="dev")
    return agent_config.get_graph_id(env)


@pytest.fixture
def agent_test_type(request):
    """Resolve suite type for framework tests from markers."""
    return _resolve_test_type_from_markers(request.node)


@pytest.fixture
def agent_testdata_dir(agent_config, agent_test_type):
    agent_root = Path(__file__).parent / "bot_tests" / agent_config.slug
    return agent_root / agent_test_type / "testdata"


@pytest.fixture
def agent_testdocs_dir(agent_config, agent_test_type):
    agent_root = Path(__file__).parent / "bot_tests" / agent_config.slug
    return agent_root / agent_test_type / "testdocs"


# ═══════════════════════════════════════════════════════════════════════════════
#  Hooks — HTML report customization
# ═══════════════════════════════════════════════════════════════════════════════


def _publish_pytest_html_report(config, payload) -> bool:
    """Write JSON sidecar next to the HTML report and upload only the JSON to S3.
    The HTML stays local."""
    html_path = payload.get("html_report")
    if not html_path or not os.path.exists(html_path):
        return False

    result = publish_report_with_json(
        report_path=html_path,
        payload=payload,
        category="pytest-html",
    )
    return result.get("json_key") is not None

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Attach HTML extras from user_properties AND captured stdout to the HTML report."""
    outcome = yield
    report = outcome.get_result()

    if report.when == "call":
        extra = getattr(report, "extras", []) or []
        try:
            # 1) Structured HTML extras injected by tests via user_properties
            for prop in item.user_properties:
                if len(prop) >= 2 and prop[0] == "html":
                    try:
                        from pytest_html import extras as html_extras
                        extra.append(html_extras.html(prop[1]))
                    except ImportError:
                        pass

            # 2) Captured stdout — render as formatted console block
            for section_name, content in report.sections:
                if "stdout" in section_name.lower() and content.strip():
                    try:
                        from pytest_html import extras as html_extras
                        import html as _html
                        escaped = _html.escape(content)
                        stdout_block = (
                            '<div style="margin:8px 0;padding:12px;border:1px solid #dee2e6;'
                            'border-radius:6px;background:#f8f9fa;font-family:-apple-system,sans-serif;">'
                            '<h4 style="margin:0 0 8px;color:#333;font-size:13px;">📋 Console Output</h4>'
                            '<pre style="background:#1e1e1e;color:#d4d4d4;padding:12px;border-radius:4px;'
                            'font-family:monospace;font-size:11px;white-space:pre-wrap;max-height:400px;'
                            f'overflow-y:auto;">{escaped}</pre></div>'
                        )
                        extra.append(html_extras.html(stdout_block))
                    except ImportError:
                        pass

            # 3) Captured log output — render as formatted log block
            for section_name, content in report.sections:
                if "log" in section_name.lower() and content.strip():
                    try:
                        from pytest_html import extras as html_extras
                        import html as _html
                        escaped = _html.escape(content)
                        log_block = (
                            '<div style="margin:8px 0;padding:12px;border:1px solid #b8daff;'
                            'border-radius:6px;background:#e7f1ff;font-family:-apple-system,sans-serif;">'
                            '<h4 style="margin:0 0 8px;color:#004085;font-size:13px;">📝 Log Output</h4>'
                            '<pre style="background:#1e1e1e;color:#d4d4d4;padding:12px;border-radius:4px;'
                            'font-family:monospace;font-size:11px;white-space:pre-wrap;max-height:600px;'
                            f'overflow-y:auto;">{escaped}</pre></div>'
                        )
                        extra.append(html_extras.html(log_block))
                    except ImportError:
                        pass
        except Exception:
            pass
        report.extras = extra


def pytest_html_report_title(report):
    """Set a custom title for the combined HTML report."""
    report.title = "AI Testing Framework — Test Report"


# ═══════════════════════════════════════════════════════════════════════════════
#  Banner
# ═══════════════════════════════════════════════════════════════════════════════

def pytest_configure(config):
    """Print startup banner."""
    config.addinivalue_line("markers", "agent(name): mark test with agent slug")
    config.addinivalue_line("markers", "bot(name): mark test with bot name (shared openevals)")

    resolved_env = (
        config.getoption("--env", default=None)
        or os.environ.get("TEST_ENV")
        or os.environ.get("DEPLOY_ENV")
        or "dev"
    ).upper()
    env_profile = os.environ.get(f"AWS_PROFILE_{resolved_env}")
    if env_profile and not os.environ.get("AWS_ACCESS_KEY_ID"):
        os.environ["AWS_PROFILE"] = env_profile

    print("\n" + "=" * 64)
    print("  🧪  AI Testing Framework")
    print("=" * 64)

    profile = os.environ.get("AWS_PROFILE", "(not set)")
    region = os.environ.get("AWS_DEFAULT_REGION", "us-west-2")
    secret_name = os.environ.get("SECRET_NAME_LOCATOR", "(not set)")
    selected_agent = config.getoption("--agent")
    if selected_agent:
        print(f"  Agent Scope : {selected_agent}")
    print("=" * 64 + "\n")

# Optional startup secret injection:
    # If SecretNameLocator is configured and LANGSMITH_API_KEY is missing,
    # fetch secrets from AWS and inject into os.environ.
    if os.environ.get("SECRET_NAME_LOCATOR"):
        try:
            print("Loading from AWS secrets into process environment.")
            SecretManagerHelper.load_secrets_to_env()
            print("AWS secrets injected into process environment.")
        except Exception as e:
            print("Secret auto-load skipped/failed: %s", e)

    print(f"  AWS Profile : {profile}")
    print(f"  AWS Region  : {region}")
    print(f"  AWS SECRET_NAME_LOCATOR  : {secret_name}")
    print(f"  AWS TEST_CONFIG_NAME  : {os.environ.get("TEST_CONFIG_NAME")}")

    print("=" * 64 + "\n")


def pytest_sessionfinish(session, exitstatus):
    """
    If pytest-html generated a file, upload it to S3 with a JSON metrics sidecar.

    This supports report names like:
    concurrent_3_report.html, sustained_10min_report.html, thread_conversation_report.html, etc.
    """
    html_path = getattr(session.config.option, "htmlpath", None)
    if not html_path:
        return

    tr = session.config.pluginmanager.get_plugin("terminalreporter")
    stats = getattr(tr, "stats", {}) if tr else {}

    passed = len(stats.get("passed", []))
    failed = len(stats.get("failed", [])) + len(stats.get("error", []))
    skipped = len(stats.get("skipped", []))
    collected = getattr(session, "testscollected", passed + failed + skipped)

    payload = build_pytest_metrics_payload(
        html_report_path=html_path,
        collected=collected,
        passed=passed,
        failed=failed,
        skipped=skipped,
        exitstatus=exitstatus,
    )

    # Stash for a second attempt in pytest_unconfigure (after plugins finalize files)
    setattr(session.config, "_s3_report_payload", payload)

    try:
        uploaded = _publish_pytest_html_report(session.config, payload)
        setattr(session.config, "_s3_report_uploaded", uploaded)
    except Exception as e:
        logger.warning("Could not publish pytest HTML report '%s': %s", html_path, e)
        setattr(session.config, "_s3_report_uploaded", False)


def pytest_unconfigure(config):
    """Final fallback: upload pytest HTML once file is definitely materialized."""
    if getattr(config, "_s3_report_uploaded", False):
        return

    payload = getattr(config, "_s3_report_payload", None)
    if not payload:
        return

    try:
        uploaded = _publish_pytest_html_report(config, payload)
        if uploaded:
            setattr(config, "_s3_report_uploaded", True)
    except Exception as e:
        logger.warning("Fallback upload failed for pytest HTML report: %s", e)


    def pytest_ignore_collect(collection_path, config):
        """When --agent is set, collect tests only from that agent's bot_tests folder."""
        selected_agent = config.getoption("--agent")
        if not selected_agent:
            return False

        path_str = str(collection_path)
        marker = f"{os.sep}bot_tests{os.sep}"

        if marker not in path_str:
            return False

        bot_tests_root = f"{os.sep}bot_tests"
        if path_str.endswith(bot_tests_root):
            return False

        allowed_prefix = f"{os.sep}bot_tests{os.sep}{selected_agent}"
        return allowed_prefix not in path_str

