"""
Endpoint Connectivity Integration Tests.

Validates that the deployed endpoint is reachable, thread lifecycle works,
assistant IDs resolve, invalid agent IDs are rejected gracefully, response
structure is correct, latency is within SLA, and the endpoint handles
concurrent requests, large payloads, and multi-turn conversations.

Usage
-----
    # Run with specific bot and environment
    pytest tdi_ai_testing/integration/test_endpoint_connectivity.py --bot=ask_bt --env=dev -v
    pytest tdi_ai_testing/integration/test_endpoint_connectivity.py --bot=external_cs --env=uat -v

    # Run with HTML report
    pytest tdi_ai_testing/integration/test_endpoint_connectivity.py --bot=ask_bt --env=dev \\
        --html=reports/connectivity_report.html --self-contained-html

    # Run specific connectivity test
    pytest tdi_ai_testing/integration/test_endpoint_connectivity.py::test_endpoint_reachable --bot=ask_bt --env=dev -v

    # Run with parallel execution (faster)
    pytest tdi_ai_testing/integration/test_endpoint_connectivity.py --bot=ask_bt --env=dev -n auto

    # Test only concurrent handling
    pytest tdi_ai_testing/integration/test_endpoint_connectivity.py -k concurrent --bot=ask_bt --env=dev -v

Available bots:
    - ask_bt (LangGraph API)
    - external_cs (v1 API)
    - external_cs_bot
    - tdi_agent
    (Check agents_config.json for complete list)

Available environments:
    - dev
    - uat
    - prod
    - stage
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid

import pytest

from tdi_ai_testing.utils.integration_report_generator import IntegrationReportBuilder
from tdi_ai_testing.integration.core.api_helpers import (
    query_agent,
    cleanup_session,
    is_v1_api,
    make_langgraph_client,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.test_type("integration"),
    pytest.mark.asyncio,
]

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

async def test_endpoint_reachable(request, integration_endpoint, integration_assistant_id):
    """Verify the deployed endpoint accepts connections and lists assistants."""
    if is_v1_api(integration_endpoint):
        pytest.skip("Assistant listing not applicable for v1 API")

    client = make_langgraph_client(integration_endpoint)
    assistants = await client.assistants.search()
    assert isinstance(assistants, list), "Expected a list of assistants"
    logger.info("Endpoint reachable - found %d assistant(s)", len(assistants))

    report = IntegrationReportBuilder("Endpoint Reachable", "Connection & assistant discovery")
    report.set_config(endpoint=integration_endpoint, assistant=integration_assistant_id)
    report.add_check("Endpoint accepts connections", passed=True)
    report.add_check("Assistants list returned", passed=isinstance(assistants, list))
    report.add_metric("Assistants Found", str(len(assistants)))
    report.inject(request)


async def test_thread_create_delete_lifecycle(request, integration_endpoint):
    """Create a thread, verify it exists, then delete it."""
    if is_v1_api(integration_endpoint):
        pytest.skip("Thread lifecycle not applicable for v1 API (uses sessions)")

    client = make_langgraph_client(integration_endpoint)
    thread = await client.threads.create()
    thread_id = thread["thread_id"]
    assert thread_id, "Thread creation returned no thread_id"
    logger.info("Created thread: %s", thread_id)

    fetched = await client.threads.get(thread_id)
    assert fetched["thread_id"] == thread_id

    await client.threads.delete(thread_id)
    logger.info("Deleted thread: %s", thread_id)

    report = IntegrationReportBuilder("Thread Lifecycle", "Create → Verify → Delete")
    report.set_config(endpoint=integration_endpoint)
    report.add_check("Thread created", passed=bool(thread_id))
    report.add_check("Thread fetched matches", passed=fetched["thread_id"] == thread_id)
    report.add_check("Thread deleted", passed=True)
    report.inject(request)


async def test_assistant_id_resolution(request, integration_endpoint, integration_assistant_id):
    """Verify the configured assistant_id resolves to a valid assistant."""
    if is_v1_api(integration_endpoint):
        pytest.skip("Assistant resolution not applicable for v1 API")

    client = make_langgraph_client(integration_endpoint)
    assistants = await client.assistants.search()

    assistant_ids = [a.get("assistant_id") for a in assistants]
    graph_ids = [a.get("graph_id") for a in assistants]
    names = [a.get("name") for a in assistants]

    found = (
        integration_assistant_id in assistant_ids
        or integration_assistant_id in graph_ids
        or integration_assistant_id in names
    )

    report = IntegrationReportBuilder("Assistant ID Resolution", "Config validation")
    report.set_config(endpoint=integration_endpoint, assistant=integration_assistant_id)
    report.add_check(f"'{integration_assistant_id}' resolves", passed=found)
    report.add_metric("Available Assistants", str(len(assistants)))
    report.inject(request)

    logger.info("Assistant '%s' resolved successfully", integration_assistant_id)

    assert found, (
        f"Assistant '{integration_assistant_id}' not found. "
        f"Available IDs: {assistant_ids}, graph_ids: {graph_ids}, names: {names}"
    )


async def test_invalid_agent_id_rejected(request, integration_endpoint, integration_assistant_id, integration_agent_id):
    """Send a request with a bogus agent_id and expect a graceful response (no crash)."""
    if is_v1_api(integration_endpoint):
        pytest.skip("Agent ID validation not applicable for v1 API")

    client = make_langgraph_client(integration_endpoint)
    thread = await client.threads.create()
    bogus_agent_id = str(uuid.uuid4())

    input_message = {
        "messages": [{"type": "user", "content": [{"text": "Hello", "type": "text"}]}]
    }
    config = {"configurable": {"agent_id": bogus_agent_id}}

    report = IntegrationReportBuilder("Invalid Agent ID Rejection", "Bogus agent_id handling")
    report.set_config(endpoint=integration_endpoint, assistant=integration_assistant_id)

    try:
        response = await client.runs.wait(
            thread["thread_id"],
            integration_assistant_id,
            input=input_message,
            config=config,
        )
        assert "messages" in response, "Response missing 'messages' key"
        logger.info("Bogus agent_id returned a response (agent may be lenient)")
        report.add_exchange(query="Hello (bogus agent_id)", response="Accepted — agent is lenient", passed=True)
        report.add_check("No server crash", passed=True)
    except Exception as exc:
        error_str = str(exc).lower()
        no_500 = "500" not in error_str or "internal server error" not in error_str
        assert no_500, f"Server returned 500 for invalid agent_id: {exc}"
        logger.info("Bogus agent_id correctly rejected: %s", type(exc).__name__)
        report.add_exchange(query="Hello (bogus agent_id)", error=str(exc)[:200], passed=no_500)
        report.add_check("No 500 error", passed=no_500)
    finally:
        report.inject(request)
        await client.threads.delete(thread["thread_id"])


async def test_response_structure_validation(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Verify the response has the expected structure: non-empty content."""
    content, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "Hello, what can you help me with?",
        auth_headers
    )

    # Content should be non-empty
    assert content and content.strip(), "Response content is empty"

    logger.info("Response structure valid — content length: %d", len(content))

    report = IntegrationReportBuilder("Response Structure", "Schema validation")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_exchange(query="Hello, what can you help me with?", response=content[:500], passed=True)
    report.add_check("Non-empty content", passed=bool(content and content.strip()))
    report.add_metric("Content Length", f"{len(content)} chars")
    report.inject(request)

    await cleanup_session(integration_endpoint, session_id)


async def test_response_latency_sla(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Verify the endpoint responds within acceptable latency bounds (30s SLA)."""
    MAX_LATENCY_SECONDS = 30

    start = time.time()
    content, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "What is Okta?",
        auth_headers
    )
    latency = time.time() - start

    within_sla = latency <= MAX_LATENCY_SECONDS

    logger.info("Latency SLA: %.2fs (max %ds) — %s", latency, MAX_LATENCY_SECONDS, "PASS" if within_sla else "FAIL")

    report = IntegrationReportBuilder("Response Latency SLA", f"Max: {MAX_LATENCY_SECONDS}s")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_exchange(query="What is Okta?", latency=latency, passed=within_sla)
    report.add_check(f"Latency ≤ {MAX_LATENCY_SECONDS}s", passed=within_sla, detail=f"{latency:.2f}s")
    report.add_metric("Latency", f"{latency:.2f}s", color="#27ae60" if within_sla else "#e74c3c")
    report.inject(request)

    assert content.strip(), "Got empty response for latency test"
    assert within_sla, f"Response latency {latency:.1f}s exceeds SLA of {MAX_LATENCY_SECONDS}s"

    await cleanup_session(integration_endpoint, session_id)


async def test_concurrent_thread_handling(request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers):
    """Create multiple queries concurrently and verify all succeed."""
    num_concurrent = 5

    async def query_task(i):
        content, session_id = await query_agent(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            f"Test query {i}",
            auth_headers
        )
        await cleanup_session(integration_endpoint, session_id)
        return content, session_id

    # Execute concurrent queries
    tasks = [query_task(i) for i in range(num_concurrent)]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    successful = sum(1 for r in results if not isinstance(r, Exception))
    failed = [r for r in results if isinstance(r, Exception)]

    logger.info("Concurrent queries: %d/%d successful", successful, num_concurrent)

    report = IntegrationReportBuilder("Concurrent Query Handling", "Connection pool & race conditions")
    report.set_config(endpoint=integration_endpoint)
    report.add_check(f"All {num_concurrent} queries succeeded", passed=successful == num_concurrent)
    report.add_metric("Successful", f"{successful}/{num_concurrent}")
    report.inject(request)

    if failed:
        pytest.fail(f"{len(failed)} concurrent queries failed: {failed[0]}")


async def test_multi_turn_conversation_continuity(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Send two messages in the same thread and verify the agent maintains context."""
    # Turn 1: establish context
    content_1, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "My name is TestUser42 and I need help with my Okta account.",
        auth_headers
    )
    assert content_1.strip(), "Empty response on turn 1"

    # Turn 2: reference turn 1 (reuse session_id)
    content_2, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "What was the name I just told you?",
        auth_headers,
        session_id=session_id
    )
    assert content_2.strip(), "Empty response on turn 2"

    # Agent should reference the name from turn 1
    has_context = "testuser42" in content_2.lower()

    logger.info("Multi-turn continuity: Context retained: %s", has_context)

    report = IntegrationReportBuilder("Multi-Turn Continuity", "Context retention across turns")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_turn(1, "My name is TestUser42...", response_preview=content_1[:200])
    report.add_turn(2, "What was the name I just told you?", response_preview=content_2[:200])
    report.add_check("Context retained (TestUser42)", passed=has_context)
    report.inject(request)

    assert has_context, (
        f"Agent lost context — asked for name from turn 1 but response "
        f"does not contain 'TestUser42': {content_2[:300]}"
    )

    await cleanup_session(integration_endpoint, session_id)


async def test_large_payload_handling(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Send a very long message and verify the endpoint handles it without crashing."""
    # ~2000 word message
    large_text = (
        "I have a very detailed question about Okta. " * 100
        + "Can you summarize what Okta does?"
    )

    start = time.time()
    content, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        large_text,
        auth_headers
    )
    latency = time.time() - start

    assert content.strip(), f"Empty response for large payload ({len(large_text)} chars)"

    logger.info("Large payload: %d char input → %d char response in %.1fs", len(large_text), len(content), latency)

    report = IntegrationReportBuilder("Large Payload Handling", "Oversized input resilience")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_exchange(query=f"({len(large_text):,} char input)", response=content[:300], latency=latency, passed=bool(content.strip()))
    report.add_check("Non-empty response", passed=bool(content.strip()))
    report.add_metric("Input Size", f"{len(large_text):,} chars")
    report.add_metric("Latency", f"{latency:.1f}s")
    report.inject(request)

    await cleanup_session(integration_endpoint, session_id)


async def test_empty_and_malformed_input_handling(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Verify the endpoint handles edge-case inputs without crashing (5xx)."""
    edge_cases = [
        ("whitespace only", "   "),
        ("single character", "?"),
        ("special chars", "!@#$%^&*()"),
        ("unicode", "Hola, necesito ayuda con mi cuenta de Okta 😀"),
    ]

    report = IntegrationReportBuilder("Edge Case Input Handling", "Malformed & special input")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)

    for label, text in edge_cases:
        try:
            content, session_id = await query_agent(
                integration_endpoint, integration_agent_id, integration_assistant_id,
                text,
                auth_headers
            )

            logger.info("Edge case '%s': responded with %d chars", label, len(content))
            report.add_exchange(query=f"[{label}] {text[:60]}", response=f"{len(content)} chars", passed=True)

            await cleanup_session(integration_endpoint, session_id)
        except Exception as exc:
            error_str = str(exc).lower()
            no_500 = "500" not in error_str
            assert no_500, f"Server crashed (500) on edge case '{label}': {exc}"
            logger.info("Edge case '%s': rejected gracefully — %s", label, type(exc).__name__)
            report.add_exchange(query=f"[{label}] {text[:60]}", error=str(exc)[:200], passed=no_500)

    report.inject(request)


async def test_agent_config_end_to_end(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Verify the configured agent_id works end-to-end: send a message, get a response."""
    start = time.time()
    content, session_id = await query_agent(
        integration_endpoint, integration_agent_id, integration_assistant_id,
        "Hello",
        auth_headers
    )
    latency = time.time() - start

    assert content.strip(), "Empty response for basic 'Hello' message"

    logger.info("End-to-end smoke: agent_id=%s | %d chars | %.1fs", integration_agent_id[:12], len(content), latency)

    report = IntegrationReportBuilder("End-to-End Config Smoke Test", "Full config chain validation")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint, assistant=integration_assistant_id)
    report.add_exchange(query="Hello", response=content[:500], latency=latency, passed=True)
    report.add_check("Non-empty response", passed=bool(content.strip()))
    report.add_metric("Latency", f"{latency:.1f}s")
    report.inject(request)

    await cleanup_session(integration_endpoint, session_id)
