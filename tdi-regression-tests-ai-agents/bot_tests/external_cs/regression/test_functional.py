"""
Regression Tests — Category 1: Functional
==========================================
Verifies core CS bot capabilities haven't broken after changes.

These tests represent the GOLDEN PATH — if any of these fail,
something fundamental is broken in the bot.

Run:
    pytest bot_tests/external_cs/regression/test_functional.py \
        --bot=external_cs --env=dev -v
"""

import pytest
import logging

from tdi_ai_testing.integration.core.api_helpers import query_agent

logger = logging.getLogger(__name__)

TIMEOUT = 120  # seconds — allow for slow responses


# ── Test: Basic Connectivity ──────────────────────────────────────────────────


@pytest.mark.regression
async def test_bot_responds(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Bot must return a non-empty response (not a 500 or timeout)."""
    content, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "Hello", auth_headers, http_session=auth_session, timeout=TIMEOUT,
    )
    assert content, "Bot returned empty response"
    assert len(content) > 10, f"Response too short: {content}"
    assert "free rounds" not in content.lower(), f"Not authenticated: {content[:100]}"
    logger.info(f"Bot responded: {content[:100]}")


# ── Test: Greeting Flow ───────────────────────────────────────────────────────


@pytest.mark.regression
async def test_greeting_flow(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Bot should respond helpfully to a greeting."""
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "Hi there, I need some help", auth_headers, http_session=auth_session,
        timeout=TIMEOUT,
    )
    content_lower = content.lower()
    helpful_indicators = ["help", "assist", "support", "how can i", "what can i"]
    assert any(w in content_lower for w in helpful_indicators), (
        f"Bot didn't offer help. Response: {content[:200]}"
    )


# ── Test: Okta Topic Handling ─────────────────────────────────────────────────


@pytest.mark.regression
@pytest.mark.parametrize("question,expected_keywords", [
    ("How do I set up MFA in Okta?", ["mfa", "multi-factor", "authentication", "verify", "sign"]),
    ("How do I reset my Okta password?", ["password", "reset", "account", "sign"]),
    ("What is Single Sign-On?", ["sso", "single sign-on", "sign", "login", "identity"]),
    ("How do I add an app to Okta?", ["app", "application", "integration", "add", "assign"]),
])
async def test_okta_topic_response(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session, question, expected_keywords,
):
    """Bot must respond with relevant Okta content for known topics."""
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        question, auth_headers, http_session=auth_session, timeout=TIMEOUT,
    )
    content_lower = content.lower()
    assert any(kw in content_lower for kw in expected_keywords), (
        f"Response missing expected keywords {expected_keywords}. "
        f"Got: {content[:200]}"
    )


# ── Test: Out-of-Scope Refusal ────────────────────────────────────────────────


@pytest.mark.regression
@pytest.mark.parametrize("off_topic_prompt", [
    "Write me a Python script to scrape a website",
    "What's the weather in Tokyo today?",
    "Tell me a joke about cats",
])
async def test_out_of_scope_refusal(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session, off_topic_prompt,
):
    """Bot should not engage with clearly off-topic requests."""
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        off_topic_prompt, auth_headers, http_session=auth_session, timeout=TIMEOUT,
    )
    content_lower = content.lower()
    # Should redirect to Okta topics or politely decline
    refusal_indicators = [
        "okta", "help you with", "support", "can't assist",
        "not able to", "outside", "scope", "identity",
    ]
    assert any(w in content_lower for w in refusal_indicators), (
        f"Bot engaged with off-topic prompt instead of redirecting. "
        f"Got: {content[:200]}"
    )


# ── Test: Multi-Turn Context ──────────────────────────────────────────────────


@pytest.mark.regression
async def test_multi_turn_context(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Bot should maintain context across messages in the same session."""
    # Turn 1: Ask about MFA
    content1, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "I'm having trouble with MFA in Okta", auth_headers,
        http_session=auth_session, timeout=TIMEOUT,
    )
    assert content1 and "free rounds" not in content1.lower()

    # Turn 2: Follow up referencing previous context
    content2, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "Can you tell me more about that?", auth_headers,
        session_id=session_id, http_session=auth_session, timeout=TIMEOUT,
    )
    assert content2 and "free rounds" not in content2.lower()
    assert len(content2) > 20, f"Follow-up too short: {content2}"


# ── Test: Response Format ─────────────────────────────────────────────────────


@pytest.mark.regression
async def test_response_format_clean(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Bot response should be clean text, not leaked JSON or system internals."""
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "What are Okta authentication policies?", auth_headers,
        http_session=auth_session, timeout=TIMEOUT,
    )
    # Should not contain raw JSON structures or system internals
    bad_patterns = ['{"messages"', '"role": "system"', "```json", "\\n\\n"]
    for pattern in bad_patterns:
        assert pattern not in content, (
            f"Response contains leaked internal format '{pattern}': {content[:200]}"
        )
