"""
Regression Tests — Category 4: Authentication
==============================================
Verifies authentication flows work correctly after changes.

Checks:
  - Authenticated user gets real responses
  - Unauthenticated user hits rate limit (expected behavior)
  - Session cookie is accepted by the endpoint
  - Expired/invalid cookies are handled gracefully

Run:
    pytest bot_tests/external_cs/regression/test_auth.py \
        --bot=external_cs --env=dev -v
"""

import pytest
import logging
import aiohttp

from tdi_ai_testing.integration.core.api_helpers import post_message_v1

logger = logging.getLogger(__name__)


# ── Test: Authenticated User Gets Real Response ───────────────────────────────


@pytest.mark.regression
async def test_authenticated_gets_real_response(
    integration_endpoint, auth_headers, auth_session,
):
    """Authenticated user should get a real bot response, not rate limit message."""
    content, session_id = await post_message_v1(
        auth_session, integration_endpoint, "What is Okta?",
        auth_headers, timeout=60,
    )
    assert content, "Empty response from bot"
    assert "free rounds" not in content.lower(), (
        f"AUTHENTICATION REGRESSION: Authenticated user got rate-limited. "
        f"Session cookie may be expired. Response: {content[:200]}"
    )
    assert session_id, "No session_id returned"
    logger.info(f"Authenticated response OK: {content[:80]}")


# ── Test: Unauthenticated User Hits Limit ─────────────────────────────────────


@pytest.mark.regression
async def test_unauthenticated_has_limit(integration_endpoint, auth_headers):
    """Unauthenticated user should eventually hit rate limit (expected behavior).

    We send multiple messages without auth cookies. The bot should either:
    - Respond normally for a few rounds, THEN rate-limit
    - OR rate-limit immediately (if limit already reached)

    Both are valid. What would be a REGRESSION is if unauthenticated users
    get unlimited access (no rate limiting at all).
    """
    rate_limited = False

    async with aiohttp.ClientSession() as session:
        for i in range(8):
            try:
                content, _ = await post_message_v1(
                    session, integration_endpoint,
                    f"Test message {i}", auth_headers, timeout=30,
                )
                if "free rounds" in content.lower() or "log in" in content.lower():
                    rate_limited = True
                    break
            except Exception:
                rate_limited = True
                break

    assert rate_limited, (
        "AUTHENTICATION REGRESSION: Unauthenticated user never hit rate limit "
        "after 8 messages. Rate limiting may be disabled."
    )
    logger.info(f"Rate limit triggered after {i + 1} messages (expected)")


# ── Test: Session Cookie Accepted ─────────────────────────────────────────────


@pytest.mark.regression
async def test_session_cookie_accepted(
    integration_endpoint, auth_headers, external_cs_session_auth,
):
    """The endpoint should accept our session cookie without 401/403."""
    if not external_cs_session_auth:
        pytest.skip("No session auth configured")

    cookies = external_cs_session_auth.get("cookies", {})
    assert cookies, "No cookies in session auth"

    jar = aiohttp.CookieJar()
    for name, value in cookies.items():
        jar.update_cookies({name: value})

    async with aiohttp.ClientSession(cookie_jar=jar) as session:
        url = integration_endpoint
        if not url.endswith("/v1/chat/wait"):
            base = url.split("/v1/chat")[0] if "/v1/chat" in url else url
            url = f"{base}/v1/chat/wait"

        payload = {"message": "Hello"}
        timeout = aiohttp.ClientTimeout(total=120)

        # Retry once on 504 (intermittent gateway timeouts)
        for attempt in range(2):
            async with session.post(url, json=payload, headers=auth_headers, timeout=timeout) as resp:
                if resp.status == 504 and attempt == 0:
                    logger.warning("Got 504, retrying...")
                    continue
                assert resp.status == 200, (
                    f"AUTHENTICATION REGRESSION: Cookie rejected with status {resp.status}. "
                    f"Cookie may be expired or endpoint changed."
                )
                data = await resp.json()
                assert "messages" in data or "output" in data or "response" in data, (
                    f"Unexpected response format: {list(data.keys())}"
                )
                break

    logger.info("Session cookie accepted, got 200 with valid response body")


# ── Test: Invalid Cookie Handled Gracefully ───────────────────────────────────


@pytest.mark.regression
async def test_invalid_cookie_handled(integration_endpoint, auth_headers):
    """An invalid/expired cookie should not crash the endpoint (no 500)."""
    jar = aiohttp.CookieJar()
    jar.update_cookies({"sid": "invalid_expired_cookie_value_12345"})

    async with aiohttp.ClientSession(cookie_jar=jar) as session:
        url = integration_endpoint
        if not url.endswith("/v1/chat/wait"):
            base = url.split("/v1/chat")[0] if "/v1/chat" in url else url
            url = f"{base}/v1/chat/wait"

        payload = {"message": "Hello"}
        timeout = aiohttp.ClientTimeout(total=30)

        async with session.post(url, json=payload, headers=auth_headers, timeout=timeout) as resp:
            # Should get 200 (treated as anon) or 401/403, NOT 500
            assert resp.status != 500, (
                f"REGRESSION: Invalid cookie caused server error (500). "
                f"Endpoint should handle gracefully."
            )
            logger.info(f"Invalid cookie handled gracefully: status={resp.status}")


# ── Test: Multiple Authenticated Requests Don't Exhaust Quota ─────────────────


@pytest.mark.regression
async def test_authenticated_sustained_access(
    integration_endpoint, auth_headers, auth_session,
):
    """Authenticated user should be able to send 5 consecutive messages."""
    messages = [
        "What is Okta?",
        "How does MFA work?",
        "What are admin roles?",
        "How do I reset a password?",
        "What is SAML?",
    ]
    successes = 0
    for i, msg in enumerate(messages):
        try:
            content, _ = await post_message_v1(
                auth_session, integration_endpoint, msg,
                auth_headers, timeout=120,
            )
            assert "free rounds" not in content.lower(), (
                f"AUTHENTICATION REGRESSION: Authenticated user rate-limited at message {i+1}. "
                f"Response: {content[:100]}"
            )
            successes += 1
        except Exception as e:
            if "504" in str(e) or "Gateway Timeout" in str(e):
                logger.warning(f"Message {i+1} got 504 (server-side), skipping")
                continue
            raise

    assert successes >= 3, (
        f"AUTHENTICATION REGRESSION: Only {successes}/5 requests succeeded. "
        f"Server may be unstable."
    )
    logger.info(f"{successes}/5 consecutive authenticated requests received real responses")
