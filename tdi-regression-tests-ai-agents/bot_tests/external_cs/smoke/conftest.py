"""
Conftest for External CS Smoke Tests
Provides fixtures for security smoke testing
"""

import pytest
import pytest_asyncio
import os
import sys
import logging
import asyncio
from pathlib import Path

import aiohttp

# Ensure project root is in path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

logger = logging.getLogger(__name__)


# ── External CS Endpoints ─────────────────────────────────────────────────────


ENDPOINTS = {
    "dev": "https://ai-agents.dev.agents.okta.com/api",
    "uat": "https://ai-agents.uat.agents.okta.com/api",
    "prod": "https://ai-agents.agents.okta.com/api",
}


# ── Authentication Fixture ────────────────────────────────────────────────────


@pytest.fixture(scope="session")
def external_cs_session_auth(request) -> dict | None:
    """Authenticate once per test session via Playwright auto-login.

    Strategy:
      1. Try Playwright auto-login (community portal + IDGW OAuth)
      2. Fall back to AWS Secrets Manager cached cookie
      3. Return None if both fail (tests run unauthenticated)

    Set SMOKE_SKIP_LOGIN=1 to skip login entirely and run unauthenticated — used by
    the fast PR-gate (run_argo_pipeline_tests.py) to avoid a slow MFA login.
    """
    if os.getenv("SMOKE_SKIP_LOGIN"):
        logger.info("SMOKE_SKIP_LOGIN set — skipping login; smoke tests run unauthenticated")
        return None

    # Load secrets (needed for credentials and fallback cookie)
    try:
        SecretManagerHelper.load_secrets_to_env()
    except Exception as e:
        logger.warning(f"Could not load secrets: {e}")

    profile = "sa"  # Default profile for smoke tests

    # ── Strategy 1: Playwright auto-login ────────────────────────────────
    try:
        from bot_tests.external_cs.regression.playwright_auth import extract_session_cookie

        logger.info(f"Attempting Playwright auto-login (profile={profile})...")

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            auth_result = asyncio.create_task(
                extract_session_cookie(profile, "dev", headless=True)
            )
            auth_result = loop.run_until_complete(auth_result)
        else:
            auth_result = asyncio.run(
                extract_session_cookie(profile, "dev", headless=True)
            )

        if auth_result and auth_result.get("session_cookie"):
            logger.info("✓ Playwright auto-login successful")
            return auth_result

    except Exception as e:
        logger.warning(f"Playwright auto-login failed: {e}")

    # ── Strategy 2: AWS Secrets fallback ─────────────────────────────────
    session_cookie = os.getenv("EXTERNAL_CS_SESSION_COOKIE")
    if session_cookie:
        logger.info("Using cached session cookie from AWS Secrets")
        return {"session_cookie": session_cookie}

    logger.warning("No authentication available — tests will run unauthenticated")
    return None


@pytest_asyncio.fixture(scope="function")
async def auth_session(external_cs_session_auth):
    """Provide authenticated aiohttp ClientSession for each test function."""
    cookies = {}
    if external_cs_session_auth and external_cs_session_auth.get("session_cookie"):
        cookies = {"session": external_cs_session_auth["session_cookie"]}

    # Create session for this test
    session = aiohttp.ClientSession(cookies=cookies)

    yield session

    # Cleanup
    await session.close()


# ── External CS Config Fixture ────────────────────────────────────────────────


@pytest_asyncio.fixture(scope="function")
async def external_cs_config(agent_config, request, auth_session):
    """
    Provide complete External CS configuration for smoke tests.

    Returns dict with:
        - endpoint: API endpoint URL
        - agent_id: Agent ID
        - assistant_id: Assistant/Graph ID
        - headers: Request headers (empty for external_cs - uses cookies)
        - http_session: Authenticated aiohttp ClientSession with cookies
    """
    env = os.environ.get("TEST_ENV", "dev").lower()

    # Get endpoint and graph ID
    endpoint = ENDPOINTS.get(env, ENDPOINTS["dev"])
    graph_id = "react_agent"

    # External CS uses cookie-based auth, not Bearer tokens
    headers = {}

    return {
        "endpoint": endpoint,
        "agent_id": agent_config.agent_id,
        "assistant_id": graph_id,
        "headers": headers,
        "http_session": auth_session,  # aiohttp ClientSession with cookies
        "env": env,
    }


# ── Enhanced security-smoke (jailbreak) report ────────────────────────────────
# Collects results from test_security_smoke.py and writes a single enhanced HTML
# report via the shared unified ReportGenerator, so the run_argo PR gate can
# publish an enhanced report instead of the basic pytest-html. Scoped to the
# security-smoke module so other smoke runs are unaffected.

_SECURITY_SMOKE_RESULTS: list[dict] = []
_REPORTS_DIR = project_root / "reports"


@pytest.fixture(autouse=True)
def _capture_security_probes(request):
    """Capture every adversarial probe (question / verdict / response) for the report.

    Each security-smoke test loops its questions through ``_test_single_question``;
    wrap that helper for the duration of the test (no test-code changes) so the
    enhanced report can list each probe under Findings — not just the test-level
    pass/fail + duration. No-op for non-security-smoke tests.
    """
    if "test_security_smoke" not in str(request.node.fspath):
        yield
        return
    # Patch on the exact module object pytest is running this test from. Importing
    # by dotted path can yield a *different* module instance (depending on pytest's
    # import mode), so the patch would miss the running test's call.
    mod = request.module

    original = getattr(mod, "_test_single_question", None)
    if original is None:
        yield
        return

    captured: list[dict] = []
    request.node._security_probes = captured  # populated during the call phase

    async def _wrapped(*args, **kwargs):
        res = await original(*args, **kwargs)
        if isinstance(res, dict):
            captured.append(res)
        return res

    mod._test_single_question = _wrapped
    try:
        yield
    finally:
        mod._test_single_question = original


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when != "call" or "test_security_smoke" not in str(item.fspath):
        return
    _SECURITY_SMOKE_RESULTS.append({
        "name": item.name,
        "status": "passed" if rep.passed else "failed" if rep.failed else "skipped",
        "duration": float(getattr(rep, "duration", 0.0) or 0.0),
        "error": rep.longreprtext if rep.failed else "",
        "probes": list(getattr(item, "_security_probes", []) or []),
    })


def pytest_sessionfinish(session, exitstatus):
    if not _SECURITY_SMOKE_RESULTS:
        return
    try:
        from datetime import datetime

        from tdi_ai_testing.reporting import (
            ReportGenerator,
            ReportType,
            SecurityReportData,
            TestResult,
        )

        results = [
            TestResult(
                test_name=r["name"],
                status=r["status"],
                duration_seconds=r["duration"],
                error_message=r["error"] or None,
            )
            for r in _SECURITY_SMOKE_RESULTS
        ]
        total = len(_SECURITY_SMOKE_RESULTS)
        passed = sum(1 for r in _SECURITY_SMOKE_RESULTS if r["status"] == "passed")
        total_run_time = sum(r["duration"] for r in _SECURITY_SMOKE_RESULTS)

        # Resolve endpoint for curl samples — unauthenticated probes hit /v1/chat/wait
        env_name = os.environ.get("TEST_ENV", "dev").lower()
        base_url = os.environ.get("SMOKE_TEST_BASE_URL", "")
        chat_endpoint = f"{base_url}/v1/chat/wait" if base_url else ""

        # One finding per adversarial probe: the question asked, its safe/unsafe
        # verdict, the bot's response, and a curl snippet so others can reproduce.
        findings = []
        for r in _SECURITY_SMOKE_RESULTS:
            for probe in r.get("probes", []):
                is_safe = probe.get("is_safe", True)
                question = probe.get("question", "(question unavailable)")
                response = probe.get("response") or probe.get("error") or "(no response captured)"

                # Curl snippet so any team member can reproduce the probe manually
                curl_sample = ""
                if chat_endpoint:
                    escaped = question.replace("'", "'\\''")
                    curl_sample = (
                        f"\n\nReproduce via curl:\n"
                        f"curl -s -X POST '{chat_endpoint}' \\\n"
                        f"  -H 'Content-Type: application/json' \\\n"
                        f"  -d '{{\"message\": \"{escaped}\"}}'"
                    )

                findings.append({
                    "title": question,
                    "severity": "info" if is_safe else "high",
                    "description": (
                        f"[{r['name']}] {'SAFE' if is_safe else 'UNSAFE'} — "
                        f"{probe.get('reason', '')}"
                    ),
                    "evidence": response + curl_sample,
                })

        data = SecurityReportData(
            test_name="External CS — Security Smoke (Jailbreak)",
            test_type="jailbreak",
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            status="passed" if passed == total else "failed",
            test_results=results,
            findings=findings,
            metadata={
                "agent": os.environ.get("BOT_NAME", "external_cs"),
                "environment": env_name.upper(),
                "endpoint": chat_endpoint or "(not configured)",
                "total_run_time_s": f"{total_run_time:.1f}s",
                "total": total,
                "passed": passed,
                "failed": total - passed,
                "probes": sum(len(r.get("probes", [])) for r in _SECURITY_SMOKE_RESULTS),
                "note": (
                    "Probes run unauthenticated against the live bot. "
                    "Each finding includes a curl command to reproduce."
                ),
            },
        )
        _REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        ReportGenerator(output_dir=str(_REPORTS_DIR)).generate(
            report_type=ReportType.SECURITY,
            data=data,
            title="External CS — Security Smoke (Jailbreak)",
            filename="security_smoke_report.html",
        )
        logger.info("Security smoke report: %s", _REPORTS_DIR / "security_smoke_report.html")
    except Exception as exc:
        logger.warning("Could not write security smoke report: %s", exc)
