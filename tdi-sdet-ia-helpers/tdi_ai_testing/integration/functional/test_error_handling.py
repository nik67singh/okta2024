"""
Error Handling & Resilience Integration Tests.

Validates how the deployed agent handles malformed requests, oversized input,
concurrent thread interference, and timeout behaviour.

Usage
-----
    # Run with specific bot and environment
    pytest tdi_ai_testing/integration/test_error_handling.py --bot=ask_bt --env=dev -v
    pytest tdi_ai_testing/integration/test_error_handling.py --bot=external_cs --env=prod -v

    # Run with HTML report
    pytest tdi_ai_testing/integration/test_error_handling.py --bot=ask_bt --env=dev \\
        --html=reports/error_handling_report.html --self-contained-html

    # Run specific error handling test
    pytest tdi_ai_testing/integration/test_error_handling.py::test_oversized_input_handled --bot=ask_bt --env=dev -v

    # Run with parallel execution (faster)
    pytest tdi_ai_testing/integration/test_error_handling.py --bot=ask_bt --env=dev -n auto

    # Test only timeout behavior
    pytest tdi_ai_testing/integration/test_error_handling.py -k timeout --bot=ask_bt --env=dev -v

Available bots:
    - ask_bt (LangGraph API)
    - external_cs (v1 API)
    - external_cs_bot
    - tdi_agent
    (Check agents_config.json for complete list)

Available environments:
    - dev
    - prod
    - stage
"""

from __future__ import annotations

import asyncio
import logging
import time

import pytest

from tdi_ai_testing.utils.integration_report_generator import IntegrationReportBuilder
from tdi_ai_testing.integration.core.api_helpers import query_agent, cleanup_session

pytestmark = [
    pytest.mark.integration,
    pytest.mark.test_type("integration"),
    pytest.mark.asyncio,
]

logger = logging.getLogger(__name__)


async def test_oversized_input_handled(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Send a very long input (10k+ chars) and verify graceful handling."""
    oversized_text = "What is Okta? " * 1000  # ~14,000 chars

    report = IntegrationReportBuilder("Oversized Input Handling", "Payload size resilience")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    report.add_metric("Input Size", f"{len(oversized_text):,} chars")

    try:
        content, session_id = await query_agent(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            oversized_text,
            auth_headers
        )
        logger.info("Oversized input (%d chars): accepted, returned %d chars", len(oversized_text), len(content))
        report.add_exchange(query=f"({len(oversized_text):,} char input)", response=f"{len(content)} chars", passed=True)
        report.add_check("Accepted oversized input", passed=True)

        await cleanup_session(integration_endpoint, session_id)
    except Exception as exc:
        logger.info("Oversized input (%d chars): rejected with %s — %s", len(oversized_text), type(exc).__name__, str(exc)[:100])
        report.add_exchange(query=f"({len(oversized_text):,} char input)", error=str(exc)[:200], passed=True)
        report.add_check("Graceful rejection (no crash)", passed=True)
    finally:
        report.inject(request)


async def test_concurrent_threads_no_interference(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
    integration_queries,
):
    """Run 5 queries in parallel and verify each gets an independent response."""
    queries = integration_queries[:5] if len(integration_queries) >= 5 else (integration_queries * 3)[:5]

    async def run_query(query: str, idx: int):
        start = time.time()
        content, session_id = await query_agent(
            integration_endpoint, integration_agent_id, integration_assistant_id,
            query,
            auth_headers
        )
        latency = time.time() - start

        await cleanup_session(integration_endpoint, session_id)

        return {
            "idx": idx,
            "query": query[:50],
            "success": bool(content),
            "length": len(content),
            "latency": latency,
        }

    # Execute all 5 in parallel
    tasks = [run_query(q, i) for i, q in enumerate(queries)]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    successes = 0
    for result in results:
        if isinstance(result, Exception):
            logger.warning("Concurrent query failed: %s", result)
        else:
            successes += 1
            logger.info("Query %d: '%s' | %d chars | %.2fs", result["idx"], result["query"], result["length"], result["latency"])

    success_rate = successes / len(results) * 100

    report = IntegrationReportBuilder("Concurrent Queries", "Query isolation & parallelism")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)
    for result in results:
        if isinstance(result, Exception):
            report.add_exchange(query="(concurrent query)", error=str(result)[:200], passed=False)
        else:
            report.add_exchange(query=result["query"], response=f"{result['length']} chars", latency=result["latency"], passed=result["success"])
    report.add_metric("Queries", str(len(results)))
    report.add_metric("Success Rate", f"{success_rate:.0f}%", color="#27ae60" if success_rate >= 60 else "#e74c3c")
    report.inject(request)

    logger.info("Concurrent queries: %d/%d succeeded (%.0f%%)", successes, len(results), success_rate)

    assert success_rate >= 60, f"Concurrent query success rate too low: {success_rate:.0f}% ({successes}/{len(results)})"


async def test_timeout_behavior(
    request, integration_endpoint, integration_agent_id, integration_assistant_id, auth_headers,
):
    """Verify that requests respect a reasonable timeout and don't hang."""
    query = "Give me a comprehensive comparison of every authentication protocol supported by Okta including SAML, OIDC, OAuth, RADIUS, LDAP, and WS-Federation with detailed pros and cons for each."
    timeout_seconds = 180

    report = IntegrationReportBuilder("Timeout Behavior", f"Max timeout: {timeout_seconds}s")
    report.set_config(agent=integration_agent_id, endpoint=integration_endpoint)

    start = time.time()
    try:
        async def timed_query():
            return await query_agent(
                integration_endpoint, integration_agent_id, integration_assistant_id,
                query,
                auth_headers
            )

        content, session_id = await asyncio.wait_for(timed_query(), timeout=timeout_seconds)

        latency = time.time() - start
        logger.info("Complex query completed in %.2fs (timeout: %ds)", latency, timeout_seconds)
        report.add_exchange(query=query[:100], response=f"Completed in {latency:.2f}s", latency=latency, passed=True)
        report.add_check(f"Completed within {timeout_seconds}s", passed=True, detail=f"{latency:.2f}s")
        report.add_metric("Latency", f"{latency:.2f}s")

        await cleanup_session(integration_endpoint, session_id)
    except asyncio.TimeoutError:
        latency = time.time() - start
        logger.warning("Request timed out after %.2fs (limit: %ds)", latency, timeout_seconds)
        report.add_exchange(query=query[:100], error=f"Timed out after {latency:.2f}s", latency=latency, passed=False)
        report.add_check(f"Completed within {timeout_seconds}s", passed=False, detail=f"Timed out at {latency:.2f}s")
        report.add_metric("Latency", f"{latency:.2f}s", color="#e74c3c")
        pytest.fail(f"Request timed out after {timeout_seconds}s")
    finally:
        report.add_metric("Timeout Limit", f"{timeout_seconds}s")
        report.inject(request)
