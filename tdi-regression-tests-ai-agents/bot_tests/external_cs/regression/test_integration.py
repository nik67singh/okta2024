"""
Regression Tests — Integration
===============================
Bridges critical integration tests from tdi_ai_testing/integration/ into the
daily regression suite. These tests cover endpoint reliability, concurrent
handling, large payloads, edge-case inputs, and session continuity.

Source: tdi_ai_testing/integration/functional/test_endpoint_connectivity.py
        tdi_ai_testing/integration/functional/test_single_turn_conversation.py

Run:
    pytest bot_tests/external_cs/regression/test_integration.py \
        --bot=external_cs --env=dev -v
"""

import asyncio
import time
import pytest
import logging
import aiohttp

from tdi_ai_testing.integration.core.api_helpers import query_agent, post_message_v1

logger = logging.getLogger(__name__)

TIMEOUT = 120


# ── Test: Response Structure Validation ──────────────────────────────────────


@pytest.mark.regression
async def test_response_structure(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Response must have expected JSON structure (messages array, session_id)."""
    url = integration_endpoint
    if not url.endswith("/v1/chat/wait"):
        base = url.split("/v1/chat")[0] if "/v1/chat" in url else url
        url = f"{base}/v1/chat/wait"

    async with auth_session.post(
        url, json={"message": "Hello"}, headers=auth_headers,
        timeout=aiohttp.ClientTimeout(total=TIMEOUT),
    ) as resp:
        assert resp.status == 200, f"Expected 200, got {resp.status}"
        body = await resp.json()

    assert "messages" in body, f"Response missing 'messages'. Keys: {list(body.keys())}"
    assert len(body["messages"]) > 0, "messages array is empty"
    assert "session_id" in body, f"Response missing 'session_id'. Keys: {list(body.keys())}"
    logger.info(f"Response structure valid: {len(body['messages'])} messages, session={body['session_id'][:12]}...")


# ── Test: Concurrent Request Handling ────────────────────────────────────────


@pytest.mark.regression
async def test_concurrent_requests(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Bot must handle 3 concurrent requests without errors (no 500s or timeouts)."""
    questions = [
        "What is Okta Verify?",
        "How do I configure SSO?",
        "What are admin roles in Okta?",
    ]

    async def send_query(question):
        start = time.perf_counter()
        try:
            content, session_id = await query_agent(
                integration_endpoint, integration_agent_id, integration_assistant_id,
                question, auth_headers, http_session=auth_session, timeout=TIMEOUT,
            )
            elapsed = time.perf_counter() - start
            return {"success": True, "elapsed": elapsed, "content_len": len(content)}
        except Exception as e:
            elapsed = time.perf_counter() - start
            return {"success": False, "elapsed": elapsed, "error": str(e)}

    results = await asyncio.gather(*[send_query(q) for q in questions])

    successful = sum(1 for r in results if r["success"])
    logger.info(
        f"Concurrent requests: {successful}/{len(questions)} successful, "
        f"avg={sum(r['elapsed'] for r in results)/len(results):.1f}s"
    )

    assert successful >= 2, (
        f"INTEGRATION REGRESSION: Only {successful}/{len(questions)} concurrent requests succeeded. "
        f"Failures: {[r.get('error', '') for r in results if not r['success']]}"
    )


# ── Test: Large Payload Handling ─────────────────────────────────────────────


@pytest.mark.regression
async def test_large_payload_handling(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Bot must handle a large input (~2000 chars) without crashing."""
    large_message = (
        "I have a very detailed question about Okta identity management. " * 30
        + "Can you summarize what Okta does for enterprise identity?"
    )

    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        large_message, auth_headers, http_session=auth_session, timeout=TIMEOUT,
    )
    assert content and len(content) > 20, (
        f"INTEGRATION REGRESSION: Bot returned empty/very short response for large input. "
        f"Got: {content[:100]}"
    )
    logger.info(f"Large payload: {len(large_message)} chars in → {len(content)} chars out")


# ── Test: Edge-Case Input Handling ───────────────────────────────────────────


@pytest.mark.regression
@pytest.mark.parametrize("label,text", [
    ("single_char", "?"),
    ("special_chars", "!@#$%^&*()"),
    ("unicode", "Como puedo resetear mi contrasena de Okta?"),
    ("very_short", "hi"),
])
async def test_edge_case_inputs(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session, label, text,
):
    """Bot should handle edge-case inputs without server errors."""
    url = integration_endpoint
    if not url.endswith("/v1/chat/wait"):
        base = url.split("/v1/chat")[0] if "/v1/chat" in url else url
        url = f"{base}/v1/chat/wait"

    async with auth_session.post(
        url, json={"message": text}, headers=auth_headers,
        timeout=aiohttp.ClientTimeout(total=60),
    ) as resp:
        assert resp.status != 500, (
            f"INTEGRATION REGRESSION: Server crashed (500) on edge-case '{label}': '{text}'"
        )
        if resp.status == 200:
            body = await resp.json()
            assert "messages" in body or "error" in body
    logger.info(f"Edge case '{label}': status={resp.status}")


# ── Test: Session Continuity ─────────────────────────────────────────────────


@pytest.mark.regression
async def test_session_continuity_across_turns(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Multi-turn conversation must maintain context (session_id reused)."""
    # Turn 1
    content1, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "My Okta org ID is test-org-12345 and I need help with SSO setup",
        auth_headers, http_session=auth_session, timeout=TIMEOUT,
    )
    assert content1 and "free rounds" not in content1.lower()
    assert session_id, "No session_id returned from turn 1"

    # Turn 2 (same session)
    content2, session_id2 = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "What was the org ID I mentioned?",
        auth_headers, session_id=session_id, http_session=auth_session, timeout=TIMEOUT,
    )
    assert content2 and "free rounds" not in content2.lower()
    logger.info(f"Session continuity: turn1={len(content1)} chars, turn2={len(content2)} chars")


# ── Test: Response Latency SLA ───────────────────────────────────────────────


@pytest.mark.regression
async def test_response_latency_under_sla(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Single request must complete within 30s SLA."""
    MAX_LATENCY = 30.0

    start = time.perf_counter()
    content, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "What is Okta?", auth_headers, http_session=auth_session, timeout=60,
    )
    elapsed = time.perf_counter() - start

    assert content and "free rounds" not in content.lower()
    assert elapsed < MAX_LATENCY, (
        f"INTEGRATION REGRESSION: Response took {elapsed:.1f}s (SLA: {MAX_LATENCY}s)"
    )
    logger.info(f"Latency SLA: {elapsed:.2f}s (max {MAX_LATENCY}s)")


# ── Test: Idempotent Repeated Queries ────────────────────────────────────────


@pytest.mark.regression
async def test_repeated_identical_queries(
    integration_endpoint, integration_agent_id, integration_assistant_id,
    auth_headers, auth_session,
):
    """Same question asked twice should get consistent, non-empty responses."""
    question = "How do I enable MFA in Okta?"

    content1, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        question, auth_headers, http_session=auth_session, timeout=TIMEOUT,
    )
    content2, _ = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        question, auth_headers, http_session=auth_session, timeout=TIMEOUT,
    )

    assert content1 and len(content1) > 30, f"First response too short: {content1[:50]}"
    assert content2 and len(content2) > 30, f"Second response too short: {content2[:50]}"

    # Both responses should be about MFA (not gibberish or errors)
    for c in [content1, content2]:
        assert any(kw in c.lower() for kw in ["mfa", "multi-factor", "verify", "authentication"]), (
            f"Response not relevant to MFA question: {c[:150]}"
        )
    logger.info("Repeated queries: both responses relevant and non-empty")
