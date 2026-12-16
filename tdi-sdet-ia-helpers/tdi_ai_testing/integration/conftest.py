"""Shared fixtures for framework-level integration suites.

Provides two layers of fixtures:

1. **OpenEvals integration** (``integration_config``, ``skip_if_no_aws_credentials``)
   — Used by evaluator pipeline tests (LangSmith workflow, offline evaluation).

2. **Endpoint integration** (``bot_config``, ``lg_client``, ``integration_params``, etc.)
   — Used by agent-level integration tests that talk to the deployed LangGraph
   endpoint via ``langgraph_sdk``.

Usage
-----
    pytest tdi_ai_testing/integration/ --bot=external_cs --env=dev -v
"""

from __future__ import annotations

import logging
import os
from typing import Any

import pytest
import pytest_asyncio

from tdi_ai_testing.openevals.config import build_openevals_config
from tdi_ai_testing.openevals.fixtures import configure_openevals_runtime
from tdi_ai_testing.openevals.tests.conftest import (
    BotConfig,
    build_bot_config,
    load_bot_dataset,
)

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
#  CLI options  (try/except — root conftest may register these first)
# ═══════════════════════════════════════════════════════════════════════════════

def pytest_addoption(parser):
    for flag, default, help_text in [
        ("--bot", None, "Bot name from agents_config.json (e.g. external_cs)."),
        ("--env", "dev", "Environment (dev, uat, prod). Default: dev."),
        ("--max-samples", 0, "Maximum test samples per file (0 = unlimited). Useful for quick validation."),
    ]:
        try:
            parser.addoption(flag, action="store", default=default, help=help_text, type=int if flag == "--max-samples" else None)
        except ValueError:
            pass

    # Authentication control flag
    try:
        parser.addoption(
            "--skip-auth",
            action="store_true",
            default=False,
            help="Skip authentication for tests (run as unauthenticated user). Default: False (authenticated)."
        )
    except ValueError:
        pass

    try:
        parser.addoption(
            "--auth-profile",
            action="store",
            default="sa",
            help="User profile for Playwright auto-login (sa, ca, aa). Default: sa."
        )
    except ValueError:
        pass


# ═══════════════════════════════════════════════════════════════════════════════
#  Internal resolvers
# ═══════════════════════════════════════════════════════════════════════════════

def _resolve_bot_name(config) -> str:
    return (
        config.getoption("--bot", default=None)
        or os.getenv("BOT_NAME")
        or os.getenv("AGENT_KEY")
        or "external_cs"
    )


def _resolve_env(config) -> str:
    return (
        config.getoption("--env", default=None)
        or os.getenv("TEST_ENV")
        or os.getenv("DEPLOY_ENV")
        or "dev"
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  OpenEvals integration fixtures (existing)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="session")
def integration_config(request, agent_config):
    """Resolve OpenEvals-backed integration config for selected agent/env."""
    env = request.config.getoption("--env", default="dev")
    cfg = build_openevals_config(agent_slug=agent_config.slug, env=env)
    configure_openevals_runtime(cfg)
    return cfg


@pytest.fixture
def skip_if_no_aws_credentials(integration_config):
    """Skip integration execution tests when AWS credentials are unavailable."""
    import boto3

    try:
        sts = boto3.client("sts", region_name=integration_config.aws_region)
        sts.get_caller_identity()
    except Exception as exc:
        pytest.skip(f"AWS credentials not available: {exc}")


# ═══════════════════════════════════════════════════════════════════════════════
#  Endpoint integration fixtures (new)
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="session")
def bot_config(request) -> BotConfig:
    """Build and return the BotConfig for the selected bot + env."""
    name = _resolve_bot_name(request.config)
    env = _resolve_env(request.config)
    return build_bot_config(name, env)


@pytest.fixture(scope="session")
def integration_endpoint(bot_config: BotConfig) -> str:
    """Resolved endpoint URL for the target environment."""
    endpoint = bot_config.get_endpoint()
    if not endpoint:
        pytest.skip("No endpoint configured for this bot/environment")
    return endpoint


@pytest.fixture(scope="session")
def integration_agent_id(bot_config: BotConfig) -> str:
    """Agent ID from agents_config.json."""
    return bot_config.agent_id


@pytest.fixture(scope="session")
def integration_assistant_id(bot_config: BotConfig) -> str:
    """Assistant ID (e.g. ``react_agent``)."""
    return bot_config.assistant_id


@pytest.fixture(scope="session")
def integration_agent_key(bot_config: BotConfig) -> str:
    """Bot name / agent key string."""
    return bot_config.bot_name


@pytest.fixture(scope="session")
def integration_queries(request, bot_config: BotConfig) -> list[str]:
    """Test queries loaded from the bot's dataset (golden / performance)."""
    max_samples = request.config.getoption("--max-samples", default=0)

    for dataset_type in ("golden", "performance"):
        try:
            rows = load_bot_dataset(bot_config.bot_name, dataset_type)
            questions = [
                r.get("question") or r.get("input") or r.get("query", "")
                for r in rows if isinstance(r, dict)
            ]
            questions = [q for q in questions if q]
            if questions:
                # Apply max_samples limit if specified
                if max_samples > 0:
                    logger.info(f"Limiting test queries to {max_samples} samples (from {len(questions)} total)")
                    return questions[:max_samples]
                return questions
        except (FileNotFoundError, KeyError):
            continue

    fallback = [
        "What is Okta?",
        "How do I set up MFA in Okta?",
        "What is single sign-on?",
    ]

    # Apply max_samples to fallback too
    if max_samples > 0:
        return fallback[:max_samples]
    return fallback


@pytest.fixture(scope="session")
def max_samples(request) -> int:
    """Maximum number of test samples per test (0 = unlimited)."""
    return request.config.getoption("--max-samples", default=0)


@pytest.fixture(scope="session")
def auth_headers(integration_endpoint):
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
    """
    from tdi_ai_testing.auth import get_auth_headers

    headers = get_auth_headers(endpoint=integration_endpoint)
    logger.info(
        "Auth0 authentication: %s for endpoint %s",
        "enabled (Bearer token)" if headers else "disabled (x-api-key fallback)",
        integration_endpoint[:80],
    )
    return headers


@pytest.fixture(scope="session")
def lg_client(bot_config: BotConfig, integration_endpoint, auth_headers):
    """Create a ``langgraph_sdk`` client connected to the endpoint with proper auth.

    Automatically uses Auth0 Bearer token for v4 endpoints or falls back to
    x-api-key for v3/legacy endpoints.

    Note: external_cs does NOT use LangGraph SDK — it uses direct HTTP.
    This fixture skips for external_cs.
    """
    # External CS doesn't use LangGraph SDK
    if bot_config.bot_name == "external_cs":
        pytest.skip("external_cs uses direct HTTP API, not LangGraph SDK")

    from langgraph_sdk import get_client

    if auth_headers:
        # v4 endpoint — use Auth0 Bearer token
        return get_client(url=integration_endpoint, headers=auth_headers)
    else:
        # v3/legacy endpoint — use x-api-key
        api_key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
        if not api_key:
            pytest.skip("LANGSMITH_API_KEY or LANGCHAIN_API_KEY not set")
        return get_client(url=integration_endpoint, api_key=api_key)


@pytest.fixture(scope="session")
def integration_params(
    integration_endpoint: str,
    integration_agent_id: str,
    integration_assistant_id: str,
    integration_queries: list[str],
    integration_agent_key: str,
) -> dict[str, Any]:
    """Bundle all integration params into a dict for easy ``**`` unpacking."""
    return {
        "agent_id": integration_agent_id,
        "endpoint": integration_endpoint,
        "assistant_id": integration_assistant_id,
        "agent_key": integration_agent_key,
        "queries": integration_queries,
    }


@pytest.fixture
def skip_if_no_endpoint(integration_endpoint):
    """Skip test when no endpoint is configured."""
    if not integration_endpoint:
        pytest.skip("No endpoint configured for this bot/environment")


@pytest.fixture(scope="session")
def make_authenticated_client():
    """Factory fixture to create authenticated LangGraph SDK clients.

    Returns a callable that creates fresh clients with proper authentication
    (Auth0 Bearer token for v4 endpoints, x-api-key for v3/legacy).

    Usage
    -----
        def test_something(make_authenticated_client):
            client = make_authenticated_client(endpoint_url)
            thread = await client.threads.create()
            ...

    This is useful for tests that need to create multiple clients or clients
    with different endpoints during test execution (e.g., access control tests).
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
    Provide IDGW authentication context for external_cs agent.

    Returns {"ref_id": str, "cookies": dict[str, str]} or skips if not applicable.

    Usage:
        def test_external_cs(idgw_auth_context, integration_endpoint):
            cookies = idgw_auth_context["cookies"]
            ref_id = idgw_auth_context["ref_id"]
            # Use in aiohttp requests...
    """
    # Only applicable for external_cs agent
    if bot_config.bot_name != "external_cs":
        pytest.skip("IDGW authentication only applicable for external_cs agent")

    from tdi_ai_testing.auth import IdgwAuthHelper
    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

    # Load secrets from AWS Secrets Manager
    SecretManagerHelper.load_secrets_to_env()

    # Get authentication context (cached for 55 minutes)
    helper = IdgwAuthHelper()
    auth_ctx = helper.get_auth_context()

    logger.info("IDGW authentication successful for external_cs")
    return auth_ctx


@pytest.fixture(scope="session")
def idgw_community_auth(bot_config: BotConfig):
    """
    Provide community portal authentication for external_cs agent.

    Returns {"cookies": dict, "final_url": str} or skips if not applicable.

    Usage:
        async def test_community_chat(idgw_community_auth, integration_endpoint):
            cookies = idgw_community_auth["cookies"]
            jar = aiohttp.CookieJar()
            # Add cookies and make requests...
    """
    # Only applicable for external_cs agent
    if bot_config.bot_name != "external_cs":
        pytest.skip("Community authentication only applicable for external_cs agent")

    import asyncio
    from tdi_ai_testing.auth import IdgwAuthHelper
    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

    # Load secrets
    SecretManagerHelper.load_secrets_to_env()

    # Run async community login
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

    Strategy (in order of preference):
      1. Playwright auto-login (community portal + IDGW OAuth) — always fresh,
         eliminates the expired-cookie problem
      2. AWS Secrets Manager — cached EXTERNAL_CS_SESSION_COOKIE
      3. IdgwAuthHelper — programmatic OAuth flow (requests, no browser)
      4. Unauthenticated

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
        logger.info("   Tests will run as UNAUTHENTICATED user")
        return None

    from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

    # Load secrets once
    SecretManagerHelper.load_secrets_to_env()

    # ── Strategy 1: Playwright auto-login ────────────────────────────────
    profile = request.config.getoption("--auth-profile", default="sa")
    try:
        from bot_tests.external_cs.regression.playwright_auth import extract_session_cookie
        import asyncio

        logger.info(f"Attempting Playwright auto-login (profile={profile})...")

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            # NOTE: this branch is for being called from inside an already-running
            # event loop. Local verification always took the asyncio.run() path
            # below (no running loop at fixture setup), so this one is unexercised.
            # The 240s cap is deliberately above the sum of extract_session_cookie's
            # own internal waits (~200s worst case) — a lower value could abort a
            # slow-but-successful login and silently downgrade to the cached cookie.
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                cookies = pool.submit(
                    asyncio.run, extract_session_cookie(profile=profile, headless=True)
                ).result(timeout=240)
        else:
            cookies = asyncio.run(extract_session_cookie(profile=profile, headless=True))

        if cookies:
            logger.info(f"✅ Playwright login successful (cookies: {list(cookies.keys())})")
            return {"cookies": cookies}
        logger.warning("Playwright login returned no cookies, falling back to cached cookie")
    except ImportError:
        logger.warning("Playwright not installed. Install with: pip install playwright && playwright install chromium")
    except Exception as e:
        logger.warning(f"Playwright login failed: {e}. Falling back to cached cookie.")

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
def authenticated_http_client(bot_config: BotConfig, integration_endpoint: str,
                                auth_headers, external_cs_session_auth):
    """
    Factory to create authenticated HTTP clients based on agent type.

    Authentication happens ONCE per session (via external_cs_session_auth fixture),
    then all tests reuse the same session credentials.

    Can run as unauthenticated user with --skip-auth flag.

    Usage:
        async def test_something(authenticated_http_client):
            async with authenticated_http_client() as session:
                async with session.post(url, json=payload) as resp:
                    assert resp.status == 200
    """
    import aiohttp
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _factory():
        """Create authenticated session based on agent type."""

        # External CS — use session-cached authentication
        if bot_config.bot_name == "external_cs":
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

        # React Agent v4 — use Auth0 Bearer token
        elif auth_headers:
            async with aiohttp.ClientSession(headers=auth_headers) as session:
                yield session

        # Fallback — basic session
        else:
            async with aiohttp.ClientSession() as session:
                yield session

    return _factory


@pytest_asyncio.fixture(scope="function")
async def auth_session(authenticated_http_client):
    """Provide authenticated HTTP session for tests.

    This fixture yields an authenticated aiohttp session that tests can use
    directly. For external_cs, it includes session cookies. For other bots,
    it's a basic session.

    Usage:
        async def test_something(auth_session):
            # Session is already authenticated
            from tdi_ai_testing.integration.core.api_helpers import query_agent
            content, sid = await query_agent(
                endpoint, agent_id, assistant_id, message, headers,
                http_session=auth_session
            )
    """
    async with authenticated_http_client() as session:
        yield session
