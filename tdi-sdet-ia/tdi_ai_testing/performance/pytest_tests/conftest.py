"""
Shared conftest for generic performance tests.

Uses the unified ``agents_config.json`` (same config that openevals uses) to
resolve agent details (endpoint, agent_id, assistant_id) and load test queries
from the bot's dataset.

Usage
-----
    pytest tdi_ai_testing/performance/pytest_tests/ --bot=test_agent --env=dev -v
    pytest tdi_ai_testing/performance/pytest_tests/ --bot=ask_bt    --env=uat -v
"""

from __future__ import annotations

import logging
import os
from typing import Any

import pytest

# ── Reuse the unified config layer from openevals ────────────────────────────
from tdi_ai_testing.openevals.tests.conftest import (
    BotConfig,
    build_bot_config,
    load_bot_dataset,
)
from tdi_ai_testing.openevals.fixtures import configure_openevals_runtime

logger = logging.getLogger(__name__)

# Default queries used when no dataset is available for the bot
_DEFAULT_QUERIES: list[str] = [
    "How to request new Okta Service Account For Test Automation User?",
    "What are the security best practices for authentication?",
    "How does OAuth 2.0 work?",
    "What is MFA and how to enable it?",
    "How to configure SSO for my application?",
    "What are Okta policies and how to create them?",
    "How to troubleshoot login issues?",
    "What is SAML and how does it work with Okta?",
    "How to integrate Okta with AWS?",
    "What are Okta groups and how to manage them?",
]


# ═══════════════════════════════════════════════════════════════════════════════
#  CLI options  (try/except because root conftest may register these first)
# ═══════════════════════════════════════════════════════════════════════════════

def pytest_addoption(parser):
    for flag, default, help_text in [
        ("--bot", None, "Bot name from agents_config.json (e.g. test_agent, ask_bt)."),
        ("--env", "dev", "Environment (dev, uat, prod). Default: dev."),
    ]:
        try:
            parser.addoption(flag, action="store", default=default, help=help_text)
        except ValueError:
            pass  # already registered

    # Authentication control flag
    try:
        parser.addoption(
            "--skip-auth",
            action="store_true",
            default=False,
            help="Skip authentication for tests (run as unauthenticated user). Default: False (authenticated)."
        )
    except ValueError:
        pass  # already registered


# ═══════════════════════════════════════════════════════════════════════════════
#  Internal resolvers
# ═══════════════════════════════════════════════════════════════════════════════

def _resolve_bot_name(config) -> str:
    return (
        config.getoption("--bot", default=None)
        or os.getenv("BOT_NAME")
        or os.getenv("AGENT_KEY")
        or "test_agent"
    )


def _resolve_env(config) -> str:
    return (
        config.getoption("--env", default=None)
        or os.getenv("TEST_ENV")
        or os.getenv("DEPLOY_ENV")
        or "dev"
    )


def _load_perf_queries(bot_cfg: BotConfig) -> list[str]:
    """Load performance queries from the bot's dataset.

    Resolution order:
    1. ``performance`` dataset (if defined in agents_config.json)
    2. ``golden`` dataset – extract the ``question`` field from each entry
    3. Built-in default query list
    """
    for dataset_type in ("performance", "golden"):
        try:
            rows = load_bot_dataset(bot_cfg.bot_name, dataset_type)
            questions = [
                r.get("question") or r.get("input") or r.get("query") or r.get("text", "")
                for r in rows
                if isinstance(r, dict)
            ]
            questions = [q for q in questions if q]
            if questions:
                logger.info(
                    "Loaded %d queries from '%s' dataset for bot '%s'",
                    len(questions), dataset_type, bot_cfg.bot_name,
                )
                return questions
        except (FileNotFoundError, KeyError, ValueError, Exception):
            continue

    logger.warning(
        "No dataset found for bot '%s' – using %d built-in default queries",
        bot_cfg.bot_name, len(_DEFAULT_QUERIES),
    )
    return list(_DEFAULT_QUERIES)


# ═══════════════════════════════════════════════════════════════════════════════
#  Session-scoped fixtures
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="session")
def bot_config(request) -> BotConfig:
    """Build and return the BotConfig for the selected bot + env."""
    name = _resolve_bot_name(request.config)
    env = _resolve_env(request.config)
    cfg = build_bot_config(name, env)
    configure_openevals_runtime(cfg)  # sets LANGCHAIN_PROJECT so traces go to the right project
    return cfg


@pytest.fixture(scope="session")
def perf_endpoint(bot_config: BotConfig) -> str:
    """Resolved endpoint URL for the target environment."""
    return bot_config.get_endpoint()


@pytest.fixture(scope="session")
def perf_agent_id(bot_config: BotConfig) -> str:
    """Agent ID from agents_config.json."""
    return bot_config.agent_id


@pytest.fixture(scope="session")
def perf_assistant_id(bot_config: BotConfig) -> str:
    """Assistant ID (e.g. ``react_agent``)."""
    return bot_config.assistant_id


@pytest.fixture(scope="session")
def test_params(request) -> dict:
    """
    Get environment-aware test parameters.

    Automatically adjusts test parameters based on environment capacity limits.

    Returns
    -------
    dict
        Test parameters with capacity-aware defaults:
        - max_users: Maximum concurrent users
        - max_rps: Maximum requests per second
        - max_turns_per_user: Maximum turns per user
        - target_success_rate: Expected success rate
        - environment: Current environment name
    """
    from tdi_ai_testing.performance.pytest_tests.dev_test_config import get_test_params

    env = _resolve_env(request.config)
    # Use safe limits by default for reliable testing
    params = get_test_params(env, use_safe_limits=True)

    logger.info(
        "Test parameters for %s environment: max_users=%d, max_rps=%d, max_turns=%d",
        env, params["max_users"], params["max_rps"], params["max_turns_per_user"]
    )

    return params


@pytest.fixture(scope="session")
def perf_agent_key(bot_config: BotConfig) -> str:
    """Bot name / agent key string."""
    return bot_config.bot_name


@pytest.fixture(scope="session")
def perf_queries(bot_config: BotConfig) -> list[str]:
    """Test queries loaded from the bot's dataset (golden / performance)."""
    return _load_perf_queries(bot_config)


@pytest.fixture(scope="session")
def perf_params(
    perf_endpoint: str,
    perf_agent_id: str,
    perf_assistant_id: str,
    perf_queries: list[str],
    perf_agent_key: str,
) -> dict[str, Any]:
    """Bundle all performance params into a dict for easy ``**`` unpacking.

    Usage inside a test::

        results = await run_concurrent_load_test(num_requests=5, **perf_params)
    """
    return {
        "agent_id": perf_agent_id,
        "endpoint": perf_endpoint,
        "assistant_id": perf_assistant_id,
        "agent_key": perf_agent_key,
        "queries": perf_queries,
    }


# ═══════════════════════════════════════════════════════════════════════════════
#  Auth0 authentication fixtures
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="session")
def auth_headers(perf_endpoint):
    """Fetch Auth0 Bearer token headers for v4 endpoints.

    Returns
    -------
    dict[str, str]
        Authorization headers with Bearer token for v4 endpoints,
        or empty dict for v3/legacy endpoints (falls back to x-api-key).

    Usage
    -----
        client = get_client(url=endpoint, headers=auth_headers)  # v4
        client = get_client(url=endpoint, api_key=key)           # v3

    Configuration
    -------------
    Set environment variables or store in AWS Secrets Manager:
        - AUTH0_SECRET_NAME: Name of AWS Secrets Manager secret (preferred)
        - AUTH0_AWS_PROFILE: AWS profile for Secrets Manager access
        - AUTH0_CLIENT_ID, AUTH0_CLIENT_SECRET, AUTH0_DOMAIN, AUTH0_AUDIENCE (fallback)
    """
    from tdi_ai_testing.auth import get_auth_headers

    headers = get_auth_headers(endpoint=perf_endpoint)
    logger.info(
        "Auth0 authentication: %s for endpoint %s",
        "enabled (Bearer token)" if headers else "disabled (x-api-key fallback)",
        perf_endpoint[:80],
    )
    return headers


@pytest.fixture(scope="session")
def perf_lg_client(bot_config: BotConfig, perf_endpoint, auth_headers):
    """Create a ``langgraph_sdk`` client for performance tests with proper auth.

    Automatically uses Auth0 Bearer token for v4 endpoints or falls back to
    x-api-key for v3/legacy endpoints.

    Note: external_cs does NOT use LangGraph SDK — it uses direct HTTP.
    This fixture skips for external_cs.

    Usage
    -----
        async def test_my_perf_test(perf_lg_client):
            thread = await perf_lg_client.threads.create()
            response = await perf_lg_client.runs.wait(...)
    """
    # External CS doesn't use LangGraph SDK
    if bot_config.bot_name == "external_cs":
        pytest.skip("external_cs uses direct HTTP API, not LangGraph SDK")

    from langgraph_sdk import get_client

    if auth_headers:
        # v4 endpoint — use Auth0 Bearer token
        logger.info("Creating LangGraph client with Auth0 Bearer token")
        return get_client(url=perf_endpoint, headers=auth_headers)
    else:
        # v3/legacy endpoint — use x-api-key
        api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
        if not api_key:
            pytest.skip("LANGSMITH_API_KEY or LANGCHAIN_API_KEY not set")
        logger.info("Creating LangGraph client with x-api-key authentication")
        return get_client(url=perf_endpoint, api_key=api_key)


@pytest.fixture(scope="session")
def make_authenticated_client():
    """Factory fixture to create authenticated LangGraph SDK clients.

    Returns a callable that creates fresh clients with proper authentication
    (Auth0 Bearer token for v4 endpoints, x-api-key for v3/legacy).

    Usage
    -----
        def test_concurrent_load(make_authenticated_client):
            client = make_authenticated_client(endpoint_url)
            results = await run_load_test(client, num_requests=100)
            ...

    This is useful for performance tests that need to create multiple clients
    or spawn clients dynamically during load testing.
    """
    from langgraph_sdk import get_client
    from tdi_ai_testing.auth import get_auth_headers

    def _factory(endpoint: str):
        auth = get_auth_headers(endpoint=endpoint)
        if auth:
            return get_client(url=endpoint, headers=auth)
        else:
            api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
            if not api_key:
                raise ValueError("LANGSMITH_API_KEY or LANGCHAIN_API_KEY not set")
            return get_client(url=endpoint, api_key=api_key)

    return _factory


# ═══════════════════════════════════════════════════════════════════════════════
#  IDGW Authentication (External CS)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="session")
def idgw_auth_context(bot_config: BotConfig):
    """
    Provide IDGW authentication context for external_cs performance tests.

    Returns {"ref_id": str, "cookies": dict[str, str]} or skips if not applicable.
    """
    if bot_config.bot_name != "external_cs":
        pytest.skip("IDGW authentication only applicable for external_cs agent")

    from tdi_ai_testing.auth import IdgwAuthHelper
    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

    SecretManagerHelper.load_secrets_to_env()
    helper = IdgwAuthHelper()
    auth_ctx = helper.get_auth_context()

    logger.info("IDGW authentication successful for external_cs")
    return auth_ctx


@pytest.fixture(scope="session")
def idgw_community_auth(bot_config: BotConfig):
    """
    Provide community portal authentication for external_cs performance tests.

    Returns {"cookies": dict, "final_url": str} or skips if not applicable.
    """
    if bot_config.bot_name != "external_cs":
        pytest.skip("Community authentication only applicable for external_cs agent")

    import asyncio
    from tdi_ai_testing.auth import IdgwAuthHelper
    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

    SecretManagerHelper.load_secrets_to_env()
    helper = IdgwAuthHelper()
    auth_ctx = asyncio.run(helper.run_community_login())

    logger.info("Community portal authentication successful for external_cs")
    return auth_ctx


@pytest.fixture(scope="session")
def external_cs_session_auth(bot_config: BotConfig, request):
    """
    Authenticate ONCE per test session for external_cs.

    This fixture runs once at the start of the test session and caches
    the authentication context for reuse across all tests.

    Can be skipped with --skip-auth flag to test unauthenticated behavior.

    Returns:
        dict: {"cookies": dict, "ref_id": str} or None if not external_cs or auth skipped
    """
    if bot_config.bot_name != "external_cs":
        return None

    # Check if authentication should be skipped
    skip_auth = request.config.getoption("--skip-auth", default=False)
    if skip_auth:
        logger.info("⚠️  Authentication SKIPPED (--skip-auth flag used)")
        logger.info("   Performance tests will run as UNAUTHENTICATED user")
        return None

    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

    # Load secrets once
    SecretManagerHelper.load_secrets_to_env()

    # Check if we have pre-configured session cookies in secrets
    session_cookie = os.getenv("EXTERNAL_CS_SESSION_COOKIE")
    ref_id = os.getenv("EXTERNAL_CS_REF_ID")

    if session_cookie and ref_id:
        # Use pre-configured session (best for CI/CD)
        logger.info("✅ Using pre-configured session cookies for external_cs (AUTHENTICATED)")
        return {
            "cookies": {"sid": session_cookie},
            "ref_id": ref_id
        }

    # Otherwise, try to authenticate programmatically
    # This uses the IdgwAuthHelper's built-in 55-minute cache
    try:
        from tdi_ai_testing.auth import IdgwAuthHelper
        helper = IdgwAuthHelper()

        # Try the OAuth flow (without Playwright - uses requests library)
        # This is cached for 55 minutes, so only runs once
        auth_ctx = helper.get_auth_context()

        logger.info("✅ External CS authentication successful (session will be reused)")
        return auth_ctx

    except Exception as e:
        logger.error(f"❌ External CS authentication failed: {e}")
        logger.info("💡 Tip: Add EXTERNAL_CS_SESSION_COOKIE to secrets for pre-configured auth")
        # Return None - tests will fail with clear message
        return None


@pytest.fixture(scope="session")
def authenticated_http_client(bot_config: BotConfig, perf_endpoint: str, auth_headers, external_cs_session_auth):
    """
    Factory to create authenticated HTTP clients for performance tests.

    Authentication happens ONCE per session (via external_cs_session_auth fixture),
    then all tests reuse the same session credentials.

    Can run as unauthenticated user with --skip-auth flag.
    """
    import aiohttp
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _factory():
        """Create authenticated session based on agent type."""

        if bot_config.bot_name == "external_cs":
            # Use the session-cached authentication
            if not external_cs_session_auth:
                # No authentication available - create basic session
                logger.info("⚠️  Running as UNAUTHENTICATED user (no auth context)")
                async with aiohttp.ClientSession() as session:
                    yield session
                return

            cookies = external_cs_session_auth.get("cookies", {})

            # Create cookie jar with authenticated session
            jar = aiohttp.CookieJar()
            for name, value in cookies.items():
                jar.update_cookies({name: value})

            logger.info("✅ Running as AUTHENTICATED user (using cached session)")
            async with aiohttp.ClientSession(cookie_jar=jar) as session:
                yield session

        elif auth_headers:
            # React Agent - use Auth0 Bearer token
            async with aiohttp.ClientSession(headers=auth_headers) as session:
                yield session

        else:
            # No auth
            async with aiohttp.ClientSession() as session:
                yield session

    return _factory
